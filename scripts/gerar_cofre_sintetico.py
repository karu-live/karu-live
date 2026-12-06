"""Gera o cofre sintético (fictício e determinístico) usado nos casos dourados.

    uv run python scripts/gerar_cofre_sintetico.py <pasta> [--notas 5000] [--semente N]

A pasta tem de ser nova ou vazia e fica **fora do repositório**.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from karu.ia.cofre_sintetico import NOTAS_PADRAO, SEMENTE_PADRAO, gerar


def principal() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pasta", type=Path)
    parser.add_argument("--notas", type=int, default=NOTAS_PADRAO)
    parser.add_argument("--semente", type=int, default=SEMENTE_PADRAO)
    args = parser.parse_args()
    raiz = Path(__file__).resolve().parents[1]
    if args.pasta.resolve().is_relative_to(raiz):
        print("A pasta do cofre sintético precisa ficar fora do repositório.", file=sys.stderr)
        return 2
    if args.pasta.exists() and any(args.pasta.iterdir()):
        print("A pasta precisa ser nova ou estar vazia.", file=sys.stderr)
        return 2
    resumo = gerar(args.pasta, args.notas, args.semente)
    print(f"{resumo.notas} notas em {args.pasta} (semente {args.semente}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
