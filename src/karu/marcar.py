"""Marcar ou desmarcar uma checkbox: muda **só** os bytes dessa linha.

A linha é conferida pelo número **e** pelo texto que o painel mostrou; se não bate, é conflito
(`Conflito`, HTTP 409), nunca um chute. O resto do arquivo, inclusive `## Nas minhas palavras`,
as quebras CRLF e a codificação, fica byte a byte igual.
"""

from __future__ import annotations

import re
from datetime import date

from karu.nucleo.cofre import Conflito
from karu.tarefas import tarefas_do_texto

# Mesmos separadores que `str.splitlines` usa depois de normalizar CR/CRLF para LF em `tarefas`.
_QUEBRA = re.compile("(\r\n|\r|\n|\x0b|\x0c|\x1c|\x1d|\x1e|\x85|\u2028|\u2029)")
_CAIXA = re.compile(r"^(\s*-\s*\[)([ xX])(\])")
_CONCLUSAO = re.compile(r"\s*✅\s*\d{4}-\d{2}-\d{2}")


def _linhas(texto: str) -> list[str]:
    """[linha, quebra, linha, quebra, ..., ultima]: juntar tudo devolve o texto original."""
    return _QUEBRA.split(texto)


def marcar_linha(
    dados: bytes,
    *,
    caminho: str,
    ambiente: str,
    linha: int,
    texto: str,
    concluida: bool,
    hoje: date,
    id_tarefa: str | None = None,
) -> bytes:
    """Devolve os bytes com a checkbox da `linha` (base 1) no estado pedido."""
    try:
        completo = dados.decode("utf-8")
    except UnicodeDecodeError as erro:
        raise ValueError("A nota não é UTF-8") from erro
    normalizado = completo.replace("\r\n", "\n").replace("\r", "\n")
    alvo = next(
        (t for t in tarefas_do_texto(normalizado, caminho, ambiente) if t.linha == linha), None
    )
    if alvo is None or alvo.texto != texto or (id_tarefa is not None and alvo.id != id_tarefa):
        raise Conflito("A tarefa mudou de lugar ou de texto")
    if alvo.concluida == concluida:
        return dados
    pedacos = _linhas(completo)
    # Os pedaços pares são linhas; a `linha` do painel conta como `splitlines` (CR/CRLF = 1 quebra).
    indice = _indice_da_linha(pedacos, linha)
    antiga = pedacos[indice]
    caixa = _CAIXA.match(antiga)
    if caixa is None:
        raise Conflito("A tarefa mudou de lugar ou de texto")
    nova = antiga[: caixa.start(2)] + ("x" if concluida else " ") + antiga[caixa.end(2) :]
    nova = _CONCLUSAO.sub("", nova).rstrip()
    if concluida:
        nova += f" ✅ {hoje.isoformat()}"
    pedacos[indice] = nova
    return "".join(pedacos).encode("utf-8")


def _indice_da_linha(pedacos: list[str], linha: int) -> int:
    """Índice em `pedacos` da linha de número `linha` (base 1)."""
    if linha < 1 or 2 * (linha - 1) >= len(pedacos):
        raise Conflito("A tarefa mudou de lugar ou de texto")
    return 2 * (linha - 1)
