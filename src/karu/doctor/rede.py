"""`--rede`: só testa se dá para **chegar** ao provedor de IA e ao Telegram.

Abre uma conexão TLS com tempo limite e fecha: não envia nenhuma requisição, então a chave e o token
nunca saem daqui; e não mostra nada do que o servidor responder.
"""

from __future__ import annotations

import socket
import ssl
import time
from collections.abc import Callable
from urllib.parse import urlsplit

from karu.doctor.modelo import Item, aviso, ok

AREA = "A rede (opcional)"
TEMPO_LIMITE = 5.0
PROVEDOR_PADRAO = "https://openrouter.ai/api/v1"
TELEGRAM = "https://api.telegram.org"

Conectar = Callable[[str, int, float], None]


def conectar_tls(host: str, porta: int, tempo_limite: float) -> None:
    """Handshake TLS e nada mais."""
    contexto = ssl.create_default_context()
    with (
        socket.create_connection((host, porta), timeout=tempo_limite) as bruto,
        contexto.wrap_socket(bruto, server_hostname=host),
    ):
        return


def verificar(
    url_provedor: str = PROVEDOR_PADRAO,
    conectar: Conectar = conectar_tls,
    relogio: Callable[[], float] = time.monotonic,
) -> list[Item]:
    alvos = (
        ("rede.provedor", "o provedor de IA", url_provedor),
        ("rede.telegram", "o Telegram", TELEGRAM),
    )
    itens: list[Item] = []
    for id_, nome, url in alvos:
        partes = urlsplit(url)
        host = partes.hostname or ""
        porta = partes.port or 443
        inicio = relogio()
        try:
            conectar(host, porta, TEMPO_LIMITE)
        except (OSError, ssl.SSLError):
            itens.append(
                aviso(
                    id_,
                    AREA,
                    f"Não consegui chegar a {nome} ({host}).",
                    "Confira a internet, o DNS e o firewall desta máquina.",
                )
            )
            continue
        itens.append(
            ok(
                id_,
                AREA,
                f"Consigo chegar a {nome} ({host}) em {(relogio() - inicio) * 1000:.0f} ms.",
            )
        )
    return itens
