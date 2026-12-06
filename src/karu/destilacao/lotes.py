"""Porte determinístico do agrupamento da v1: autor, sequência de cinco minutos e tema."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta
from typing import Any

TEMAS = {
    "obra": {"obra", "obras", "reforma", "reformas"},
    "viagem": {"viagem", "viagens", "viajar"},
    "compra": {"compra", "compras"},
    "evento": {"evento", "eventos", "festa"},
    "consulta": {"consulta", "consultas", "exame", "exames"},
}
CORRECOES = [
    (r"^\s*obro\b", "Obra"),
    (r"^\s*cobra(?=\s+d[oa]s?\b)", "Obra"),
    (r"\bobro\b", "obra"),
    (r"\brojo da p[eê]\b", "rodapé"),
    (r"\bje[cç]o\b", "gesso"),
    (r"\bbanerinho\b", "banheirinho"),
    (r"\bbanheiro do colo\b", "banheiro do closet"),
]


def tema(texto: str) -> tuple[str | None, list[dict[str, str]]]:
    correcoes: list[dict[str, str]] = []
    for padrao, substituto in CORRECOES:

        def trocar(m: re.Match[str], novo: str = substituto) -> str:
            correcoes.append({"fala": m[0], "entendido": novo})
            return novo

        texto = re.sub(padrao, trocar, texto, flags=re.I)
    palavras = set(
        re.findall(
            "[a-z0-9]+",
            unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower(),
        )
    )
    return next((nome for nome, termos in TEMAS.items() if palavras & termos), None), correcoes


def agrupar(itens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    autores: dict[str, list[dict[str, Any]]] = {}
    for item in itens:
        autores.setdefault(item["autor"], []).append(item)
    lotes = []
    for lista in autores.values():
        corridas: list[list[dict[str, Any]]] = []
        for item in sorted(lista, key=lambda i: i["quando"]):
            if corridas and datetime.fromisoformat(item["quando"]) - datetime.fromisoformat(
                corridas[-1][-1]["quando"]
            ) <= timedelta(minutes=5):
                corridas[-1].append(item)
            else:
                corridas.append([item])
        for corrida in corridas:
            por_tema: dict[str, list[dict[str, Any]]] = {}
            for item in corrida:
                assunto, _ = tema(item.get("essencial", item["texto"]))
                if assunto:
                    por_tema.setdefault(assunto, []).append(item)
            for assunto, membros in por_tema.items():
                if len(membros) >= 3:
                    lotes.append(
                        {
                            "tema": assunto,
                            "tipo": "projeto",
                            "itens": [i["caminho"] for i in membros[:40]],
                        }
                    )
    return lotes


def organizar(itens: list[dict[str, Any]]) -> str:
    """Grupos e checklists do motor v1; interpretação explícita, nunca reescreve a fala."""
    verbos = {
        "tirar",
        "colocar",
        "trocar",
        "instalar",
        "pintar",
        "arrancar",
        "ajustar",
        "nivelar",
        "abrir",
        "puxar",
        "embutir",
        "cobrir",
        "comprar",
        "contratar",
        "pedir",
        "consertar",
        "revisar",
        "refazer",
        "demolir",
        "passar",
        "isolar",
        "fechar",
        "substituir",
        "remover",
        "construir",
        "montar",
        "limpar",
        "medir",
    }
    grupos: dict[str, list[str]] = {}
    for item in itens:
        texto = " ".join(item.get("essencial", item["texto"]).split())
        for padrao, substituto in CORRECOES:
            texto = re.sub(padrao, substituto, texto, flags=re.I)
        match = re.match(
            r"^\s*(?:obra|obras|reforma)\s+(?:d[oa]s?\s+)?([^,.:;]+?)\s*[,.:;]\s*(.*)$",
            texto,
            re.I | re.S,
        )
        nome, resto = (match[1].strip(), match[2]) if match else ("Geral", texto)
        tarefas = grupos.setdefault(nome, [])
        ultimo = ""
        for parte in re.split(r",|;|\s+e\s+(?=\S)", resto):
            parte = parte.strip(" .;")
            if not parte:
                continue
            primeira = (
                unicodedata.normalize("NFKD", parte.split()[0])
                .encode("ascii", "ignore")
                .decode()
                .lower()
            )
            if primeira in verbos:
                ultimo = parte.split()[0]
            elif ultimo:
                parte = ultimo + " " + parte
            parte = parte[:1].upper() + parte[1:]
            if parte not in tarefas:
                tarefas.append(parte)
    linhas = ["## Próximas ações"]
    for nome, tarefas in grupos.items():
        linhas.extend(["### " + nome, *("- [ ] " + t for t in tarefas)])
    linhas.extend(
        [
            "## Interpretações a confirmar",
            "As tarefas foram separadas pelas vírgulas e pelo “e”; "
            "confira se nada foi partido ou unido errado.",
        ]
    )
    return "\n\n".join(linhas)
