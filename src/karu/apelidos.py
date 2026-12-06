"""Identificadores de projetos e áreas declarados no início da ficha."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

import yaml

from karu.nucleo.frontmatter import efetivos

if TYPE_CHECKING:
    from karu.grafo import Entrada

_FRENTE = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", re.S)
_FIM_CABECALHO = re.compile(r"^ {0,3}(?:#{2,6}[ \t]|\x60{3,}|~{3,})", re.M)
_DECLARACAO = re.compile(
    r"^(?:apelidos?|alias)[ \t]*[:=][ \t]*(@[\w-]+(?:[ \t]+@[\w-]+)*)[ \t]*\r?$",
    re.M | re.I,
)
_TAG = re.compile(r"@[\w-]+")
ERRO_PROJETO = "Esse afazer pode pertencer a um projeto ou área; use propor_alteracao."
RESERVADOS = frozenset({"casa", "casal", "familia", "lar", "mercado", "compras"})


class TagNaoEncontrada(ValueError):
    """Nenhum projeto ou área responde à tag."""


_PALAVRA = re.compile(r"[a-z0-9]{3,}")


def chave(apelido: str) -> str:
    texto = unicodedata.normalize("NFD", apelido.removeprefix("@").lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def _declaracoes(texto: str) -> list[re.Match[str]]:
    frente = _FRENTE.match(texto)
    inicio = frente.end() if frente else 0
    fim = _FIM_CABECALHO.search(texto, inicio)
    return list(_DECLARACAO.finditer(texto, inicio, fim.start() if fim else len(texto)))


def ler_apelidos(bruto: bytes) -> tuple[str, ...]:
    texto = bruto.decode("utf-8")
    return tuple(tag for linha in _declaracoes(texto) for tag in linha[1].split())


@dataclass(frozen=True)
class FichaAtiva:
    bruto: bytes
    apelidos: frozenset[str]
    palavras_chave: tuple[str, ...]


def fichas_com_apelidos(
    entradas: Mapping[str, Entrada],
    ambientes: Mapping[str, str],
    ler: Callable[[str], bytes | None],
) -> dict[str, bytes]:
    return {
        caminho: ficha.bruto
        for caminho, ficha in fichas_ativas(entradas, ambientes, ler).items()
        if ficha.apelidos
    }


def fichas_ativas(
    entradas: Mapping[str, Entrada],
    ambientes: Mapping[str, str],
    ler: Callable[[str], bytes | None],
) -> dict[str, FichaAtiva]:
    fichas = {}
    for caminho, entrada in entradas.items():
        partes = caminho.split("/")
        if (
            entrada.tipo not in {"projeto", "area"}
            or ambientes.get(partes[0]) not in {"pessoa", "compartilhado"}
            or any(p.startswith(".") or p in {"arquivo", "templates", "_sistema"} for p in partes)
            or partes[-1].startswith("~$")
            or ".sync-conflict-" in partes[-1]
        ):
            continue
        bruto = ler(caminho)
        if bruto is None:
            continue
        try:
            frente = _FRENTE.match(bruto.decode("utf-8"))
            meta = yaml.safe_load(frente[1]) if frente else None
        except (UnicodeError, yaml.YAMLError, RecursionError):
            continue
        campos = meta if isinstance(meta, dict) else {}
        status = campos.get("status")
        if status is not None and str(status).strip().lower() not in {"ativo", ""}:
            continue
        palavras = campos.get("palavras_chave")
        if isinstance(palavras, str):
            palavras = palavras.split(",")
        kws = palavras if isinstance(palavras, list) else []
        # `aliases:` é o campo de apelidos do Obsidian e da v1: valem como palavras-chave, e os de
        # uma palavra só também como apelido.
        nomes = campos.get("aliases")
        if isinstance(nomes, str):
            nomes = nomes.split(",")
        outros = (
            [a.strip() for a in nomes if isinstance(a, str) and a.strip()]
            if isinstance(nomes, list)
            else []
        )
        fichas[caminho] = FichaAtiva(
            bruto,
            frozenset(
                [chave(tag) for tag in ler_apelidos(bruto)]
                + [chave(a) for a in outros if " " not in a]
            ),
            tuple(
                chave(kw.strip()) for kw in [*kws, *outros] if isinstance(kw, str) and kw.strip()
            ),
        )
    return fichas


def resolver_tag(tag: str, fichas: Mapping[str, FichaAtiva]) -> str:
    por_apelido = [caminho for caminho, ficha in fichas.items() if tag in ficha.apelidos]
    encontrados = por_apelido or [
        caminho
        for caminho, ficha in fichas.items()
        if tag in chave(PurePosixPath(caminho).stem)
        or any(tag in kw for kw in ficha.palavras_chave)
    ]
    if len(encontrados) == 1:
        return encontrados[0]
    if not encontrados:
        raise TagNaoEncontrada("Projeto ou área não encontrado.")
    caminhos = sorted(encontrados)
    nomes = [PurePosixPath(caminho).stem for caminho in caminhos]
    if len({chave(nome) for nome in nomes}) < len(nomes):
        nomes = caminhos
    prefixo = "Apelido repetido." if por_apelido else "Tag ambígua."
    raise ValueError(
        f"{prefixo} Fichas encontradas: {', '.join(nomes)}. Use um apelido ou nome mais específico."
    )


def rotear_por_palavras(texto: str, fichas: Mapping[str, FichaAtiva]) -> str | None:
    """Ficha cujas `palavras_chave` aparecem no texto (como na v1): uma palavra vale 2, uma
    expressão vale 3, e é preciso somar ao menos 2. Empate no topo não escolhe nenhuma."""
    normal = chave(texto)
    palavras = set(_PALAVRA.findall(normal))
    pontos: dict[str, int] = {}
    for caminho, ficha in fichas.items():
        total = sum(
            3 if " " in kw and kw in normal else 2 if kw in palavras else 0
            for kw in set(ficha.palavras_chave)
        )
        if total >= 2:
            pontos[caminho] = total
    if not pontos:
        return None
    melhor = max(pontos.values())
    topo = [caminho for caminho, total in pontos.items() if total == melhor]
    return topo[0] if len(topo) == 1 else None


def tags_explicitas(texto: str) -> set[str]:
    return {chave(tag) for tag in _TAG.findall(texto)}


def _criado(bruto: bytes) -> datetime:
    meta = efetivos(bruto, estrito=False)
    valor = meta.get("criado") if meta else None
    try:
        data = datetime.fromisoformat(valor) if valor else datetime.min
        return data.replace(tzinfo=data.tzinfo or UTC).astimezone(UTC)
    except (ValueError, OverflowError):
        return datetime.min.replace(tzinfo=UTC)


@dataclass(frozen=True)
class Renumeracao:
    caminho: str
    anterior: str
    novo: str


def conflitos(fichas: Mapping[str, bytes]) -> list[Renumeracao]:
    """A primeira ficha pela data de criação preserva o apelido."""
    declarados: dict[str, dict[str, str]] = {}
    por_idade = sorted(fichas, key=lambda caminho: (_criado(fichas[caminho]), caminho))
    for caminho in por_idade:
        for apelido in ler_apelidos(fichas[caminho]):
            declarados.setdefault(chave(apelido), {}).setdefault(caminho, apelido)

    ocupados = set(declarados) | RESERVADOS
    ajustes = []
    for nome, donos in declarados.items():
        repetidos = list(donos.items()) if nome in RESERVADOS else list(donos.items())[1:]
        numero = 1
        for caminho, apelido in repetidos:
            while f"{nome}{numero}" in ocupados:
                numero += 1
            novo = f"{apelido}{numero}"
            ocupados.add(f"{nome}{numero}")
            ajustes.append(Renumeracao(caminho, apelido, novo))
    return ajustes


def substituir(bruto: bytes, anterior: str, novo: str) -> bytes:
    """Troca apenas o identificador nas declarações, preservando os outros bytes."""
    texto = bruto.decode("utf-8")
    for linha in reversed(_declaracoes(texto)):
        inicio, fim = linha.span(1)
        atualizada = _TAG.sub(lambda m: novo if chave(m[0]) == chave(anterior) else m[0], linha[1])
        texto = texto[:inicio] + atualizada + texto[fim:]
    return texto.encode("utf-8")
