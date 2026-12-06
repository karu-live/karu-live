"""Rotas do vínculo com o Telegram: gerar o código, ver se está vinculada e desvincular."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from karu.membros import ErroMembros
from karu.telegram import vinculos


class CodigoVinculo(BaseModel):
    codigo: str
    expira: str


class EstadoVinculo(BaseModel):
    vinculado: bool


def _indisponivel() -> JSONResponse:
    return JSONResponse({"detail": "Vínculo indisponível."}, status_code=500)


def criar_rotas_telegram(cofre: Path) -> APIRouter:
    roteador = APIRouter(prefix="/api/v1/telegram/vinculo")

    @roteador.post("", response_model=CodigoVinculo)
    def gerar(request: Request) -> JSONResponse:
        try:
            codigo, expira = vinculos.gerar_codigo(cofre, request.state.pessoa.id)
        except (vinculos.ErroVinculo, ErroMembros, OSError):
            return _indisponivel()
        return JSONResponse({"codigo": codigo, "expira": expira.strftime("%Y-%m-%dT%H:%M:%SZ")})

    @roteador.get("", response_model=EstadoVinculo)
    def ver(request: Request) -> JSONResponse:
        try:
            vinculada = vinculos.esta_vinculada(cofre, request.state.pessoa.id)
        except (vinculos.ErroVinculo, ErroMembros, OSError):
            return _indisponivel()
        return JSONResponse({"vinculado": vinculada})

    @roteador.delete("")
    def desfazer(request: Request) -> JSONResponse:
        try:
            vinculos.desvincular_pessoa(cofre, request.state.pessoa.id)
        except (vinculos.ErroVinculo, ErroMembros, OSError):
            return _indisponivel()
        return JSONResponse({"ok": True})

    return roteador
