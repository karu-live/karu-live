"""Extração de horário natural e separação de múltiplas tarefas numa mesma fala/texto.

Portado da v1 (`tarefas.py`: extração de horário e `extrair_multiplas_tarefas_de_fala`),
com a regra de segurança da v2: na dúvida, nunca separa e nunca perde texto.
"""

from __future__ import annotations

import re
import unicodedata

from karu.tarefas import _ITENS_DE_COMPRA

# Horários naturais:
# - com marcador/preposição: "⏰ 14:30", "às 14:30", "as 14:30", "às 14h", "às 14h30"
# - compacto com "h": "14h", "14h30", "9h", "09h05"
# - HH:MM isolado: "14:30", "09:05" (nunca dentro de timestamp ISO nem URL)
_HORARIO_COLON = re.compile(
    r"(?:(?P<pref>⏰|\b(?:às|as))\s*)?(?<![\d:/\-T])(?P<h>\d{1,2}):(?P<m>\d{2})(?![\d:])",
    re.I,
)
_HORARIO_H = re.compile(
    r"(?:(?P<pref>⏰|\b(?:às|as))\s*)?(?<![\d:/\-T])(?P<h>\d{1,2})h(?P<m>\d{2})?(?!\w)",
    re.I,
)

_VERBOS_ACAO = (
    r"definir|imprimir|cobrar|marcar|agendar|ligar|passar|comprar|pagar|pedir|"
    r"falar com|falar|ver com|ver|levar|buscar|fazer|enviar|mandar|conferir|"
    r"arrumar|pegar|organizar|revisar|estudar|reservar|cancelar|renovar|"
    r"trocar|lavar|limpar|responder|escrever"
)

_INICIO_VERBO_NAO_COMPRA = re.compile(
    r"^(?:(?:tem que|tenho que|preciso|lembrar de)\s+)?"
    r"(?:definir|imprimir|cobrar|marcar|agendar|ligar|passar|pagar|pedir|"
    r"falar|ver|levar|buscar|fazer|enviar|mandar|conferir|arrumar|organizar|"
    r"revisar|estudar|reservar|cancelar|renovar|trocar|lavar|limpar|responder|escrever)\b",
    re.I,
)

_PADRAO_MULTI_ACOES = re.compile(
    rf"(?:[.;]+|(?:,\s*|\s+(?:e|depois|al[eé]m disso|tamb[eé]m)\s+))"
    rf"(?=(?:(?:tem que|tenho que|preciso|lembrar de)\s+)?(?:{_VERBOS_ACAO})\b)",
    re.I,
)

_PREFIXO_CONVERSACIONAL = re.compile(
    r"^(?:(?:e\s+|tamb[eé]m\s+|depois\s+|al[eé]m disso\s+|outra coisa\s+|ah\s+|ent[aã]o\s+)*"
    r"(?:tem que|tenho que|preciso|lembrar de)\s+)",
    re.I,
)
_CONECTOR_INICIAL = re.compile(r"^(?:e|depois|tamb[eé]m|al[eé]m disso)\s+", re.I)
_GATO_COMPRA = re.compile(
    r"^(?:comprar|pegar|trazer|falta|anotar no mercado|mercado:?)\s+(.+)$",
    re.I,
)
_MARCADOR_LISTA = re.compile(r"^\s*(?:-\s*\[[ xX]\]\s*|[-*•]\s+)")


