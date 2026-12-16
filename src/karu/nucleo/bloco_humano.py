"""Proteção da voz humana em bytes, sem normalizar espaços ou quebras de linha."""

import re
from collections.abc import Collection

import yaml

_CABECALHO = re.compile(rb" {0,3}##[ \t]+Nas minhas palavras[ \t]*(?:\r?\n)?$")
_TITULO = re.compile(rb" {0,3}#{1,2}[ \t]+")
_CERCA = re.compile(rb" {0,3}(`{3,}|~{3,})([^\r\n]*)(?:\r?\n)?$")


def extrair_bloco_humano(dados: bytes) -> bytes | None:
    """Inclui o cabeçalho; só #/## fora de código encerram a seção humana."""
    inicio = None
    pos = 0
    cerca = None
    bloco = None
    for linha in dados.splitlines(keepends=True):
        if cerca is not None:
            # O fechamento precisa do mesmo caractere e ao menos o tamanho da abertura.
            if re.fullmatch(
                rb" {0,3}"
                + re.escape(cerca[:1])
                + rb"{"
                + str(len(cerca)).encode("ascii")
                + rb",}[ \t]*(?:\r?\n)?",
                linha,
            ):
                cerca = None
        else:
            match = _CERCA.fullmatch(linha)
            if match and not (match[1].startswith(b"`") and b"`" in match[2]):
                cerca = match[1]
            elif _TITULO.match(linha):
                if inicio is not None:
                    bloco = dados[inicio:pos]
                    inicio = None
                if _CABECALHO.fullmatch(linha):
                    if bloco is not None:
                        raise ValueError("Nas minhas palavras duplicada")
                    inicio = pos
        pos += len(linha)
    return dados[inicio:] if inicio is not None else bloco


def inalterado(antes: bytes, depois: bytes) -> bool:
    """Se havia seção humana, todos os seus bytes devem continuar idênticos."""
    bloco = extrair_bloco_humano(antes)
    if bloco is None:
        return extrair_bloco_humano(depois) is None
    return bloco == extrair_bloco_humano(depois)


# Onde a pessoa escreve ou fala com as próprias palavras, mesmo sem usar o modelo de nota.
ORIGENS_FALA_PROPRIA = frozenset({"telegram", "telegram_audio", "portal", "portal_chat"})
_ORIGENS_SEM_SECAO = ORIGENS_FALA_PROPRIA | {"obsidian"}
_FRENTE = re.compile(rb"\A---\r?\n(.*?)\r?\n---\r?\n", re.S)


def corpo_da_captura(bruto: bytes) -> bytes:
    """Remove somente o frontmatter e o título inicial, mantendo os demais bytes."""
    frente = _FRENTE.match(bruto)
    corpo = bruto if frente is None else bruto[frente.end() :]
    return re.sub(rb"\A(?:\r?\n)*# [^\r\n]*(?:\r?\n|$)(?:\r?\n)?", b"", corpo, count=1)


def texto_proprio_sem_secao(bruto: bytes, pessoas: Collection[str]) -> bytes | None:
    """O texto de uma captura que a própria pessoa escreveu sem `## Nas minhas palavras`.

    `None` quando há a seção, quando o autor não é uma pessoa do cofre (a IA, por exemplo), quando
    a origem não é de escrita própria ou quando a captura é de terceiro.
    """
    frente = _FRENTE.match(bruto)
    if frente is None or extrair_bloco_humano(bruto) is not None:
        return None
    try:
        meta = yaml.safe_load(frente[1])
    except (yaml.YAMLError, UnicodeError, RecursionError):
        return None
    if (
        not isinstance(meta, dict)
        or str(meta.get("autor", "")) not in pessoas
        or str(meta.get("origem", "")).lower() not in _ORIGENS_SEM_SECAO
        or str(meta.get("procedencia", "")).lower() == "terceiro"
    ):
        return None
    return corpo_da_captura(bruto).strip(b"\r\n") or None


def com_secao_humana(texto: bytes) -> bytes:
    """O texto sob `## Nas minhas palavras`, byte a byte; a seção vai até o próximo `#`/`##`."""
    return b"## Nas minhas palavras\n\n" + texto + b"\n\n## Complemento da IA\n"
