"""Regra fixa da v1 para separar ação de conhecimento, antes da triagem da IA.

Porta fiel de `classificar_natureza_nota` do destilador da v1: tipo e tags declarados,
checkbox em nota curta, verbo de tarefa em texto curto, seções reais ou texto longo.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping
from typing import Any

VERBOS_ACAO = (
    "lembrar de ",
    "lembrar ",
    "comprar ",
    "agendar ",
    "marcar ",
    "pagar ",
    "cobrar ",
    "fazer ",
    "ligar ",
    "resolver ",
    "rodar ",
    "levar ",
    "buscar ",
    "consertar ",
    "pedir ",
    "enviar ",
    "mandar ",
    "ir ",
    "passar ",
    "conferir ",
    "checar ",
    "separar ",
    "organizar ",
    "limpar ",
    "arrumar ",
)
_TIPOS_ACAO = {"tarefa", "lembrete", "acao", "ação", "afazer", "compras"}
_TAGS_ACAO = ("compras", "mercado", "tarefa", "tarefas", "lembrete", "lembretes", "afazer")
_BOILERPLATE = {"## Nas minhas palavras", "## Complemento da IA"}


def _sem_acento(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def texto_essencial(corpo: str, titulo: str = "") -> str:
    if "## Nas minhas palavras" in corpo:
        bloco = corpo.split("## Nas minhas palavras", 1)[1]
        return bloco.split("## Complemento da IA", 1)[0].strip()
    linhas = [
        linha.strip()
        for linha in corpo.splitlines()
        if linha.strip() and not linha.strip().startswith("# ")
    ]
    return "\n".join(linhas).strip() or titulo.strip()


def classificar_natureza(corpo: str, meta: Mapping[str, Any], titulo: str = "") -> str:
    """'acao' ou 'conhecimento', com as mesmas regras e a mesma ordem da v1."""
    tipo = str(meta.get("tipo", "")).lower()
    if tipo in _TIPOS_ACAO:
        return "acao"
    if tipo in {"fonte", "estudo", "artigo"}:
        return "conhecimento"
    tags = str(meta.get("tags", "")).lower()
    if any(t in tags for t in _TAGS_ACAO):
        return "acao"
    linhas = [linha.strip() for linha in corpo.splitlines() if linha.strip()]
    marcadas = sum(1 for linha in linhas if linha.startswith(("- [ ]", "- [x]")))
    if marcadas > 0 and len(linhas) <= 18:
        return "acao"
    essencial = texto_essencial(corpo, titulo)
    essencial_norm = _sem_acento(essencial).strip(" .-•*")
    titulo_norm = _sem_acento(titulo).strip(" .-•*")
    if (
        any(
            essencial_norm.startswith(_sem_acento(v)) or titulo_norm.startswith(_sem_acento(v))
            for v in VERBOS_ACAO
        )
        and len(essencial) <= 280
    ):
        return "acao"
    secoes = [
        linha for linha in linhas if linha.startswith(("## ", "### ")) and linha not in _BOILERPLATE
    ]
    if secoes or len(essencial) > 250:
        return "conhecimento"
    if tipo in {"nota", "registro", "rascunho", ""} and marcadas == 0 and not meta.get("prazo"):
        return "conhecimento"
    return "acao"
