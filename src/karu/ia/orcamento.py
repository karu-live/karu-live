"""O orçamento diário **compartilhado** da instalação: um livro em `--estado`, com trava.

Cada chamada paga **reserva** o pior caso antes de sair (entrada + esquemas + saída máxima imposta)
e **liquida** o custo real (ou uma estimativa conservadora) no fim. A reserva e a liquidação
acontecem sob `flock`, então duas respostas na mesma máquina, ou dois processos, nunca gastam o
mesmo saldo. Uma reserva interrompida (processo morto ou vencida) é recuperada na próxima
admissão: o valor reservado vira gasto, o lado seguro.

O livro nasce do gasto já medido do dia (`ia-medicao.jsonl`), se houver, e a partir daí é a fonte.
"""

from __future__ import annotations

import fcntl
import json
import math
import os
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from karu.ia.medicao import Medidor

ARQUIVO = "ia-orcamento.json"
TRAVA = "ia-orcamento.lock"
VERSAO = 1


@dataclass(frozen=True)
class Reserva:
    id: str
    valor: float


def _pid_vivo(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class Orcamento:
    def __init__(
        self,
        estado: Path,
        dia: Callable[[], date],
        *,
        agora: Callable[[], float] = time.time,
        vivo: Callable[[int], bool] = _pid_vivo,
        pid: Callable[[], int] = os.getpid,
    ) -> None:
        self._estado = estado
        self._dia = dia
        self._agora = agora
        self._vivo = vivo
        self._pid = pid

    @contextmanager
    def _travado(self) -> Iterator[dict[str, Any]]:
        self._estado.mkdir(parents=True, exist_ok=True, mode=0o700)
        descritor = os.open(self._estado / TRAVA, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(descritor, fcntl.LOCK_EX)
            livro = self._ler()
            self._recuperar(livro)
            yield livro
            self._gravar(livro)
        finally:
            os.close(descritor)  # fechar solta a trava

    def _ler(self) -> dict[str, Any]:
        dia = self._dia().isoformat()
        try:
            dados = json.loads((self._estado / ARQUIVO).read_text(encoding="utf-8"))
            if (
                isinstance(dados, dict)
                and dados.get("versao") == VERSAO
                and isinstance(dados.get("reservas"), dict)
                and isinstance(dados.get("gasto"), (int, float))
                and math.isfinite(dados["gasto"])
            ):
                if dados.get("dia") != dia:
                    dados["dia"], dados["gasto"] = dia, 0.0  # virou o dia
                return dict(dados)
        except (OSError, ValueError):
            pass
        # Livro novo ou estragado: recomeça do gasto já medido (o lado seguro, nunca zero).
        return {
            "versao": VERSAO,
            "dia": dia,
            "gasto": Medidor(self._estado).gasto_do_dia(self._dia()),
            "reservas": {},
        }

    def _gravar(self, livro: dict[str, Any]) -> None:
        temporario = self._estado / f".{ARQUIVO}.{uuid.uuid4().hex}"
        descritor = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descritor, "w", encoding="utf-8") as saida:
            saida.write(json.dumps(livro, sort_keys=True))
            saida.flush()
            os.fsync(saida.fileno())
        os.replace(temporario, self._estado / ARQUIVO)

    def _recuperar(self, livro: dict[str, Any]) -> None:
        agora = self._agora()
        for identificador, reserva in list(livro["reservas"].items()):
            try:
                morta = reserva["expira"] < agora or not self._vivo(int(reserva["pid"]))
                valor = float(reserva["valor"])
            except (KeyError, TypeError, ValueError):
                morta, valor = True, 0.0
            if morta:
                livro["gasto"] += valor  # interrompida: assume que foi tudo gasto
                del livro["reservas"][identificador]

    @staticmethod
    def _disponivel(livro: dict[str, Any], teto: float) -> float:
        reservado = sum(float(r["valor"]) for r in livro["reservas"].values())
        return teto - float(livro["gasto"]) - reservado

    # -- API ----------------------------------------------------------------------------------

    def disponivel(self, teto_dia: float) -> float:
        """O que ainda cabe hoje: teto menos o gasto e as reservas em andamento."""
        with self._travado() as livro:
            return self._disponivel(livro, teto_dia)

    def reservar(
        self,
        teto_dia: float,
        calcular: Callable[[float], float],
        validade: float,
    ) -> Reserva:
        """Reserva o que `calcular(disponivel)` pedir (ou levanta, e nada é reservado)."""
        with self._travado() as livro:
            valor = calcular(self._disponivel(livro, teto_dia))
            identificador = uuid.uuid4().hex
            livro["reservas"][identificador] = {
                "valor": valor,
                "pid": self._pid(),
                "expira": self._agora() + validade,
            }
            return Reserva(identificador, valor)

    def liquidar(self, reserva: Reserva, custo: float) -> None:
        """Troca a reserva pelo custo real (ou estimado): o gasto sobe, a reserva sai."""
        with self._travado() as livro:
            if livro["reservas"].pop(reserva.id, None) is None:
                return  # já recuperada como interrompida: o valor já está no gasto
            livro["gasto"] += custo

    def registrar_gasto(self, usd: float) -> None:
        with self._travado() as livro:
            livro["gasto"] += usd

    def gasto_do_dia(self) -> float:
        with self._travado() as livro:
            return float(livro["gasto"])
