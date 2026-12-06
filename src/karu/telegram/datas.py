"""Datas nas mensagens: ISO, DD/MM[/AAAA], hoje, amanhã e dias da semana.

Regra: só entra data quando não há dúvida. Palavra de data só vale **no começo ou no fim** do
texto (com "para", "na", "até"... antes) e sobrando texto de tarefa; um dia da semana dito
no próprio dia significa a semana seguinte, como na v1; mais de uma intenção dá `DataAmbigua`.
O resultado sempre traz a data no formato `📅 AAAA-MM-DD`, que o painel entende.
Fuso: o da máquina (`hoje` vem de quem chama).
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

_DIAS = {
    "segunda": 0,
    "terca": 1,
    "quarta": 2,
    "quinta": 3,
    "sexta": 4,
    "sabado": 5,
    "domingo": 6,
}
_PREPOSICOES = frozenset({"para", "pra", "na", "no", "ate", "em"})
_ISO_QUALQUER = re.compile(r"(?<![\d-])(\d{4})-(\d{2})-(\d{2})(?![\d-])")
_COM_ICONE = re.compile(r"📅\s*(\d{4})-(\d{2})-(\d{2})(?!\d)")
_NUMERICA = re.compile(r"\b(?:dia\s+)?(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b", re.I)


def _sem_acento(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def _data_iso(ano: str, mes: str, dia: str) -> date | None:
    try:
        return date(int(ano), int(mes), int(dia))
    except ValueError:
        return None


def _palavra(tokens: list[str], hoje: date) -> tuple[int, date | None] | None:
    """Quantos tokens (do começo da lista) formam uma data relativa, e qual."""
    limpos = [_sem_acento(t).strip(",.;:!?") for t in tokens]
    if limpos[:3] == ["depois", "de", "amanha"]:
        return 3, hoje + timedelta(days=2)
    if not limpos:
        return None
    primeiro = limpos[0]
    if primeiro == "hoje":
        return 1, hoje
    if primeiro == "amanha":
        return 1, hoje + timedelta(days=1)
    deslocamento = 1 if primeiro in {"proxima", "proximo"} and len(limpos) > 1 else 0
    nome = limpos[deslocamento].removesuffix("-feira")
    if nome in _DIAS:
        alvo = _DIAS[nome]
        dias = (alvo - hoje.weekday()) % 7 or 7
        return deslocamento + 1, hoje + timedelta(days=dias)
    return None


def _intencoes(tokens: list[str], hoje: date) -> list[tuple[int, int, date | None]]:
    """Todas as palavras de data do texto, em qualquer posição: (índice, tamanho, data)."""
    achadas: list[tuple[int, int, date | None]] = []
    i = 0
    while i < len(tokens):
        achado = _palavra(tokens[i:], hoje)
        if achado is None:
            i += 1
        else:
            achadas.append((i, achado[0], achado[1]))
            i += achado[0]
    return achadas


class DataAmbigua(ValueError):
    """O texto tem mais de uma intenção de data (alternativas, ou marcadores `📅` repetidos)."""


def aplicar_datas(texto: str, hoje: date) -> str:
    """O texto da tarefa com a data, se houver **uma só** intenção de data e sem dúvida, como
    `... 📅 AAAA-MM-DD`. Com **mais de uma** ("amanhã ou sábado", `📅 A ou 📅 B`, ISO e relativa,
    em qualquer ordem ou posição) levanta `DataAmbigua`: quem chama não grava nada e pede uma
    data só. (Devolver o texto como veio não bastaria: o painel lê o primeiro `📅` como prazo.)"""
    texto = " ".join(texto.split())
    tokens = texto.split(" ") if texto else []
    isos = list(_ISO_QUALQUER.finditer(texto))
    numericas = list(_NUMERICA.finditer(texto))
    relativas = _intencoes(tokens, hoje)
    total = len(isos) + len(numericas) + len(relativas)
    if total > 1:
        raise DataAmbigua(texto)
    if total != 1:
        return texto
    if _COM_ICONE.search(texto):
        return texto  # já vem com o ícone: vale como está
    if numericas:
        m = numericas[0]
        ano = int(m[3]) if m[3] else hoje.year
        try:
            dia_numerico = date(ano, int(m[2]), int(m[1]))
            if m[3] is None and dia_numerico < hoje:
                dia_numerico = date(ano + 1, int(m[2]), int(m[1]))
        except ValueError:
            return texto
        antes = texto[: m.start()].rstrip()
        apos = texto[m.end() :].strip()
        resto = " ".join(p for p in (antes, apos) if p).strip(" ,;.-")
        return f"{resto} 📅 {dia_numerico.isoformat()}" if resto else texto
    if isos:
        m = isos[0]
        if _data_iso(m[1], m[2], m[3]) is None:
            return texto
        antes = re.sub(
            r"(^|\s)(para|pra|na|no|até|em)$", "", texto[: m.start()].rstrip(), flags=re.I
        ).strip()
        apos = texto[m.end() :].strip()
        resto = " ".join(p for p in (antes, apos) if p)
        return f"{resto} 📅 {m[0]}" if resto else texto
    indice, tamanho, dia = relativas[0]
    if dia is None:
        return texto
    antes_t = tokens[:indice]
    depois_t = tokens[indice + tamanho :]
    while antes_t and _sem_acento(antes_t[-1]) in _PREPOSICOES:
        antes_t = antes_t[:-1]
    if antes_t and depois_t:
        return texto  # no meio da frase: não dá para saber o que a data modifica
    resto = " ".join(antes_t + depois_t).strip(" ,;")
    if not resto:
        return texto
    return f"{resto} 📅 {dia.isoformat()}"
