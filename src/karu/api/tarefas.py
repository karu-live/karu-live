"""Rota do painel de tarefas."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from fastapi import APIRouter, HTTPException

from karu.membros import ErroMembros
from karu.tarefas import AmbienteInexistente, Painel, coletar, painel


def criar_rotas_tarefas(cofre: Path) -> APIRouter:
    roteador = APIRouter()

    @roteador.get("/api/v1/tarefas/painel", response_model=Painel)
    def obter_painel(ambiente: str | None = None, data: str | None = None) -> Painel:
        try:
            if data is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data):
                raise ValueError("Data inválida.")
            referencia = date.today() if data is None else date.fromisoformat(data)
        except ValueError as erro:
            raise HTTPException(status_code=400, detail="Data inválida: use AAAA-MM-DD.") from erro
        try:
            return painel(coletar(cofre, ambiente), referencia)
        except AmbienteInexistente as erro:
            raise HTTPException(status_code=404, detail="Ambiente não encontrado.") from erro
        except (ErroMembros, OSError) as erro:
            raise HTTPException(
                status_code=500, detail="Configuração do cofre indisponível."
            ) from erro

    return roteador
