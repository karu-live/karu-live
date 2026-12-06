"""Inserção de uma ação numa seção de lista, sem tocar no resto do arquivo (como a v1)."""

from __future__ import annotations

import re

_METADATA_TEXTO = re.compile(r"[\x00-\x1f\x7f]")


def inserir_acao(bruto: bytes, texto: str, secao: str) -> bytes:
    frase = " ".join(texto.split())
    frase = re.sub(r"(?i)^lembrar de\s+", "", frase)
    if not frase or len(frase) > 200 or "\n" in frase or _METADATA_TEXTO.search(frase):
        raise ValueError("Ação inválida")
    linha = f"- [ ] {frase[0].upper() + frase[1:]}\n".encode()
    cabecalho = f"## {secao}".encode()
    linhas = bruto.splitlines(keepends=True)
    indices = [i for i, atual in enumerate(linhas) if atual.rstrip(b"\r\n") == cabecalho]
    if not indices:
        separador = b"" if bruto.endswith(b"\n\n") else b"\n" if bruto.endswith(b"\n") else b"\n\n"
        return bruto + separador + cabecalho + b"\n\n" + linha
    if len(indices) != 1:
        raise ValueError("Seção de ações ambígua")
    fim = indices[0] + 1
    while fim < len(linhas) and not re.match(rb"^#{1,6}\s+", linhas[fim]):
        fim += 1
    bloco = b"".join(linhas[indices[0] + 1 : fim])
    if linha.rstrip(b"\n") in [atual.rstrip(b"\r\n") for atual in bloco.splitlines()]:
        raise ValueError("Ação já consta da lista")
    prefixo = b"" if bloco.endswith(b"\n") else b"\n"
    return b"".join(linhas[:fim]) + prefixo + linha + b"".join(linhas[fim:])
