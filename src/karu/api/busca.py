"""Rota da busca nas notas."""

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
        quantidade = LIMITE_PADRAO
        if limite is not None:
            if not limite.isascii() or not limite.isdigit():
                raise HTTPException(status_code=400, detail="O limite precisa ser um número.")
            quantidade = int(limite)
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

    return roteador
