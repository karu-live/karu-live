"""Rotas da busca nas notas e da lista do que entrou por último."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from karu.busca import LIMITE_PADRAO, Busca, ErroBusca
from karu.membros import ErroMembros


class ResultadoBusca(BaseModel):
    caminho: str
    titulo: str
    ambiente: str
    tipo: str
    trecho: str
    pontuacao: float


class BuscaResponse(BaseModel):
    resultados: list[ResultadoBusca]


class RecenteResumo(BaseModel):
    caminho: str
    titulo: str
    ambiente: str
    tipo: str
    criado: str | None
    origem: str | None


class RecentesResponse(BaseModel):
    resultados: list[RecenteResumo]


def _quantidade(limite: str | None) -> int:
    if limite is None:
        return LIMITE_PADRAO
    if not limite.isascii() or not limite.isdigit():
        raise HTTPException(status_code=400, detail="O limite precisa ser um número.")
    return int(limite)


def criar_rotas_busca(busca: Busca) -> APIRouter:
    roteador = APIRouter()

    @roteador.get("/api/v1/busca", response_model=BuscaResponse)
    def buscar(
        q: str = "",
        ambiente: str | None = None,
        tipo: str | None = None,
        pasta: str | None = None,
        limite: str | None = None,
    ) -> BuscaResponse:
        quantidade = _quantidade(limite)
        try:
            if ambiente is not None and ambiente not in busca.ambientes_validos():
                raise HTTPException(status_code=404, detail="Ambiente não encontrado.")
            achados = busca.buscar(q, ambiente=ambiente, tipo=tipo, pasta=pasta, limite=quantidade)
        except ErroBusca as erro:
            raise HTTPException(status_code=400, detail=str(erro)) from erro
        except (ErroMembros, OSError, sqlite3.Error) as erro:
            raise HTTPException(status_code=500, detail="Busca indisponível.") from erro
        return BuscaResponse(
            resultados=[
                ResultadoBusca(
                    caminho=a.caminho,
                    titulo=a.titulo,
                    ambiente=a.ambiente,
                    tipo=a.tipo,
                    trecho=a.trecho,
                    pontuacao=a.pontuacao,
                )
                for a in achados
            ]
        )

    @roteador.get("/api/v1/recentes", response_model=RecentesResponse)
    def recentes(
        ambiente: str | None = None,
        tipo: str | None = None,
        origem: str | None = None,
        pasta: str | None = None,
        desde: str | None = None,
        limite: str | None = None,
    ) -> RecentesResponse:
        """O que entrou por último, da criação mais nova para a mais antiga."""
        quantidade = _quantidade(limite)
        try:
            if ambiente is not None and ambiente not in busca.ambientes_validos():
                raise HTTPException(status_code=404, detail="Ambiente não encontrado.")
            achados = busca.recentes(
                ambiente=ambiente,
                tipo=tipo,
                origem=origem,
                pasta=pasta,
                desde=desde,
                limite=quantidade,
            )
        except ErroBusca as erro:
            raise HTTPException(status_code=400, detail=str(erro)) from erro
        except (ErroMembros, OSError, sqlite3.Error) as erro:
            raise HTTPException(status_code=500, detail="Lista indisponível.") from erro
        return RecentesResponse(
            resultados=[
                RecenteResumo(
                    caminho=a.caminho,
                    titulo=a.titulo,
                    ambiente=a.ambiente,
                    tipo=a.tipo,
                    criado=a.criado,
                    origem=a.origem,
                )
                for a in achados
            ]
        )

    return roteador
