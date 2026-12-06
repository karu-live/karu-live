"""Contrato HTTP do grafo; a proteção de sessão vem de ProtecaoApi."""

import re
from pathlib import Path

from fastapi import APIRouter, HTTPException

from karu.grafo import Grafo, RespostaGrafo
from karu.membros import ErroMembros


def criar_rotas_grafo(cofre: Path, estado: Path) -> APIRouter:
    rotas = APIRouter()
    grafo = Grafo(cofre, estado)

    @rotas.get("/api/v1/grafo", response_model=RespostaGrafo)
    def obter_grafo(
        ambiente: str | None = None, limite: str = "2000", atualizar: str = "0"
    ) -> RespostaGrafo:
        if (
            not re.fullmatch(r"[0-9]{1,4}", limite)
            or not 1 <= int(limite) <= 2000
            or atualizar not in ("0", "1")
        ):
            raise HTTPException(status_code=400, detail="Parâmetros do grafo inválidos.")
        try:
            return grafo.obter(ambiente, int(limite), atualizar == "1")
        except LookupError as erro:
            raise HTTPException(status_code=404, detail="Ambiente não encontrado.") from erro
        except (OSError, ErroMembros) as erro:
            raise HTTPException(status_code=500, detail="Não foi possível ler o grafo.") from erro

    return rotas
