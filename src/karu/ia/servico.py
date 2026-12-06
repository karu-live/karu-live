"""Junta as peças de uma resposta: pessoa, busca, ferramentas, teto, laço e medição."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

from karu.busca import Busca
from karu.ia.custo import PRECO_DESCONHECIDO, Controle, Preco, ProvedorGuardado, Tetos
from karu.ia.ferramentas import Ferramentas
from karu.ia.laco import MAX_RODADAS_PADRAO, Resposta, responder
from karu.ia.medicao import Medida, Medidor
from karu.ia.orcamento import Orcamento
from karu.ia.provedor import MODELO_PADRAO, Mensagem, Provedor
from karu.membros import ErroMembros, Pessoa, ler_pessoas
from karu.sessoes import validar_estado


def achar_pessoa(cofre: Path, pessoa_id: str) -> Pessoa:
    for pessoa in ler_pessoas(cofre):
        if pessoa.id == pessoa_id:
            return pessoa
    raise ErroMembros(f"não há pessoa com id {pessoa_id!r}.")


def perguntar(
    cofre: Path,
    estado: Path,
    pessoa_id: str,
    pergunta: str,
    provedor: Provedor,
    *,
    modelo: str = MODELO_PADRAO,
    tetos: Tetos | None = None,
    precos: dict[str, Preco] | None = None,
    agora: Callable[[], datetime] = datetime.now,
    historico: Sequence[Mensagem] = (),
    max_rodadas: int = MAX_RODADAS_PADRAO,
    relogio: Callable[[], float] = time.monotonic,
) -> tuple[Resposta, Medida]:
    """Responde a uma pergunta da pessoa e grava a medição (sem o texto)."""
    pessoa = achar_pessoa(cofre, pessoa_id)
    pasta = validar_estado(estado, cofre)
    medidor = Medidor(pasta)
    preco = (precos or {}).get(modelo, PRECO_DESCONHECIDO)
    controle = Controle(
        tetos or Tetos.do_ambiente(),
        preco,
        Orcamento(pasta, lambda: agora().date()),
        relogio=relogio,
    )
    guardado = ProvedorGuardado(provedor, controle)
    ferramentas = Ferramentas(cofre, pasta, pessoa, Busca(cofre, pasta), agora)
    resposta = responder(
        pergunta=pergunta,
        pessoa=pessoa,
        agora=agora,
        provedor=guardado,
        ferramentas=ferramentas,
        historico=historico,
        max_rodadas=max_rodadas,
        relogio=relogio,
    )
    medida = Medida(
        dia=agora().date().isoformat(),
        modelo=modelo,
        tempo_total=round(controle.segundos, 3),
        tempo_primeiro_token=(
            None
            if resposta.tempo_primeiro_token is None
            else round(resposta.tempo_primeiro_token, 3)
        ),
        entrada=controle.entrada,
        saida=controle.saida,
        cache=controle.cache,
        custo_usd=round(controle.custo, 8),
        rodadas=resposta.rodadas,
        ferramentas=len(resposta.ferramentas),
        parada=resposta.parada,
    )
    medidor.registrar(medida)
    return resposta, medida
