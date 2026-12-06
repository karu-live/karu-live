"""Monta a aplicação FastAPI do Karu: erros, proteção e um router por grupo de rotas.

Aqui não se declara rota: cada grupo mora no seu arquivo (`sessao`, `convites`, `cofre`,
`tarefas`, `busca`, `escrita`, `conversas`, `propostas`, `telegram`).
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable, Sequence
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from karu.api.anexos import criar_rotas_anexos
from karu.api.audio import criar_rotas_audio
from karu.api.busca import criar_rotas_busca
from karu.api.codigos import criar_rotas_codigos
from karu.api.cofre import criar_rotas_cofre
from karu.api.conversas import criar_rotas_conversas
from karu.api.convites import criar_rotas_convites
from karu.api.escrita import criar_rotas_escrita
from karu.api.escrita_tarefas import criar_rotas_escrita_tarefas
from karu.api.grafo import criar_rotas_grafo
from karu.api.inbox import criar_rotas_inbox
from karu.api.propostas import criar_rotas_propostas
from karu.api.protecao import ProtecaoApi
from karu.api.sessao import criar_rotas_sessao
from karu.api.tarefas import criar_rotas_tarefas
from karu.api.telegram import criar_rotas_telegram
from karu.api.vinculos import criar_rotas_vinculos
from karu.autenticacao import Autenticador
from karu.busca import Busca
from karu.curador_inbox import CuradorInbox, registrar_falha_curadoria
from karu.ia.conversa import ConfigIA, Conversas
from karu.limite import PEDIDOS_POR_MINUTO, LimitePedidos

HOSTS_LOCAIS = ("127.0.0.1", "localhost")


def criar_app(
    cofre: Path,
    autenticador: Autenticador,
    *,
    hosts_aceitos: Sequence[str] = HOSTS_LOCAIS,
    seguro: bool = False,
    pedidos_por_minuto: int = PEDIDOS_POR_MINUTO,
    ia: ConfigIA | None = None,
    curador_ativo: bool = False,
    avisar_curador: Callable[[str, str], bool] | None = None,
    portal_url: str = "http://127.0.0.1:8765",
) -> FastAPI:
    """Cria a aplicação FastAPI vinculada ao diretório `cofre`.

    Toda rota sob `/api/` exige sessão (ver `karu.api.protecao`). Sem páginas de documentação.
    O índice de busca fica na mesma pasta de estado das sessões (`autenticador.estado`).
    """
    busca = Busca(cofre, autenticador.estado)
    app = FastAPI(
        title="Karu API",
        version="0.2.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.exception_handler(RequestValidationError)
    async def pedido_invalido(_: Request, __: RequestValidationError) -> JSONResponse:
        # Sem o detalhe padrão: ele devolveria a entrada (e a senha) na resposta.
        return JSONResponse({"detail": "Pedido inválido."}, status_code=422)

    @app.exception_handler(Exception)
    async def erro_interno(_: Request, __: Exception) -> JSONResponse:
        return JSONResponse({"detail": "Erro interno."}, status_code=500)

    app.include_router(criar_rotas_audio())
    app.include_router(criar_rotas_sessao(autenticador, seguro=seguro))

    app.include_router(criar_rotas_convites(cofre, autenticador))
    app.include_router(criar_rotas_tarefas(cofre))
    app.include_router(criar_rotas_cofre(cofre))
    app.include_router(criar_rotas_busca(busca))
    app.include_router(criar_rotas_codigos())
    app.include_router(criar_rotas_grafo(cofre, autenticador.estado))
    app.include_router(criar_rotas_conversas(Conversas(cofre, autenticador.estado, ia), busca))
    app.include_router(criar_rotas_propostas(cofre, autenticador.estado, busca))
    app.include_router(criar_rotas_escrita(cofre, autenticador.estado, busca))
    app.include_router(criar_rotas_escrita_tarefas(cofre, autenticador.estado, busca))
    app.include_router(criar_rotas_telegram(cofre))
    app.include_router(criar_rotas_vinculos(cofre, autenticador.estado, ia))
    app.include_router(criar_rotas_inbox(cofre, autenticador.estado, ia))

    if curador_ativo and ia is not None:
        curador = CuradorInbox(
            cofre, autenticador.estado, ia, avisar=avisar_curador, portal_url=portal_url
        )
        tarefa: asyncio.Task[None] | None = None

        async def ciclo() -> None:
            while True:
                try:
                    await asyncio.to_thread(curador.rodada)
                except Exception as erro:
                    registrar_falha_curadoria(erro)
                await asyncio.sleep(600)

        async def iniciar_curador() -> None:
            nonlocal tarefa
            tarefa = asyncio.create_task(ciclo())

        async def parar_curador() -> None:
            if tarefa is not None:
                tarefa.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await tarefa

        app.router.add_event_handler("startup", iniciar_curador)
        app.router.add_event_handler("shutdown", parar_curador)
    app.include_router(criar_rotas_anexos(autenticador.estado))

    app.add_middleware(
        ProtecaoApi,
        autenticador=autenticador,
        hosts_aceitos=hosts_aceitos,
        seguro=seguro,
        limite_pedidos=LimitePedidos(pedidos_por_minuto),
    )
    return app
