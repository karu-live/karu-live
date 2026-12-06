"""Proteção da voz humana em bytes, sem normalizar espaços ou quebras de linha."""

import re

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
