"""Porta de escrita do Portal: valida o caminho, monta o núcleo e escreve com a autoria da sessão.

Aqui não há HTTP. As rotas (`karu.api.escrita`) só traduzem pedido e erro. Toda escrita passa
pelo núcleo (`karu.nucleo.cofre.Cofre`), com autoria da sessão, recibo e desfazer.
Edição exige versão; adição de afazer usa a inserção atômica compartilhada com o Telegram.
O diário de recibos fica em `_karu/recibos/` (sincroniza com o cofre; ver o ADR 005), um arquivo
por máquina; o identificador da máquina mora na pasta de estado local.
"""

from __future__ import annotations

import contextlib
import os
import re
import secrets
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path, PurePosixPath
from typing import Literal

from karu.apelidos import (
    RESERVADOS,
    FichaAtiva,
    TagNaoEncontrada,
    chave,
    fichas_ativas,
    resolver_tag,
    rotear_por_palavras,
    tags_explicitas,
)
from karu.arquivamento import STATUS_ESCOLHIVEIS, marcar_status
from karu.fala_tarefas import extrair_horario, separar_tarefas_da_fala
from karu.grafo import Grafo
from karu.marcar import marcar_linha
from karu.membros import (
    ARQUIVO_COMPRAS,
    DIRETORIO_CONFIG,
    ErroMembros,
    Pessoa,
    _abrir_cofre,
    _abrir_subpasta,
    _ambientes_fd,
    citar_metadata,
    exigir_ambiente_editavel,
    nome_arquivo_tarefas,
    texto_de_compra,
)
from karu.membros import (
    AmbienteNegado as AmbienteNegado,
)
from karu.nomes import nome_do_titulo
from karu.nucleo.acoes import inserir_acao
from karu.nucleo.cofre import (
    LIMITE_NOTA,
    AfazerInvalido,
    Cofre,
    _proteger,
    autoria_pessoa,
    hash_bytes,
    preparar_texto_afazer,
)
from karu.tarefas import _ITENS_DE_COMPRA
from karu.telegram.datas import aplicar_datas

PastaNova = Literal["notas", "projetos", "areas", "fontes", "diario"]
TIPO_POR_PASTA: dict[PastaNova, str] = {
    "notas": "nota",
    "projetos": "projeto",
    "areas": "area",
    "fontes": "fonte",
    "diario": "registro",
}
PROIBIDAS = frozenset({"inbox", "fontes", DIRETORIO_CONFIG})
LIMITE_TITULO = 120
ARQUIVO_MAQUINA = "maquina-id"


def agora() -> datetime:
    return datetime.now(UTC)


BACKLOG = frozenset({"backlog", "ideia", "ideias", "incubacao", "estudo", "estudos"})
_ISO = re.compile(r"📅 (\d{4}-\d{2}-\d{2})")
_PALAVRAS = re.compile(r"[a-z0-9]{3,}")
_TAGS_DE_COMPRA = frozenset({"mercado", "compras"})
_VERBOS_COMPRA = frozenset({"comprar", "compra", "compras", "mercado", "supermercado", "feira"})
_VERBOS_ITEM = frozenset({"comprar", "mercado", "falta", "acabou", "trazer", "pegar"})


def _interpretar(texto: str, destinos: frozenset[str], *, data_ref: date | None = None) -> str:
    """Retira as tags, lê o horário (`⏰ 14:00`, `às 14:00`, `14h`, `14:30`) e a data."""
    limpo = preparar_texto_afazer(texto, destinos=destinos)
    limpo_sem_hora, horario = extrair_horario(limpo)
    if horario is not None:
        if not limpo_sem_hora:
            raise AfazerInvalido("Descreva o afazer.")
        limpo = limpo_sem_hora
    final = aplicar_datas(limpo, data_ref or hoje())
    if horario is None:
        return final
    marca = f"⏰ {horario}"
    data = re.search(r" 📅 \d{4}-\d{2}-\d{2}$", final)
    if data is None:
        return f"{final} {marca}"
    return f"{final[: data.start()]} {marca}{data[0]}"


