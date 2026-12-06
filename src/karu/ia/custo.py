"""O teto de custo central: **toda** chamada paga ao modelo passa por aqui.

- Um teto por resposta (dólares e segundos) e um teto diário por instalação; os três são
  configuráveis. Como na v1, 20% do teto da resposta ficam reservados para a síntese final.
- `ProvedorGuardado` envolve o provedor e **admite cada chamada**: reserva no livro compartilhado
  (`orcamento.py`) o pior caso (entrada + esquemas + saída máxima) e **impõe** `max_tokens` ao
  provedor, nunca maior que o saldo da resposta e do dia. No fim (também em erro e cancelamento)
  liquida o custo real, ou uma estimativa conservadora se o uso não chegou, sem duplicar o que o
  provedor informou. O laço só enxerga o provedor guardado: não há caminho pago fora dele.
- Preço por modelo numa tabela configurável (JSON). Modelo fora da tabela usa um preço
  conservador (alto), para o teto não ser burlado por um nome desconhecido.
"""

from __future__ import annotations

import json
import math
import os
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from karu.ia.orcamento import Orcamento, Reserva
from karu.ia.provedor import (
    ChamadaFerramenta,
    Evento,
    Mensagem,
    Parcial,
    Provedor,
    Texto,
    Uso,
    UsoInformado,
)

FRACAO_RESERVADA = 0.20
MIN_TOKENS_SINTESE = 200
MAX_TOKENS_SINTESE = 8192
MAX_TOKENS_CHAMADA = 4096
RESERVA_FOLGA_SEGUNDOS = 60.0


@dataclass(frozen=True)
class Preco:
    """Dólares por 1 milhão de tokens."""

    entrada: float
    saida: float
    cache: float


PRECOS_PADRAO: dict[str, Preco] = {
    "deepseek/deepseek-v4.1-flash": Preco(entrada=0.045, saida=0.50, cache=0.045),
}
PRECO_DESCONHECIDO = Preco(entrada=3.0, saida=15.0, cache=3.0)


class ErroPrecos(ValueError):
    """A tabela de preços configurada não é válida."""


def carregar_precos(arquivo: Path | None) -> dict[str, Preco]:
    """A tabela padrão, com as entradas do arquivo JSON (`{modelo: {entrada, saida, cache}}`)."""
    tabela = dict(PRECOS_PADRAO)
    if arquivo is None:
        return tabela
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        raise ErroPrecos("não consegui ler a tabela de preços.") from erro
    if not isinstance(dados, dict):
        raise ErroPrecos("a tabela de preços precisa ser um objeto JSON.")
    for modelo, item in dados.items():
        try:
            preco = Preco(float(item["entrada"]), float(item["saida"]), float(item["cache"]))
        except (KeyError, TypeError, ValueError) as erro:
            raise ErroPrecos(f"preço inválido para {modelo!r}.") from erro
        if not all(math.isfinite(v) and v >= 0 for v in (preco.entrada, preco.saida, preco.cache)):
            raise ErroPrecos(f"preço inválido para {modelo!r}.")
        tabela[str(modelo)] = preco
    return tabela


@dataclass(frozen=True)
class Tetos:
    usd_resposta: float = 0.15
    segundos: float = 90.0
    usd_dia: float = 2.0

    @classmethod
    def do_ambiente(cls, ambiente: Mapping[str, str] | None = None) -> Tetos:
        env = os.environ if ambiente is None else ambiente

        def valor(nome: str, padrao: float) -> float:
            try:
                v = float(env.get(nome, padrao))
            except (TypeError, ValueError):
                return padrao
            return v if math.isfinite(v) and v >= 0 else padrao

        return cls(
            valor("KARU_IA_TETO_USD", cls.usd_resposta),
            valor("KARU_IA_TETO_SEGUNDOS", cls.segundos),
            valor("KARU_IA_TETO_DIA_USD", cls.usd_dia),
        )


class Cancelada(Exception):
    """A pessoa saiu: nenhuma chamada paga nem ação nova começa; a que já corria é liquidada."""


class TetoEstourado(Exception):
    """Um teto foi atingido: a chamada paga **não** é feita. `motivo`: usd, segundos ou dia."""

    def __init__(self, motivo: str) -> None:
        super().__init__(motivo)
        self.motivo = motivo


def custo_do_uso(uso: Uso, preco: Preco) -> float:
    novos = max(0, uso.entrada - uso.cache)
    return (novos * preco.entrada + uso.cache * preco.cache + uso.saida * preco.saida) / 1_000_000


def estimar_tokens(mensagens: Sequence[Mensagem]) -> int:
    """Estimativa para decidir contexto (caracteres / 4)."""
    return len(json.dumps(list(mensagens), ensure_ascii=False, default=str)) // 4


def estimar_tokens_cobranca(carga: object) -> int:
    """Estimativa **conservadora** para o orçamento: um token a cada 3 caracteres, para cima."""
    return len(json.dumps(carga, ensure_ascii=False, default=str)) // 3 + 1


