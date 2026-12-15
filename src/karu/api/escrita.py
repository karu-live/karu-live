"""Rotas de escrita de notas e o histórico (recibos, desfazer). A autoria vem só da sessão.

Nenhum corpo aceita `autor`, `quem` ou `como` (`extra="forbid"`): quem escreve é
`request.state.pessoa`. Toda escrita grava um recibo e pede a versão que a pessoa leu.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from karu.busca import Busca
from karu.credenciais import ErroCredenciais
from karu.escrita import (
    AmbienteNegado,
    ErroCaminho,
    Escritor,
    Gravada,
    PastaNova,
    TamanhoExcedido,
)
from karu.membros import ErroMembros
from karu.nucleo.cofre import ArquivoModificado, Conflito, ReciboInexistente, VersaoDesatualizada

VERSAO = r"^[0-9a-f]{64}$"


class _Pedido(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NotaEdicao(_Pedido):
    caminho: str = Field(min_length=1, max_length=512)
    conteudo: str
    versao: str = Field(pattern=VERSAO)


class NotaArquivar(_Pedido):
    caminho: str = Field(min_length=1, max_length=512)
    versao: str = Field(pattern=VERSAO)


class NotaStatus(_Pedido):
    caminho: str = Field(min_length=1, max_length=512)
    versao: str = Field(pattern=VERSAO)
    status: Literal["ativo", "inativo"]


class NotaNova(_Pedido):
    ambiente: str = Field(min_length=1, max_length=64)
    pasta: PastaNova
    titulo: str | None = Field(default=None, min_length=1, max_length=400)
    corpo: str = ""
    fonte: str | None = Field(default=None, max_length=4096)
    data: str | None = None


class DesfazerPedido(_Pedido):
    recibo: str = Field(min_length=1, max_length=64)


def resposta_gravada(gravada: Gravada, status: int = 200) -> JSONResponse:
    return JSONResponse(
        {
            "caminho": gravada.caminho,
            "versao": gravada.versao,
            "recibo": gravada.recibo,
            "alterou": gravada.recibo is not None,
        },
        status_code=status,
    )


def traduzir(erro: Exception) -> JSONResponse:
    """Erro do núcleo/serviço -> resposta HTTP. Nunca devolve caminho do disco nem o conteúdo."""
    if isinstance(erro, VersaoDesatualizada):
        atual = erro.atual
        return JSONResponse(
            {
                "detail": "A nota mudou desde que você a leu.",
                "versao_atual": hashlib.sha256(atual).hexdigest() if atual is not None else None,
                "conteudo_atual": atual.decode("utf-8", errors="replace")
                if atual is not None
                else None,
            },
            status_code=409,
        )
    if isinstance(erro, (ArquivoModificado, Conflito)):
        return JSONResponse({"detail": str(erro)}, status_code=409)
    if isinstance(erro, FileExistsError):
        return JSONResponse({"detail": "Já existe uma nota com esse nome."}, status_code=409)
    if isinstance(erro, (FileNotFoundError, ReciboInexistente)):
        return JSONResponse({"detail": "Não encontrado."}, status_code=404)
    if isinstance(erro, AmbienteNegado):
        return JSONResponse({"detail": str(erro)}, status_code=404 if erro.nao_existe else 403)
    if isinstance(erro, TamanhoExcedido):
        return JSONResponse({"detail": str(erro)}, status_code=413)
    if isinstance(erro, ErroCaminho):
        return JSONResponse({"detail": str(erro)}, status_code=400)
    if isinstance(erro, (ErroMembros, ErroCredenciais)):
        return JSONResponse({"detail": "Configuração do cofre indisponível."}, status_code=500)
    if isinstance(erro, OSError):
        if erro.errno in (errno.ELOOP, errno.ENOTDIR, errno.EISDIR):
            return JSONResponse({"detail": "Caminho inválido."}, status_code=400)
        return JSONResponse({"detail": "Não foi possível gravar."}, status_code=500)
    if isinstance(erro, ValueError):
        return JSONResponse({"detail": str(erro)}, status_code=400)
    raise erro


def reindexar(busca: Busca) -> None:
    """A busca enxerga a escrita na hora (incremental: só a nota que mudou)."""
    with contextlib.suppress(Exception):  # o índice é um extra; a escrita já está feita
        busca.atualizar(forcar=True)


def criar_rotas_escrita(cofre: Path, estado: Path, busca: Busca) -> APIRouter:
    rotas = APIRouter()
    escritor = Escritor(cofre, estado)

    @rotas.put("/api/v1/cofre/nota")
    def editar(pedido: NotaEdicao, request: Request) -> JSONResponse:
        try:
            gravada = escritor.editar(
                request.state.pessoa, pedido.caminho, pedido.conteudo, pedido.versao
            )
        except Exception as erro:
            return traduzir(erro)
        reindexar(busca)
        return resposta_gravada(gravada)

    @rotas.post("/api/v1/cofre/nota/arquivar")
    def arquivar(pedido: NotaArquivar, request: Request) -> JSONResponse:
        try:
            destino, recibo = escritor.arquivar(request.state.pessoa, pedido.caminho, pedido.versao)
        except Exception as erro:
            return traduzir(erro)
        reindexar(busca)
        return JSONResponse(
            {
                "sucesso": True,
                "titulo": Path(pedido.caminho).stem,
                "caminho_antigo": pedido.caminho,
                "caminho_arquivado": destino,
                "recibo": recibo,
            }
        )

    @rotas.post("/api/v1/cofre/nota/status")
    def definir_status(pedido: NotaStatus, request: Request) -> JSONResponse:
        try:
            gravada = escritor.definir_status(
                request.state.pessoa, pedido.caminho, pedido.versao, pedido.status
            )
        except Exception as erro:
            return traduzir(erro)
        reindexar(busca)
        return resposta_gravada(gravada)

    @rotas.post("/api/v1/cofre/nota")
    def criar(pedido: NotaNova, request: Request) -> JSONResponse:
        try:
            gravada = escritor.criar(
                request.state.pessoa,
                pedido.ambiente,
                pedido.pasta,
                pedido.titulo,
                pedido.corpo,
                fonte=pedido.fonte,
                data=pedido.data,
            )
        except Exception as erro:
            return traduzir(erro)
        reindexar(busca)
        return resposta_gravada(gravada, 201)

    @rotas.post("/api/v1/escrita/desfazer")
    def desfazer(pedido: DesfazerPedido, request: Request) -> JSONResponse:
        try:
            gravada = escritor.desfazer(request.state.pessoa, pedido.recibo)
        except Exception as erro:
            return traduzir(erro)
        reindexar(busca)
        return resposta_gravada(gravada)

    @rotas.get("/api/v1/escrita/recibos")
    def recibos(limite: int = Query(20, ge=1, le=100)) -> JSONResponse:
        try:
            itens = escritor.recibos(limite)
        except Exception as erro:
            return traduzir(erro)
        return JSONResponse(
            {
                "recibos": [
                    {
                        "id": r.id,
                        "tipo": r.tipo,
                        "caminho": r.caminho,
                        "quando": r.quando,
                        "quem": r.quem,
                        "como": r.como,
                        "desfeito": r.desfeito,
                    }
                    for r in itens
                ]
            }
        )

    return rotas
