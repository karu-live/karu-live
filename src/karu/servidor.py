"""Servidor local do Karu: API de leitura e Portal na mesma origem.

Toda rota de dados exige sessão (login por pessoa). Sem `--rede`, o servidor só escuta em
`127.0.0.1`; a rede só pelo Tailscale ou com HTTPS (ver `karu.cli`).
"""

from __future__ import annotations

import errno
import logging
import mimetypes
import os
import stat
import time
import uuid
from collections.abc import Callable, Sequence
from copy import deepcopy
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from uvicorn.config import LOGGING_CONFIG

from karu.api import criar_app
from karu.autenticacao import Autenticador
from karu.ia.conversa import ConfigIA
from karu.limite import PEDIDOS_POR_MINUTO

HOST_PERMITIDO = "127.0.0.1"
HOSTS_ACEITOS = ("127.0.0.1", "localhost")

CABECALHOS_SEGURANCA: dict[str, str] = {
    "content-security-policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "media-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
        # Servidor local de originais (karu armazenamento): o Portal só testa se ele responde e o
        # exibe num quadro. Sem script de leitura, sem CORS; ver docs/adr/013.
        "connect-src 'self' http://127.0.0.1:8787 http://localhost:8787; "
        "frame-src http://127.0.0.1:8787 http://localhost:8787"
    ),
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
}

_ABRIR_PASTA = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_TIPOS = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css"}


class ErroServidor(ValueError):
    """Configuração recusada ao subir o servidor (mensagem clara para o usuário)."""


