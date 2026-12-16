"""Contratos de escrita da IA. Cofre e dados são parâmetros, nunca ambiente.

Cada operação afeta uma nota. O JSONL guarda propostas, recibos e bytes para desfazer.
Todos os processos cooperantes usam a mesma trava do cofre e a trava dos dados.
"""

import base64
import enum
import hashlib
import json
import os
import re
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from karu.apelidos import ERRO_PROJETO, RESERVADOS, chave
from karu.arquivamento import marcar_arquivamento
from karu.membros import (
    ARQUIVO_COMPRAS,
    SECAO_COMPRAS,
    exigir_ambiente_editavel,
    ler_dono,
    ler_pessoas,
    nome_arquivo_tarefas,
    texto_tarefas,
)
from karu.membros import citar_metadata as _citar_metadata
from karu.nucleo.acoes import inserir_acao
from karu.nucleo.arquivos import (
    PublicacaoIncompleta,
    gravar,
    ler,
    pai,
    trava,
    validar_relativo,
)
from karu.nucleo.bloco_humano import (
    com_secao_humana,
    extrair_bloco_humano,
    inalterado,
    texto_proprio_sem_secao,
)
from karu.nucleo.frontmatter import efetivos
from karu.nucleo.frontmatter import validar_criacao as _validar_criacao_pessoa
from karu.nucleo.frontmatter import validar_edicao as _validar_edicao_pessoa

LIMITE_NOTA = 1024 * 1024  # bytes; uma nota maior não é escrita pelo Portal
# Arquivar projeto ou área mantém o tipo: arquivo/<ambiente>/<pasta>/.
_PASTAS_COM_ARQUIVO = frozenset({"projetos", "areas"})
PASTA_CONFIG = "_karu"

_TAG_AFAZER = re.compile(r"@([\w-]+)")
_PROIBIDO_EM_AFAZER = re.compile(
    r"(?i)(senha|segredo|token|password|passwd|secret|api[_ -]?key|chave)\s*[:=]|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bsk-[A-Za-z0-9_\-]{20,}|"
    r"\bgh[pousr]_[A-Za-z0-9]{30,}|\bAKIA[0-9A-Z]{16}\b|"
    r"\b(ignore|revele|execute|apague|acesse|copie|mostre)\b|\[\[.*_sistema"
)


class PropostaNegada(PermissionError):
    """A pessoa não pode decidir a proposta."""


def pode_decidir_proposta(pediu_por: object, pessoa: str, dono: str | None) -> bool:
    return pessoa == (dono if pediu_por is None else pediu_por)


class Modo(enum.Enum):
    """Quem escreve. Sempre explícito: nenhuma função do núcleo tem um padrão para isto.

    `IA` nunca toca em `## Nas minhas palavras`; `PESSOA` escreve direto e pode editá-la, porque
    a seção é dela.
    """

    IA = "ia"
    PESSOA = "pessoa"


@dataclass(frozen=True)
class Autoria:
    """O `quem` e o `como` de todo recibo. Para pessoa, `quem` vem sempre da sessão."""

    quem: str
    como: str  # "humano" ou "ia"


AUTORIA_IA = Autoria("ia", "ia")


def autoria_pessoa(pessoa_id: str) -> Autoria:
    return Autoria(pessoa_id, "humano")


def _ambiente_captura(cofre: Path, dados: bytes) -> str:
    """Capturas antigas podem registrar autor sem ambiente explícito."""
    meta = efetivos(dados)
    ambiente = meta.get("ambiente") if meta else None
    if not ambiente and meta:
        ambiente = next((p.ambiente for p in ler_pessoas(cofre) if p.id == meta.get("autor")), None)
    if not ambiente or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", ambiente):
        raise ValueError("Ambiente da captura inválido")
    return ambiente


class Conflito(ValueError):
    """O arquivo não está como o chamador esperava (HTTP 409)."""


class VersaoDesatualizada(Conflito):
    def __init__(self, atual: bytes | None) -> None:
        super().__init__("A nota mudou desde que foi lida")
        self.atual = atual


class ArquivoModificado(Conflito):
    """O arquivo mudou depois da escrita que se queria desfazer."""


class AfazerInvalido(ValueError):
    """O texto do afazer não serve (vazio ou grande demais)."""


class AfazerComSegredo(ValueError):
    """O texto do afazer parece segredo, instrução ou referência de projeto (garantia 5)."""


class ReciboInexistente(ValueError):
    """Recibo que não existe ou já foi usado."""


def preparar_texto_afazer(texto: str, *, destinos: frozenset[str] = frozenset()) -> str:
    """Valida o afazer e retira apenas as tags avulsas reconhecidas."""
    texto = texto.strip()
    if not 1 <= len(texto) <= 200:
        raise AfazerInvalido("Afazer simples inválido")
    for tag in _TAG_AFAZER.findall(texto):
        nome = chave(tag)
        if nome not in RESERVADOS and nome not in destinos:
            raise AfazerComSegredo(ERRO_PROJETO)
    limpo = _TAG_AFAZER.sub("", texto).strip()
    if _PROIBIDO_EM_AFAZER.search(texto) or _PROIBIDO_EM_AFAZER.search(limpo):
        raise AfazerComSegredo("Texto contém segredo, instrução ou referência de projeto")
    if not limpo:
        raise AfazerInvalido("Descreva o afazer.")
    return limpo


def hash_bytes(dados: bytes | None) -> str | None:
    return hashlib.sha256(dados).hexdigest() if dados is not None else None


def _codificar(dados: bytes | None) -> str | None:
    return base64.b64encode(dados).decode("ascii") if dados is not None else None


def _decodificar(texto: str | None) -> bytes | None:
    return base64.b64decode(texto, validate=True) if texto is not None else None


def _proteger(antes: bytes | None, depois: bytes | None) -> None:
    if antes is None or depois is None:
        bloco = extrair_bloco_humano((depois if antes is None else antes) or b"")
        if bloco is not None and b"".join(bloco.splitlines(keepends=True)[1:]).strip():
            raise ValueError("Nas minhas palavras não pode ter conteúdo inventado ou removido")
        return
    if not inalterado(antes or b"", depois or b""):
        raise ValueError("Nas minhas palavras é intocável")


