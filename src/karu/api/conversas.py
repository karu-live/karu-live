"""Rotas da conversa com o Karu: criar, listar, ler, arquivar e responder em streaming (SSE).

A conversa é de quem a criou: para qualquer outra pessoa ela não existe (404). Isso é privacidade
de conversa, não de cofre. A resposta sai como eventos SSE (`texto`, `ferramenta`, `proposta`,
`fim`, `erro`, e ainda `recomecar`, `gravacao` e `titulo`); os de ferramenta nunca levam conteúdo
de nota.
Se a conexão fecha no meio, o gerador é fechado e o laço para: nenhuma rodada nova é cobrada.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal

import anyio
from fastapi import APIRouter, Path, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from karu.api.cofre import _ler_nota
from karu.api.comandos_conversa import ComandoInvalido, desfazer_comando, executar_comando
from karu.api.escrita import reindexar, traduzir
from karu.busca import Busca
from karu.escrita import Escritor
from karu.ia import textos
from karu.ia.conversa import Conversas, SemIA
from karu.ia.historico import MAX_MENSAGEM, Conversa, ConversaCheia, MensagemSalva, NaoEncontrada
from karu.ia.nota_chat import injetar_nota
from karu.telegram import textos as textos_codigos
from karu.telegram.codigos import interpretar_codigo

_ID = re.compile(r"[0-9a-f]{32}")
INTERVALO_VIGIA = 0.05


class MensagemPedido(BaseModel):
    model_config = ConfigDict(extra="forbid")
    texto: str = Field(min_length=1, max_length=MAX_MENSAGEM)


class RenomearPedido(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    titulo: str = Field(min_length=1, max_length=100)


class InjetarNotaPedido(BaseModel):
    model_config = ConfigDict(extra="forbid")
    caminho_rel: str = Field(min_length=1, max_length=1000)
    sessao_id: str | None = None
    tipo: Literal["compact_generoso", "completo"] = "compact_generoso"


def _resumo(c: Conversa) -> dict[str, Any]:
    return {"id": c.id, "titulo": c.titulo, "criada": c.criada, "atualizada": c.atualizada}


def _mensagem(m: MensagemSalva) -> dict[str, Any]:
    return {
        "id": m.id,
        "papel": m.papel,
        "conteudo": m.conteudo,
        "acoes": m.acoes,
        "quando": m.quando,
        **({"desfazivel": m.desfazivel} if m.papel == "system" else {}),
    }


def _nao_encontrada() -> JSONResponse:
    return JSONResponse({"detail": "Conversa não encontrada."}, status_code=404)


def sse(nome: str, dados: dict[str, Any]) -> bytes:
    return f"event: {nome}\ndata: {json.dumps(dados, ensure_ascii=False)}\n\n".encode()


def criar_rotas_conversas(conversas: Conversas, busca: Busca | None = None) -> APIRouter:
    rotas = APIRouter(prefix="/api/v1/conversas")
    historico = conversas.historico
    escritor = Escritor(conversas.cofre, conversas.estado)
    indice = busca if busca is not None else Busca(conversas.cofre, conversas.estado)

    @rotas.post("", status_code=201)
    def criar(request: Request) -> JSONResponse:
        try:
            nova = historico.criar(request.state.pessoa.id)
        except ConversaCheia as erro:
            return JSONResponse({"detail": str(erro)}, status_code=409)
        return JSONResponse(_resumo(nova), status_code=201)

    @rotas.get("")
    def listar(
        request: Request, arquivadas: bool = False, q: Annotated[str, Query(max_length=200)] = ""
    ) -> JSONResponse:
        itens = historico.listar(request.state.pessoa.id, arquivadas=arquivadas, termo=q)
        return JSONResponse({"conversas": [_resumo(c) for c in itens]})

    @rotas.post("/injetar-nota")
    def injetar(pedido: InjetarNotaPedido, request: Request) -> JSONResponse:
        try:
            if pedido.sessao_id and pedido.sessao_id != "nova":
                if not _ID.fullmatch(pedido.sessao_id):
                    raise NaoEncontrada(pedido.sessao_id)
                historico.obter(request.state.pessoa.id, pedido.sessao_id, ativa=True)
            nota = _ler_nota(conversas.cofre, pedido.caminho_rel)
            return JSONResponse(
                injetar_nota(
                    conversas,
                    request.state.pessoa.id,
                    nota.caminho,
                    nota.conteudo,
                    pedido.sessao_id,
                    pedido.tipo,
                )
            )
        except (NaoEncontrada, FileNotFoundError):
            return _nao_encontrada()
        except ConversaCheia as erro:
            return JSONResponse({"detail": str(erro)}, status_code=409)
        except (ValueError, OSError):
            return JSONResponse({"detail": "Nota inválida."}, status_code=422)

    @rotas.get("/{conversa}")
    def ler(conversa: str, request: Request) -> JSONResponse:
        pessoa = request.state.pessoa.id
        try:
            if not _ID.fullmatch(conversa):
                raise NaoEncontrada(conversa)
            dados = historico.obter(pessoa, conversa, ativa=True)
            mensagens = historico.mensagens(pessoa, conversa)
        except NaoEncontrada:
            return _nao_encontrada()
        return JSONResponse({**_resumo(dados), "mensagens": [_mensagem(m) for m in mensagens]})

    @rotas.patch("/{conversa}")
    def renomear(conversa: str, pedido: RenomearPedido, request: Request) -> JSONResponse:
        if any(ord(c) < 32 for c in pedido.titulo):
            return JSONResponse({"detail": "Use um título de uma linha."}, status_code=422)
        try:
            if not _ID.fullmatch(conversa):
                raise NaoEncontrada(conversa)
            historico.definir_titulo(request.state.pessoa.id, conversa, pedido.titulo)
        except NaoEncontrada:
            return _nao_encontrada()
        return JSONResponse({"titulo": pedido.titulo})

    def mudar_arquivo(request: Request, conversa: str, arquivada: bool) -> JSONResponse:
        try:
            if not _ID.fullmatch(conversa):
                raise NaoEncontrada(conversa)
            historico.arquivar(request.state.pessoa.id, conversa, arquivada)
        except NaoEncontrada:
            return _nao_encontrada()
        return JSONResponse({"ok": True})

    @rotas.delete("/{conversa}")
    def arquivar(conversa: str, request: Request) -> JSONResponse:
        return mudar_arquivo(request, conversa, True)

    @rotas.post("/{conversa}/restaurar")
    def restaurar(conversa: str, request: Request) -> JSONResponse:
        return mudar_arquivo(request, conversa, False)

    @rotas.post("/{conversa}/mensagens/{mensagem}/desfazer")
    def desfazer(
        conversa: str, request: Request, mensagem: Annotated[int, Path(ge=1, le=2**63 - 1)]
    ) -> JSONResponse:
        pessoa = request.state.pessoa
        try:
            if not _ID.fullmatch(conversa):
                raise NaoEncontrada(conversa)
            salva = historico.desfazer_comando(
                pessoa.id,
                conversa,
                mensagem,
                lambda recibo, proposta: desfazer_comando(escritor, pessoa, recibo, proposta),
                textos_codigos.DESFEITO,
            )
        except NaoEncontrada:
            return _nao_encontrada()
        except Exception as erro:
            return traduzir(erro)
        reindexar(indice)
        return JSONResponse(_mensagem(salva))

    def comando(conversa: str, request: Request, acao: str, texto: str) -> StreamingResponse:
        pessoa = request.state.pessoa
        try:
            salva = historico.registrar_comando(
                pessoa.id, conversa, lambda: executar_comando(escritor, indice, pessoa, acao, texto)
            )
        except ComandoInvalido as erro:
            evento = sse("comando_invalido", {"mensagem": str(erro)})
        else:
            reindexar(indice)
            evento = sse("comando", _mensagem(salva))
        return StreamingResponse(iter((evento,)), media_type="text/event-stream")

    @rotas.post("/{conversa}/mensagens", response_model=None)
    async def responder(
        conversa: str, pedido: MensagemPedido, request: Request
    ) -> StreamingResponse | JSONResponse:
        pessoa = request.state.pessoa
        try:
            if not _ID.fullmatch(conversa):
                raise NaoEncontrada(conversa)
            codigo = interpretar_codigo(pedido.texto)
            if codigo is not None and codigo[0] in ("tarefa", "compra", "anotar"):
                return await run_in_threadpool(comando, conversa, request, *codigo)
            turno = await run_in_threadpool(conversas.preparar, pessoa, conversa, pedido.texto)
        except NaoEncontrada:
            return _nao_encontrada()
        except SemIA:
            return JSONResponse({"detail": textos.SEM_CHAVE}, status_code=503)
        except ConversaCheia as erro:
            return JSONResponse({"detail": str(erro)}, status_code=409)
        except ValueError:
            return JSONResponse({"detail": "Mensagem inválida."}, status_code=422)

        async def vigiar() -> None:
            """Levanta a bandeira assim que a pessoa sai, mesmo no meio de uma chamada paga."""
            while True:
                if await request.is_disconnected():
                    turno.cancelado.set()
                    return
                await asyncio.sleep(INTERVALO_VIGIA)

        async def fluxo() -> AsyncIterator[bytes]:
            iterador = turno.eventos()
            vigia = asyncio.create_task(vigiar())
            try:
                while not turno.cancelado.is_set():
                    if await request.is_disconnected():
                        break  # confere também entre as fases, sem depender do vigia
                    evento = await run_in_threadpool(next, iterador, None)
                    if evento is None:
                        break
                    if evento["evento"] == "ponto":
                        continue  # só um ponto de parada interno: não vai ao cliente
                    yield sse(evento["evento"], evento["dados"])
            finally:
                turno.cancelado.set()
                vigia.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await vigia
                with anyio.CancelScope(shield=True):
                    await run_in_threadpool(iterador.close)

        return StreamingResponse(
            fluxo(),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"},
        )

    return rotas