class Controle:
    """O orçamento de **uma** resposta, dentro do teto diário compartilhado da instalação."""

    def __init__(
        self,
        tetos: Tetos,
        preco: Preco,
        orcamento: Orcamento,
        *,
        relogio: Callable[[], float] = time.monotonic,
        cancelado: Callable[[], bool] | None = None,
    ) -> None:
        self.tetos = tetos
        self.preco = preco
        self.orcamento = orcamento
        self._cancelado = cancelado
        self._relogio = relogio
        self._inicio = relogio()
        self.entrada = 0
        self.saida = 0
        self.cache = 0
        self.chamadas = 0

    @property
    def custo(self) -> float:
        return custo_do_uso(Uso(self.entrada, self.saida, self.cache), self.preco)

    @property
    def segundos(self) -> float:
        return max(0.0, self._relogio() - self._inicio)

    def verificar_cancelamento(self) -> None:
        """Ponto de cancelamento: chamado antes de toda chamada paga e de toda ação nova."""
        if self._cancelado is not None and self._cancelado():
            raise Cancelada()

    def registrar(self, uso: Uso) -> None:
        self.entrada += uso.entrada
        self.saida += uso.saida
        self.cache += uso.cache

    def motivo_duro(self) -> str | None:
        """Teto estourado: nenhuma chamada paga pode acontecer."""
        if self.orcamento.disponivel(self.tetos.usd_dia) <= 0:
            return "dia"
        if self.custo >= self.tetos.usd_resposta:
            return "usd"
        if self.segundos >= self.tetos.segundos:
            return "segundos"
        return None

    def motivo_parada(self) -> str | None:
        """Hora de parar as rodadas e sintetizar: 20% do teto da resposta ficam de reserva."""
        duro = self.motivo_duro()
        if duro:
            return duro
        if self.custo >= self.tetos.usd_resposta * (1 - FRACAO_RESERVADA):
            return "usd"
        if self.segundos >= self.tetos.segundos * (1 - FRACAO_RESERVADA):
            return "segundos"
        return None

    def restante_segundos(self) -> float:
        return max(0.0, self.tetos.segundos - self.segundos)

    def admitir(self, entrada_estimada: int, pedido: int | None) -> tuple[Reserva, int]:
        """Admite **uma** chamada: reserva o pior caso e devolve a saída máxima a impor.

        O pior caso é a entrada estimada (mensagens + esquemas) mais a saída máxima efetiva, que é
        o menor entre o pedido do chamador, o teto de saída e o que ainda cabe na resposta e no
        dia. Sem saldo para o mínimo, `TetoEstourado` (e nada é reservado)."""
        impor = 0

        def calcular(disponivel_dia: float) -> float:
            nonlocal impor
            na_resposta = self.tetos.usd_resposta - self.custo
            saldo = min(na_resposta, disponivel_dia)
            motivo = "usd" if na_resposta <= disponivel_dia else "dia"
            custo_entrada = entrada_estimada * self.preco.entrada / 1_000_000
            minimo = min(pedido or MIN_TOKENS_SINTESE, MIN_TOKENS_SINTESE)
            if saldo <= custo_entrada:
                raise TetoEstourado(motivo)
            teto_saida = min(pedido or MAX_TOKENS_CHAMADA, MAX_TOKENS_SINTESE)
            if self.preco.saida > 0:
                cabe = int((saldo - custo_entrada) * 1_000_000 / self.preco.saida + 1e-6)
                if cabe < minimo:
                    raise TetoEstourado(motivo)
                teto_saida = min(teto_saida, cabe)
            impor = teto_saida
            return custo_entrada + teto_saida * self.preco.saida / 1_000_000

        validade = self.restante_segundos() + RESERVA_FOLGA_SEGUNDOS
        reserva = self.orcamento.reservar(self.tetos.usd_dia, calcular, validade)
        return reserva, impor


class ProvedorGuardado:
    """O único caminho pago: reserva antes, liquida depois (também em erro e cancelamento)."""

    def __init__(self, provedor: Provedor, controle: Controle) -> None:
        self._provedor = provedor
        self.controle = controle

    def conversar(
        self,
        mensagens: Sequence[Mensagem],
        ferramentas: Sequence[Mapping[str, Any]],
        *,
        escolha: str = "auto",
        max_tokens: int | None = None,
        tempo_limite: float = 60.0,
    ) -> Iterator[Evento]:
        controle = self.controle
        controle.verificar_cancelamento()  # a pessoa saiu: a chamada nem começa
        motivo = controle.motivo_duro()
        if motivo:
            raise TetoEstourado(motivo)
        entrada = estimar_tokens_cobranca([list(mensagens), list(ferramentas)])
        reserva, maximo = controle.admitir(entrada, max_tokens)
        controle.chamadas += 1
        limite = min(tempo_limite, max(1.0, controle.restante_segundos()))
        informado: Uso | None = None
        texto = 0  # caracteres de texto
        parciais = 0  # caracteres de ferramenta, à medida que o modelo gera
        completas = 0  # os mesmos, quando a chamada chega inteira (não somar duas vezes)
        try:
            for evento in self._provedor.conversar(
                mensagens,
                ferramentas,
                escolha=escolha,
                max_tokens=maximo,  # sempre imposto, nunca maior que o saldo
                tempo_limite=limite,
            ):
                if isinstance(evento, UsoInformado):
                    informado = evento.uso
                elif isinstance(evento, Texto):
                    texto += len(evento.delta)
                elif isinstance(evento, Parcial):
                    parciais += evento.caracteres
                elif isinstance(evento, ChamadaFerramenta):
                    completas += len(evento.argumentos) + len(evento.nome)
                yield evento
        finally:
            # Erro, cancelamento ou fim sem uso: liquida uma estimativa conservadora (entrada +
            # esquemas + o que já saiu). Com uso informado, vale só ele (sem duplicar).
            gerado = texto + max(parciais, completas)
            uso = informado or Uso(entrada, gerado // 3 + 1, 0)
            custo = custo_do_uso(uso, controle.preco)
            controle.registrar(uso)
            controle.orcamento.liquidar(reserva, custo)
