"""Logs, cabeçalhos e limites pelas entradas reais do servidor, com cofre sintético."""

import asyncio
import logging
import re
import sys
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest

from karu import cli
from karu.api.audio import ROTA_VOZ as ROTA
from karu.busca import Busca
from karu.limite import LimitePedidos, TentativaBloqueada
from karu.servidor import configuracao_logs
from tests.ajuda import SENHA, app_servidor, definir_senha, novo_cliente
from tests.test_escrita import montar_cofre


@pytest.fixture
def cenario(tmp_path: Path) -> tuple[Path, Path]:
    cofre = montar_cofre(tmp_path)
    portal = tmp_path / "portal"
    portal.mkdir()
    (portal / "index.html").write_text("<title>Karu</title>")
    return cofre, portal


def test_log_registra_molde_status_e_tempo_sem_dados(
    cenario: tuple[Path, Path], caplog: pytest.LogCaptureFixture
) -> None:
    cofre, portal = cenario
    cliente = novo_cliente(app_servidor(cofre, portal))
    definir_senha(cliente, cofre, "usuario1")
    conversa = cliente.post("/api/v1/conversas").json()["id"]
    caplog.set_level(logging.INFO, logger="karu.http")

    cliente.get("/api/v1/busca", params={"q": "busca-marcador"})
    cliente.get("/api/v1/cofre/nota", params={"caminho": "usuario1/notas/nota-marcador.md"})
    cliente.get(f"/api/v1/conversas/{conversa}")
    cliente.post(ROTA, json={"texto": "voz-marcador", "taxa": "inválida"})
    cliente.get("/estatico-marcador")
    cliente.get("/api/v1/desconhecida-marcador")
    cliente.request("METODO-MARCADOR", "/")

    registros = [r.getMessage() for r in caplog.records if r.name == "karu.http"]
    esperados = (
        "GET /api/v1/busca ",
        "GET /api/v1/cofre/nota ",
        "GET /api/v1/conversas/{conversa} ",
        f"POST {ROTA} 422 ",
        "GET /{caminho:path} 404 ",
        "GET /{caminho:path} 404 ",
        "OUTRO /{caminho:path} 405 ",
    )
    assert len(registros) == len(esperados)
    for registro, prefixo in zip(registros, esperados, strict=True):
        assert registro.startswith(prefixo)
        assert re.search(r" [0-9]{3} [0-9]+\.[0-9]ms$", registro)
        assert "marcador" not in registro.lower()
        assert conversa not in registro