def _sem_acento(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def _hora_valida(h: int, m: int) -> bool:
    return 0 <= h <= 23 and 0 <= m <= 59


def _dentro_de_url(texto: str, pos: int) -> bool:
    inicio = texto.rfind(" ", 0, pos) + 1
    trecho = texto[inicio : pos + 1].lower()
    return "://" in trecho


def extrair_horario(texto: str) -> tuple[str, str | None]:
    """Extrai o primeiro horário válido (`HH:MM`) e devolve `(texto_limpo, 'HH:MM' | None)`.

    Aceita `"às 14:30"`, `"14:30"`, `"14h"`, `"14h30"`, `"⏰ 09:00"`.
    Horários inválidos (ex.: `"25:00"`, `"14:75"`, `"24h"`) são ignorados sem alterar o texto.
    """
    candidatos: list[tuple[int, int, int, int]] = []
    for padrao in (_HORARIO_COLON, _HORARIO_H):
        for m in padrao.finditer(texto):
            if _dentro_de_url(texto, m.start()):
                continue
            hora = int(m.group("h"))
            minuto = int(m.group("m")) if m.group("m") is not None else 0
            if _hora_valida(hora, minuto):
                candidatos.append((m.start(), m.end(), hora, minuto))
    if not candidatos:
        return texto, None

    inicio, fim, hora, minuto = min(candidatos, key=lambda item: item[0])
    antes = texto[:inicio].rstrip()
    depois = texto[fim:].lstrip()
    # Se sobrou "às"/"as" solto antes do horário sem marcador, remove.
    antes = re.sub(r"(?:^|\s)(?:às|as)$", "", antes, flags=re.I).rstrip()
    limpo = " ".join(p for p in (antes, depois) if p).strip()
    return limpo, f"{hora:02d}:{minuto:02d}"


def _eh_lista_compras_curta(texto: str, corpo: str, tem_gatilho: bool) -> list[str] | None:
    partes = [p.strip(" .,-:;") for p in re.split(r",|\be\b|;", corpo, flags=re.I)]
    partes = [p for p in partes if len(p) >= 2]
    if len(partes) < 2:
        return None
    if any(_INICIO_VERBO_NAO_COMPRA.match(p) for p in partes):
        return None
    if any(not re.search(r"[A-Za-zÀ-ÿ]{2,}", p) for p in partes):
        return None
    # Segurança contra frases ambíguas como "Comprar presente para a mãe e o pai":
    # exige que os itens sejam curtos e ao menos 2 sejam itens domésticos conhecidos, ou
    # todos os itens sejam curtos (<= 3 palavras) após gatilho explícito de mercado/compra
    # sem preposição "para" no primeiro trecho.
    norm = _sem_acento(texto)
    itens_casa = sum(1 for item in _ITENS_DE_COMPRA if re.search(rf"\b{re.escape(item)}\b", norm))
    if itens_casa < 2:
        if not tem_gatilho:
            return None
        if any(len(p.split()) > 3 for p in partes):
            return None
        if re.search(r"\b(?:para|pro|pra|com)\b", _sem_acento(partes[0])):
            return None
    resultado: list[str] = []
    for p in partes:
        if p.lower().startswith("comprar "):
            resultado.append(p[0].upper() + p[1:])
        else:
            resultado.append(f"Comprar {p}")
    return resultado


def separar_tarefas_da_fala(texto: str) -> list[str]:
    """Separa várias tarefas de uma mesma fala/texto, como na v1.

    Na dúvida, devolve `[texto_limpo]` (uma única tarefa) e nunca descarta texto.
    """
    bruto = texto.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not bruto:
        return []

    # Caso 0: múltiplas linhas explícitas
    linhas = [_MARCADOR_LISTA.sub("", ln).strip() for ln in bruto.splitlines()]
    linhas = [ln for ln in linhas if ln]
    if len(linhas) >= 2:
        return linhas

    uma_linha = " ".join(bruto.split())

    # Preserva frases com @tags explícitas como tarefa única para não quebrar o roteamento.
    if "@" in uma_linha:
        return [uma_linha]

    # Caso 1: lista curta de compras ("Comprar leite, pão e ovos")
    m_compra = _GATO_COMPRA.match(uma_linha)
    if m_compra:
        compras = _eh_lista_compras_curta(uma_linha, m_compra.group(1), tem_gatilho=True)
        if compras is not None:
            return compras
    elif len(uma_linha.split()) <= 10:
        compras = _eh_lista_compras_curta(uma_linha, uma_linha, tem_gatilho=False)
        if compras is not None:
            return compras

    # Caso 2: fala com múltiplos verbos de ação separados por vírgula / "e" / "." / ";"
    partes = _PADRAO_MULTI_ACOES.split(uma_linha)
    if len(partes) > 1:
        resultado: list[str] = []
        for p in partes:
            limpo = p.strip(" .,-;:").strip()
            limpo = _PREFIXO_CONVERSACIONAL.sub("", limpo).strip(" .,-;:").strip()
            limpo = _CONECTOR_INICIAL.sub("", limpo).strip()
            if len(limpo) >= 4:
                resultado.append(limpo[0].upper() + limpo[1:])
        primeiro_tem_verbo = bool(
            resultado and re.match(rf"^(?:{_VERBOS_ACAO})\b", resultado[0], flags=re.I)
        )
        if len(resultado) >= 2 and primeiro_tem_verbo:
            return resultado

    return [uma_linha]