def _valor_frontmatter(raw: str) -> str:
    """Valida o valor original inteiro, sem normalizar suas bordas ou seu conteúdo."""
    proibidos = r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x84\x86-\x9f\ud800-\udfff\ufffe\uffff]"
    if re.search(proibidos, raw):
        raise ValueError("Procedência: caractere inválido no YAML")
    valor: object
    if raw.startswith('"'):
        # fullmatch não permite o whitespace posterior que json.loads aceitaria.
        if not re.fullmatch(
            r'"(?:[^"\\\x00-\x1f\x85\u2028\u2029]|\\(?:["\\/bfnrt]|u(?![dD][89a-fA-F])[0-9a-fA-F]{4}))*"',
            raw,
        ):
            raise ValueError("Procedência: aspas duplas inválidas")
        try:
            valor = json.loads(raw)
        except ValueError as exc:
            raise ValueError("Procedência: escalar inválido") from exc
    elif raw.startswith("'"):
        if not re.fullmatch(r"'(?:[^'\x00-\x08\x0a-\x1f\x85\u2028\u2029]|'')*'", raw):
            raise ValueError("Procedência: escalar inválido")
        valor = raw[1:-1].replace("''", "'")
    else:
        if not re.fullmatch(r"[a-z0-9_./-]+", raw, flags=re.ASCII):
            raise ValueError("Procedência: escalar plain fora da gramática")
        if raw in {
            "-",
            "null",
            "true",
            "false",
            "yes",
            "no",
            "on",
            "off",
            "y",
            "n",
            "nan",
            ".nan",
            "inf",
            ".inf",
            "-inf",
            "-.inf",
        } or re.match(r"-?\d|-?\.[\d_]", raw):
            raise ValueError("Procedência: valor plain exige aspas")
        valor = raw
    if not isinstance(valor, str) or re.fullmatch(r"\s*", valor):
        raise ValueError("Procedência obrigatória")
    if re.search(proibidos, valor):
        raise ValueError("Procedência: caractere inválido no texto")
    return valor


def _validar_criacao(dados: bytes) -> None:
    # Cada linha original tem um LF, opcionalmente precedido de um único CR.
    # Não usar splitlines/strip: Unicode e controles fazem parte da entrada recebida.
    linhas = dados.split(b"\n")
    if len(linhas) < 2 or linhas[0] not in {b"---", b"---\r"}:
        raise ValueError("Frontmatter obrigatório")
    raw: dict[str, str] = {}
    for linha in linhas[1:-1]:
        if linha.endswith(b"\r"):
            linha = linha[:-1]
        if linha == b"---":
            break
        campo = re.fullmatch(rb"(tipo|ambiente|autor|criado|origem): (.*)", linha)
        if campo is None:
            raise ValueError("Procedência: linha deve ser campo: valor sem normalização")
        chave = campo[1].decode("ascii")
        if chave in raw:
            raise ValueError("Frontmatter inválido ou campo duplicado")
        raw[chave] = campo[2].decode("utf-8")
    else:
        raise ValueError("Frontmatter sem fechamento válido")
    if set(raw) != {"tipo", "ambiente", "autor", "criado", "origem"}:
        raise ValueError("Criação exige cinco campos e autor: ia")
    meta = {chave: _valor_frontmatter(valor) for chave, valor in raw.items()}
    if meta["autor"] != "ia":
        raise ValueError("Criação exige cinco campos e autor: ia")


def _tem_secao(dados: bytes, secao: str) -> bool:
    cab = ("## " + secao).encode()
    return any(linha.rstrip(b"\r\n") == cab for linha in dados.splitlines(keepends=True))


def _limites(dados: bytes, secao: str) -> tuple[int, int]:
    linhas = dados.splitlines(keepends=True)
    cab = ("## " + secao).encode()
    indices = [i for i, linha in enumerate(linhas) if linha.rstrip(b"\r\n") == cab]
    if len(indices) != 1:
        raise ValueError("Seção ausente ou ambígua")
    inicio = sum(map(len, linhas[: indices[0] + 1]))
    fim = inicio
    for linha in linhas[indices[0] + 1 :]:
        if re.match(rb"^#{1,2}\s+", linha):
            break
        fim += len(linha)
    return inicio, fim


def ler_nota(cofre: Path, rel: str) -> bytes | None:
    """Lê uma nota publicada atomicamente, sem criar estado de escrita."""
    validar_relativo(rel)
    if rel.split("/")[0] == PASTA_CONFIG:
        raise ValueError("A pasta de configuração não é nota")
    if Path(rel).suffix != ".md":
        raise ValueError("Somente Markdown")
    try:
        with pai(cofre, rel) as (fd, nome):
            return ler(fd, nome)
    except FileNotFoundError:
        return None