def _e_compra(final: str) -> bool:
    """Regras de compras da v1 sem tag: verbo de compra, ou item da casa em frase curta."""
    normal = chave(_ISO.sub("", final))
    palavras = set(_PALAVRAS.findall(normal))
    if palavras & _VERBOS_COMPRA:
        return True
    tem_item = any(
        item in palavras or (" " in item and item in normal) for item in _ITENS_DE_COMPRA
    )
    return tem_item and (bool(palavras & _VERBOS_ITEM) or len(palavras) <= 4)


def _secao_backlog(final: str) -> str:
    tema = final.lower()
    if any(k in tema for k in ("estudar", "estudo", "aprender", "curso", "livro")):
        return "📚 Estudos & Aprendizado"
    if any(k in tema for k in ("ideia", "projeto", "funcionalidade", "feature", "app")):
        return "💡 Ideias de Projetos & Funcionalidades"
    if any(k in tema for k in ("refatorar", "refatoracao", "melhoria", "tecnica", "fix")):
        return "🔧 Melhorias Técnicas & Refatoração"
    return "📌 Backlog Geral"


def _unica_ficha(tags: set[str]) -> Callable[[dict[str, FichaAtiva]], str | None]:
    def escolher(fichas: dict[str, FichaAtiva]) -> str | None:
        candidatos = {resolver_tag(tag, fichas) for tag in sorted(tags)}
        if len(candidatos) != 1:
            raise ValueError("Use tags de um só projeto ou área por tarefa.")
        return candidatos.pop()

    return escolher


def _por_palavras(final: str) -> Callable[[dict[str, FichaAtiva]], str | None]:
    return lambda fichas: rotear_por_palavras(final, fichas)


def hoje() -> date:
    return date.today()


class ErroCaminho(ValueError):
    """Caminho recusado pelas regras de escrita."""


@dataclass(frozen=True)
class Gravada:
    caminho: str
    versao: str | None
    recibo: str | None


@dataclass(frozen=True)
class TarefaGravada:
    caminho: str
    versao: str | None
    recibo: str | None
    texto: str


@dataclass(frozen=True)
class ReciboResumo:
    id: str
    tipo: str
    caminho: str
    quando: str
    quem: str
    como: str
    desfeito: bool


def _id_pessoa_ou_ambiente(valor: str) -> str:
    return valor if re.fullmatch(r"[a-z0-9][a-z0-9-]*", valor) else citar_metadata(valor)


def esqueleto(
    tipo: str, ambiente: str, autor: str, titulo: str, corpo: str, *, fonte: str = ""
) -> bytes:
    """Monta a nota com a autoria da sessão e o bloco de texto humano."""
    criado = agora().strftime("%Y-%m-%dT%H:%M")
    extras = ""
    voz_padrao = "*(vazio)*"
    complemento = "*(vazio)*"
    if tipo == "fonte":
        extras = f'fonte: {citar_metadata(fonte)}\nprojeto: ""\ntags: []\n'
        voz_padrao = "*(Por que salvei esta fonte / o que me chamou atenção)*"
        complemento = (
            "### Resumo e pontos-chave\n- \n\n### Trechos importantes / Cópia de segurança\n- "
        )
    elif tipo == "registro":
        voz_padrao = "- "
        complemento = "*(Opcional — contexto, links sugeridos ou resumos gerados por IA)*"
    voz = corpo.strip("\n") or voz_padrao
    texto = (
        f"---\ntipo: {tipo}\nambiente: {_id_pessoa_ou_ambiente(ambiente)}\n"
        f'autor: {_id_pessoa_ou_ambiente(autor)}\ncriado: "{criado}"\norigem: portal\n'
        f"{extras}---\n\n"
        f"# {titulo}\n\n## Nas minhas palavras\n\n{voz}\n\n## Complemento da IA\n\n{complemento}\n"
    )
    return _bytes(texto)


def _titulo_novo(titulo: str | None) -> str:
    if titulo is None or re.search(r"[\x00-\x1f\x7f\x85\u2028\u2029]", titulo):
        raise ValueError("Título inválido.")
    titulo = " ".join(titulo.split())
    if not titulo or len(titulo) > LIMITE_TITULO:
        raise ValueError("Título inválido.")
    return titulo


