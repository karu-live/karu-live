"""Proteção de toda a API: sessão obrigatória (padrão: negar) e conferência de origem.

- Tudo sob `/api/` exige sessão válida, **exceto** a lista explícita `ROTAS_PUBLICAS`. Uma rota
  nova esquecida fica protegida por padrão.
- Pedidos que mudam estado (qualquer método além de GET e HEAD) precisam de `Origin` igual ao
  `Host` do pedido, com o esquema esperado e o host entre os aceitos (CSRF, além do `SameSite`).
- Corpo de pedido limitado a 8 KiB (a rota da nota, que carrega texto, tem limite próprio).
- Respostas da API levam `Cache-Control: no-store`.
- A pessoa da sessão fica em `request.state.pessoa` (gancho de autoria para a escrita futura).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from contextlib import ExitStack
from urllib.parse import urlsplit

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from karu.api.audio import ROTA_VOZ
from karu.autenticacao import Autenticador
from karu.limite import LimitePedidos, TentativaBloqueada
from karu.membros import Pessoa

NOME_COOKIE = "karu_sessao"
LIMITE_CORPO = 8192
LIMITE_CORPO_NOTA = 8 * 1024 * 1024  # o texto de uma nota (até 1 MiB) pode crescer ao virar JSON
# Até 4.000 caracteres, inclusive quando codificados como pares de escapes JSON.
LIMITES_POR_ROTA = {"/api/v1/cofre/nota": LIMITE_CORPO_NOTA, ROTA_VOZ: 64 * 1024}
ROTAS_PUBLICAS = frozenset(
    {
        "/api/v1/sessao/entrar",
        "/api/v1/sessao/primeiro-acesso",
        "/api/v1/sessao/sair",
    }
)
_METODOS_SEGUROS = frozenset({"GET", "HEAD"})
_ESCRITAS = (
    "/api/v1/cofre",
    "/api/v1/escrita",
    "/api/v1/tarefas",
    "/api/v1/propostas",
    "/api/v1/inbox",
    "/api/v1/vinculos",
)


def _pedido_caro(metodo: str, caminho: str) -> bool:
    if metodo not in {"POST", "PUT", "PATCH", "DELETE"}:
        return False
    return (
        caminho == ROTA_VOZ
        or (
            caminho.startswith("/api/v1/conversas/")
            and caminho.endswith(("/mensagens", "/desfazer"))
        )
        or caminho == "/api/v1/conversas/injetar-nota"
        or any(caminho == prefixo or caminho.startswith(prefixo + "/") for prefixo in _ESCRITAS)
    )


def _host_de(valor: str) -> str:
    """Host sem porta (aceita IPv6 entre colchetes)."""
    valor = valor.strip().lower()
    if valor.startswith("["):
        return valor[1 : valor.find("]")] if "]" in valor else valor
    return valor.rsplit(":", 1)[0] if valor.count(":") == 1 else valor


def origem_confere(headers: dict[str, str], hosts_aceitos: Sequence[str], *, seguro: bool) -> bool:
    origem = headers.get("origin", "")
    host = headers.get("host", "")
    if not origem or not host:
        return False
    if headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return False
    try:
        partes = urlsplit(origem)
    except ValueError:
        return False
    if partes.scheme != ("https" if seguro else "http") or partes.path not in ("", "/"):
        return False
    if partes.query or partes.fragment or partes.netloc.lower() != host.strip().lower():
        return False
    return _host_de(host) in {h.lower() for h in hosts_aceitos}


class ProtecaoApi:
    def __init__(
        self,
        app: ASGIApp,
        *,
        autenticador: Autenticador,
        hosts_aceitos: Sequence[str],
        seguro: bool,
        limite_pedidos: LimitePedidos,
    ) -> None:
        self._app = app
        self._autenticador = autenticador
        self._hosts = tuple(hosts_aceitos)
        self._seguro = seguro
        self._limite_pedidos = limite_pedidos

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        caminho: str = scope["path"]
        if not (caminho == "/api" or caminho.startswith("/api/")):
            await self._app(scope, receive, send)
            return

        async def enviar(mensagem: Message) -> None:
            if mensagem["type"] == "http.response.start":
                cabecalhos = [
                    (n, v) for n, v in mensagem.get("headers", []) if n != b"cache-control"
                ]
                cabecalhos.append((b"cache-control", b"no-store"))
                mensagem = {**mensagem, "headers": cabecalhos}
            await send(mensagem)

        async def recusar(status: int, detalhe: str) -> None:
            await JSONResponse({"detail": detalhe}, status_code=status)(scope, receive, enviar)

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        metodo = scope["method"]
        if metodo not in _METODOS_SEGUROS and not origem_confere(
            headers, self._hosts, seguro=self._seguro
        ):
            await recusar(403, "Origem não aceita.")
            return

        pessoa = None
        if caminho not in ROTAS_PUBLICAS:
            token = Request(scope).cookies.get(NOME_COOKIE, "")
            pessoa = await run_in_threadpool(self._autenticador.pessoa_da_sessao, token)
            if pessoa is None:
                await recusar(401, "É preciso entrar.")
                return
            scope.setdefault("state", {})["pessoa"] = pessoa

        limite_corpo = LIMITES_POR_ROTA.get(caminho, LIMITE_CORPO)
        total = 0
        excedeu = False

        async def receber() -> Message:
            nonlocal total, excedeu
            mensagem = await receive()
            if mensagem["type"] == "http.request":
                total += len(mensagem.get("body", b""))
                if total > limite_corpo:
                    excedeu = True
                    return {"type": "http.request", "body": b"", "more_body": False}
            return mensagem

        if int(headers.get("content-length", "0") or 0) > limite_corpo:
            await recusar(413, "Pedido grande demais.")
            return

        async def enviar_ou_413(mensagem: Message) -> None:
            # Corpo em pedaços que passou do limite: a resposta do app é descartada e vira 413.
            if excedeu:
                if mensagem["type"] == "http.response.start":
                    await JSONResponse({"detail": "Pedido grande demais."}, status_code=413)(
                        scope, receive, enviar
                    )
                return
            await enviar(mensagem)

        with ExitStack() as reserva:
            if pessoa is not None and _pedido_caro(metodo, caminho.rstrip("/")):
                try:
                    reserva.enter_context(self._limite_pedidos.ocupar(pessoa.id))
                except TentativaBloqueada as erro:
                    await JSONResponse(
                        {
                            "codigo": "limite_pedidos",
                            "detail": "Dê um instante para eu terminar. Depois, tente de novo.",
                        },
                        status_code=429,
                        headers={"Retry-After": str(math.ceil(erro.espera))},
                    )(scope, receive, enviar)
                    return
            await self._app(scope, receber, enviar_ou_413)


def pessoa_atual(request: Request) -> Pessoa:
    """Dependência para rotas de dados: a pessoa da sessão (autoria da escrita futura)."""
    pessoa: Pessoa = request.state.pessoa
    return pessoa
