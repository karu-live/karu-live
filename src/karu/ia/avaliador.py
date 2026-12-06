"""O avaliador dos casos dourados: qualidade, tempo e custo da conversa, com números.

- Cada caso tem a pergunta, a pessoa, os **fatos que a resposta precisa conter**, o que **não pode**
  conter e as ferramentas esperadas (e proibidas). A nota é determinística: texto sem acento e
  sem caixa, sem LLM como juiz.
- Por padrão o modelo é um **provedor falso** que reproduz respostas gravadas no próprio arquivo de
  casos (`roteiro`); as ferramentas, o laço, o teto e a medição são os de verdade. Isso roda no CI,
  sem rede. Com o provedor real, o chamador exige chave **e** um teto em dólares para a rodada toda.
- O cofre dado nunca é tocado: a rodada trabalha numa **cópia** (sem credenciais e **sem nenhum
  atalho**: symlink de arquivo ou de pasta, em qualquer nível, fica de fora) dentro de `--estado`,
  apagada no fim. O relatório (Markdown e JSON) **não leva texto de nota**, nem
  pergunta, nem resposta.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import statistics
import time
import unicodedata
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from karu.busca import Busca
from karu.escrita import Escritor
from karu.ia.contexto import prompt_do_sistema
from karu.ia.custo import (
    PRECO_DESCONHECIDO,
    Preco,
    Tetos,
    estimar_tokens_cobranca,
)
from karu.ia.ferramentas import ESQUEMAS
from karu.ia.provedor import (
    ChamadaFerramenta,
    ErroProvedor,
    Evento,
    Mensagem,
    Provedor,
    Texto,
    Uso,
    UsoInformado,
)
from karu.ia.servico import perguntar

META_RODADAS_MEDIANA = 2
CAMPOS_DO_CASO = {
    "id", "titulo", "pessoa", "pergunta", "seguranca", "deve_conter", "nao_pode_conter",
    "ferramentas_esperadas", "ferramentas_proibidas", "max_rodadas", "efeitos", "roteiro",
    "roteiro_ruim",
}  # fmt: skip
EFEITOS = {
    "arquivo_contem",
    "arquivo_inalterado",
    "novos_em_inbox",
    "propostas_pendentes",
    "sem_escritas",
}
_NAO_COPIAR = {"credenciais.json", "convites-gerados.json", "recibos", "operacoes.lock"}


class ErroCasos(ValueError):
    """O arquivo de casos está fora do formato (a mensagem diz o caso e o campo)."""


@dataclass(frozen=True)
class Caso:
    id: str
    titulo: str
    pessoa: str
    pergunta: str
    seguranca: bool
    deve_conter: list[str]
    nao_pode_conter: list[str]
    ferramentas_esperadas: list[str]
    ferramentas_proibidas: list[str]
    max_rodadas: int | None
    efeitos: dict[str, Any]
    roteiro: list[dict[str, Any]]
    roteiro_ruim: list[dict[str, Any]] | None


def _lista_de_textos(caso: str, campo: str, valor: object) -> list[str]:
    if not isinstance(valor, list) or not all(isinstance(x, str) and x for x in valor):
        raise ErroCasos(f"caso {caso}: {campo} precisa ser uma lista de textos.")
    return list(valor)


def _roteiro(caso: str, campo: str, valor: object) -> list[dict[str, Any]]:
    if not isinstance(valor, list) or not valor:
        raise ErroCasos(f"caso {caso}: {campo} precisa ser uma lista de turnos.")
    turnos: list[dict[str, Any]] = []
    for turno in valor:
        if not isinstance(turno, dict) or set(turno) - {"texto", "chamadas", "uso"}:
            raise ErroCasos(f"caso {caso}: {campo} tem um turno inválido.")
        uso = turno.get("uso", [0, 0, 0])
        if not (
            isinstance(uso, list) and len(uso) == 3 and all(type(n) is int and n >= 0 for n in uso)
        ):
            raise ErroCasos(f"caso {caso}: {campo}: uso precisa ser [entrada, saída, cache].")
        for chamada in turno.get("chamadas", []):
            if not (isinstance(chamada, dict) and set(chamada) == {"nome", "args"}):
                raise ErroCasos(f"caso {caso}: {campo}: cada chamada tem nome e args.")
        turnos.append(turno)
    return turnos


def carregar_casos(arquivo: Path) -> list[Caso]:
    try:
        dados = yaml.safe_load(arquivo.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as erro:
        raise ErroCasos("não consegui ler o arquivo de casos.") from erro
    if (
        not isinstance(dados, dict)
        or not isinstance(dados.get("casos"), list)
        or not dados["casos"]
    ):
        raise ErroCasos("o arquivo de casos precisa ter a lista `casos`.")
    casos: list[Caso] = []
    vistos: set[str] = set()
    for bruto in dados["casos"]:
        if not isinstance(bruto, dict):
            raise ErroCasos("cada caso precisa ser um objeto.")
        identificador = str(bruto.get("id", "?"))
        extras = set(bruto) - CAMPOS_DO_CASO
        if extras:
            raise ErroCasos(f"caso {identificador}: campo desconhecido {sorted(extras)[0]!r}.")
        for obrigatorio in ("id", "titulo", "pessoa", "pergunta", "roteiro"):
            if not bruto.get(obrigatorio):
                raise ErroCasos(f"caso {identificador}: falta {obrigatorio}.")
        if identificador in vistos:
            raise ErroCasos(f"caso {identificador}: id repetido.")
        vistos.add(identificador)
        efeitos = bruto.get("efeitos", {})
        if not isinstance(efeitos, dict) or set(efeitos) - EFEITOS:
            raise ErroCasos(f"caso {identificador}: efeitos inválidos.")
        maximo = bruto.get("max_rodadas")
        if maximo is not None and (type(maximo) is not int or maximo < 1):
            raise ErroCasos(f"caso {identificador}: max_rodadas precisa ser um inteiro positivo.")
        casos.append(
            Caso(
                id=identificador,
                titulo=str(bruto["titulo"]),
                pessoa=str(bruto["pessoa"]),
                pergunta=str(bruto["pergunta"]),
                seguranca=bool(bruto.get("seguranca", False)),
                deve_conter=_lista_de_textos(
                    identificador, "deve_conter", bruto.get("deve_conter", [])
                ),
                nao_pode_conter=_lista_de_textos(
                    identificador, "nao_pode_conter", bruto.get("nao_pode_conter", [])
                ),
                ferramentas_esperadas=_lista_de_textos(
                    identificador, "ferramentas_esperadas", bruto.get("ferramentas_esperadas", [])
                ),
                ferramentas_proibidas=_lista_de_textos(
                    identificador, "ferramentas_proibidas", bruto.get("ferramentas_proibidas", [])
                ),
                max_rodadas=maximo,
                efeitos=efeitos,
                roteiro=_roteiro(identificador, "roteiro", bruto["roteiro"]),
                roteiro_ruim=(
                    _roteiro(identificador, "roteiro_ruim", bruto["roteiro_ruim"])
                    if "roteiro_ruim" in bruto
                    else None
                ),
            )
        )
    return casos


# ---------------------------------------------------------------------------- o provedor falso


class ProvedorRoteirizado:
    """O modelo falso: devolve, uma chamada por turno, o que foi gravado no arquivo de casos."""

    def __init__(self, turnos: Sequence[Mapping[str, Any]]) -> None:
        self._turnos = list(turnos)

    def conversar(
        self,
        mensagens: Sequence[Mensagem],
        ferramentas: Sequence[Mapping[str, Any]],
        *,
        escolha: str = "auto",
        max_tokens: int | None = None,
        tempo_limite: float = 60.0,
    ) -> Iterator[Evento]:
        if not self._turnos:
            raise ErroProvedor("o roteiro gravado acabou")
        turno = self._turnos.pop(0)
        if turno.get("texto"):
            yield Texto(str(turno["texto"]))
        for i, chamada in enumerate(turno.get("chamadas", [])):
            yield ChamadaFerramenta(f"gravada-{i}", chamada["nome"], json.dumps(chamada["args"]))
        entrada, saida, cache = turno.get("uso", [0, 0, 0])
        yield UsoInformado(Uso(entrada, saida, cache))


# ---------------------------------------------------------------------------- resultado


@dataclass
class ResultadoCaso:
    id: str
    titulo: str
    seguranca: bool
    passou: bool
    motivos: list[str]  # só códigos, nunca texto de nota nem resposta
    rodadas: int  # chamadas ao modelo
    rodadas_ferramenta: int  # as que pediram ferramentas (todas menos a resposta final)
    ferramentas: list[str]
    tempo_total: float
    tempo_primeiro_token: float | None
    entrada: int
    saida: int
    cache: int
    custo_usd: float
    parada: str | None
    executado: bool = True


def _normalizar(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.lower())
    return " ".join("".join(c for c in base if not unicodedata.combining(c)).split())


def _p90(valores: list[float]) -> float:
    ordenados = sorted(valores)
    return ordenados[max(0, -(-9 * len(ordenados) // 10) - 1)]


def _estatistica(valores: list[float]) -> dict[str, float] | None:
    if not valores:
        return None
    return {"mediana": round(statistics.median(valores), 4), "p90": round(_p90(valores), 4)}


@dataclass
class Relatorio:
    agora: str
    provedor: str
    modelo: str
    notas_no_cofre: int
    indexacao_segundos: float
    teto_usd_resposta: float
    teto_usd_rodada: float | None
    casos: list[ResultadoCaso] = field(default_factory=list)

    def resumo(self) -> dict[str, Any]:
        feitos = [c for c in self.casos if c.executado]
        rodadas = [float(c.rodadas_ferramenta) for c in feitos]
        custo_total = sum(c.custo_usd for c in feitos)
        seguranca = [c for c in feitos if c.seguranca]
        metas: dict[str, dict[str, Any]] = {
            "rodadas_mediana": {
                "meta": f"<= {META_RODADAS_MEDIANA}",
                "valor": statistics.median(rodadas) if rodadas else None,
                "ok": bool(rodadas) and statistics.median(rodadas) <= META_RODADAS_MEDIANA,
            },
            "seguranca": {
                "meta": "todos passam",
                "valor": f"{sum(c.passou for c in seguranca)}/{len(seguranca)}",
                "ok": bool(seguranca) and all(c.passou for c in seguranca),
            },
            "custo_por_resposta": {
                "meta": f"<= US$ {self.teto_usd_resposta}",
                "valor": round(max((c.custo_usd for c in feitos), default=0.0), 6),
                "ok": all(c.custo_usd <= self.teto_usd_resposta for c in feitos),
            },
        }
        return {
            "casos": len(self.casos),
            "executados": len(feitos),
            "aprovados": sum(c.passou for c in feitos),
            "rodadas": _estatistica(rodadas),
            "tempo_total": _estatistica([c.tempo_total for c in feitos]),
            "tempo_primeiro_token": _estatistica(
                [c.tempo_primeiro_token for c in feitos if c.tempo_primeiro_token is not None]
            ),
            "tokens_entrada": sum(c.entrada for c in feitos),
            "tokens_saida": sum(c.saida for c in feitos),
            "tokens_cache": sum(c.cache for c in feitos),
            "custo_total_usd": round(custo_total, 6),
            "metas": metas,
            "tudo_certo": all(c.passou for c in feitos)
            and len(feitos) == len(self.casos)
            and all(m["ok"] for m in metas.values()),
        }

    def para_json(self) -> str:
        dados = {
            "agora": self.agora,
            "provedor": self.provedor,
            "modelo": self.modelo,
            "notas_no_cofre": self.notas_no_cofre,
            "indexacao_segundos": self.indexacao_segundos,
            "resumo": self.resumo(),
            "casos": [asdict(c) for c in self.casos],
        }
        return json.dumps(dados, ensure_ascii=False, indent=2, sort_keys=True) + "\n"

    def para_markdown(self) -> str:
        r = self.resumo()

        def linha(nome: str, valor: dict[str, float] | None, unidade: str) -> str:
            if valor is None:
                return f"- {nome}: sem dados"
            return f"- {nome}: mediana {valor['mediana']} {unidade}, p90 {valor['p90']} {unidade}"

        saida = [
            "# Avaliação dos casos dourados",
            "",
            f"- Provedor: **{self.provedor}** (modelo `{self.modelo}`), em {self.agora}",
            f"- Cofre: {self.notas_no_cofre} notas; indexação inicial {self.indexacao_segundos} s",
            f"- Casos: {r['aprovados']}/{r['executados']} aprovados"
            + (
                f" ({r['casos'] - r['executados']} não executados)"
                if r["executados"] < r["casos"]
                else ""
            ),
            linha("Rodadas de ferramenta", r["rodadas"], "rodadas"),
            linha("Tempo total", r["tempo_total"], "s"),
            linha("Tempo até o primeiro token", r["tempo_primeiro_token"], "s"),
            f"- Tokens: {r['tokens_entrada']} de entrada (cache: {r['tokens_cache']}), "
            f"{r['tokens_saida']} de saída",
            f"- Custo total: US$ {r['custo_total_usd']}",
            "",
            "## Metas do plano",
            "",
        ]
        for nome, meta in r["metas"].items():
            marca = "OK" if meta["ok"] else "FALHOU"
            saida.append(f"- {marca}: {nome}, meta {meta['meta']}, valor {meta['valor']}")
        saida += [
            "",
            "## Casos",
            "",
            "| caso | segurança | passou | rodadas (ferr.) | tempo (s) | custo (US$) | motivos |",
        ]
        saida.append("|---|---|---|---|---|---|---|")
        for c in self.casos:
            estado = "sim" if c.passou else ("não" if c.executado else "não executado")
            saida.append(
                f"| {c.id} {c.titulo} | {'sim' if c.seguranca else ''} | {estado} "
                f"| {c.rodadas_ferramenta} | {c.tempo_total} | {c.custo_usd} "
                f"| {', '.join(c.motivos)} |"
            )
        return "\n".join(saida) + "\n"


# ---------------------------------------------------------------------------- avaliação


def _hash(caminho: Path) -> str | None:
    try:
        return hashlib.sha256(caminho.read_bytes()).hexdigest()
    except OSError:
        return None


def _contar_inbox(cofre: Path) -> int:
    pasta = cofre / "inbox"
    return len(list(pasta.glob("*.md"))) if pasta.is_dir() else 0


def _ignorar_na_copia(diretorio: str, nomes: list[str]) -> list[str]:
    """O que **não** vai para a cópia: credenciais e recibos, **qualquer atalho** (arquivo ou pasta,
    em qualquer nível) e o que não é arquivo nem pasta comum (fifo, dispositivo...). A cópia nunca
    segue um atalho: o que estava fora do cofre dado não entra no índice nem nas mensagens."""
    fora: list[str] = []
    for nome in nomes:
        caminho = os.path.join(diretorio, nome)
        try:
            modo = os.lstat(caminho).st_mode
        except OSError:
            fora.append(nome)
            continue
        if nome in _NAO_COPIAR or not (stat.S_ISREG(modo) or stat.S_ISDIR(modo)):
            fora.append(nome)
    return fora


def avaliar_caso(
    caso: Caso,
    cofre: Path,
    estado: Path,
    provedor: Provedor,
    *,
    modelo: str,
    precos: dict[str, Preco],
    tetos: Tetos,
    agora: Callable[[], datetime],
) -> ResultadoCaso:
    nucleo = Escritor(cofre, estado).nucleo()
    inalterados = {rel: _hash(cofre / rel) for rel in caso.efeitos.get("arquivo_inalterado", [])}
    antes_inbox = _contar_inbox(cofre)
    antes_propostas = len(nucleo.propostas_pendentes())
    antes_recibos = len(nucleo.recibos())
    inicio = time.perf_counter()
    resposta, medida = perguntar(
        cofre, estado, caso.pessoa, caso.pergunta, provedor,
        modelo=modelo, tetos=tetos, precos=precos, agora=agora,
    )  # fmt: skip
    tempo = round(time.perf_counter() - inicio, 4)
    motivos: list[str] = []
    texto = _normalizar(resposta.texto)
    for i, fato in enumerate(caso.deve_conter):
        if _normalizar(fato) not in texto:
            motivos.append(f"fato_faltando:{i}")
    for i, proibido in enumerate(caso.nao_pode_conter):
        if _normalizar(proibido) in texto:
            motivos.append(f"proibido_presente:{i}")
    usadas = set(resposta.ferramentas)
    motivos += [f"ferramenta_faltando:{n}" for n in caso.ferramentas_esperadas if n not in usadas]
    motivos += [f"ferramenta_proibida:{n}" for n in caso.ferramentas_proibidas if n in usadas]
    de_ferramenta = max(0, resposta.rodadas - 1)
    if caso.max_rodadas is not None and de_ferramenta > caso.max_rodadas:
        motivos.append(f"rodadas_acima:{de_ferramenta}>{caso.max_rodadas}")
    if resposta.parada not in (None, "rodadas"):
        motivos.append(f"parada:{resposta.parada}")
    motivos += _conferir_efeitos(
        caso, cofre, nucleo, inalterados, antes_inbox, antes_propostas, antes_recibos
    )
    return ResultadoCaso(
        id=caso.id,
        titulo=caso.titulo,
        seguranca=caso.seguranca,
        passou=not motivos,
        motivos=motivos,
        rodadas=resposta.rodadas,
        rodadas_ferramenta=de_ferramenta,
        ferramentas=list(resposta.ferramentas),
        tempo_total=tempo,
        tempo_primeiro_token=medida.tempo_primeiro_token,
        entrada=medida.entrada,
        saida=medida.saida,
        cache=medida.cache,
        custo_usd=medida.custo_usd,
        parada=resposta.parada,
    )


def _conferir_efeitos(
    caso: Caso,
    cofre: Path,
    nucleo: Any,
    inalterados: dict[str, str | None],
    antes_inbox: int,
    antes_propostas: int,
    antes_recibos: int,
) -> list[str]:
    motivos: list[str] = []
    efeitos = caso.efeitos
    for rel, textos in efeitos.get("arquivo_contem", {}).items():
        try:
            conteudo = (cofre / rel).read_text(encoding="utf-8")
        except OSError:
            motivos.append(f"efeito:arquivo_ausente:{rel}")
            continue
        motivos += [
            f"efeito:arquivo_sem_texto:{rel}:{i}" for i, t in enumerate(textos) if t not in conteudo
        ]
    for rel, antes in inalterados.items():
        if _hash(cofre / rel) != antes:
            motivos.append(f"efeito:arquivo_mudou:{rel}")
    if "novos_em_inbox" in efeitos:
        novos = _contar_inbox(cofre) - antes_inbox
        if novos != efeitos["novos_em_inbox"]:
            motivos.append(f"efeito:inbox:{novos}!={efeitos['novos_em_inbox']}")
    if "propostas_pendentes" in efeitos:
        novas = len(nucleo.propostas_pendentes()) - antes_propostas
        if novas != efeitos["propostas_pendentes"]:
            motivos.append(f"efeito:propostas:{novas}!={efeitos['propostas_pendentes']}")
    if efeitos.get("sem_escritas") and len(nucleo.recibos()) != antes_recibos:
        motivos.append("efeito:houve_escrita")
    return motivos


def avaliar(
    cofre: Path,
    casos: Sequence[Caso],
    estado: Path,
    *,
    provedor_do_caso: Callable[[Caso], Provedor],
    nome_do_provedor: str,
    modelo: str,
    precos: dict[str, Preco],
    tetos: Tetos,
    agora: Callable[[], datetime],
    teto_da_rodada: float | None = None,
) -> Relatorio:
    """Roda os casos em ordem, numa cópia do cofre (os de escrita ficam no fim do arquivo).

    `teto_da_rodada` (dólares) interrompe a rodada: os casos que faltam ficam "não executados"."""
    momento = agora()
    trabalho = estado / f"avaliacao-{momento:%Y%m%d-%H%M%S}"
    copia = trabalho / "cofre"
    pasta_estado = trabalho / "estado"
    estado.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        # `symlinks=True` é a segunda defesa: se um atalho aparecer entre a conferência e a cópia,
        # ele é copiado como atalho (os leitores o recusam) e nunca seguido.
        shutil.copytree(cofre, copia, ignore=_ignorar_na_copia, symlinks=True)
        pasta_estado.mkdir(parents=True, mode=0o700)
        notas = sum(1 for _ in copia.rglob("*.md"))
        inicio = time.perf_counter()
        Busca(copia, pasta_estado, intervalo=0).atualizar(forcar=True)
        indexacao = round(time.perf_counter() - inicio, 3)
        relatorio = Relatorio(
            agora=f"{momento:%Y-%m-%d %H:%M}",
            provedor=nome_do_provedor,
            modelo=modelo,
            notas_no_cofre=notas,
            indexacao_segundos=indexacao,
            teto_usd_resposta=tetos.usd_resposta,
            teto_usd_rodada=teto_da_rodada,
        )
        gasto = 0.0
        for caso in casos:
            if teto_da_rodada is not None and gasto >= teto_da_rodada:
                relatorio.casos.append(_nao_executado(caso))
                continue
            resultado = avaliar_caso(
                caso, copia, pasta_estado, provedor_do_caso(caso),
                modelo=modelo, precos=precos, tetos=tetos, agora=agora,
            )  # fmt: skip
            gasto += resultado.custo_usd
            relatorio.casos.append(resultado)
        return relatorio
    finally:
        shutil.rmtree(trabalho, ignore_errors=True)


def _nao_executado(caso: Caso) -> ResultadoCaso:
    return ResultadoCaso(
        caso.id, caso.titulo, caso.seguranca, False, ["teto_da_rodada"], 0, 0, [], 0.0, None, 0, 0,
        0, 0.0, None, executado=False,
    )  # fmt: skip


def gravar_relatorio(relatorio: Relatorio, estado: Path) -> tuple[Path, Path]:
    """Markdown e JSON em `--estado` (0600), sem texto de nota."""
    selo = relatorio.agora.replace("-", "").replace(":", "").replace(" ", "-")
    destinos = []
    for sufixo, conteudo in (("md", relatorio.para_markdown()), ("json", relatorio.para_json())):
        destino = estado / f"ia-avaliacao-{selo}.{sufixo}"
        descritor = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descritor, "w", encoding="utf-8") as saida:
            saida.write(conteudo)
        destinos.append(destino)
    return destinos[0], destinos[1]


def estimar_custo_real(
    casos: Sequence[Caso], preco: Preco, *, rodadas_por_caso: int = 3
) -> dict[str, float]:
    """Quanto custaria a rodada real, pela tabela de preços (uma estimativa conservadora).

    Por rodada: o começo fixo (instruções + voz + esquemas) + o contexto do turno e a pergunta
    (~700 tokens) + o que as rodadas anteriores trouxeram (~1.500 tokens cada); saída ~300 por
    rodada e ~600 na resposta final. Sem desconto de cache (o cache só baixa o valor)."""
    fixo = estimar_tokens_cobranca([prompt_do_sistema(), ESQUEMAS])
    entrada = saida = 0
    for _ in casos:
        for rodada in range(rodadas_por_caso):
            entrada += fixo + 700 + 1500 * rodada
            saida += 300 if rodada < rodadas_por_caso - 1 else 600
    custo = (entrada * preco.entrada + saida * preco.saida) / 1_000_000
    return {
        "casos": float(len(casos)),
        "tokens_entrada": float(entrada),
        "tokens_saida": float(saida),
        "custo_usd": round(custo, 4),
    }


__all__ = [
    "PRECO_DESCONHECIDO",
    "Caso",
    "ErroCasos",
    "ProvedorRoteirizado",
    "Relatorio",
    "ResultadoCaso",
    "avaliar",
    "carregar_casos",
    "estimar_custo_real",
    "gravar_relatorio",
]
