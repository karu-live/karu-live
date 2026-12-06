"""Guarda de arquitetura: `api/app.py` só monta a aplicação; um arquivo por grupo de rotas."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
API = RAIZ / "src" / "karu" / "api"

METODOS_DE_ROTA = {
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "head",
    "options",
    "trace",
    "api_route",
    "route",
    "websocket",
    "websocket_route",
    "add_api_route",
    "add_route",
    "add_api_websocket_route",
    "add_websocket_route",
    "mount",
}


def declaracoes_de_rota(fonte: str) -> list[str]:
    """Decoradores e chamadas que registram rota, em qualquer lugar do módulo."""
    achadas: list[str] = []
    for no in ast.walk(ast.parse(fonte)):
        if (
            isinstance(no, ast.Call)
            and isinstance(no.func, ast.Attribute)
            and no.func.attr in METODOS_DE_ROTA
        ):
            achadas.append(f"linha {no.lineno}: .{no.func.attr}(...)")
    return achadas


def test_app_nao_declara_rota() -> None:
    achadas = declaracoes_de_rota((API / "app.py").read_text(encoding="utf-8"))
    assert achadas == [], f"app.py só monta a aplicação; mova a rota para um router: {achadas}"


@pytest.mark.parametrize(
    "fonte",
    [
        "@app.get('/x')\ndef f(): ...",
        "@app.post('/x')\ndef f(): ...",
        "def g(app):\n    @app.delete('/x')\n    def f(): ...",
        "app.add_api_route('/x', f)",
        "app.add_route('/x', f)",
        "@app.api_route('/x', methods=['GET'])\ndef f(): ...",
        "@app.websocket('/x')\nasync def f(ws): ...",
        "app.mount('/x', outro)",
    ],
)
def test_a_guarda_enxerga_cada_forma_de_declarar_rota(fonte: str) -> None:
    assert declaracoes_de_rota(fonte)


def test_include_router_nao_conta_como_rota() -> None:
    assert declaracoes_de_rota("app.include_router(r)\napp.add_middleware(M)") == []


@pytest.mark.parametrize(
    ("arquivo", "caminho"),
    [
        ("cofre.py", "/api/v1/cofre/arvore"),
        ("cofre.py", "/api/v1/cofre/nota"),
        ("tarefas.py", "/api/v1/tarefas/painel"),
        ("busca.py", "/api/v1/busca"),
        ("escrita.py", "/api/v1/escrita/recibos"),
        ("escrita_tarefas.py", "/api/v1/tarefas/marcar"),
        ("sessao.py", "/api/v1/sessao"),
    ],
)
def test_cada_grupo_mora_no_seu_arquivo(arquivo: str, caminho: str) -> None:
    assert f'"{caminho}' in (API / arquivo).read_text(encoding="utf-8")
    # `protecao.py` só cita a rota para o limite de corpo; a escrita da nota (PUT/POST) vive em
    # `escrita.py`, separada da leitura (GET) de `cofre.py`.
    permitidos = {"protecao.py"} | ({"escrita.py"} if caminho == "/api/v1/cofre/nota" else set())
    for outro in API.glob("*.py"):
        if outro.name != arquivo:
            assert f'"{caminho}"' not in outro.read_text(encoding="utf-8") or (
                outro.name in permitidos
            ), outro.name
