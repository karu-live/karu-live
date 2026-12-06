"""Testes do `karu servir` e do servidor local (sem rede: só o cliente em memória)."""

from __future__ import annotations

import asyncio
import functools
import importlib.util
import os
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from karu import cli
from karu.membros import Pessoa, criar_configuracao
from karu.servidor import CABECALHOS_SEGURANCA
from tests.ajuda import app_servidor, definir_senha, novo_cliente

RAIZ = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1"


@pytest.fixture
def cofre(tmp_path: Path) -> Path:
    destino = tmp_path / "cofre"
    criar_configuracao(destino, [Pessoa(id="usuario1", ambiente="usuario1", nome="Usuario 1")])
    return destino


@pytest.fixture
def portal(tmp_path: Path) -> Path:
    destino = tmp_path / "dist"
    (destino / "assets").mkdir(parents=True)
    (destino / "index.html").write_text("<!doctype html><title>Karu</title>", encoding="utf-8")
    (destino / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (destino / "assets" / "app.css").write_text("body{}", encoding="utf-8")
    return destino


@pytest.fixture
def cliente(cofre: Path, portal: Path) -> TestClient:
    return novo_cliente(app_servidor(cofre, portal))


# ---------------------------------------------------------------------------- CLI


def _argv(cofre: Path, portal: Path, *extra: str) -> list[str]:
    estado = cofre.parent / "estado"
    return [
        "servir",
        "--cofre",
        str(cofre),
        "--portal",
        str(portal),
        "--estado",
        str(estado),
        *extra,
    ]


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.0.10", "localhost", "karu.local", ""])
def test_recusa_host_externo(
    host: str, cofre: Path, portal: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.principal(_argv(cofre, portal, "--host", host)) == 2
    assert "--rede" in capsys.readouterr().err


def test_recusa_cofre_invalido(
    tmp_path: Path, portal: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    vazio = tmp_path / "vazio"
    vazio.mkdir()
    assert cli.principal(_argv(vazio, portal)) == 2
    assert "karu.yaml" in capsys.readouterr().err


def test_recusa_cofre_inexistente(
    tmp_path: Path, portal: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.principal(_argv(tmp_path / "nao-existe", portal)) == 2
    assert "cofre inválido" in capsys.readouterr().err


def test_recusa_karu_yaml_malformado(
    tmp_path: Path, portal: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cofre = tmp_path / "ruim"
    (cofre / "_karu").mkdir(parents=True)
    (cofre / "_karu" / "karu.yaml").write_text("pessoas: [", encoding="utf-8")
    assert cli.principal(_argv(cofre, portal)) == 2
    assert "cofre inválido" in capsys.readouterr().err


def test_recusa_portal_sem_build(
    cofre: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.principal(_argv(cofre, tmp_path / "sem-build")) == 2
    assert "npm --prefix portal run build" in capsys.readouterr().err


@pytest.mark.parametrize("porta", ["0", "70000"])
def test_recusa_porta_invalida(porta: str, cofre: Path, portal: Path) -> None:
    assert cli.principal(_argv(cofre, portal, "--porta", porta)) == 2


def test_sobe_somente_em_loopback(
    cofre: Path, portal: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chamadas: list[dict[str, Any]] = []
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: chamadas.append(kw))
    assert cli.principal(_argv(cofre, portal)) == 0
    [chamada] = chamadas
    assert "karu.http" in chamada.pop("log_config")["loggers"]
    assert chamada == {
        "host": "127.0.0.1",
        "port": 8765,
        "log_level": "info",
        "access_log": False,
        "proxy_headers": False,
    }


def test_porta_escolhida(cofre: Path, portal: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[dict[str, Any]] = []
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: chamadas.append(kw))
    assert cli.principal(_argv(cofre, portal, "--porta", "9001")) == 0
    assert chamadas[0]["port"] == 9001


def test_entrada_karu_no_pyproject() -> None:
    texto = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert 'karu = "karu.cli:principal"' in texto


# ---------------------------------------------------------------------------- servidor


def test_raiz_devolve_index(cliente: TestClient) -> None:
    resposta = cliente.get("/")
    assert resposta.status_code == 200
    assert "<title>Karu</title>" in resposta.text
    assert resposta.headers["content-type"].startswith("text/html")


def test_estaticos_com_tipo_certo(cliente: TestClient) -> None:
    js = cliente.get("/assets/app.js")
    css = cliente.get("/assets/app.css")
    assert js.status_code == css.status_code == 200
    assert js.headers["content-type"].startswith("text/javascript")
    assert css.headers["content-type"].startswith("text/css")


def test_health_publico_sem_cache_e_api_sem_sessao_negada(
    cofre: Path, portal: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def direto(funcao, *args, **kwargs):  # type: ignore[no-untyped-def]
        return funcao(*args, **kwargs)

    # O transporte ASGI e os middlewares são reais, sem o executor de threads da sandbox.
    monkeypatch.setattr("fastapi.routing.run_in_threadpool", direto)
    monkeypatch.setattr("karu.api.protecao.run_in_threadpool", direto)

    async def conferir() -> None:
        app = app_servidor(cofre, portal)
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as cliente:
            resposta = await cliente.get("/health")
            assert resposta.status_code == 200
            assert resposta.json() == {"status": "ok"}
            assert resposta.headers["cache-control"] == "no-store"
            assert "set-cookie" not in resposta.headers
            assert resposta.headers["x-content-type-options"] == "nosniff"
            negada = await cliente.get("/api/v1/cofre/arvore")
            assert negada.status_code == 401
            assert negada.headers["cache-control"] == "no-store"
            host_invalido = await cliente.get("/health", headers={"Host": "outro.invalid"})
            assert host_invalido.status_code == 400

    asyncio.run(conferir())


def test_api_continua_funcionando(cliente: TestClient, cofre: Path) -> None:
    definir_senha(cliente, cofre, "usuario1")
    resposta = cliente.get("/api/v1/cofre/arvore")
    assert resposta.status_code == 200
    assert resposta.json()["ambientes"][0]["nome"] == "usuario1"


@pytest.mark.parametrize(
    "caminho", ["/api/v1/nao-existe", "/api", "/api/", "/api/v1/cofre/arvore/x", "/api/index.html"]
)
def test_api_inexistente_e_404_json(cliente: TestClient, cofre: Path, caminho: str) -> None:
    definir_senha(cliente, cofre, "usuario1")
    resposta = cliente.get(caminho)
    assert resposta.status_code == 404
    assert resposta.headers["content-type"].startswith("application/json")
    assert "<html" not in resposta.text.lower()


@pytest.mark.parametrize("caminho", ["/nao-existe.js", "/assets", "/assets/", "/assets/nada.js"])
def test_estatico_inexistente_ou_pasta_e_404_sem_listar(cliente: TestClient, caminho: str) -> None:
    resposta = cliente.get(caminho)
    assert resposta.status_code == 404
    assert "app.js" not in resposta.text


@pytest.mark.parametrize(
    "caminho",
    [
        "/../segredo.txt",
        "/%2e%2e/segredo.txt",
        "/assets/../../segredo.txt",
        "/assets/%2e%2e/%2e%2e/segredo.txt",
        "/..%2fsegredo.txt",
        "/%2e%2e%2fsegredo.txt",
        "/assets/..%5c..%5csegredo.txt",
        "//etc/passwd",
        "/assets//app.js",
        "/%00",
        "/assets/app.js%00.txt",
    ],
)
def test_nao_serve_fora_da_pasta_estatica(cliente: TestClient, portal: Path, caminho: str) -> None:
    (portal.parent / "segredo.txt").write_text("SEGREDO", encoding="utf-8")
    resposta = cliente.get(caminho)
    assert "SEGREDO" not in resposta.text
    assert resposta.status_code in (400, 404)


def test_nao_segue_symlink_de_arquivo(cliente: TestClient, portal: Path) -> None:
    (portal.parent / "segredo.txt").write_text("SEGREDO", encoding="utf-8")
    (portal / "ligacao.txt").symlink_to(portal.parent / "segredo.txt")
    resposta = cliente.get("/ligacao.txt")
    assert resposta.status_code == 404
    assert "SEGREDO" not in resposta.text


def test_nao_segue_symlink_de_pasta(cliente: TestClient, portal: Path) -> None:
    fora = portal.parent / "fora"
    fora.mkdir()
    (fora / "segredo.txt").write_text("SEGREDO", encoding="utf-8")
    (portal / "pasta").symlink_to(fora, target_is_directory=True)
    resposta = cliente.get("/pasta/segredo.txt")
    assert resposta.status_code == 404
    assert "SEGREDO" not in resposta.text


def test_index_symlink_nao_e_servido(cofre: Path, portal: Path) -> None:
    (portal.parent / "outro.html").write_text("FORA", encoding="utf-8")
    (portal / "index.html").unlink()
    (portal / "index.html").symlink_to(portal.parent / "outro.html")
    cliente = novo_cliente(app_servidor(cofre, portal))
    resposta = cliente.get("/")
    assert resposta.status_code == 404
    assert "FORA" not in resposta.text


def test_fifo_na_pasta_estatica_nao_trava(cliente: TestClient, portal: Path) -> None:
    os.mkfifo(portal / "fila")
    assert cliente.get("/fila").status_code == 404


def test_so_get_nos_estaticos(cliente: TestClient) -> None:
    assert cliente.post("/").status_code == 405
    assert cliente.delete("/assets/app.js").status_code == 405


@pytest.mark.parametrize(
    "caminho",
    ["/", "/assets/app.js", "/nao-existe", "/api/v1/cofre/arvore", "/api/v1/nada", "/../x"],
)
def test_cabecalhos_de_seguranca_em_toda_resposta(cliente: TestClient, caminho: str) -> None:
    resposta = cliente.get(caminho)
    for nome, valor in CABECALHOS_SEGURANCA.items():
        assert resposta.headers[nome] == valor


def test_cabecalhos_exatos(cliente: TestClient) -> None:
    h = cliente.get("/").headers
    assert h["content-security-policy"] == (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "media-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
        "connect-src 'self' http://127.0.0.1:8787 http://localhost:8787; "
        "frame-src http://127.0.0.1:8787 http://localhost:8787"
    )
    assert h["x-content-type-options"] == "nosniff"
    assert h["referrer-policy"] == "no-referrer"


def test_cabecalhos_tambem_em_erro_interno(
    cofre: Path, portal: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cliente = TestClient(
        app_servidor(cofre, portal),
        base_url=BASE,
        headers={"Origin": BASE},
        raise_server_exceptions=False,
    )
    definir_senha(cliente, cofre, "usuario1")

    def explode(_: Path) -> None:
        raise RuntimeError("falha inesperada")

    monkeypatch.setattr("karu.api.cofre._ler_arvore", explode)
    resposta = cliente.get("/api/v1/cofre/arvore")
    assert resposta.status_code == 500
    assert resposta.headers["x-content-type-options"] == "nosniff"


def test_sem_cors(cliente: TestClient) -> None:
    for caminho in ("/", "/api/v1/cofre/arvore"):
        resposta = cliente.get(caminho, headers={"Origin": "https://outro.exemplo"})
        assert not any(h.startswith("access-control-") for h in resposta.headers)
    preflight = cliente.options(
        "/api/v1/cofre/arvore",
        headers={"Origin": "https://outro.exemplo", "Access-Control-Request-Method": "GET"},
    )
    assert preflight.status_code in (403, 404, 405)
    assert not any(h.startswith("access-control-") for h in preflight.headers)


@pytest.mark.parametrize("host", ["karu.exemplo", "evil.com", "127.0.0.1.evil.com", "192.168.0.5"])
def test_recusa_host_de_rebinding(cofre: Path, portal: Path, host: str) -> None:
    cliente = novo_cliente(app_servidor(cofre, portal))
    resposta = cliente.get("/api/v1/cofre/arvore", headers={"Host": host})
    assert resposta.status_code == 400
    assert "ambientes" not in resposta.text


@pytest.mark.parametrize("host", ["127.0.0.1:8765", "localhost:8765", "127.0.0.1"])
def test_aceita_hosts_locais(cofre: Path, portal: Path, host: str) -> None:
    cliente = novo_cliente(app_servidor(cofre, portal))
    assert cliente.get("/", headers={"Host": host}).status_code == 200


def test_servidor_sobre_o_cofre_exemplo(portal: Path, tmp_path: Path) -> None:
    import shutil

    copia = tmp_path / "exemplo"
    shutil.copytree(RAIZ / "fixtures" / "cofre-exemplo", copia)
    cliente = novo_cliente(app_servidor(copia, portal))
    definir_senha(cliente, copia, "usuario1")
    nomes = [a["nome"] for a in cliente.get("/api/v1/cofre/arvore").json()["ambientes"]]
    assert "compartilhado" in nomes
    assert "usuario1" in nomes


# ---------------------------------------------------------------------------- contrato


def _gerador() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "gerar_contrato_api", RAIZ / "scripts" / "gerar_contrato_api.py"
    )
    assert spec is not None
    assert spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@functools.cache
def _gerado() -> dict[str, str]:
    return dict(_gerador().gerar())


def _versionados() -> set[str]:
    return {p.name for p in (RAIZ / "tests" / "contrato" / "fixtures").glob("api-*.json")}


def test_contrato_nao_tem_arquivo_sobrando_nem_faltando() -> None:
    assert set(_gerado()) == _versionados()


@pytest.mark.parametrize("nome", sorted(_versionados()))
def test_contrato_da_api_esta_atualizado(nome: str) -> None:
    gerado = _gerado()[nome]
    versionado = (RAIZ / "tests" / "contrato" / "fixtures" / nome).read_text(encoding="utf-8")
    assert versionado == gerado, (
        "a API mudou sem regenerar o contrato: uv run python scripts/gerar_contrato_api.py"
    )


def test_contrato_cobre_ambientes_e_wikilink() -> None:
    gerado = _gerado()
    assert '"compartilhado"' in gerado["api-arvore.json"]
    assert "[[" in gerado["api-nota.json"]


def test_contrato_nao_tem_segredo() -> None:
    for texto in _gerado().values():
        assert "argon2" not in texto
        assert "senha-do-contrato" not in texto