_LOG = logging.getLogger("karu.http")
_METODOS = frozenset(
    {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"}
)


class _FluxoInterrompido(Exception):
    """O servidor precisa encerrar uma resposta parcial sem registrar a exceção original."""


class _FiltroExcecoes(logging.Filter):
    def filter(self, registro: logging.LogRecord) -> bool:
        if registro.exc_info:
            erro = registro.exc_info[1]
            if isinstance(erro, _FluxoInterrompido):
                return False
            registro.msg = "%s id=%s"
            registro.args = (type(erro).__name__, uuid.uuid4().hex)
            registro.exc_info = None
            registro.exc_text = None
            registro.stack_info = None
        return True


def configuracao_logs() -> dict[str, Any]:
    config = deepcopy(LOGGING_CONFIG)
    config["filters"] = {"sem_conteudo": {"()": _FiltroExcecoes}}
    config["handlers"]["default"]["filters"] = ["sem_conteudo"]
    config["loggers"]["karu.http"] = {
        "handlers": ["default"],
        "level": "INFO",
        "propagate": False,
    }
    return config


class _PrivacidadeHttp:
    """Aplica cabeçalhos e registra apenas metadados de acesso, por fora de toda a aplicação."""

    def __init__(self, app: ASGIApp, *, seguro: bool) -> None:
        self._app = app
        self._seguro = seguro

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        inicio = time.perf_counter()
        status: int | None = None
        completa = False

        async def enviar(mensagem: Message) -> None:
            nonlocal status, completa
            if mensagem["type"] == "http.response.start":
                status = mensagem["status"]
                existentes = {nome.lower() for nome, _ in mensagem.get("headers", [])}
                cabecalhos = list(mensagem.get("headers", []))
                for nome, valor in CABECALHOS_SEGURANCA.items():
                    if nome.encode() not in existentes:
                        cabecalhos.append((nome.encode(), valor.encode()))
                if self._seguro and scope["scheme"] == "https":
                    cabecalhos.append((b"strict-transport-security", b"max-age=31536000"))
                mensagem = {**mensagem, "headers": cabecalhos}
            await send(mensagem)
            if mensagem["type"] == "http.response.body" and not mensagem.get("more_body", False):
                completa = True

        try:
            await self._app(scope, receive, enviar)
        except Exception as erro:
            _LOG.error("%s id=%s", type(erro).__name__, uuid.uuid4().hex)
            if status is None:
                await JSONResponse({"detail": "Erro interno."}, status_code=500)(
                    scope, receive, enviar
                )
            elif not completa:
                raise _FluxoInterrompido() from None
        finally:
            # Caminhos com parâmetros e arquivos estáticos usam apenas o molde do roteador.
            rota = getattr(scope.get("route"), "path", "-")
            metodo = scope["method"] if scope["method"] in _METODOS else "OUTRO"
            _LOG.info(
                "%s %s %d %.1fms",
                metodo,
                rota,
                status or 499,
                (time.perf_counter() - inicio) * 1000,
            )


def _nao_encontrado() -> JSONResponse:
    return JSONResponse({"detail": "Não encontrado."}, status_code=404)


def _tipo_de(nome: str) -> str:
    sufixo = os.path.splitext(nome)[1].lower()
    return _TIPOS.get(sufixo) or mimetypes.guess_type(nome)[0] or "application/octet-stream"


def _ler_estatico(raiz: Path, partes: list[str]) -> bytes | None:
    """Lê um arquivo regular dentro de `raiz`, sem seguir nenhum symlink do build para baixo."""
    try:
        fd = os.open(raiz, _ABRIR_PASTA)
    except OSError:
        return None
    try:
        for componente in partes[:-1]:
            proximo = os.open(componente, _ABRIR_PASTA, dir_fd=fd)
            os.close(fd)
            fd = proximo
        numero = os.open(partes[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except OSError as erro:
        if erro.errno in (errno.ENOENT, errno.ELOOP, errno.ENOTDIR, errno.EACCES, errno.EISDIR):
            return None
        raise
    finally:
        os.close(fd)
    try:
        if not stat.S_ISREG(os.fstat(numero).st_mode):
            os.close(numero)
            return None
    except OSError:
        os.close(numero)
        raise
    with os.fdopen(numero, "rb") as arquivo:
        return arquivo.read()


def _partes_validas(caminho: str) -> list[str] | None:
    if caminho == "":
        return ["index.html"]
    if "\x00" in caminho or "\\" in caminho:
        return None
    partes = caminho.split("/")
    for parte in partes:
        if not parte or parte in (".", "..") or any(ord(c) < 32 for c in parte):
            return None
    return partes


def validar_portal(portal: Path) -> None:
    """Recusa a pasta do build se ela não tiver um `index.html` regular."""
    if _ler_estatico(portal, ["index.html"]) is None:
        raise ErroServidor(
            f"a pasta do Portal {str(portal)!r} não tem index.html. "
            "Gere o build com: npm --prefix portal run build"
        )


def criar_app_servidor(
    cofre: Path,
    portal: Path,
    autenticador: Autenticador,
    *,
    hosts_aceitos: Sequence[str] = HOSTS_ACEITOS,
    seguro: bool = False,
    pedidos_por_minuto: int = PEDIDOS_POR_MINUTO,
    ia: ConfigIA | None = None,
    curador_ativo: bool = False,
    avisar_curador: Callable[[str, str], bool] | None = None,
    portal_url: str = "http://127.0.0.1:8765",
) -> ASGIApp:
    """API em `/api/v1/...` e Portal em `/`, na mesma origem (sem CORS).

    O Portal estático carrega sem sessão (precisa mostrar a tela de entrada); os dados, não.
    """
    app: FastAPI = criar_app(
        cofre,
        autenticador,
        hosts_aceitos=hosts_aceitos,
        seguro=seguro,
        pedidos_por_minuto=pedidos_por_minuto,
        ia=ia,
        curador_ativo=curador_ativo,
        avisar_curador=avisar_curador,
        portal_url=portal_url,
    )

    @app.get("/health", include_in_schema=False)
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok"}, headers={"Cache-Control": "no-store"})

    @app.get("/{caminho:path}", include_in_schema=False)
    def estatico(caminho: str) -> Response:
        if caminho == "api" or caminho.startswith("api/"):
            return _nao_encontrado()
        partes = _partes_validas(caminho)
        if partes is None:
            return _nao_encontrado()
        conteudo = _ler_estatico(portal, partes)
        if conteudo is None:
            return _nao_encontrado()
        return Response(content=conteudo, media_type=_tipo_de(partes[-1]))

    # Defesa contra DNS rebinding: só responde a pedidos feitos aos nomes e IPs aceitos.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(hosts_aceitos))
    return _PrivacidadeHttp(app, seguro=seguro)
