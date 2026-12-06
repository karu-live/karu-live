"""Voz neural da v1; erros antes e durante o fluxo nunca simulam fim de parágrafo."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from importlib import import_module
from typing import Any, Protocol, cast

from anyio import CancelScope
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.types import Receive, Scope, Send

ROTA_VOZ = "/api/v1/portal/audio/falar"


class _VozAusente(Exception):
    pass


class Sintetizador(Protocol):
    def stream(self) -> AsyncGenerator[dict[str, Any], None]: ...


class MotorVoz(Protocol):
    def Communicate(self, texto: str, voz: str, *, rate: str) -> Sintetizador: ...


class PedidoVoz(BaseModel):
    model_config = ConfigDict(extra="forbid")

    texto: str
    voz: str = "pt-BR-AntonioNeural"
    taxa: str = Field(default="+0%", pattern=r"^[+-][0-9]{1,3}%$")


class _RespostaVoz(StreamingResponse):
    def __init__(self, fluxo: AsyncGenerator[bytes, None]) -> None:
        self._fluxo = fluxo
        super().__init__(
            fluxo,
            media_type="audio/mpeg",
            headers={"Cache-Control": "no-store", "Accept-Ranges": "bytes"},
        )

    async def _enviar(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Valida o primeiro áudio antes de abrir o 200, mesmo com a vigia já em andamento.
        try:
            primeiro = await anext(self._fluxo)
        except _VozAusente:
            detalhe = "A voz neural não está instalada neste computador. Use a voz do navegador."
        except StopAsyncIteration:
            detalhe = "Voz neural não devolveu áudio."
        except Exception:
            detalhe = "Voz neural indisponível no momento."
        else:

            async def gerar() -> AsyncIterator[bytes]:
                yield primeiro
                async for item in self._fluxo:
                    yield item

            self.body_iterator = gerar()
            await self.stream_response(send)
            return
        await JSONResponse({"detail": detalhe}, status_code=503)(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        transmissao = asyncio.create_task(self._enviar(scope, receive, send))
        vigia = asyncio.create_task(self.listen_for_disconnect(receive))
        try:
            concluidas, _ = await asyncio.wait(
                (transmissao, vigia), return_when=asyncio.FIRST_COMPLETED
            )
            await (transmissao if transmissao in concluidas else vigia)
        finally:
            # Um cancelamento por tarefa deixa o provedor concluir a limpeza assíncrona.
            for tarefa in (transmissao, vigia):
                if not tarefa.done():
                    tarefa.cancel()
            with CancelScope(shield=True):
                await asyncio.gather(transmissao, vigia, return_exceptions=True)
                await self._fluxo.aclose()


def criar_rotas_audio() -> APIRouter:
    rotas = APIRouter()

    @rotas.post(ROTA_VOZ)
    async def falar(pedido: PedidoVoz) -> StreamingResponse:
        texto_limpo = pedido.texto.strip()[:4000]
        if not texto_limpo:
            raise HTTPException(status_code=400, detail="Texto vazio.")
        vozes = ("pt-BR-AntonioNeural", "pt-BR-FranciscaNeural", "pt-BR-ThalitaNeural")
        voz_canon = pedido.voz if pedido.voz in vozes else vozes[0]

        async def pedacos() -> AsyncGenerator[bytes, None]:
            try:
                motor = cast(MotorVoz, import_module("edge_tts"))
            except ImportError:
                raise _VozAusente from None
            sintetizador = motor.Communicate(texto_limpo, voz_canon, rate=pedido.taxa).stream()
            try:
                async for chunk in sintetizador:
                    if chunk["type"] == "audio" and chunk.get("data"):
                        yield cast(bytes, chunk["data"])
            finally:
                with CancelScope(shield=True):
                    await sintetizador.aclose()

        return _RespostaVoz(pedacos())

    return rotas
