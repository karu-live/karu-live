"""Adição rápida e marcação de tarefas do Portal pela porta de escrita."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from karu.api.escrita import VERSAO, _Pedido, reindexar, resposta_gravada, traduzir
from karu.busca import Busca
from karu.escrita import Escritor
from karu.telegram.datas import DataAmbigua


class AdicionarPedido(_Pedido):
    texto: str = Field(min_length=1, max_length=1000)
    ambiente: str | None = Field(default=None, min_length=1, max_length=64)


class MarcarPedido(_Pedido):
    caminho: str = Field(min_length=1, max_length=512)
    linha: int = Field(ge=1, le=10_000_000)
    texto: str = Field(min_length=1, max_length=1000)
    versao: str = Field(pattern=VERSAO)
    concluida: bool
    id: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


def criar_rotas_escrita_tarefas(cofre: Path, estado: Path, busca: Busca) -> APIRouter:
    rotas = APIRouter()
    escritor = Escritor(cofre, estado)

    @rotas.post("/api/v1/tarefas/adicionar")
    def adicionar(pedido: AdicionarPedido, request: Request) -> JSONResponse:
        try:
            gravadas = escritor.anotar_tarefas(request.state.pessoa, pedido.texto, pedido.ambiente)
        except DataAmbigua:
            return JSONResponse(
                {"detail": "Indique uma só data para a tarefa.", "codigo": "data_ambigua"},
                status_code=400,
            )
        except Exception as erro:
            return traduzir(erro)
        reindexar(busca)
        primeira = gravadas[0]
        return JSONResponse(
            {
                "caminho": primeira.caminho,
                "versao": primeira.versao,
                "recibo": primeira.recibo,
                "alterou": any(g.recibo is not None for g in gravadas),
                "itens": [
                    {
                        "caminho": g.caminho,
                        "versao": g.versao,
                        "recibo": g.recibo,
                        "texto": g.texto,
                    }
                    for g in gravadas
                ],
            },
            status_code=201,
        )

    @rotas.get("/api/v1/tarefas/destinos")
    def destinos(request: Request) -> JSONResponse:
        return JSONResponse({"destinos": escritor.destinos_tarefa(request.state.pessoa)})

    @rotas.post("/api/v1/tarefas/marcar")
    def marcar(pedido: MarcarPedido, request: Request) -> JSONResponse:
        try:
            gravada = escritor.marcar(
                request.state.pessoa,
                pedido.caminho,
                linha=pedido.linha,
                texto=pedido.texto,
                versao=pedido.versao,
                concluida=pedido.concluida,
                id_tarefa=pedido.id,
            )
        except Exception as erro:
            return traduzir(erro)
        reindexar(busca)
        return resposta_gravada(gravada)

    return rotas
