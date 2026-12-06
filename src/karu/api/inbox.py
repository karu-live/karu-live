"""Triagem manual das capturas, com sessão e aprovação posterior das propostas."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from karu.curador_inbox import CuradorInbox, listar_capturas, registrar_falha_curadoria
from karu.escrita import Escritor
from karu.ia.conversa import ConfigIA
from karu.nucleo.cofre import Conflito, ReciboInexistente


class PedidoCura(BaseModel):
    caminho: str | None = Field(default=None, pattern=r"^inbox/[^/]+\.md$")


class PedidoRefinar(BaseModel):
    proposta: str = Field(pattern=r"^[0-9a-f]{32}$")
    instrucao: str = Field(min_length=3, max_length=1500)
    historico: list[str] = Field(default_factory=list, max_length=6)


class PedidoDescartar(BaseModel):
    caminho: str = Field(pattern=r"^inbox/[^/]+\.md$")


class PedidoEditar(BaseModel):
    caminho: str = Field(pattern=r"^inbox/[^/]+\.md$")
    texto: str = Field(max_length=1_000_000)
    versao: str = Field(pattern=r"^[0-9a-f]{64}$")


def criar_rotas_inbox(cofre: Path, estado: Path, ia: ConfigIA | None) -> APIRouter:
    rotas = APIRouter(prefix="/api/v1/inbox")
    curador = CuradorInbox(cofre, estado, ia) if ia is not None else None

    @rotas.get("/itens")
    def itens() -> JSONResponse:
        try:
            capturas = listar_capturas(cofre, estado)
        except Exception as erro:
            registrar_falha_curadoria(erro)
            return JSONResponse({"detail": "Não consegui listar a inbox."}, status_code=500)
        return JSONResponse({"total": len(capturas), "itens": capturas})

    @rotas.post("/curar")
    def curar(pedido: PedidoCura) -> JSONResponse:
        if curador is None:
            return JSONResponse({"detail": "A IA não está configurada."}, status_code=503)
        try:
            resultado = curador.rodada(pedido.caminho)
        except Exception as erro:
            registrar_falha_curadoria(erro)
            return JSONResponse({"detail": "Não consegui organizar a inbox."}, status_code=500)
        if resultado.ocupado:
            return JSONResponse({"detail": "A inbox já está sendo organizada."}, status_code=409)
        return JSONResponse(
            {
                "itens_processados": resultado.itens_processados,
                "propostas_criadas": resultado.propostas_criadas,
                "tokens_total": resultado.tokens_total,
                "propostas": list(resultado.propostas),
                "falhas": list(resultado.falhas),
                "arquivadas": list(resultado.arquivadas),
            }
        )

    @rotas.post("/refinar")
    def refinar(pedido: PedidoRefinar, request: Request) -> JSONResponse:
        if curador is None:
            return JSONResponse({"detail": "A IA não está configurada."}, status_code=503)
        nucleo = Escritor(cofre, estado).nucleo()
        evento = next((e for e in nucleo.recibos() if e.get("id") == pedido.proposta), None)
        origem = str(evento.get("origem_inbox", "")) if evento else ""
        if (
            evento is None
            or evento.get("tipo") != "proposta"
            or not origem
            or evento.get("pediu_por") != request.state.pessoa.id
        ):
            return JSONResponse({"detail": "Proposta não encontrada."}, status_code=404)
        anterior = f"destino: {evento.get('caminho')}; tipo: {evento.get('classe_inbox')}"
        try:
            nucleo.recusar(pedido.proposta, por=request.state.pessoa.id)
            resultado = curador.refinar(origem, pedido.instrucao, pedido.historico, anterior)
        except (Conflito, ReciboInexistente):
            return JSONResponse({"detail": "A proposta já foi decidida."}, status_code=409)
        except Exception as erro:
            registrar_falha_curadoria(erro)
            return JSONResponse({"detail": "Não consegui refazer a proposta."}, status_code=500)
        if resultado.ocupado:
            return JSONResponse({"detail": "A inbox já está sendo organizada."}, status_code=409)
        return JSONResponse(
            {
                "propostas_criadas": resultado.propostas_criadas,
                "propostas": list(resultado.propostas),
                "falhas": list(resultado.falhas),
            }
        )

    @rotas.post("/descartar")
    def descartar(pedido: PedidoDescartar, request: Request) -> JSONResponse:
        try:
            destino = (
                Escritor(cofre, estado)
                .nucleo()
                .descartar_inbox(pedido.caminho, request.state.pessoa.id)
            )
        except Conflito:
            return JSONResponse({"detail": "A captura tem propostas pendentes."}, status_code=409)
        except (FileNotFoundError, ValueError):
            return JSONResponse({"detail": "Captura não encontrada."}, status_code=404)
        except Exception as erro:
            registrar_falha_curadoria(erro)
            return JSONResponse({"detail": "Não consegui descartar a captura."}, status_code=500)
        return JSONResponse({"arquivado": destino})

    @rotas.put("/item")
    def editar(pedido: PedidoEditar, request: Request) -> JSONResponse:
        try:
            versao = (
                Escritor(cofre, estado)
                .nucleo()
                .editar_inbox(pedido.caminho, pedido.texto, pedido.versao, request.state.pessoa.id)
            )
        except Conflito:
            return JSONResponse({"detail": "A captura mudou. Reabra para editar."}, status_code=409)
        except (FileNotFoundError, ValueError):
            return JSONResponse({"detail": "Captura não editável."}, status_code=400)
        except Exception as erro:
            registrar_falha_curadoria(erro)
            return JSONResponse({"detail": "Não consegui editar a captura."}, status_code=500)
        return JSONResponse({"versao": versao})

    return rotas
