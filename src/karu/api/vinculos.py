"""Vínculos: diagnóstico, reconciliação direta e enriquecimento por proposta."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from karu.apelidos import Renumeracao
from karu.api.escrita import _Pedido, resposta_gravada, traduzir
from karu.api.protecao import NOME_COOKIE
from karu.ia.conversa import ConfigIA
from karu.ia.custo import TetoEstourado
from karu.ia.provedor import ErroProvedor
from karu.nucleo.cofre import VersaoDesatualizada
from karu.sessoes import hash_token
from karu.vinculos import Vinculos


class Alvo(_Pedido):
    caminho: str


class Apelido(_Pedido):
    caminho: str
    anterior: str
    novo: str


class Par(_Pedido):
    alvo: str
    nota: str


class SugestaoJardinagem(_Pedido):
    id: str = Field(pattern=r"^[0-9a-f]{64}$")


class AceiteJardinagem(_Pedido):
    ids: list[str] = Field(min_length=1)


def _sessao(request: Request) -> str:
    return hash_token(request.cookies[NOME_COOKIE])


def criar_rotas_vinculos(cofre: Path, estado: Path, ia: ConfigIA | None) -> APIRouter:
    rotas = APIRouter(prefix="/api/v1/vinculos")
    servico = Vinculos(cofre, estado, ia)

    @rotas.get("/jardinagem")
    def jardinagem() -> dict[str, object]:
        return servico.jardinagem()

    @rotas.post("/jardinagem")
    def propor_relatorio(request: Request) -> dict[str, str]:
        return {"proposta": servico.propor_relatorio(request.state.pessoa)}

    @rotas.get("/jardinagem/sugestoes")
    def sugestoes(request: Request) -> JSONResponse:
        try:
            return JSONResponse(
                servico.sugestoes_jardinagem(request.state.pessoa, _sessao(request))
            )
        except Exception as erro:
            return traduzir(erro)

    @rotas.post("/jardinagem/aceitar")
    def aceitar_jardinagem(pedido: AceiteJardinagem, request: Request) -> JSONResponse:
        try:
            gravada = servico.aceitar_jardinagem(request.state.pessoa, _sessao(request), pedido.ids)
            return resposta_gravada(gravada)
        except Exception as erro:
            return traduzir(erro)

    @rotas.post("/jardinagem/descartar")
    def descartar_jardinagem(pedido: SugestaoJardinagem, request: Request) -> JSONResponse:
        try:
            servico.descartar_jardinagem(request.state.pessoa, _sessao(request), pedido.id)
            return JSONResponse({"descartado": True})
        except Exception as erro:
            return traduzir(erro)

    @rotas.get("/reconciliacao")
    def reconciliacao() -> dict[str, object]:
        return servico.relatorio_reconciliacao()

    @rotas.post("/reconciliacao/renumerar-apelido")
    def renumerar_apelido(pedido: Apelido, request: Request) -> JSONResponse:
        try:
            ajuste = Renumeracao(pedido.caminho, pedido.anterior, pedido.novo)
            return resposta_gravada(servico.renumerar_apelido(ajuste, request.state.pessoa))
        except Exception as erro:
            return traduzir(erro)

    @rotas.get("/reconciliacao/descartados")
    def descartados() -> dict[str, object]:
        return {"descartados": servico.listar_descartados()}

    @rotas.post("/reconciliacao/adicionar")
    def adicionar(par: Par, request: Request) -> JSONResponse:
        try:
            return JSONResponse(
                servico.adicionar_reconciliacao(par.alvo, request.state.pessoa, par.nota)
            )
        except Exception as erro:
            return traduzir(erro)

    @rotas.post("/reconciliacao/adicionar-todos")
    def adicionar_todos(alvo: Alvo, request: Request) -> JSONResponse:
        try:
            return JSONResponse(servico.adicionar_reconciliacao(alvo.caminho, request.state.pessoa))
        except Exception as erro:
            return traduzir(erro)

    @rotas.post("/reconciliacao/descartar")
    def descartar(par: Par, request: Request) -> dict[str, str]:
        try:
            return servico.descartar(par.alvo, par.nota, request.state.pessoa.id)
        except ValueError as erro:
            raise HTTPException(status_code=400, detail=str(erro)) from erro

    @rotas.post("/reconciliacao/restaurar")
    def restaurar(par: Par) -> dict[str, bool]:
        return {"restaurado": servico.restaurar(par.alvo, par.nota)}

    @rotas.post("/reconciliacao")
    def propor_reconciliacao(par: Par, request: Request) -> dict[str, str]:
        try:
            proposta = servico.propor_reconciliacao(par.alvo, par.nota, request.state.pessoa.id)
        except (ValueError, FileNotFoundError) as erro:
            raise HTTPException(status_code=400, detail=str(erro)) from erro
        return {"proposta": proposta}

    @rotas.post("/enriquecer")
    def enriquecer(alvo: Alvo, request: Request) -> dict[str, object]:
        if ia is None:
            raise HTTPException(status_code=503, detail="A IA não está configurada.")
        try:
            return servico.enriquecer(alvo.caminho, request.state.pessoa.id)
        except TetoEstourado as erro:
            if erro.motivo == "segundos":
                raise HTTPException(status_code=504, detail="A sugestão demorou demais.") from erro
            raise HTTPException(status_code=429, detail="O teto de custo foi atingido.") from erro
        except VersaoDesatualizada as erro:
            raise HTTPException(
                status_code=409, detail="A nota mudou durante a preparação."
            ) from erro
        except ErroProvedor as erro:
            raise HTTPException(status_code=502, detail="O modelo não respondeu.") from erro
        except (ValueError, FileNotFoundError) as erro:
            raise HTTPException(
                status_code=400, detail="Não foi possível enriquecer a nota."
            ) from erro

    return rotas
