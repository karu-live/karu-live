"""Rotas dos convites gerados por outra pessoa: gerar e dar o aviso por visto."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from karu import convites
from karu.autenticacao import Autenticador, EntradaRecusada, ExcessoDeTentativas
from karu.credenciais import ErroCredenciais, PessoaSemSenha
from karu.membros import ErroMembros, ler_pessoas

TAMANHO_MAX_ID = 64


class ConvitePedido(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pessoa: str = Field(max_length=TAMANHO_MAX_ID)
    senha_atual: SecretStr


class VistoPedido(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=TAMANHO_MAX_ID)


class ConviteResposta(BaseModel):
    codigo: str
    expira: str


def criar_rotas_convites(cofre: Path, autenticador: Autenticador) -> APIRouter:
    rotas = APIRouter(prefix="/api/v1/sessao/convites")

    @rotas.post("", response_model=ConviteResposta)
    def gerar(pedido: ConvitePedido, request: Request) -> JSONResponse:
        quem = request.state.pessoa
        if pedido.pessoa == quem.id:
            return JSONResponse(
                {"detail": "Para a sua própria senha, use o caminho de trocar a senha."},
                status_code=400,
            )
        try:
            alvo = next((p for p in ler_pessoas(cofre) if p.id == pedido.pessoa), None)
        except (ErroMembros, OSError):
            return JSONResponse({"detail": "Configuração do cofre indisponível."}, status_code=500)
        if alvo is None:
            return JSONResponse({"detail": "Pessoa não encontrada."}, status_code=404)
        ip = request.client.host if request.client else "desconhecido"
        try:
            autenticador.reautenticar(quem, pedido.senha_atual.get_secret_value(), ip=ip)
        except EntradaRecusada as erro:
            return JSONResponse({"detail": erro.mensagem}, status_code=401)
        except ExcessoDeTentativas as erro:
            return JSONResponse(
                {"detail": "Muitas tentativas. Tente de novo em instantes."},
                status_code=429,
                headers={"Retry-After": str(erro.espera)},
            )
        try:
            codigo, expira = convites.gerar(cofre, quem.id, alvo.id)
        except PessoaSemSenha:
            return JSONResponse(
                {"detail": "Essa pessoa ainda não entrou: o convite dela vem do terminal."},
                status_code=409,
            )
        except convites.RegistroCheio as erro:
            return JSONResponse({"detail": str(erro)}, status_code=409)
        except (ErroCredenciais, ErroMembros, OSError):
            return JSONResponse({"detail": "Não foi possível gerar o convite."}, status_code=500)
        return JSONResponse({"codigo": codigo, "expira": expira.strftime("%Y-%m-%dT%H:%M:%SZ")})

    @rotas.post("/visto")
    def visto(pedido: VistoPedido, request: Request) -> JSONResponse:
        try:
            convites.marcar_visto(cofre, request.state.pessoa.id, pedido.id)
        except (ErroCredenciais, ErroMembros, OSError):
            return JSONResponse({"detail": "Não foi possível registrar."}, status_code=500)
        return JSONResponse({"ok": True})

    return rotas
