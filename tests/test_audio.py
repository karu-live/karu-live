"""Áudio com motor simulado; sem rede, inclusive em falha de streaming."""

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import Message, Scope

from karu.api.audio import ROTA_VOZ as ROTA
from karu.api.audio import criar_rotas_audio
from tests.ajuda import BASE, definir_senha, montar, novo_cliente
from tests.test_escrita import montar_cofre


def cliente_audio() -> TestClient:
    app = FastAPI()
    app.include_router(criar_rotas_audio())
    return TestClient(app)


@pytest.mark.parametrize("tipo", ["audio", "vazio", "falha", "meio"])
def test_stream_e_falhas(tipo: str) -> None:
    chamadas: list[tuple[str, str, str]] = []

    class Motor:
        def __init__(self, texto: str, voz: str, *, rate: str) -> None:
            chamadas.append((texto, voz, rate))

        async def stream(self) -> AsyncIterator[dict[str, object]]:
            if tipo == "falha":
                raise OSError("sem rede")
            yield {"type": "WordBoundary", "data": b"ignorado"}
            if tipo != "vazio":
                yield {"type": "audio", "data": b"mp3"}
            if tipo == "meio":
                raise OSError("interrompido")

    with patch("karu.api.audio.import_module", return_value=SimpleNamespace(Communicate=Motor)):
        cliente = cliente_audio()
        if tipo == "meio":
            with pytest.raises(OSError, match="interrompido"):
                cliente.post(ROTA, json={"texto": "Texto"})
            return
        resposta = cliente.post(
            ROTA,
            json={"texto": " x" + "a" * 4100, "voz": "en-US", "taxa": "+25%"},
        )
    assert chamadas == [("x" + "a" * 3999, "pt-BR-AntonioNeural", "+25%")]
    if tipo == "audio":
        assert resposta.status_code == 200
        assert resposta.content == b"mp3"
        assert resposta.headers["cache-control"] == "no-store"
        assert resposta.headers["content-type"] == "audio/mpeg"
    else:
        assert resposta.status_code == 503


def test_motor_ausente_retorna_503() -> None:
    with patch("karu.api.audio.import_module", side_effect=ImportError("edge_tts")):
        resposta = cliente_audio().post(ROTA, json={"texto": "Leia para mim"})
    assert resposta.status_code == 503
    assert resposta.json()["detail"] == (
        "A voz neural não está instalada neste computador. Use a voz do navegador."
    )


def test_texto_vazio() -> None:
    assert cliente_audio().post(ROTA, json={"texto": "  "}).status_code == 400


def test_get_antigo_foi_removido() -> None:
    assert cliente_audio().get(ROTA, params={"texto": "Teste"}).status_code == 405


@pytest.mark.parametrize("taxa", ["0%", "-1000%", "+3", "+1%\n", "+\u0661%", "+1.5%", 3])
def test_taxa_invalida_e_recusada(taxa: str | int) -> None:
    with patch("karu.api.audio.import_module") as importar:
        assert cliente_audio().post(ROTA, json={"texto": "Teste", "taxa": taxa}).status_code == 422
    importar.assert_not_called()


def test_rota_exige_sessao_e_origem(tmp_path: Path) -> None:
    cofre = montar_cofre(tmp_path)
    app, _ = montar(cofre, tmp_path / "estado")
    cliente = novo_cliente(app)
    assert cliente.post(ROTA, json={"texto": "Teste"}).status_code == 401
    definir_senha(cliente, cofre, "usuario1")
    with patch("karu.api.audio.import_module", side_effect=OSError) as importar:
        assert cliente.post(ROTA, json={"texto": "Teste"}).status_code == 503
        assert (
            cliente.post(
                ROTA, json={"texto": "Teste"}, headers={"Origin": "https://outro.test"}
            ).status_code
            == 403
        )
        del cliente.headers["origin"]
        assert cliente.post(ROTA, json={"texto": "Teste"}).status_code == 403
        assert cliente.get(ROTA, params={"texto": "Teste"}).status_code == 405
    importar.assert_called_once()


@pytest.mark.parametrize("apos_audio", [False, True])
def test_desconexao_cancela_sintese_e_libera_reserva(tmp_path: Path, apos_audio: bool) -> None:
    cofre = montar_cofre(tmp_path)
    app, _ = montar(cofre, tmp_path / "estado")
    cliente = novo_cliente(app)
    definir_senha(cliente, cofre, "usuario1")
    cookie = "; ".join(f"{k}={v}" for k, v in cliente.cookies.items())
    bloqueado = asyncio.Event()
    fechado = asyncio.Event()
    enviados: list[Message] = []

    class Motor:
        def __init__(self, texto: str, voz: str, *, rate: str) -> None:
            self.texto = texto

        async def stream(self) -> AsyncIterator[dict[str, object]]:
            if self.texto == "retomada":
                yield {"type": "audio", "data": b"mp3"}
                return
            try:
                if apos_audio:
                    yield {"type": "audio", "data": b"primeiro"}
                bloqueado.set()
                await asyncio.Future()
            finally:
                await asyncio.sleep(0)
                fechado.set()

    async def executar() -> None:
        entregue = False

        async def receive() -> Message:
            nonlocal entregue
            if not entregue:
                entregue = True
                return {"type": "http.request", "body": b'{"texto":"cancelar"}'}
            await bloqueado.wait()
            return {"type": "http.disconnect"}

        async def send(mensagem: Message) -> None:
            enviados.append(mensagem)

        escopo: Scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": ROTA,
            "query_string": b"",
            "root_path": "",
            "headers": [
                (b"host", b"127.0.0.1"),
                (b"origin", BASE.encode()),
                (b"cookie", cookie.encode()),
                (b"content-type", b"application/json"),
            ],
        }
        async with asyncio.timeout(5):
            await app(escopo, receive, send)

    with patch("karu.api.audio.import_module", return_value=SimpleNamespace(Communicate=Motor)):
        asyncio.run(executar())
        assert fechado.is_set()
        if apos_audio:
            assert enviados[0]["status"] == 200
            assert enviados[-1] == {
                "type": "http.response.body",
                "body": b"primeiro",
                "more_body": True,
            }
        else:
            assert enviados == []
        resposta = cliente.post(ROTA, json={"texto": "retomada"})
        assert resposta.status_code == 200
        assert resposta.content == b"mp3"
