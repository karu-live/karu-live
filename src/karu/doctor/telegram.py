"""O Telegram: o token (fonte e formato) e quantas pessoas estão vinculadas."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path

from karu.configuracao import fonte
from karu.doctor.modelo import Item, aviso, ok
from karu.doctor.segredos import avaliar_segredo
from karu.telegram.token import VARIAVEL, ler_token

AREA = "O Telegram"


def verificar(
    cofre: Path,
    token_arquivo: Path | None,
    ambiente: Mapping[str, str] | None = None,
) -> list[Item]:
    env = os.environ if ambiente is None else ambiente
    itens = [
        avaliar_segredo(
            "telegram.token",
            AREA,
            "Telegram: token",
            VARIAVEL,
            fonte(token_arquivo, VARIAVEL, "telegram.token", env),
            cofre,
            env,
            ler=ler_token,
            descrever=lambda origem, _: f"Telegram: token configurado ({origem}).",
            ausente=(
                "Telegram: não configurado.",
                "Para ligar, rode karu telegram configurar.",
            ),
        )
    ]
    itens.append(_vinculos(cofre))
    return itens


def _vinculos(cofre: Path) -> Item:
    arquivo = cofre / "_karu" / "telegram.json"
    if not arquivo.is_file():
        return ok("telegram.vinculos", AREA, "Nenhuma pessoa vinculou o Telegram ainda.")
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        total = len(dados["vinculos"])
    except (OSError, ValueError, KeyError, TypeError):
        return aviso(
            "telegram.vinculos",
            AREA,
            "Não consegui ler o arquivo de vínculos do Telegram.",
            "Peça a cada pessoa para vincular de novo pelo Portal (menu da pessoa, Telegram).",
        )
    quantas = "Nenhuma pessoa vinculou" if total == 0 else f"{total} pessoa(s) vinculada(s)"
    return ok("telegram.vinculos", AREA, f"{quantas} ao Telegram.")
