"""Frontmatter de nota escrita por pessoa: os 5 campos não saem e a autoria não se troca.

A conferência usa a **interpretação efetiva** do frontmatter, a mesma do leitor do Portal
(`yaml.safe_load` do bloco entre `---`, depois de normalizar as quebras de linha), e não uma
leitura linha a linha: o que vale para a guarda é o que o leitor vai mostrar. Campo repetido
(em qualquer forma: `autor:`, `"autor" :`, `'autor':`) é recusado, porque o YAML ficaria com a
última ocorrência e a guarda poderia olhar outra.
"""

from __future__ import annotations

import re
from datetime import date, datetime

import yaml

CAMPOS = ("tipo", "ambiente", "autor", "criado", "origem")
IMUTAVEIS = ("autor", "criado", "ambiente")
_BLOCO = re.compile(r"^---\n(.*?)\n---(?:\n|$)", re.S)
_CHAVE = re.compile(
    r"""^[ \t]*(?:\?[ \t]+)?(?:"([^"\n]*)"|'([^'\n]*)'|([^\s:#"'{\[][^:#\n]*?))[ \t]*:(?:\s|$)"""
)


class FrontmatterAmbiguo(ValueError):
    """Campo repetido ou frontmatter que o leitor interpretaria de outro jeito."""


def _normalizar(texto: str) -> str:
    return texto.replace("\r\n", "\n").replace("\r", "\n")


def _valor(valor: object) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, (str, int, float, bool)):
        return str(valor)
    return None


def efetivos(dados: bytes, *, estrito: bool = True) -> dict[str, str | None] | None:
    """Os 5 campos como o leitor os vê; `None` se não há frontmatter (para o leitor).

    Com `estrito`, levanta `FrontmatterAmbiguo` se algum dos 5 campos aparece mais de uma vez
    no bloco (sem `estrito`, vale o que o leitor veria: a última ocorrência)."""
    try:
        texto = _normalizar(dados.decode("utf-8"))
    except UnicodeDecodeError:
        return None
    achado = _BLOCO.match(texto)
    if achado is None:
        return None
    bloco = achado.group(1)
    vistos: set[str] = set()
    for linha in bloco.split("\n"):
        chave = _CHAVE.match(linha)
        nome = next((g for g in chave.groups() if g is not None), "").strip() if chave else ""
        if nome in CAMPOS:
            if nome in vistos and estrito:
                raise FrontmatterAmbiguo(f"O campo {nome} aparece mais de uma vez no frontmatter")
            vistos.add(nome)
    try:
        lido = yaml.safe_load(bloco)
    except yaml.YAMLError:
        return None
    if not isinstance(lido, dict):
        return None
    return {campo: _valor(lido.get(campo)) for campo in CAMPOS}


def _completo(campos: dict[str, str | None] | None) -> bool:
    return campos is not None and all(campos.get(c) for c in CAMPOS)


def validar_edicao(antes: bytes, depois: bytes, quem: str) -> None:
    """Edição humana. Se a nota já tinha os 5 campos, continuam todos, com autor, data e
    ambiente iguais. Nota legada (sem frontmatter ou incompleto) pode **ganhar** campos, mas
    ninguém assina por outra pessoa: um `autor` novo tem de ser o de quem escreve."""
    anteriores = efetivos(antes, estrito=False)  # uma nota já repetida pode ser consertada
    atuais = efetivos(depois)  # o que se grava nunca tem campo repetido
    if _completo(anteriores) and not _completo(atuais):
        raise ValueError("O frontmatter com os 5 campos não pode ser removido")
    for campo in IMUTAVEIS:
        antigo = anteriores.get(campo) if anteriores else None
        novo = atuais.get(campo) if atuais else None
        if antigo:
            if novo != antigo:
                raise ValueError(f"O campo {campo} do frontmatter não pode mudar")
        elif campo == "autor" and novo and novo != quem:
            raise ValueError("O campo autor do frontmatter não pode ser de outra pessoa")


def validar_criacao(dados: bytes, autor: str, ambiente: str) -> None:
    """Nota nova de pessoa: 5 campos, `autor` = a pessoa da sessão, `ambiente` o esperado."""
    achados = efetivos(dados)
    if not _completo(achados):
        raise ValueError("Frontmatter obrigatório com os 5 campos")
    assert achados is not None  # _completo garante
    for campo, esperado in (("autor", autor), ("ambiente", ambiente)):
        if achados[campo] != esperado:
            raise ValueError(f"O campo {campo} do frontmatter não confere")
