"""Medição local de cada resposta: um JSONL em `--estado`, **sem** o texto da pergunta nem da
resposta (só tempos, tokens, custo e contagens). `karu medir-ia` resume.
"""

from __future__ import annotations

import fcntl
import json
import math
import os
import statistics
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

ARQUIVO = "ia-medicao.jsonl"
_CAMPOS = (
    "dia",
    "modelo",
    "tempo_total",
    "tempo_primeiro_token",
    "entrada",
    "saida",
    "cache",
    "custo_usd",
    "rodadas",
    "ferramentas",
    "parada",
    "tipo",
)


@dataclass(frozen=True)
class Medida:
    dia: str  # AAAA-MM-DD, no fuso local
    modelo: str
    tempo_total: float
    tempo_primeiro_token: float | None
    entrada: int
    saida: int
    cache: int
    custo_usd: float
    rodadas: int
    ferramentas: int
    parada: str | None  # None, "usd", "segundos", "dia", "rodadas", "erro" ou "cancelada"
    tipo: str = "resposta"  # "resposta", "resumo" ou "titulo" (chamadas pagas de apoio)


class Medidor:
    def __init__(self, estado: Path) -> None:
        self._arquivo = estado / ARQUIVO

    def registrar(self, medida: Medida) -> None:
        self._arquivo.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        linha = json.dumps(asdict(medida), ensure_ascii=False, sort_keys=True) + "\n"
        descritor = os.open(
            self._arquivo, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600
        )
        with os.fdopen(descritor, "a", encoding="utf-8") as saida:
            fcntl.flock(saida.fileno(), fcntl.LOCK_EX)
            saida.write(linha)
            saida.flush()

    def ler(self) -> list[Medida]:
        try:
            texto = self._arquivo.read_text(encoding="utf-8")
        except (FileNotFoundError, OSError):
            return []
        medidas: list[Medida] = []
        for linha in texto.splitlines():
            try:
                dados = json.loads(linha)
                if isinstance(dados, dict) and set(_CAMPOS) - {"tipo"} <= set(dados) <= set(
                    _CAMPOS
                ):
                    medidas.append(Medida(**dados))
            except (ValueError, TypeError):
                continue
        return medidas

    def gasto_do_dia(self, dia: date) -> float:
        return sum(m.custo_usd for m in self.ler() if m.dia == dia.isoformat())


def _p90(valores: list[float]) -> float:
    ordenados = sorted(valores)
    return ordenados[max(0, math.ceil(0.9 * len(ordenados)) - 1)]


def _estatistica(valores: list[float]) -> dict[str, float] | None:
    if not valores:
        return None
    return {"mediana": statistics.median(valores), "p90": _p90(valores)}


def resumo(todas: list[Medida], hoje: date) -> dict[str, object]:
    """Tempos só das respostas; o custo soma também o resumo e o título."""
    medidas = [m for m in todas if m.tipo == "resposta"]
    semana = {(hoje - timedelta(days=i)).isoformat() for i in range(7)}
    return {
        "respostas": len(medidas),
        "tempo_total": _estatistica([m.tempo_total for m in medidas]),
        "tempo_primeiro_token": _estatistica(
            [m.tempo_primeiro_token for m in medidas if m.tempo_primeiro_token is not None]
        ),
        "custo_hoje": round(sum(m.custo_usd for m in todas if m.dia == hoje.isoformat()), 6),
        "custo_semana": round(sum(m.custo_usd for m in todas if m.dia in semana), 6),
        "tokens_cache": sum(m.cache for m in medidas),
        "tokens_entrada": sum(m.entrada for m in medidas),
    }


def formatar(dados: dict[str, object]) -> str:
    def linha(nome: str, valor: object, unidade: str) -> str:
        if not isinstance(valor, dict):
            return f"{nome}: sem dados"
        return f"{nome}: mediana {valor['mediana']:.2f} {unidade}, p90 {valor['p90']:.2f} {unidade}"

    return "\n".join(
        [
            f"Respostas medidas: {dados['respostas']}",
            linha("Tempo total", dados["tempo_total"], "s"),
            linha("Tempo até o primeiro token", dados["tempo_primeiro_token"], "s"),
            f"Custo hoje: US$ {dados['custo_hoje']:.4f}",
            f"Custo nos últimos 7 dias: US$ {dados['custo_semana']:.4f}",
            f"Tokens de entrada: {dados['tokens_entrada']} (do cache: {dados['tokens_cache']})",
        ]
    )