class Escritor:
    def __init__(self, cofre: Path, estado: Path) -> None:
        self._cofre = cofre
        self._estado = estado
        self._maquina: str | None = None

    # -- infraestrutura

    def _id_maquina(self) -> str:
        if self._maquina is None:
            arquivo = self._estado / ARQUIVO_MAQUINA
            with contextlib.suppress(OSError, ValueError):
                valor = arquivo.read_text(encoding="utf-8").strip()
                if re.fullmatch(r"[a-z0-9]{16}", valor):
                    self._maquina = valor
            if self._maquina is None:
                self._estado.mkdir(parents=True, exist_ok=True, mode=0o700)
                novo = secrets.token_hex(8)
                descritor = os.open(
                    arquivo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600
                )
                with os.fdopen(descritor, "w", encoding="utf-8") as saida:
                    saida.write(novo + "\n")
                self._maquina = novo
        return self._maquina

    def nucleo(self) -> Cofre:
        """O núcleo de escrita deste cofre (diário em `_karu/recibos/`, uma máquina por arquivo)."""
        return self._nucleo()

    def _nucleo(self) -> Cofre:
        real = Path(os.path.abspath(self._cofre))
        with _abrir_cofre(real) as raiz:
            config = _abrir_subpasta(raiz, DIRETORIO_CONFIG, criar=True)
            if config is None:  # pragma: no cover - criar=True
                raise ErroMembros("configuração ausente.")
            try:
                with contextlib.suppress(FileExistsError):
                    os.mkdir("recibos", mode=0o700, dir_fd=config)
            finally:
                os.close(config)
        return Cofre(real, real / DIRETORIO_CONFIG / "recibos", maquina=self._id_maquina())

    def _ambientes(self) -> dict[str, str]:
        """Nome do ambiente -> estado (`pessoa`, `compartilhado`, `arquivado`)."""
        with _abrir_cofre(self._cofre) as raiz:
            return {a.nome: a.estado for a in _ambientes_fd(raiz)}

    def _exigir_ambiente(self, ambiente: str) -> None:
        exigir_ambiente_editavel(self._cofre, ambiente)

    def validar_caminho(self, caminho: str) -> list[str]:
        """Só `.md` dentro de um ambiente; nunca `_karu/`, `inbox/` nem `fontes/`."""
        if not caminho or "\x00" in caminho or "\\" in caminho or caminho.startswith("/"):
            raise ErroCaminho("Caminho inválido.")
        partes = caminho.split("/")
        if len(partes) < 2 or any(
            not p or p in (".", "..") or p.startswith(".") or any(ord(c) < 32 for c in p)
            for p in partes
        ):
            raise ErroCaminho("Caminho inválido.")
        if not partes[-1].endswith(".md"):
            raise ErroCaminho("Só arquivos Markdown (.md) podem ser escritos.")
        if (
            partes[0] in PROIBIDAS
            or DIRETORIO_CONFIG in partes
            or (len(partes) > 2 and partes[1] in PROIBIDAS)
        ):
            raise ErroCaminho("Essa pasta não é escrita pelo Portal.")
        self._exigir_ambiente(partes[0])
        return partes

    # -- operações

    def editar(self, pessoa: Pessoa, caminho: str, conteudo: str, versao: str) -> Gravada:
        self.validar_caminho(caminho)
        novo = _bytes(conteudo)
        recibo, bytes_novos = self._nucleo().editar_como_pessoa(
            caminho, versao, autoria_pessoa(pessoa.id), lambda _antes: novo
        )
        return Gravada(caminho, hash_bytes(bytes_novos), recibo)

    def arquivar(self, pessoa: Pessoa, caminho: str, versao: str) -> tuple[str, str]:
        self.validar_caminho(caminho)
        return self._nucleo().arquivar_nota(caminho, versao, autoria_pessoa(pessoa.id))

    def definir_status(self, pessoa: Pessoa, caminho: str, versao: str, status: str) -> Gravada:
        """Ativa ou desativa um projeto ou uma área (`status` no cabeçalho), com recibo."""
        partes = self.validar_caminho(caminho)
        if len(partes) < 3 or partes[1] not in ("projetos", "areas"):
            raise ErroCaminho("Só projetos e áreas podem ser ativados ou desativados.")
        if status not in STATUS_ESCOLHIVEIS:
            raise ValueError("Estado inválido: use ativo ou inativo.")
        recibo, novos = self._nucleo().editar_como_pessoa(
            caminho,
            versao,
            autoria_pessoa(pessoa.id),
            lambda antes: marcar_status(antes, status),
            tipo="definir_status",
        )
        return Gravada(caminho, hash_bytes(novos), recibo)

    def criar(
        self,
        pessoa: Pessoa,
        ambiente: str,
        pasta: PastaNova,
        titulo: str | None,
        corpo: str,
        *,
        fonte: str | None = None,
        data: str | None = None,
    ) -> Gravada:
        if pasta not in TIPO_POR_PASTA:
            raise ErroCaminho("Pasta inválida.")
        if (fonte is not None and pasta != "fontes") or (data is not None and pasta != "diario"):
            raise ValueError("Campo incompatível com o tipo da nota.")
        self._exigir_ambiente(ambiente)
        tipo = TIPO_POR_PASTA[pasta]
        autoria = autoria_pessoa(pessoa.id)
        if pasta == "diario":
            if data is None or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", data):
                raise ValueError("Escolha a data do registro.")
            try:
                dia = date.fromisoformat(data)
            except ValueError as erro:
                raise ValueError("Escolha uma data válida para o registro.") from erro
            caminho = f"{ambiente}/diario/{data[:4]}/{dia.isoformat()}.md"
            self.validar_caminho(caminho)
            conteudo = esqueleto(tipo, ambiente, pessoa.id, f"{dia.isoformat()} — Diário", corpo)
            recibo = self._nucleo().criar_como_pessoa(caminho, conteudo, autoria)
            return Gravada(caminho, hash_bytes(conteudo), recibo)

        titulo = _titulo_novo(titulo)
        if pasta == "fontes":
            titulo = unicodedata.normalize("NFC", titulo)
            if (
                titulo.startswith(".")
                or titulo.endswith(".")
                or re.search(r'[<>:"/\\|?*]', titulo)
                or len(_bytes(titulo + ".md")) > 255
                or re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])", titulo.split(".")[0])
            ):
                raise ValueError("Título inválido para o arquivo da fonte.")
            nome = f"{titulo}.md"
            caminho = f"fontes/{nome}"
            conteudo = esqueleto(
                tipo, ambiente, pessoa.id, titulo, corpo, fonte=(fonte or "").strip()
            )
            self._exigir_nome_livre(("fontes",), nome)
            recibo = self._nucleo().criar_como_pessoa(caminho, conteudo, autoria, ambiente=ambiente)
            return Gravada(caminho, hash_bytes(conteudo), recibo)

        conteudo = esqueleto(tipo, ambiente, pessoa.id, titulo, corpo)
        for repeticao in range(1000):
            nome = nome_do_titulo(titulo, repeticao=repeticao)
            caminho = f"{ambiente}/{pasta}/{nome}"
            self.validar_caminho(caminho)
            try:
                self._exigir_nome_livre((ambiente, pasta), nome)
                recibo = self._nucleo().criar_como_pessoa(caminho, conteudo, autoria)
            except FileExistsError:
                continue
            return Gravada(caminho, hash_bytes(conteudo), recibo)
        raise FileExistsError("Nomes esgotados")

    def anotar_tarefa(
        self,
        pessoa: Pessoa,
        texto: str,
        ambiente: str | None = None,
        *,
        canal: str = "portal",
        data_ref: date | None = None,
    ) -> Gravada:
        """Adição rápida, como na v1: o destino sai da tag (`@casa`, `@backlog`, `@projeto`) ou, sem
        tag, das compras, das `palavras_chave` de uma ficha e, por fim, da lista de avulsas.
        Data portuguesa e horário ficam na linha da tarefa, sem IA."""
        gravada = self._anotar_uma_tarefa(
            pessoa,
            texto,
            ambiente,
            canal=canal,
            data_ref=data_ref,
        )
        return Gravada(gravada.caminho, gravada.versao, gravada.recibo)

    def anotar_tarefas(
        self,
        pessoa: Pessoa,
        texto: str,
        ambiente: str | None = None,
        *,
        canal: str = "portal",
        data_ref: date | None = None,
    ) -> list[TarefaGravada]:
        """Separa várias tarefas numa fala (quando claro) e grava cada uma com seu recibo."""
        itens = separar_tarefas_da_fala(texto)
        if not itens:
            raise AfazerInvalido("Descreva o afazer.")
        # Pré-valida todas as tarefas antes de gravar qualquer uma (evita gravação parcial).
        for item in itens:
            _bytes(item)
            _interpretar(item, frozenset(tags_explicitas(item)), data_ref=data_ref)
        return [
            self._anotar_uma_tarefa(
                pessoa,
                item,
                ambiente,
                canal=canal,
                data_ref=data_ref,
            )
            for item in itens
        ]

    def _anotar_uma_tarefa(
        self,
        pessoa: Pessoa,
        texto: str,
        ambiente: str | None = None,
        *,
        canal: str = "portal",
        data_ref: date | None = None,
    ) -> TarefaGravada:
        destino = ambiente if ambiente is not None else pessoa.ambiente
        self._exigir_ambiente(destino)
        _bytes(texto)
        tags = tags_explicitas(texto)
        solta = False
        if projetos := tags - RESERVADOS - BACKLOG:
            final = _interpretar(texto, frozenset(tags), data_ref=data_ref)
            try:
                gravada = self._gravar_em_ficha(pessoa, final, _unica_ficha(projetos), canal=canal)
            except TagNaoEncontrada:
                solta = True  # como na v1: tag sem ficha cai na lista pessoal
                if canal == "telegram":
                    # No Telegram, tag desconhecida volta ao texto para a guarda de segredos.
                    final = _interpretar(texto, frozenset(), data_ref=data_ref)
            else:
                assert gravada is not None
                return TarefaGravada(gravada.caminho, gravada.versao, gravada.recibo, final)
        else:
            final = _interpretar(texto, frozenset(tags), data_ref=data_ref)
        caminho: str | None = None
        secao: str | None = None
        base = destino
        compra = bool(tags & _TAGS_DE_COMPRA) or (
            not solta and not tags & BACKLOG and _e_compra(final)
        )
        if compra:
            base = self.ambiente_compartilhado()
            caminho = f"{base}/{ARQUIVO_COMPRAS}"
            final = texto_de_compra(final, pessoa.nome, canal)
        elif tags & RESERVADOS:
            base = self.ambiente_compartilhado()  # tarefa de todos: tarefas comuns
            caminho = f"{base}/{nome_arquivo_tarefas(base)}"
        elif tags & BACKLOG and not solta:
            caminho = f"{destino}/backlog.md"
            secao = _secao_backlog(final)
        elif (
            not tags
            and (gravada := self._gravar_em_ficha(pessoa, final, _por_palavras(final), canal=canal))
            is not None
        ):
            return TarefaGravada(gravada.caminho, gravada.versao, gravada.recibo, final)
        if caminho is None:
            caminho = f"{destino}/{nome_arquivo_tarefas(destino)}"
        self.validar_caminho(caminho)
        nucleo = self._nucleo()
        recibo = nucleo.anotar_afazer(
            base,
            final,
            compras=None if caminho.endswith(f"/{nome_arquivo_tarefas(base)}") else caminho,
            secao=secao,
            autoria=autoria_pessoa(pessoa.id),
            canal=canal,
        )
        return TarefaGravada(caminho, hash_bytes(nucleo.conteudo_atual(caminho)), recibo, final)

    def ambiente_compartilhado(self) -> str:
        compartilhado = next(
            (nome for nome, estado in self._ambientes().items() if estado == "compartilhado"),
            None,
        )
        if compartilhado is None:
            raise ValueError("O cofre não tem um ambiente compartilhado para as tarefas da casa.")
        return compartilhado

    def _fichas_visiveis(
        self, pessoa: Pessoa, grafo: Grafo, ler: Callable[[str], bytes | None]
    ) -> dict[str, FichaAtiva]:
        """Projetos e áreas ativos da pessoa e do ambiente compartilhado."""
        ambientes = {
            nome: estado
            for nome, estado in self._ambientes().items()
            if nome == pessoa.ambiente or estado == "compartilhado"
        }
        entradas = {
            caminho: entrada
            for caminho, entrada in grafo.inventario().items()
            if (partes := caminho.split("/"))[0] in ambientes
            and len(partes) >= 3
            and partes[1] in {"projetos", "areas"}
        }
        return fichas_ativas(entradas, ambientes, ler)

    def destinos_tarefa(self, pessoa: Pessoa) -> list[dict[str, str]]:
        """Tags que a tarefa rápida aceita, para o autocompletar do `@`."""
        destinos = [
            {"tag": "casa", "titulo": "Casa e família"},
            {"tag": "compras", "titulo": "Compras e mercado"},
            {"tag": "backlog", "titulo": "Backlog"},
        ]
        grafo = Grafo(self._cofre, self._estado)
        fichas = self._fichas_visiveis(pessoa, grafo, self._nucleo().conteudo_atual)
        for caminho, ficha in sorted(fichas.items()):
            titulo = PurePosixPath(caminho).stem
            palavras = [p for p in re.split(r"[\s_-]+", titulo) if p]
            primeira = chave(palavras[0]) if palavras else ""
            tags = sorted(ficha.apelidos) or ([primeira] if len(primeira) >= 3 else [])
            destinos += [
                {"tag": tag, "titulo": titulo}
                for tag in tags
                if tag not in RESERVADOS | BACKLOG and re.fullmatch(r"[\w-]+", tag)
            ]
        return destinos

    def _gravar_em_ficha(
        self,
        pessoa: Pessoa,
        final: str,
        escolher: Callable[[dict[str, FichaAtiva]], str | None],
        *,
        canal: str = "portal",
    ) -> Gravada | None:
        """Grava na ficha escolhida; `None` se nenhuma ficha serve."""
        nucleo = self._nucleo()
        grafo = Grafo(self._cofre, self._estado)

        def localizar(ler: Callable[[str], bytes | None]) -> tuple[str, bytes] | None:
            fichas = self._fichas_visiveis(pessoa, grafo, ler)
            caminho = escolher(fichas)
            return None if caminho is None else (caminho, fichas[caminho].bruto)

        achado = localizar(nucleo.conteudo_atual)
        if achado is None:
            return None
        caminho, bruto = achado
        self.validar_caminho(caminho)
        versao = hash_bytes(bruto)
        assert versao is not None

        def transformar(atual: bytes) -> bytes:
            self._exigir_ambiente(caminho.split("/")[0])
            alvo = localizar(nucleo._ler_nota)
            if alvo is None or alvo[0] != caminho:
                raise ValueError("O destino da tag mudou. Envie a tarefa de novo.")
            secao = (
                "Próximos Passos"
                if "## Próximos Passos".encode() in atual.splitlines()
                else "Próximas ações"
            )
            depois = inserir_acao(atual, final, secao)
            _proteger(atual, depois)
            nucleo._validar_links_novos(atual, depois)
            return depois

        recibo, depois = nucleo.editar_como_pessoa(
            caminho, versao, autoria_pessoa(pessoa.id), transformar, canal=canal
        )
        return Gravada(caminho, hash_bytes(depois), recibo)

    def _exigir_nome_livre(self, pastas: tuple[str, ...], nome: str) -> None:
        """Detecta também colisões de caixa e de normalização Unicode."""
        with _abrir_cofre(self._cofre) as raiz, contextlib.ExitStack() as abertos:
            pasta = raiz
            for componente in pastas:
                sub = _abrir_subpasta(pasta, componente)
                if sub is None:
                    return
                abertos.callback(os.close, sub)
                pasta = sub
            with os.scandir(pasta) as entradas:
                chave = unicodedata.normalize("NFC", nome).casefold()
                if any(unicodedata.normalize("NFC", e.name).casefold() == chave for e in entradas):
                    raise FileExistsError(nome)

    def criar_com_vinculos(self, pessoa: Pessoa, caminho: str, conteudo: bytes) -> Gravada:
        """Cria uma nota de jardinagem com alvos conferidos sob a trava da escrita."""
        self.validar_caminho(caminho)
        recibo = self._nucleo().criar_como_pessoa(
            caminho, conteudo, autoria_pessoa(pessoa.id), canal="portal", validar_links=True
        )
        return Gravada(caminho, hash_bytes(conteudo), recibo)

    def editar_vinculos(
        self, pessoa: Pessoa, caminho: str, versao: str, transformar: Callable[[bytes], bytes]
    ) -> Gravada:
        """Reconciliação direta autorizada pela pessoa; voz humana e alvos protegidos."""
        self.validar_caminho(caminho)
        nucleo = self._nucleo()

        def mudar(antes: bytes) -> bytes:
            self._exigir_ambiente(caminho.split("/")[0])
            depois = transformar(antes)
            _proteger(antes, depois)
            nucleo._validar_links_novos(antes, depois)
            return depois

        recibo, depois = nucleo.editar_como_pessoa(
            caminho,
            versao,
            autoria_pessoa(pessoa.id),
            mudar,
            canal="portal",
            reconciliacao=True,
        )
        return Gravada(caminho, hash_bytes(depois), recibo)

    def marcar(
        self,
        pessoa: Pessoa,
        caminho: str,
        *,
        linha: int,
        texto: str,
        versao: str,
        concluida: bool,
        id_tarefa: str | None = None,
        canal: str | None = None,
        data_ref: date | None = None,
    ) -> Gravada:
        partes = self.validar_caminho(caminho)
        ambiente = partes[0]
        avulso = len(partes) == 2 and partes[1] == nome_arquivo_tarefas(ambiente)
        compra = (
            len(partes) == 2
            and partes[1] == ARQUIVO_COMPRAS
            and self._ambientes().get(ambiente) == "compartilhado"
        )
        if not (avulso or compra or (len(partes) > 2 and partes[1] in ("projetos", "areas"))):
            raise ErroCaminho("Esse arquivo não tem tarefas do painel.")
        dia = data_ref if data_ref is not None else hoje()

        def mudar(antes: bytes) -> bytes:
            depois = marcar_linha(
                antes,
                caminho=caminho,
                ambiente=ambiente,
                linha=linha,
                texto=texto,
                concluida=concluida,
                hoje=dia,
                id_tarefa=id_tarefa,
            )
            _proteger(antes, depois)
            return depois

        recibo, depois = self._nucleo().editar_como_pessoa(
            caminho,
            versao,
            autoria_pessoa(pessoa.id),
            mudar,
            tipo="marcar",
            **({"canal": canal} if canal else {}),
            linha=linha,
            concluida=concluida,
        )
        return Gravada(caminho, hash_bytes(depois), recibo)

    def desfazer(self, pessoa: Pessoa, recibo: str) -> Gravada:
        """Qualquer pessoa desfaz qualquer escrita (o cofre é colaborativo); fica o recibo."""
        nucleo = self._nucleo()
        original = next((e for e in nucleo.recibos() if e["id"] == recibo), None)
        if original is not None:
            ambiente = str(original.get("caminho", "")).split("/")[0]
            # Ambiente arquivado é só leitura: nem o Desfazer pode alterar nota dele.
            if ambiente in self._ambientes():
                self._exigir_ambiente(ambiente)
        novo = nucleo.desfazer_como_pessoa(recibo, autoria_pessoa(pessoa.id))
        origem = nucleo.restaurar_inbox_desfeita(recibo)
        if origem is not None:
            captura = nucleo.conteudo_atual(origem)
            if captura is not None:
                nucleo.marcar_curadoria(
                    origem,
                    {
                        "curador_id": "",
                        "curado_em": "",
                        "curando_em": "",
                        "proposta_id": "",
                        "curador_tentativas": 0,
                    },
                    esperado=captura,
                )
        evento = next(e for e in nucleo.recibos() if e["id"] == novo)
        atual = nucleo.conteudo_atual(evento["caminho"])
        return Gravada(str(evento["caminho"]), hash_bytes(atual), novo)

    def recibos(self, limite: int) -> list[ReciboResumo]:
        eventos = self._nucleo().recibos()
        usados = {e["referencia"] for e in eventos if e.get("referencia")}
        resumo = [
            ReciboResumo(
                id=str(e["id"]),
                tipo=str(e["tipo"]),
                caminho=str(e["caminho"]),
                quando=str(e["quando"]),
                quem=str(e.get("quem", "ia")),
                como=str(e.get("como", "ia")),
                desfeito=e["id"] in usados,
            )
            for e in eventos
            if e["tipo"] not in {"proposta", "autorizar_destilacao"}
        ]
        return list(reversed(resumo))[:limite]


def _bytes(conteudo: str) -> bytes:
    try:
        dados = conteudo.encode("utf-8")
    except UnicodeEncodeError as erro:
        raise ValueError("Texto inválido.") from erro
    if b"\x00" in dados:
        raise ValueError("Texto inválido.")
    if len(dados) > LIMITE_NOTA:
        raise TamanhoExcedido("Nota grande demais.")
    return dados


class TamanhoExcedido(ValueError):
    """O conteúdo passa do limite de uma nota."""
