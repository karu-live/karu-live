"""Contrato HTTP real em memória; sem rede nem portal de threads do TestClient."""

import asyncio
from pathlib import Path

import httpx
import pytest

from karu.api import criar_app
from karu.autenticacao import Autenticador
from karu.credenciais import emitir_convite
from karu.membros import Pessoa, criar_configuracao


def test_sessao_contrato_erros_e_atualizar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Executar callbacks síncronos no mesmo loop evita a limitação de threads da sandbox.
    # Os callbacks são reais: nenhuma autenticação ou guarda de caminho é substituída.
    async def executar(func, *args, **kwargs):  # type: ignore[no-untyped-def]
        return func(*args, **kwargs)

    for modulo in ("karu.api.protecao", "fastapi.routing", "fastapi.dependencies.utils"):
        monkeypatch.setattr(f"{modulo}.run_in_threadpool", executar)
    cofre, estado = tmp_path / "cofre", tmp_path / "estado"
    criar_configuracao(cofre, [Pessoa("usuario1", "usuario1", "Usuario 1")])
    (cofre / "usuario1/notas/cafe.md").write_text("# Café\n\nCONTEUDO PRIVADO\n")
    app = criar_app(cofre, Autenticador(cofre, estado))

    async def cenario() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1",
            headers={"Origin": "http://127.0.0.1"},
        ) as client:
            r = await client.get("/api/v1/grafo")
            assert r.status_code == 401
            assert not list(estado.glob("grafo-*"))
            convite, _ = emitir_convite(cofre, "usuario1")
            entrada = await client.post(
                "/api/v1/sessao/primeiro-acesso",
                json={"pessoa": "usuario1", "convite": convite, "senha": "senha-ficticia-12345"},
            )
            assert entrada.status_code == 200
            r = await client.get("/api/v1/grafo")
            assert r.status_code == 200
            assert r.headers["cache-control"] == "no-store"
            assert any(n["titulo"] == "Café" for n in r.json()["nos"])
            assert "CONTEUDO PRIVADO" not in r.text
            assert str(cofre) not in r.text
            assert (await client.get("/api/v1/grafo?limite=0")).status_code == 400
            assert (await client.get("/api/v1/grafo?ambiente=ausente")).status_code == 404
            assert (await client.get("/api/v1/grafo?atualizar=1")).json() == r.json()
            client.cookies.clear()
            assert (await client.get("/api/v1/grafo")).status_code == 401

    asyncio.run(cenario())
