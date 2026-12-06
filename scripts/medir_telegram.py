"""Medição sem rede, com cofre sintético e custo TLS explicitamente simulado.

    uv run python scripts/medir_telegram.py

Não lê token nem cofre real. O cenário sem reuso modela o transporte anterior.
"""

from __future__ import annotations

import json
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from karu.busca import Busca
from karu.membros import Pessoa, criar_configuracao
from karu.telegram import vinculos
from karu.telegram.bot import Bot
from karu.telegram.cliente import ClienteTelegram, TransporteHttp


def medir_transporte(*, reusar: bool) -> None:
    total = 0.0
    conexoes = 0

    class Conexao:
        sock = None

        def __init__(self, *_a: Any, **_k: Any) -> None:
            self.aberta = False

        def request(self, *_a: Any, **_k: Any) -> None:
            nonlocal total, conexoes
            if not self.aberta:
                conexoes += 1
                total += 200  # milissegundos simulados para abrir TLS
                self.aberta = True
            total += 50  # milissegundos simulados por chamada

        def getresponse(self) -> Any:
            return self

        status = 200

        def read(self) -> bytes:
            return json.dumps({"ok": True, "result": []}).encode()

        def close(self) -> None:
            self.aberta = False

    with patch("http.client.HTTPSConnection", Conexao):
        transporte = TransporteHttp("token-ficticio")
        cliente = ClienteTelegram(transporte)
        for _ in range(2):
            for metodo in ("getUpdates", "sendMessage"):
                if not reusar:
                    transporte.fechar()
                inicio = total
                if metodo == "getUpdates":
                    cliente.buscar_atualizacoes(0)
                else:
                    cliente.enviar(1, "resposta ficticia")
                print(f"{metodo}={total - inicio:.0f} ms simulados")
        transporte.fechar()
    print(f"reuso={reusar}: {conexoes} conexões, {total:.0f} ms simulados")


def medir_processamento() -> None:
    class SemRede:
        def chamar(self, *_a: Any, **_k: Any) -> Any:
            return True

    with tempfile.TemporaryDirectory(prefix="karu-telegram-") as pasta:
        base = Path(pasta)
        cofre = base / "cofre"
        criar_configuracao(cofre, [Pessoa("usuario1", "usuario1", "Usuario 1")])
        bot = Bot(cofre, Busca(cofre, base / "estado"), ClienteTelegram(SemRede()))
        medidas: dict[str, list[float]] = {"vincular": [], "desvincular": []}
        for _ in range(100):
            codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
            for comando, argumento in (("vincular", codigo), ("desvincular", "")):
                atualizacao = {
                    "message": {
                        "chat": {"id": 1, "type": "private"},
                        "from": {"is_bot": False},
                        "text": f"/{comando} {argumento}",
                    }
                }
                inicio = time.perf_counter()
                bot.tratar(atualizacao)
                medidas[comando].append((time.perf_counter() - inicio) * 1000)
        for comando, tempos in medidas.items():
            print(
                f"/{comando}: n=100 mediana={statistics.median(tempos):.3f} ms "
                f"p95={sorted(tempos)[94]:.3f} ms (transporte instantâneo)"
            )


if __name__ == "__main__":
    medir_transporte(reusar=False)
    medir_transporte(reusar=True)
    medir_processamento()