def test_excecao_do_app_so_logada_com_classe_e_id(
    cenario: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    cofre, portal = cenario
    cliente = novo_cliente(app_servidor(cofre, portal))
    definir_senha(cliente, cofre, "usuario1")

    def falhar(*args: object, **kwargs: object) -> None:
        raise RuntimeError("conteúdo privado simulado")

    monkeypatch.setattr(Busca, "buscar", falhar)
    caplog.set_level(logging.INFO, logger="karu.http")
    assert cliente.get("/api/v1/busca").status_code == 500
    erros = [r for r in caplog.records if r.name == "karu.http" and r.levelno == logging.ERROR]
    [erro] = erros
    assert re.fullmatch(r"RuntimeError id=[0-9a-f]{32}", erro.getMessage())
    assert erro.exc_info is None
    assert "conteúdo privado simulado" not in caplog.text


def test_filtro_do_uvicorn_retira_o_contexto_e_a_excecao() -> None:
    configurar = configuracao_logs()
    try:
        raise RuntimeError("detalhe privado da exceção")
    except RuntimeError:
        registro = logging.LogRecord(
            "uvicorn.error",
            logging.ERROR,
            __file__,
            1,
            "%s",
            ("detalhe privado nos argumentos",),
            sys.exc_info(),
            sinfo="detalhe privado da pilha",
        )
    filtro = configurar["filters"]["sem_conteudo"]["()"]()
    assert filtro.filter(registro)
    assert re.fullmatch(r"RuntimeError id=[0-9a-f]{32}", registro.getMessage())
    assert registro.exc_info is None
    assert registro.stack_info is None


@pytest.mark.parametrize(
    ("seguro", "base", "hsts"),
    [
        (False, "http://127.0.0.1", None),
        (False, "http://100.64.0.9", None),
        (False, "https://100.64.0.9", None),
        (True, "https://127.0.0.1", "max-age=31536000"),
        (True, "http://127.0.0.1", None),
    ],
)
def test_hsts_so_no_https_proprio(
    cenario: tuple[Path, Path], seguro: bool, base: str, hsts: str | None
) -> None:
    cofre, portal = cenario
    cliente = novo_cliente(
        app_servidor(cofre, portal, seguro=seguro, hosts_aceitos=["127.0.0.1", "100.64.0.9"]),
        base=base,
    )
    for caminho in ("/", "/health", "/api/v1/busca"):
        resposta = cliente.get(caminho)
        assert resposta.headers.get("strict-transport-security") == hsts
        assert "media-src 'self' blob:" in resposta.headers["content-security-policy"]


def test_limite_cobre_fluxo_ate_o_fim_e_compartilha_teto_por_pessoa(
    cenario: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    cofre, portal = cenario
    app = app_servidor(cofre, portal, pedidos_por_minuto=2)
    primeira, segunda, outra = (novo_cliente(app) for _ in range(3))
    definir_senha(primeira, cofre, "usuario1")
    definir_senha(outra, cofre, "usuario2")
    assert (
        segunda.post(
            "/api/v1/sessao/entrar", json={"pessoa": "usuario1", "senha": SENHA}
        ).status_code
        == 200
    )

    começou, liberar = Event(), Event()

    class Motor:
        def __init__(self, texto: str, voz: str, *, rate: str) -> None:
            self.texto = texto

        async def stream(self) -> AsyncIterator[dict[str, object]]:
            yield {"type": "audio", "data": b"mp3"}
            if self.texto == "em fluxo":
                começou.set()
                assert await asyncio.to_thread(liberar.wait, 10)
            yield {"type": "audio", "data": b"fim"}

    monkeypatch.setattr(
        "karu.api.audio.import_module", lambda _: SimpleNamespace(Communicate=Motor)
    )
    with ThreadPoolExecutor(max_workers=1) as pool:
        futuro = pool.submit(primeira.post, ROTA, json={"texto": "em fluxo"})
        try:
            assert começou.wait(10)
            limite = segunda.post("/api/v1/inbox/curar", json={})
            assert limite.status_code == 429
            assert limite.headers["retry-after"] == "1"
            assert limite.headers["cache-control"] == "no-store"
            assert limite.json()["codigo"] == "limite_pedidos"
            assert outra.post(ROTA, json={"texto": "outra"}).status_code == 200
            assert segunda.get("/api/v1/busca", params={"q": "livre"}).status_code == 200
        finally:
            liberar.set()
        assert futuro.result(timeout=10).content == b"mp3fim"

    assert segunda.post(ROTA, json={"texto": "segunda"}).status_code == 200
    acima = primeira.post("/api/v1/vinculos/enriquecer", json={"caminho": "qualquer.md"})
    assert acima.status_code == 429
    assert 1 < int(acima.headers["retry-after"]) <= 60
    assert outra.post(ROTA, json={"texto": "outra pessoa"}).status_code == 200


def test_janela_deslizante_libera_mesmo_apos_erro() -> None:
    tempo = 0.0
    limite = LimitePedidos(2, agora=lambda: tempo)
    with pytest.raises(RuntimeError), limite.ocupar("usuario1"):
        raise RuntimeError
    tempo = 20
    with limite.ocupar("usuario1"):
        pass
    tempo = 59.25
    with pytest.raises(TentativaBloqueada) as erro, limite.ocupar("usuario1"):
        pytest.fail("o teto deveria bloquear")
    assert erro.value.espera == 1
    tempo = 60
    with limite.ocupar("usuario1"):
        pass


def test_cli_documenta_proxy_e_limite(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as saida:
        cli.principal(["servir", "--help"])
    assert saida.value.code == 0
    ajuda = " ".join(capsys.readouterr().out.split())
    assert "proxy reverso" in ajuda
    assert "compartilham o limite de login por IP" in ajuda
    assert "--pedidos-por-minuto" in ajuda