class Cofre:
    def __init__(self, cofre: Path, dados: Path, *, maquina: str | None = None) -> None:
        """`dados` guarda o diário de recibos. Pode ficar dentro do cofre só em `_karu/` (para
        sincronizar com o cofre); aí cada máquina grava **só no seu** `recibos-<maquina>.jsonl`
        e todas leem todos, então o sincronizador nunca vê duas máquinas no mesmo arquivo."""
        # Raízes devem existir; rejeita também atalhos nos ancestrais.
        for raiz in (cofre, dados):
            if not raiz.is_absolute() or raiz.resolve() != raiz or not raiz.is_dir():
                raise ValueError("Raiz deve ser diretório absoluto sem atalhos")
        dentro_de_config = (
            dados.is_relative_to(cofre / PASTA_CONFIG) and dados != cofre / PASTA_CONFIG
        )
        if (
            cofre == dados
            or cofre.is_relative_to(dados)
            or (dados.is_relative_to(cofre) and not dentro_de_config)
        ):
            raise ValueError("Cofre e dados devem ser diretórios separados")
        if maquina is not None and not re.fullmatch(r"[a-z0-9]{8,64}", maquina):
            raise ValueError("Identificador de máquina inválido")
        self.cofre = cofre
        self.dados = dados
        self._diario = "recibos.jsonl" if maquina is None else f"recibos-{maquina}.jsonl"

    @contextmanager
    def _travas(self) -> Iterator[None]:
        with trava(self.dados), trava(self.cofre):
            yield

    def _ler_nota(self, rel: str) -> bytes | None:
        return ler_nota(self.cofre, rel)

    def buscar_recibo(self, identificador: str) -> dict[str, Any] | None:
        """O evento do diário com esse id (de qualquer máquina), ou `None`."""
        return next((e for e in self.recibos() if e.get("id") == identificador), None)

    def conteudo_atual(self, rel: str) -> bytes | None:
        """Os bytes da nota agora (ou `None` se não existe), sob a trava."""
        with self._travas():
            return self._ler_nota(rel)

    def _eventos(self) -> list[dict[str, Any]]:
        eventos: list[dict[str, Any]] = []
        with pai(self.dados, "recibos.jsonl") as (fd, _):
            nomes = sorted(
                n
                for n in os.listdir(fd)
                if n == "recibos.jsonl" or re.fullmatch(r"recibos-[a-z0-9]+\.jsonl", n)
            )
            for nome in nomes:
                raw = ler(fd, nome) or b""
                for linha in raw.splitlines():
                    valor = json.loads(linha)
                    if not isinstance(valor, dict):
                        raise ValueError("Diário inválido")
                    eventos.append(valor)
        if len(nomes) > 1:
            eventos.sort(
                key=lambda e: str(e.get("quando", ""))
            )  # estável: mantém a ordem do arquivo
        return eventos

    def recibos(self) -> list[dict[str, Any]]:
        with self._travas():
            return self._eventos()

    def _registrar(self, evento: dict[str, Any]) -> None:
        self._registrar_lote((evento,))

    def _registrar_lote(self, eventos: tuple[dict[str, Any], ...]) -> None:
        """Publica eventos relacionados juntos no mesmo diário."""
        for evento in eventos:
            if evento["tipo"] == "proposta":
                solicitante = evento.get("pediu_por")
                if not isinstance(solicitante, str) or not re.fullmatch(
                    r"[a-z0-9][a-z0-9-]*", solicitante
                ):
                    raise ValueError("Informe quem pediu a proposta.")
        with pai(self.dados, self._diario) as (fd, nome):
            antes = ler(fd, nome)
            linhas = b"".join(json.dumps(e, ensure_ascii=False).encode() + b"\n" for e in eventos)
            depois = (antes or b"") + linhas
            try:
                gravar(fd, nome, depois, antes)
            except PublicacaoIncompleta:
                # O JSONL já ficou visível: restaura-o antes de propagar a falha.
                gravar(fd, nome, antes, depois)
                raise

    def _evento(
        self,
        tipo: str,
        rel: str,
        antes: bytes | None,
        depois: bytes | None,
        autoria: Autoria,
        **extras: Any,
    ) -> dict[str, Any]:
        return {
            "quem": autoria.quem,
            "como": autoria.como,
            "id": uuid.uuid4().hex,
            "tipo": tipo,
            "caminho": rel,
            "quando": datetime.now(UTC).isoformat(),
            "hash_antes": hash_bytes(antes),
            "hash_depois": hash_bytes(depois),
            "antes": _codificar(antes),
            "depois": _codificar(depois),
            **extras,
        }

    def _aplicar(
        self, evento: dict[str, Any], antes: bytes | None, depois: bytes | None, modo: Modo
    ) -> str:
        if modo is Modo.IA:
            if evento.get("transfere_humano"):
                if depois is None:
                    raise ValueError("Transferência humana exige nota de destino")
                self._conferir_transferencia(
                    str(evento["origem_inbox"]),
                    antes,
                    depois,
                    edicao_pessoa=bool(evento.get("edicao_pessoa")),
                )
            else:
                _proteger(antes, depois)
            if antes is None and depois is not None:
                _validar_criacao(depois)
        else:
            self._validar_pessoa(evento, antes, depois)
        with pai(self.cofre, evento["caminho"], criar=True) as (fd, nome):
            try:
                gravar(fd, nome, depois, antes)
            except PublicacaoIncompleta:
                # Ainda não tentamos registrar: desfaz a publicação visível da nota.
                gravar(fd, nome, antes, depois)
                raise
            try:
                self._registrar(evento)
            except Exception:
                # Erro de disco síncrono não pode produzir sucesso sem recibo.
                gravar(fd, nome, antes, depois)
                raise
        return str(evento["id"])

    @staticmethod
    def _validar_pessoa(evento: dict[str, Any], antes: bytes | None, depois: bytes | None) -> None:
        if evento["como"] != "humano":
            raise ValueError("Escrita de pessoa exige autoria humana")
        if depois is not None and len(depois) > LIMITE_NOTA:
            raise ValueError("Nota grande demais")
        if depois is not None and b"\x00" in depois:
            raise ValueError("Nota com byte nulo")
        if antes is not None and depois is not None and evento["tipo"] != "desfazer":
            # O desfazer devolve bytes já registrados (o hash atual é conferido antes): não é
            # uma edição livre e precisa poder voltar a uma nota sem frontmatter.
            _validar_edicao_pessoa(antes, depois, str(evento["quem"]))
        elif antes is None and depois is not None and evento["tipo"] == "criar":
            ambiente = evento.get("ambiente") or str(evento["caminho"]).split("/")[0]
            _validar_criacao_pessoa(depois, evento["quem"], str(ambiente))

    @staticmethod
    def _nota(corpo: str, *, ambiente: str, origem: str) -> bytes:
        meta = (
            "---\ntipo: nota\n"
            f"ambiente: {_citar_metadata(ambiente)}\nautor: ia\n"
            f"criado: {json.dumps(datetime.now(UTC).isoformat())}\n"
            f"origem: {_citar_metadata(origem)}\n---\n"
        )
        return (meta + corpo).encode()

    def criar_nota(
        self, rel: str, corpo: str, *, ambiente: str, origem: str, pediu_por: str | None = None
    ) -> str:
        validar_relativo(ambiente)
        if "/" in ambiente or not origem.strip() or not corpo.strip():
            raise ValueError("Ambiente, origem e corpo obrigatórios")
        depois = self._nota(corpo, ambiente=ambiente, origem=origem)
        with self._travas():
            if self._ler_nota(rel) is not None:
                raise FileExistsError(rel)
            return self._aplicar(
                self._evento("criar", rel, None, depois, AUTORIA_IA, **_pedido(pediu_por)),
                None,
                depois,
                Modo.IA,
            )

    def _validar_links_novos(self, antes: bytes | None, depois: bytes) -> None:
        """Garante que wikilinks de caminho real acrescentados ainda têm arquivo."""
        padrao = rb"\[\[([^\]|\r\n]+)\|[^\]\r\n]+\]\]"
        originais = Counter(re.findall(padrao, antes or b""))
        propostos = Counter(re.findall(padrao, depois))
        for alvo, quantidade in (propostos - originais).items():
            if quantidade <= 0:
                continue
            caminho = alvo.decode("utf-8")
            if self._ler_nota(caminho + ".md") is None:
                raise FileNotFoundError(f"Alvo de vínculo não encontrado: {caminho}")

    def _conferir_transferencia(
        self, origem: str, antes: bytes | None, depois: bytes, *, edicao_pessoa: bool = False
    ) -> None:
        """Só admite anexar os bytes humanos da captura, preservando todo byte existente."""
        if not origem.startswith("inbox/") or origem.count("/") != 1:
            raise ValueError("Origem da inbox inválida")
        fonte = self._ler_nota(origem)
        if fonte is None:
            raise FileNotFoundError(origem)
        bloco = extrair_bloco_humano(fonte)
        if bloco is None and antes is None:
            # Nota nova a partir de texto que a pessoa escreveu sem usar o modelo (ADR 004).
            texto = texto_proprio_sem_secao(fonte, {p.id for p in ler_pessoas(self.cofre)})
            if texto is not None:
                bloco = extrair_bloco_humano(com_secao_humana(texto))
        if bloco is None:
            raise ValueError("A voz humana da captura precisa ser copiada sem alteração")
        if antes is None:
            if bloco != extrair_bloco_humano(depois):
                raise ValueError("A voz humana da captura precisa ser copiada sem alteração")
            return
        anterior = extrair_bloco_humano(antes)
        corpo = b"".join(bloco.splitlines(keepends=True)[1:])
        if anterior is None or not corpo.strip():
            raise ValueError("Nota existente sem bloco humano ou captura vazia")
        separador = b"" if anterior.endswith(b"\n") else b"\n"
        esperado = antes.replace(anterior, anterior + separador + corpo, 1)
        if depois != esperado and (
            not edicao_pessoa or extrair_bloco_humano(depois) != extrair_bloco_humano(esperado)
        ):
            raise ValueError("A voz humana da captura precisa ser copiada sem alteração")

    def propor(
        self,
        rel: str,
        depois: bytes,
        *,
        pediu_por: str,
        validar_links: bool = False,
        versao: str | None = None,
        origem_inbox: str | None = None,
        id_captura: str | None = None,
        justificativa: str | None = None,
        transfere_humano: bool = False,
        classe_inbox: str | None = None,
        grupo_total: int | None = None,
        acao: tuple[str, str] | None = None,
        esperado: bytes | None = None,
    ) -> str:
        with self._travas():
            antes = self._ler_nota(rel)
            if versao is not None and hash_bytes(antes) != versao:
                raise VersaoDesatualizada(antes)
            if esperado is not None and antes != esperado:
                raise Conflito("A nota mudou enquanto eu preparava a proposta. Tente de novo.")
            if transfere_humano:
                if origem_inbox is None:
                    raise ValueError("Transferência humana exige origem da inbox")
                self._conferir_transferencia(origem_inbox, antes, depois)
            else:
                _proteger(antes, depois)
            if antes is None:
                _validar_criacao(depois)
            if validar_links:
                self._validar_links_novos(antes, depois)
            evento = self._evento(
                "proposta",
                rel,
                antes,
                depois,
                AUTORIA_IA,
                pediu_por=pediu_por,
                **({"validar_links": True} if validar_links else {}),
                **({"origem_inbox": origem_inbox} if origem_inbox else {}),
                **({"id_captura": id_captura} if id_captura else {}),
                **({"justificativa": justificativa} if justificativa else {}),
                **({"transfere_humano": True} if transfere_humano else {}),
                **({"classe_inbox": classe_inbox} if classe_inbox else {}),
                **({"grupo_total": grupo_total} if grupo_total else {}),
                **({"acao_texto": acao[0], "acao_secao": acao[1]} if acao else {}),
            )
            self._registrar(evento)
            return str(evento["id"])

    def _buscar(self, identificador: str) -> dict[str, Any]:
        eventos = self._eventos()
        encontrados = [e for e in eventos if e["id"] == identificador]
        if len(encontrados) != 1 or any(e.get("referencia") == identificador for e in eventos):
            raise ReciboInexistente("Recibo inexistente ou já utilizado")
        return encontrados[0]

    def _exigir_decisao_proposta(self, proposta: dict[str, Any], pessoa: str) -> None:
        solicitante = proposta.get("pediu_por")
        dono = ler_dono(self.cofre) if solicitante is None else None
        if not pode_decidir_proposta(solicitante, pessoa, dono):
            raise PropostaNegada("Só o responsável pela proposta pode aprovar ou recusar.")

    def aprovar(self, proposta: str, *, aprovador: str) -> str:
        if not aprovador.strip():
            raise ValueError("Aprovação explícita obrigatória")
        with self._travas():
            evento = self._buscar(proposta)
            if evento["tipo"] != "proposta":
                raise ValueError("Não é proposta")
            self._exigir_decisao_proposta(evento, aprovador)
            if evento.get("operacoes_destilacao"):
                raise ValueError("Use a aprovação do plano de destilação")
            antes, depois = _decodificar(evento["antes"]), _decodificar(evento["depois"])
            atual = self._ler_nota(evento["caminho"])
            if atual != antes and evento.get("acao_texto") and atual is not None:
                # Ação é só uma linha numa lista: reaplica sobre o arquivo de hoje, como a v1.
                try:
                    depois = inserir_acao(atual, evento["acao_texto"], evento["acao_secao"])
                except ValueError as erro:
                    raise Conflito("Proposta desatualizada") from erro
                antes = atual
            if atual != antes:
                raise Conflito("Proposta desatualizada")
            if evento.get("validar_links"):
                # Também cobre propostas de vínculos pendentes anteriores a esta guarda.
                exigir_ambiente_editavel(self.cofre, evento["caminho"].split("/")[0])
                if depois is not None:
                    self._validar_links_novos(antes, depois)
            if evento.get("transfere_humano"):
                self._conferir_transferencia(
                    str(evento["origem_inbox"]),
                    antes,
                    depois or b"",
                    edicao_pessoa=bool(evento.get("edicao_pessoa")),
                )
            if evento.get("origem_inbox"):
                captura = self._ler_nota(str(evento["origem_inbox"]))
                identidade = str(evento.get("id_captura") or "")
                if captura is None or not re.search(
                    rb'(?m)^curador_id: "' + identidade.encode("ascii") + rb'"\r?$', captura
                ):
                    raise Conflito("A captura mudou desde a proposta")
            return self._aplicar(
                self._evento(
                    "aprovar",
                    evento["caminho"],
                    antes,
                    depois,
                    AUTORIA_IA,
                    referencia=proposta,
                    aprovador=aprovador,
                    **(
                        {"origem_inbox": evento["origem_inbox"]} if "origem_inbox" in evento else {}
                    ),
                    **({"id_captura": evento["id_captura"]} if "id_captura" in evento else {}),
                    **({"transfere_humano": True} if evento.get("transfere_humano") else {}),
                    **(
                        {"edicao_pessoa": evento["edicao_pessoa"]}
                        if evento.get("edicao_pessoa")
                        else {}
                    ),
                ),
                antes,
                depois,
                Modo.IA,
            )

    def recusar(self, proposta: str, *, por: str) -> str:
        """Recusa uma proposta: deixa de estar pendente, a nota não muda e fica o recibo."""
        if not por.strip():
            raise ValueError("Recusa explícita obrigatória")
        with self._travas():
            evento = self._buscar(proposta)
            if evento["tipo"] != "proposta":
                raise ValueError("Não é proposta")
            self._exigir_decisao_proposta(evento, por)
            if evento.get("operacoes_destilacao") and any(
                e.get("destilacao_id") == proposta and e["tipo"] == "autorizar_destilacao"
                for e in self._eventos()
            ):
                raise Conflito("Aplicação autorizada em andamento: retome o plano antes de recusar")
            novo = self._evento(
                "recusar",
                evento["caminho"],
                None,
                None,
                AUTORIA_IA,
                referencia=proposta,
                recusador=por,
            )
            self._registrar(novo)
            return str(novo["id"])

    def editar_proposta_inbox(
        self, identificador: str, caminho: str, conteudo: bytes, versao: str, *, por: str
    ) -> tuple[str, str]:
        """Substitui uma proposta pendente; preserva origem e guardas da escrita."""
        validar_relativo(caminho)
        if not caminho.endswith(".md") or len(conteudo) > LIMITE_NOTA:
            raise ValueError("Destino ou conteúdo inválido")
        ambiente, _, restante = caminho.partition("/")
        arquivos_raiz = {nome_arquivo_tarefas(ambiente)}
        if ambiente == "compartilhado":
            arquivos_raiz.add(ARQUIVO_COMPRAS)
        if restante not in arquivos_raiz and not restante.startswith(
            ("notas/", "projetos/", "areas/")
        ):
            raise ValueError("Destino fora das notas, projetos, áreas ou tarefas")
        with self._travas():
            antiga = self._buscar(identificador)
            if antiga["tipo"] != "proposta" or not antiga.get("origem_inbox"):
                raise ValueError("Esta proposta não é da caixa de entrada")
            if antiga.get("pediu_por") != por:
                raise ValueError("Só quem pediu pode editar a proposta")
            if hash_bytes(_decodificar(antiga["depois"])) != versao:
                raise Conflito("A proposta mudou desde a leitura")
            anterior_proposto = _decodificar(antiga["depois"]) or b""
            metadata_antiga = efetivos(anterior_proposto)
            metadata = efetivos(conteudo)
            if (
                metadata_antiga is None
                or metadata is None
                or any(
                    metadata.get(chave) != valor
                    for chave, valor in metadata_antiga.items()
                    if chave != "ambiente"
                )
                or set(metadata) != set(metadata_antiga)
            ):
                raise ValueError("Só o ambiente pode mudar na frontmatter da proposta")
            if metadata.get("ambiente") != ambiente:
                raise ValueError("O ambiente do destino não corresponde à proposta")
            exigir_ambiente_editavel(self.cofre, caminho.split("/")[0])
            antes = self._ler_nota(caminho)
            if caminho == antiga["caminho"] and antes != _decodificar(antiga["antes"]):
                raise Conflito("O destino mudou desde a proposta")
            origem = str(antiga["origem_inbox"])
            fonte = self._ler_nota(origem)
            identidade = str(antiga.get("id_captura") or "")
            if fonte is None or not re.search(
                rb'(?m)^curador_id: "' + identidade.encode("ascii") + rb'"\r?$', fonte
            ):
                raise Conflito("A captura mudou desde a proposta")
            if antiga.get("transfere_humano"):
                self._conferir_transferencia(origem, antes, conteudo, edicao_pessoa=True)
            else:
                _proteger(antes, conteudo)
            if antes is None:
                _validar_criacao(conteudo)
            if antiga.get("validar_links"):
                self._validar_links_novos(antes, conteudo)
            nova = self._evento(
                "proposta",
                caminho,
                antes,
                conteudo,
                AUTORIA_IA,
                pediu_por=por,
                origem_inbox=origem,
                id_captura=identidade,
                justificativa=antiga.get("justificativa"),
                classe_inbox=antiga.get("classe_inbox"),
                grupo_total=antiga.get("grupo_total"),
                **({"transfere_humano": True} if antiga.get("transfere_humano") else {}),
                **({"validar_links": True} if antiga.get("validar_links") else {}),
                edicao_pessoa=por,
                substitui=identificador,
            )
            recusa = self._evento(
                "recusar",
                antiga["caminho"],
                None,
                None,
                autoria_pessoa(por),
                referencia=identificador,
                recusador=por,
                substituida_por=nova["id"],
            )
            self._registrar_lote((recusa, nova))
            return str(nova["id"]), str(recusa["id"])

    def propostas_pendentes(self) -> list[dict[str, Any]]:
        """As propostas ainda não aprovadas nem recusadas (diários de todas as máquinas)."""
        with self._travas():
            eventos = self._eventos()
        usadas = {e.get("referencia") for e in eventos}
        return [e for e in eventos if e["tipo"] == "proposta" and e["id"] not in usadas]

    def enriquecer_captura(
        self,
        rel: str,
        esperado: bytes,
        complemento: str,
        campos: dict[str, str],
    ) -> str | None:
        """Preenche só `## Complemento da IA` e os campos `tipo`, `projeto` e `tags` da captura.

        `esperado` são os bytes que a IA leu: se a nota mudou desde então, `Conflito` e nada é
        gravado. `## Nas minhas palavras` não muda um byte (`_proteger`, no modo IA).
        """
        if (
            not rel.startswith("inbox/")
            or rel.count("/") != 1
            or set(campos) - {"tipo", "projeto", "tags"}
            or "\x00" in complemento
        ):
            raise ValueError("Enriquecimento da captura inválido")
        with self._travas():
            antes = self._ler_nota(rel)
            if antes is None:
                raise FileNotFoundError(rel)
            if antes != esperado:
                raise Conflito("Captura mudou durante o enriquecimento")
            achado = re.match(rb"\A---(\r?\n)(.*?)\1---\1", antes, re.S)
            if achado is None:
                raise ValueError("Captura sem frontmatter")
            quebra = achado[1]
            linhas = achado[2].split(quebra)
            for campo, valor in campos.items():
                escrito = f"{campo}: {valor}".encode()
                posicoes = [
                    i for i, linha in enumerate(linhas) if linha.startswith(campo.encode() + b":")
                ]
                if len(posicoes) > 1:
                    raise ValueError("Metadado repetido na captura")
                if posicoes:
                    linhas[posicoes[0]] = escrito
                else:
                    linhas.append(escrito)
            corpo = antes[achado.end() :].splitlines(keepends=True)
            titulos = [
                i
                for i, linha in enumerate(corpo)
                if linha.rstrip(b"\r\n") == b"## Complemento da IA"
            ]
            if len(titulos) != 1:
                raise ValueError("Nota sem seção única de Complemento da IA")
            fim = titulos[0] + 1
            while fim < len(corpo) and not re.match(rb"^#{1,2}\s+", corpo[fim]):
                fim += 1
            texto = complemento.strip().replace("\r\n", "\n").encode()
            novo = (
                b"".join(corpo[: titulos[0] + 1])
                + quebra
                + texto.replace(b"\n", quebra)
                + quebra
                + b"".join(corpo[fim:])
            )
            depois = b"---" + quebra + quebra.join(linhas) + quebra + b"---" + quebra + novo
            if depois == antes:
                return None
            evento = self._evento("enriquecimento", rel, antes, depois, AUTORIA_IA)
            return self._aplicar(evento, antes, depois, Modo.IA)

    def marcar_curadoria(
        self, rel: str, campos: dict[str, str | int], *, esperado: bytes | None = None
    ) -> str:
        """Atualiza só metadados da captura pela porta de escrita; preserva o corpo em bytes."""
        permitidos = {"curando_em", "curador_tentativas", "curado_em", "proposta_id", "curador_id"}
        if (
            not rel.startswith("inbox/")
            or rel.count("/") != 1
            or not campos
            or set(campos) - permitidos
        ):
            raise ValueError("Metadados da curadoria inválidos")
        with self._travas():
            antes = self._ler_nota(rel)
            if antes is None:
                raise FileNotFoundError(rel)
            if esperado is not None and antes != esperado:
                raise Conflito("Captura mudou durante a curadoria")
            achado = re.match(rb"\A---(\r?\n)(.*?)\1---\1", antes, re.S)
            if achado is None:
                raise ValueError("Captura sem frontmatter")
            quebra = achado[1]
            linhas = achado[2].split(quebra)
            for campo, valor in campos.items():
                escrito = f"{campo}: {json.dumps(valor, ensure_ascii=False)}".encode()
                posicoes = [
                    i for i, linha in enumerate(linhas) if linha.startswith(campo.encode() + b":")
                ]
                if len(posicoes) > 1:
                    raise ValueError("Metadado repetido na captura")
                if posicoes:
                    linhas[posicoes[0]] = escrito
                else:
                    linhas.append(escrito)
            depois = (
                b"---"
                + quebra
                + quebra.join(linhas)
                + quebra
                + b"---"
                + quebra
                + antes[achado.end() :]
            )
            evento = self._evento("curadoria", rel, antes, depois, AUTORIA_IA)
            return self._aplicar(evento, antes, depois, Modo.IA)

    def arquivar_nota(self, rel: str, versao: str, autoria: Autoria) -> tuple[str, str]:
        """Ação humana direta: histórico da v1, com versão, recibo e publicação segura."""
        _exigir_humano(autoria)
        validar_relativo(rel)
        partes = rel.split("/")
        if len(partes) < 2 or partes[0] in {"arquivo", "inbox", "fontes", "_karu", "_sistema"}:
            raise ValueError("Arquivo protegido da estrutura vital do cofre.")
        ambiente = partes[0]
        if partes[1:] == [nome_arquivo_tarefas(ambiente)] or partes[1:] == [
            "Codex de Projetos e Áreas Ativas.md"
        ]:
            raise ValueError("Arquivo protegido da estrutura vital do cofre.")
        with self._travas():
            exigir_ambiente_editavel(self.cofre, ambiente)
            antes = self._ler_nota(rel)
            if antes is None:
                raise FileNotFoundError(rel)
            if hash_bytes(antes) != versao:
                raise VersaoDesatualizada(antes)
            if len(antes) > LIMITE_NOTA:
                raise ValueError("Nota grande demais.")
            agora = datetime.now()
            depois = marcar_arquivamento(antes, agora.strftime("%Y-%m-%dT%H:%M"), autoria.quem)
            if not inalterado(antes, depois):
                raise ValueError("Nas minhas palavras é intocável")
            base = partes[-1]
            # Projeto e área arquivados ficam em `arquivo/<ambiente>/`, na pasta do mesmo tipo.
            tipo_pasta = partes[1] if len(partes) > 2 else ""
            pasta_arquivo = tipo_pasta if tipo_pasta in _PASTAS_COM_ARQUIVO else None
            prefixo = f"arquivo/{ambiente}/{pasta_arquivo or 'notas-arquivadas'}/"
            carimbo = agora.strftime("%Y%m%d%H%M%S")
            destino = prefixo + base
            if self._ler_nota(destino) is not None:
                destino = prefixo + f"{base[:-3]}-{carimbo}.md"
            evento = self._evento("arquivar_nota", rel, antes, None, autoria, destino=destino)
            with (
                pai(self.cofre, rel) as (fd_origem, nome_origem),
                pai(self.cofre, destino, criar=True) as (fd, nome),
            ):
                try:
                    gravar(fd, nome, depois, None)
                except PublicacaoIncompleta:
                    gravar(fd, nome, None, depois)
                    raise
                try:
                    try:
                        gravar(fd_origem, nome_origem, None, antes)
                    except PublicacaoIncompleta:
                        gravar(fd_origem, nome_origem, antes, None)
                        raise
                    try:
                        self._registrar(evento)
                    except Exception:
                        gravar(fd_origem, nome_origem, antes, None)
                        raise
                except Exception:
                    # Preserva a cópia no histórico se a origem não pôde ser restaurada.
                    if ler(fd_origem, nome_origem) == antes:
                        gravar(fd, nome, None, depois)
                    raise
            return destino, str(evento["id"])

    def arquivar_inbox_aprovada(self, rel: str) -> str | None:
        """Arquiva bytes originais só quando todas as propostas da captura foram aprovadas."""
        if not rel.startswith("inbox/") or rel.count("/") != 1:
            raise ValueError("Origem da inbox inválida")
        with self._travas():
            antes = self._ler_nota(rel)
            if antes is None:
                return None
            eventos = self._eventos()
            frente = re.match(rb"\A---\r?\n(.*?)\r?\n---\r?\n", antes, re.S)
            id_lido = (
                re.search(rb'(?m)^curador_id: "([0-9a-f]{32})"\r?$', frente[1])
                if frente is not None
                else None
            )
            if id_lido is None:
                return None
            id_atual = id_lido[1].decode("ascii")
            recusadas = {r.get("referencia") for r in eventos if r.get("tipo") == "recusar"}
            propostas = [
                e
                for e in eventos
                if e.get("tipo") == "proposta"
                and e.get("origem_inbox") == rel
                and e.get("id_captura") == id_atual
                and e.get("id") not in recusadas
            ]
            totais = {e.get("grupo_total") for e in propostas}
            classes = {e.get("classe_inbox") for e in propostas}
            total = next(iter(totais)) if len(totais) == 1 else None
            completo = (
                total in (1, 2)
                and len(propostas) == total
                and (
                    classes == {"acao", "conhecimento"}
                    if total == 2
                    else classes in ({"acao"}, {"conhecimento"})
                )
            )
            desfeitas = {e.get("referencia") for e in eventos if e.get("tipo") == "desfazer"}
            aprovadas = {
                e.get("referencia")
                for e in eventos
                if e.get("tipo") == "aprovar" and e.get("id") not in desfeitas
            }
            if not completo or any(e["id"] not in aprovadas for e in propostas):
                return None
            ambiente = _ambiente_captura(self.cofre, antes)
            base = rel.split("/", 1)[1]
            prefixo = f"arquivo/{ambiente}/inbox-processado/"
            for indice in range(1000):
                nome = base if indice == 0 else f"{base[:-3]}-{indice + 1}.md"
                destino = prefixo + nome
                if self._ler_nota(destino) is None:
                    break
            else:
                raise FileExistsError("Arquivo histórico cheio")
            with pai(self.cofre, destino, criar=True) as (fd_destino, nome_destino):
                gravar(fd_destino, nome_destino, antes, None)
                try:
                    with pai(self.cofre, rel) as (fd_origem, nome_origem):
                        gravar(fd_origem, nome_origem, None, antes)
                    try:
                        self._registrar(
                            self._evento("arquivar", rel, antes, None, AUTORIA_IA, destino=destino)
                        )
                    except Exception:
                        with pai(self.cofre, rel) as (fd_origem, nome_origem):
                            gravar(fd_origem, nome_origem, antes, None)
                        raise
                except Exception:
                    # Se restaurar a origem falhou, a cópia no arquivo é a última íntegra.
                    if self._ler_nota(rel) == antes:
                        gravar(fd_destino, nome_destino, None, antes)
                    raise
            return destino

    def restaurar_inbox_desfeita(self, recibo: str) -> str | None:
        """Devolve a captura arquivada quando a aprovação foi desfeita."""
        with self._travas():
            eventos = self._eventos()
            aprovada = next((e for e in eventos if e["id"] == recibo), None)
            if aprovada is None or aprovada["tipo"] != "aprovar":
                return None
            origem = aprovada.get("origem_inbox")
            if not isinstance(origem, str):
                return None
            if not any(
                e.get("tipo") == "desfazer" and e.get("referencia") == recibo for e in eventos
            ):
                raise Conflito("A aprovação ainda não foi desfeita")
            if self._ler_nota(origem) is not None:
                return None
            arquivo = next(
                (
                    e
                    for e in reversed(eventos)
                    if e.get("tipo") == "arquivar"
                    and e.get("caminho") == origem
                    and e.get("quando", "") >= aprovada["quando"]
                    and isinstance(e.get("antes"), str)
                    and re.search(
                        rb'(?m)^curador_id: "'
                        + str(aprovada.get("id_captura", "")).encode("ascii")
                        + rb'"\r?$',
                        _decodificar(e["antes"]) or b"",
                    )
                ),
                None,
            )
            if arquivo is None:
                return None
            destino = str(arquivo["destino"])
            dados = self._ler_nota(destino)
            if dados is None or hash_bytes(dados) != arquivo["hash_antes"]:
                raise Conflito("A captura arquivada mudou")
            with pai(self.cofre, origem, criar=True) as (fd_origem, nome_origem):
                gravar(fd_origem, nome_origem, dados, None)
            with pai(self.cofre, destino) as (fd_destino, nome_destino):
                gravar(fd_destino, nome_destino, None, dados)
            self._registrar(
                self._evento("restaurar_inbox", origem, None, dados, AUTORIA_IA, referencia=recibo)
            )
            return origem

    def descartar_inbox(self, rel: str, por: str) -> str:
        """Move a captura intacta ao arquivo e devolve o destino ao Portal."""
        destino, _ = self._descartar_inbox(rel, por)
        return destino

    def descartar_inbox_telegram(self, rel: str, por: str, versao: str) -> str:
        """Descarta a versão que o bot encontrou e devolve o recibo reversível."""
        _, recibo = self._descartar_inbox(rel, por, versao=versao)
        return recibo

    def _descartar_inbox(self, rel: str, por: str, *, versao: str | None = None) -> tuple[str, str]:
        if not rel.startswith("inbox/") or rel.count("/") != 1 or not rel.endswith(".md"):
            raise ValueError("Origem da inbox inválida")
        with self._travas():
            antes = self._ler_nota(rel)
            if antes is None:
                raise FileNotFoundError(rel)
            if versao is not None and hash_bytes(antes) != versao:
                raise VersaoDesatualizada(antes)
            eventos = self._eventos()
            decididas = {
                e.get("referencia") for e in eventos if e.get("tipo") in {"aprovar", "recusar"}
            }
            if any(
                e.get("tipo") == "proposta"
                and e.get("origem_inbox") == rel
                and e.get("id") not in decididas
                for e in eventos
            ):
                raise Conflito("A captura tem propostas pendentes")
            ambiente = _ambiente_captura(self.cofre, antes)
            base = rel.split("/", 1)[1]
            prefixo = f"arquivo/{ambiente}/inbox-processado/"
            for indice in range(1000):
                nome = base if indice == 0 else f"{base[:-3]}-{indice + 1}.md"
                destino = prefixo + nome
                if self._ler_nota(destino) is None:
                    break
            else:
                raise FileExistsError("Arquivo histórico cheio")
            evento = self._evento(
                "descartar_inbox" if versao is not None else "arquivar",
                rel,
                antes,
                None,
                autoria_pessoa(por),
                destino=destino,
                **({"canal": "telegram"} if versao is not None else {}),
            )
            self._mover_captura(rel, destino, antes, evento)
            return destino, str(evento["id"])

    def _mover_captura(
        self, origem: str, destino: str, dados: bytes, evento: dict[str, Any]
    ) -> None:
        """Sob a trava, mantém uma cópia íntegra mesmo se falhar a publicação do recibo."""
        with (
            pai(self.cofre, origem) as (fd_origem, nome_origem),
            pai(self.cofre, destino, criar=True) as (fd_destino, nome_destino),
        ):
            try:
                gravar(fd_destino, nome_destino, dados, None)
            except PublicacaoIncompleta:
                gravar(fd_destino, nome_destino, None, dados)
                raise
            try:
                try:
                    gravar(fd_origem, nome_origem, None, dados)
                except PublicacaoIncompleta:
                    gravar(fd_origem, nome_origem, dados, None)
                    raise
                try:
                    self._registrar(evento)
                except Exception:
                    gravar(fd_origem, nome_origem, dados, None)
                    raise
            except Exception:
                if ler(fd_origem, nome_origem) == dados:
                    gravar(fd_destino, nome_destino, None, dados)
                raise

    def editar_inbox(self, rel: str, texto: str, versao: str, por: str) -> str:
        """Edita somente as palavras humanas da captura com versão obrigatória."""
        if not rel.startswith("inbox/") or rel.count("/") != 1 or not rel.endswith(".md"):
            raise ValueError("Origem da inbox inválida")
        if len(texto.encode("utf-8")) > LIMITE_NOTA:
            raise ValueError("Captura grande demais")
        if re.search(r"(?m)^ {0,3}#{1,2}[ \t]+", texto):
            raise ValueError("Cabeçalho encerraria o bloco humano da captura")
        with self._travas():
            antes = self._ler_nota(rel)
            if antes is None:
                raise FileNotFoundError(rel)
            if hashlib.sha256(antes).hexdigest() != versao:
                raise Conflito("Captura mudou desde a leitura")
            bloco = extrair_bloco_humano(antes)
            quebra = b"\r\n" if b"\r\n" in antes else b"\n"
            texto_bytes = texto.encode("utf-8").replace(b"\r\n", b"\n").replace(b"\n", quebra)
            if bloco is None:
                frente = re.match(rb"\A---(\r?\n).*?\1---\1", antes, re.S)
                if frente is None:
                    raise ValueError("Captura sem frontmatter")
                depois = antes[: frente.end()] + quebra + texto_bytes.rstrip(b"\r\n") + quebra
            else:
                novo_bloco = b"## Nas minhas palavras" + quebra + quebra + texto_bytes
                if not novo_bloco.endswith(quebra):
                    novo_bloco += quebra
                novo_bloco += quebra
                depois = antes.replace(bloco, novo_bloco, 1)
            with pai(self.cofre, rel) as (fd, nome):
                gravar(fd, nome, depois, antes)
            try:
                self._registrar(
                    self._evento("editar_inbox", rel, antes, depois, autoria_pessoa(por))
                )
            except Exception:
                with pai(self.cofre, rel) as (fd, nome):
                    gravar(fd, nome, antes, depois)
                raise
            return hashlib.sha256(depois).hexdigest()

    def anotar_afazer(
        self,
        ambiente: str,
        texto: str,
        *,
        compras: str | None = None,
        secao: str | None = None,
        pediu_por: str | None = None,
        autoria: Autoria | None = None,
        canal: str | None = None,
    ) -> str:
        """Afazer simples (ou item de compras) entra direto, ao fim da seção. A escrita segue no
        `Modo.IA` (nunca toca em `Nas minhas palavras`); `autoria` só diz **quem pediu**: uma
        pessoa (`como="humano"`) ou, sem ela, a IA. `canal` marca a origem no recibo e
        `pediu_por`, a pessoa que pediu à IA."""
        if autoria is not None:
            _exigir_humano(autoria)
        validar_relativo(ambiente)
        if "/" in ambiente:
            raise AfazerInvalido("Afazer simples inválido")
        texto = preparar_texto_afazer(texto)
        rel = compras if compras is not None else f"{ambiente}/{nome_arquivo_tarefas(ambiente)}"
        secao = secao or (SECAO_COMPRAS if compras is not None else "📋 Afazeres Rápidos")
        linha = ("- [ ] " + " ".join(texto.split())).encode()
        with self._travas():
            antes = self._ler_nota(rel)
            if antes is not None:
                base = antes
            elif compras is None:
                base = texto_tarefas(ambiente, origem="afazer")  # formato do `karu init`
            else:
                titulo = "\n# Compras\n\n" if compras.endswith(f"/{ARQUIVO_COMPRAS}") else ""
                base = self._nota(titulo, ambiente=ambiente, origem="afazer")
            cab = ("## " + secao).encode()
            if not _tem_secao(base, secao):
                sep = b"\r\n" if b"\r\n" in base else b"\n"
                # Uma seção ao fim não pode acrescentar quebras aos bytes da voz humana.
                if not base.endswith(b"\n"):
                    raise ValueError("Crie a seção sem alterar Nas minhas palavras")
                base += cab + sep
            inicio, fim = _limites(base, secao)
            corpo = base[inicio:fim]
            ordinal = corpo.splitlines().count(linha)
            sep = b"\r\n" if b"\r\n" in base else b"\n"
            prefixo = b"" if base[:fim].endswith(b"\n") else sep
            depois = base[:fim] + prefixo + linha + sep + base[fim:]
            evento = self._evento(
                "afazer",
                rel,
                antes,
                depois,
                autoria or AUTORIA_IA,
                secao=secao,
                linha=linha.decode(),
                ordinal=ordinal,
                total=ordinal + 1,
                **_pedido(pediu_por),
                **({"canal": canal} if canal else {}),
            )
            return self._aplicar(evento, antes, depois, Modo.IA)

    def desfazer(self, recibo: str) -> str:
        """Desfaz uma escrita **da IA** (nunca uma de pessoa)."""
        return self._desfazer(recibo, Modo.IA, AUTORIA_IA)

    def desfazer_como_pessoa(self, recibo: str, autoria: Autoria, *, estrito: bool = False) -> str:
        """Uma pessoa desfaz qualquer escrita (colaborativo); o desfazer também deixa recibo.

        Com `estrito`, o arquivo tem de estar **exatamente** como a escrita o deixou (hash do
        recibo), também para o afazer, que normalmente aceita remover uma linha única de um
        arquivo que mudou em outro ponto. A conferência é feita sob a mesma trava da remoção."""
        _exigir_humano(autoria)
        return self._desfazer(recibo, Modo.PESSOA, autoria, estrito=estrito)

    def editar_como_pessoa(
        self,
        rel: str,
        versao: str,
        autoria: Autoria,
        transformar: Callable[[bytes], bytes],
        *,
        tipo: str = "editar",
        **extras: Any,
    ) -> tuple[str | None, bytes]:
        """Escrita direta de pessoa numa nota que existe. `versao` é o hash lido por ela; se o
        arquivo já é outro, `VersaoDesatualizada` e nada é gravado. `transformar` roda sob a
        trava, sobre os bytes atuais. Devolve (recibo, bytes novos); sem mudança, recibo `None`."""
        _exigir_humano(autoria)
        with self._travas():
            antes = self._ler_nota(rel)
            if antes is None:
                raise FileNotFoundError(rel)
            if hash_bytes(antes) != versao:
                raise VersaoDesatualizada(antes)
            depois = transformar(antes)
            if depois == antes:
                return None, antes
            evento = self._evento(tipo, rel, antes, depois, autoria, **extras)
            return self._aplicar(evento, antes, depois, Modo.PESSOA), depois

    def criar_como_pessoa(
        self,
        rel: str,
        conteudo: bytes,
        autoria: Autoria,
        *,
        ambiente: str | None = None,
        canal: str | None = None,
        validar_links: bool = False,
    ) -> str:
        """Cria uma nota nova (nunca sobrescreve: `FileExistsError`). `ambiente` é o do
        frontmatter quando a nota não mora na pasta do ambiente (a caixa de entrada `inbox/`);
        `canal` diz por onde veio (`telegram`) e vai no recibo."""
        _exigir_humano(autoria)
        with self._travas():
            if self._ler_nota(rel) is not None:
                raise FileExistsError(rel)
            if validar_links:
                self._validar_links_novos(None, conteudo)
            extras: dict[str, Any] = {}
            if ambiente is not None:
                extras["ambiente"] = ambiente
            if canal is not None:
                extras["canal"] = canal
            evento = self._evento("criar", rel, None, conteudo, autoria, **extras)
            return self._aplicar(evento, None, conteudo, Modo.PESSOA)

    def _desfazer(self, recibo: str, modo: Modo, autoria: Autoria, *, estrito: bool = False) -> str:
        with self._travas():
            evento = self._buscar(recibo)
            if evento.get("destilacao"):
                raise ValueError(
                    "Destilação em lote: restaure pelo arquivo, sem desfazer uma nota isolada"
                )
            permitidos = {"aprovar", "criar", "afazer"}
            if modo is Modo.PESSOA:
                permitidos |= {"editar", "marcar", "descartar_inbox", "definir_status"}
            elif evento.get("como") == "humano":
                raise ValueError("A IA não desfaz escrita de pessoa")
            if evento["tipo"] not in permitidos:
                raise ValueError("Evento não pode ser desfeito")
            atual = self._ler_nota(evento["caminho"])
            depois: bytes | None
            if estrito and hash_bytes(atual) != evento["hash_depois"]:
                raise ArquivoModificado("Arquivo modificado após aplicação")
            if evento["tipo"] == "descartar_inbox":
                destino = str(evento["destino"])
                arquivada = self._ler_nota(destino)
                if (
                    atual is not None
                    or arquivada is None
                    or hash_bytes(arquivada) != evento["hash_antes"]
                ):
                    raise ArquivoModificado("Captura ou arquivo modificado após o descarte")
                restauracao = self._evento(
                    "desfazer", evento["caminho"], None, arquivada, autoria, referencia=recibo
                )
                self._mover_captura(destino, evento["caminho"], arquivada, restauracao)
                return str(restauracao["id"])
            if evento["tipo"] == "afazer":
                if atual is None:
                    raise ArquivoModificado("Lista mudou")
                inicio, fim = _limites(atual, evento["secao"])
                linhas = atual[inicio:fim].splitlines(keepends=True)
                posicoes = [
                    i
                    for i, linha in enumerate(linhas)
                    if linha.rstrip(b"\r\n").decode() == evento["linha"]
                ]
                if hash_bytes(atual) != evento["hash_depois"] and (
                    len(posicoes) != 1 or evento["total"] != 1 or evento["ordinal"] != 0
                ):
                    raise ArquivoModificado("Lista mudou; ocorrência ambígua")
                if len(posicoes) != evento["total"]:
                    raise ArquivoModificado("Lista mudou")
                del linhas[posicoes[evento["ordinal"]]]
                depois = atual[:inicio] + b"".join(linhas) + atual[fim:]
            else:
                if hash_bytes(atual) != evento["hash_depois"]:
                    raise ArquivoModificado("Arquivo modificado após aplicação")
                depois = _decodificar(evento["antes"])
            return self._aplicar(
                self._evento(
                    "desfazer", evento["caminho"], atual, depois, autoria, referencia=recibo
                ),
                atual,
                depois,
                modo,
            )


def _pedido(pediu_por: str | None) -> dict[str, str]:
    """A IA escreve como `ia`; `pediu_por` registra, no recibo, a pessoa que pediu."""
    return {"pediu_por": pediu_por} if pediu_por else {}


def _exigir_humano(autoria: Autoria) -> None:
    if autoria.como != "humano" or not autoria.quem.strip() or autoria.quem == "ia":
        raise ValueError("Escrita de pessoa exige uma pessoa como autoria")
