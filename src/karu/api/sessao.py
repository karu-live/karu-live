"""Rotas da sessão: entrar, primeiro acesso, sair e "quem sou eu"."""

from __future__ import annotations

from contextlib import suppress

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool

from karu import convites
from karu.api.protecao import NOME_COOKIE
from karu.autenticacao import (
    Autenticador,
    Entrada,
    EntradaRecusada,
    ExcessoDeTentativas,
    SenhaInvalida,
)
from karu.credenciais import ErroCredenciais
from karu.membros import ErroMembros, Pessoa, ler_site
from karu.sessoes import DURACAO_LEMBRAR


class PessoaLogada(BaseModel):
    id: str
    nome: str
    ambiente: str
    site: str | None = Field(default=None, exclude_if=lambda valor: valor is None)


class AvisoConvite(BaseModel):
    id: str
    por: str
    por_nome: str
    em: str
    expira: str


class SessaoAtual(PessoaLogada):
    """Quem sou eu, mais o aviso de convite gerado por outra pessoa (ou `null`)."""

    aviso_convite: AvisoConvite | None = None


class _Pedido(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EntrarPedido(_Pedido):
    pessoa: str = Field(max_length=64)
    senha: SecretStr
    lembrar: StrictBool = False


class PrimeiroAcessoPedido(_Pedido):
    pessoa: str = Field(max_length=64)
    convite: SecretStr
    senha: SecretStr
    lembrar: StrictBool = False


def _logada(pessoa: Pessoa) -> PessoaLogada:
    return PessoaLogada(id=pessoa.id, nome=pessoa.nome, ambiente=pessoa.ambiente)


def _ip(request: Request) -> str:
    return request.client.host if request.client else "desconhecido"


def criar_rotas_sessao(autenticador: Autenticador, *, seguro: bool) -> APIRouter:
    rotas = APIRouter(prefix="/api/v1/sessao")

    def logada(pessoa: Pessoa) -> PessoaLogada:
        dados = _logada(pessoa)
        # O link opcional não impede a entrada.
        with suppress(ErroMembros, OSError):
            dados.site = ler_site(autenticador.cofre)
        return dados

    def com_cookie(entrada: Entrada, lembrar: bool) -> JSONResponse:
        resposta = JSONResponse(logada(entrada.pessoa).model_dump())
        resposta.set_cookie(
            NOME_COOKIE,
            entrada.token,
            max_age=DURACAO_LEMBRAR if lembrar else None,
            path="/",
            httponly=True,
            samesite="strict",
            secure=seguro,
        )
        return resposta

    def limite(erro: ExcessoDeTentativas) -> JSONResponse:
        return JSONResponse(
            {"detail": "Muitas tentativas. Tente de novo em instantes."},
            status_code=429,
            headers={"Retry-After": str(erro.espera)},
        )

    @rotas.get("", response_model=SessaoAtual)
    def quem_sou_eu(request: Request) -> SessaoAtual:
        pessoa = request.state.pessoa
        try:
            aviso = convites.aviso_para(autenticador.cofre, pessoa.id)
        except (ErroCredenciais, ErroMembros, OSError):
            aviso = None  # o aviso é um extra: não derruba "quem sou eu"
        return SessaoAtual(
            **logada(pessoa).model_dump(),
            aviso_convite=None
            if aviso is None
            else AvisoConvite(
                id=aviso.id,
                por=aviso.por,
                por_nome=aviso.por_nome,
                em=aviso.em.strftime("%Y-%m-%dT%H:%M:%SZ"),
                expira=aviso.expira.strftime("%Y-%m-%dT%H:%M:%SZ"),
            ),
        )

    @rotas.post("/entrar", response_model=PessoaLogada)
    def entrar(pedido: EntrarPedido, request: Request) -> Response:
        try:
            entrada = autenticador.entrar(
                pedido.pessoa,
                pedido.senha.get_secret_value(),
                lembrar=pedido.lembrar,
                ip=_ip(request),
            )
        except EntradaRecusada as erro:
            return JSONResponse({"detail": erro.mensagem}, status_code=401)
        except ExcessoDeTentativas as erro:
            return limite(erro)
        return com_cookie(entrada, pedido.lembrar)

    @rotas.post("/primeiro-acesso", response_model=PessoaLogada)
    def primeiro_acesso(pedido: PrimeiroAcessoPedido, request: Request) -> Response:
        try:
            entrada = autenticador.primeiro_acesso(
                pedido.pessoa,
                pedido.convite.get_secret_value(),
                pedido.senha.get_secret_value(),
                lembrar=pedido.lembrar,
                ip=_ip(request),
            )
        except SenhaInvalida as erro:
            return JSONResponse({"detail": str(erro)}, status_code=400)
        except EntradaRecusada as erro:
            return JSONResponse({"detail": erro.mensagem}, status_code=401)
        except ExcessoDeTentativas as erro:
            return limite(erro)
        return com_cookie(entrada, pedido.lembrar)

    @rotas.post("/sair")
    def sair(request: Request) -> Response:
        autenticador.sair(request.cookies.get(NOME_COOKIE, ""))
        resposta = JSONResponse({"ok": True})
        resposta.delete_cookie(
            NOME_COOKIE, path="/", httponly=True, samesite="strict", secure=seguro
        )
        return resposta

    return rotas
