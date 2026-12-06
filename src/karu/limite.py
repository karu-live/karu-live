"""Limite de tentativas de entrada, em memória: por pessoa e por IP.

Cada chave aguenta `maximo` erros por `janela` segundos. No erro seguinte, bloqueia por uma espera
que dobra a cada bloqueio (30 s, 60 s, 120 s... até 15 min). Enquanto bloqueada, a chave recusa
tudo, inclusive a senha certa, sem gastar hash. Há teto de chaves para o mapa não crescer sem fim.
"""

from __future__ import annotations

import time
from collections import OrderedDict, deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import RLock

ESPERA_BASE = 30.0
ESPERA_MAXIMA = 900.0
ESQUECER_APOS = 3600.0
MAX_CHAVES = 10_000


@dataclass
class _Chave:
    erros: deque[float] = field(default_factory=deque)
    pedidos: deque[float] = field(default_factory=deque)
    bloqueado_ate: float = 0.0
    bloqueios: int = 0
    visto: float = 0.0
    em_andamento: int = 0


@dataclass
class Reserva:
    nomes: tuple[str, ...]
    encerrada: bool = False


class TentativaBloqueada(Exception):
    def __init__(self, espera: float) -> None:
        self.espera = espera


class _MapaChaves:
    def __init__(
        self,
        *,
        agora: Callable[[], float],
    ) -> None:
        self._trava = RLock()
        self._agora = agora
        self._chaves: OrderedDict[str, _Chave] = OrderedDict()

    def _chave(self, nome: str, *, criar: bool) -> _Chave | None:
        agora = self._agora()
        chave = self._chaves.get(nome)
        if (
            chave is not None
            and not chave.em_andamento
            and agora - chave.visto > ESQUECER_APOS
            and chave.bloqueado_ate < agora
        ):
            del self._chaves[nome]
            chave = None
        if chave is None:
            if not criar:
                return None
            while len(self._chaves) >= MAX_CHAVES:
                # Reservas vivas nunca podem desaparecer por expiração ou pelo teto.
                vitima = next((n for n, c in self._chaves.items() if not c.em_andamento), None)
                if vitima is None:
                    return None
                del self._chaves[vitima]
            chave = _Chave()
            self._chaves[nome] = chave
        self._chaves.move_to_end(nome)
        chave.visto = agora
        return chave


class LimiteTentativas(_MapaChaves):
    def __init__(
        self,
        *,
        maximo: int = 5,
        janela: float = 60.0,
        agora: Callable[[], float] = time.time,
    ) -> None:
        super().__init__(agora=agora)
        self._maximo = maximo
        self._janela = janela

    def espera(self, *nomes: str) -> float:
        """Segundos até alguma das chaves poder tentar de novo (0 = livre)."""
        with self._trava:
            agora = self._agora()
            maior = 0.0
            for nome in nomes:
                chave = self._chave(nome, criar=False)
                if chave is not None:
                    maior = max(maior, chave.bloqueado_ate - agora)
            return maior

    def erro(self, *nomes: str) -> None:
        with self._trava:
            agora = self._agora()
            for nome in nomes:
                chave = self._chave(nome, criar=True)
                if chave is None:
                    continue
                while chave.erros and agora - chave.erros[0] > self._janela:
                    chave.erros.popleft()
                chave.erros.append(agora)
                if len(chave.erros) >= self._maximo:
                    chave.bloqueios += 1
                    chave.bloqueado_ate = agora + min(
                        ESPERA_BASE * 2 ** (chave.bloqueios - 1), ESPERA_MAXIMA
                    )
                    chave.erros.clear()

    def acerto(self, *nomes: str) -> None:
        """Zera a contagem de erros e os bloqueios já cumpridos das chaves de pessoa."""
        with self._trava:
            for nome in nomes:
                chave = self._chave(nome, criar=False)
                if chave is not None and chave.bloqueado_ate <= self._agora():
                    chave.erros.clear()
                    chave.bloqueios = 0

    def reservar(self, *nomes: str) -> Reserva:
        """Consulta e ocupa todas as chaves atomicamente, antes de executar o hash."""
        with self._trava:
            nomes = tuple(dict.fromkeys(nomes))
            agora = self._agora()
            espera = self.espera(*nomes)
            if espera > 0:
                raise TentativaBloqueada(espera)
            ocupadas: list[_Chave] = []
            try:
                for nome in nomes:
                    chave = self._chave(nome, criar=True)
                    if chave is None:
                        raise TentativaBloqueada(ESPERA_BASE)
                    while chave.erros and agora - chave.erros[0] > self._janela:
                        chave.erros.popleft()
                    if len(chave.erros) + chave.em_andamento >= self._maximo:
                        raise TentativaBloqueada(ESPERA_BASE)
                    chave.em_andamento += 1
                    ocupadas.append(chave)
            except BaseException:
                for chave in ocupadas:
                    chave.em_andamento -= 1
                raise
            return Reserva(nomes)

    def finalizar(self, reserva: Reserva, *, erro: bool, acerto: str | None = None) -> None:
        """Troca a reserva por erro ou a libera, inclusive em falhas inesperadas."""
        with self._trava:
            if reserva.encerrada:
                return
            for nome in reserva.nomes:
                self._chaves[nome].em_andamento -= 1
            reserva.encerrada = True
            if erro:
                self.erro(*reserva.nomes)
            elif acerto is not None:
                self.acerto(acerto)


PEDIDOS_POR_MINUTO = 30


class LimitePedidos(_MapaChaves):
    """Uma operação ativa por pessoa e uma janela deslizante de admissões."""

    def __init__(
        self, maximo: int = PEDIDOS_POR_MINUTO, *, agora: Callable[[], float] = time.monotonic
    ) -> None:
        if maximo < 1:
            raise ValueError("O limite de pedidos por minuto precisa ser positivo.")
        super().__init__(agora=agora)
        self._maximo = maximo

    @contextmanager
    def ocupar(self, pessoa: str) -> Iterator[None]:
        with self._trava:
            chave = self._chave(pessoa, criar=True)
            if chave is None:
                raise TentativaBloqueada(1)
            agora = self._agora()
            while chave.pedidos and agora - chave.pedidos[0] >= 60:
                chave.pedidos.popleft()
            espera = 60 - (agora - chave.pedidos[0]) if len(chave.pedidos) >= self._maximo else 0
            if espera or chave.em_andamento:
                raise TentativaBloqueada(max(espera, 1))
            chave.pedidos.append(agora)
            chave.em_andamento = 1
        try:
            yield
        finally:
            with self._trava:
                chave.em_andamento = 0
