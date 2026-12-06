"""Ajudas dos testes que precisam de um cofre com sessão (sem rede: cliente em memória)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from fastapi.testclient import TestClient
from starlette.types import ASGIApp

from karu.api import criar_app
from karu.autenticacao import Autenticador
from karu.credenciais import emitir_convite

BASE = "http://127.0.0.1"
SENHA = "uma-senha-de-teste-longa"
HOSTS = ("127.0.0.1", "localhost")


def novo_cliente(app: ASGIApp, *, base: str = BASE, ip: str = "testclient") -> TestClient:
    """Cliente em memória; manda `Origin` igual ao host, como o navegador na mesma origem."""
    return TestClient(app, base_url=base, headers={"Origin": base}, client=(ip, 50000))


def montar(
    cofre: Path,
    estado: Path,
    *,
    hosts: Sequence[str] = HOSTS,
    seguro: bool = False,
    relogio: object = None,
    ia: object = None,
) -> tuple[ASGIApp, Autenticador]:
    autenticador = Autenticador(cofre, estado, **({"agora": relogio} if relogio else {}))  # type: ignore[arg-type]
    return criar_app(
        cofre,
        autenticador,
        hosts_aceitos=hosts,
        seguro=seguro,
        ia=ia,  # type: ignore[arg-type]
    ), autenticador


def definir_senha(cliente: TestClient, cofre: Path, pessoa: str, senha: str = SENHA) -> None:
    """Convite + primeiro acesso pela API (deixa o cliente com a sessão aberta)."""
    codigo, _ = emitir_convite(cofre, pessoa)
    resposta = cliente.post(
        "/api/v1/sessao/primeiro-acesso",
        json={"pessoa": pessoa, "convite": codigo, "senha": senha},
    )
    assert resposta.status_code == 200, resposta.text


def cliente_logado(cofre: Path, tmp_path: Path, pessoa: str | None = None) -> TestClient:
    """App sobre `cofre`, com a primeira pessoa (ou `pessoa`) já com senha e sessão aberta."""
    from karu.membros import ler_pessoas

    app, _ = montar(cofre, tmp_path / "estado")
    cliente = novo_cliente(app)
    definir_senha(cliente, cofre, pessoa or ler_pessoas(cofre)[0].id)
    return cliente


def app_servidor(cofre: Path, portal: Path, **kw: object) -> ASGIApp:
    """Servidor completo (API + Portal) sobre `cofre`, com estado de sessão ao lado do cofre."""
    from karu.servidor import criar_app_servidor

    autenticador = Autenticador(cofre, cofre.parent / "estado")
    return criar_app_servidor(cofre, portal, autenticador, **kw)  # type: ignore[arg-type]
