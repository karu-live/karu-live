"""Ponte de teste por pipes: Portal -> cliente HTTP -> ASGI real -> cofre temporário.

Sem TCP, serviço externo, cofre real ou código substituído de escrita.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path

import fastapi.routing
import pytest_socket
import starlette.concurrency
from httpx import ASGITransport, AsyncClient

from karu.api import protecao
from karu.api.app import criar_app
from karu.autenticacao import Autenticador
from karu.credenciais import emitir_convite
from tests.test_vinculos_tela import QUEM, cenario


async def direto(func, *args, **kwargs):  # type: ignore[no-untyped-def]
    return func(*args, **kwargs)


async def executar() -> None:
    pytest_socket.disable_socket(allow_unix_socket=True)
    # Apenas o executor AnyIO é substituído, pois ele trava nesta sandbox.
    protecao.run_in_threadpool = direto
    fastapi.routing.run_in_threadpool = direto
    starlette.concurrency.run_in_threadpool = direto
    with tempfile.TemporaryDirectory(prefix="karu-fluxo-vinculos-") as tmp:
        cofre, servico, alvo, origens = cenario(Path(tmp), "area")
        autenticador = Autenticador(cofre, Path(tmp) / "estado")
        convite, _ = emitir_convite(cofre, QUEM.id)
        entrada = autenticador.primeiro_acesso(
            QUEM.id, convite, "senha-sintetica-bem-longa", lembrar=False, ip="teste"
        )
        async with AsyncClient(
            transport=ASGITransport(app=criar_app(cofre, autenticador)),
            base_url="http://127.0.0.1",
            headers={"Origin": "http://127.0.0.1"},
            cookies={"karu_sessao": entrada.token},
        ) as cliente:
            print(json.dumps({"pronto": True, "alvo": alvo, "origens": origens}), flush=True)
            for linha in sys.stdin:
                pedido = json.loads(linha)
                if pedido.get("fim"):
                    break
                if pedido.get("snapshot"):
                    dados = {
                        "arquivos": {
                            p.relative_to(cofre).as_posix(): p.read_text()
                            for p in cofre.rglob("*.md")
                        },
                        "recibos": [
                            {k: r.get(k) for k in ("id", "tipo", "quem", "como")}
                            for r in servico.escritor.nucleo().recibos()
                        ],
                    }
                    status = 200
                else:
                    resposta = await cliente.request(
                        pedido.get("metodo", "GET"),
                        pedido["rota"],
                        **({"json": pedido["corpo"]} if "corpo" in pedido else {}),
                    )
                    status = resposta.status_code
                    dados = resposta.json()
                print(
                    json.dumps({"id": pedido["id"], "status": status, "dados": dados}), flush=True
                )


if __name__ == "__main__":
    asyncio.run(executar())
