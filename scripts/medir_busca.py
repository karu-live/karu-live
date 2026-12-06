"""Mede a busca num cofre sintético: primeira indexação, atualização e consulta.

    uv run python scripts/medir_busca.py [quantidade de notas]

Cria tudo em uma pasta temporária (fora do cofre real) e apaga no fim.
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from karu.busca import Busca
from karu.membros import Pessoa, criar_configuracao

PALAVRAS = [
    "fermentação",
    "farinha",
    "água",
    "sal",
    "hábito",
    "corrida",
    "planta",
    "sombra",
    "horta",
    "cozinha",
    "leitura",
    "projeto",
    "área",
    "tarefa",
    "mercado",
    "receita",
    "pão",
    "massa",
    "forno",
    "treino",
    "saúde",
    "jardim",
    "vaso",
    "adubo",
]


def main(total: int) -> None:
    with tempfile.TemporaryDirectory(dir=Path.home() / ".cache") as base_txt:
        base = Path(base_txt)
        cofre = base / "cofre"
        criar_configuracao(
            cofre, [Pessoa(f"usuario{i}", f"usuario{i}", f"Usuario {i}") for i in (1, 2, 3)]
        )
        for i in range(total):
            amb = f"usuario{i % 3 + 1}"
            pasta = cofre / amb / ("notas", "projetos", "areas")[i % 3] / f"g{i % 50}"
            pasta.mkdir(parents=True, exist_ok=True)
            corpo = " ".join(PALAVRAS[(i * 7 + k) % len(PALAVRAS)] for k in range(150))
            (pasta / f"nota-{i}.md").write_text(
                f"---\ntipo: nota\nambiente: {amb}\nautor: ia\ncriado: 2026-11-19T10:00\n"
                f"origem: medicao\n---\n\n# Nota {i} {PALAVRAS[i % len(PALAVRAS)]}\n\n{corpo}\n",
                encoding="utf-8",
            )
        busca = Busca(cofre, base / "estado", intervalo=0)
        t = time.perf_counter()
        n = busca.atualizar(forcar=True)
        print(f"primeira indexação de {n} notas: {time.perf_counter() - t:.2f} s")
        t = time.perf_counter()
        n = busca.atualizar(forcar=True)
        print(f"varredura sem mudanças ({n} reindexadas): {time.perf_counter() - t:.3f} s")
        for i in range(10):
            arq = cofre / f"usuario{i % 3 + 1}" / ("notas", "projetos", "areas")[i % 3]
            alvo = arq / f"g{i % 50}" / f"nota-{i}.md"
            alvo.write_text(
                alvo.read_text(encoding="utf-8") + "\nacréscimo novo\n", encoding="utf-8"
            )
        t = time.perf_counter()
        n = busca.atualizar(forcar=True)
        print(
            f"atualização com 10 notas mudadas ({n} reindexadas): {time.perf_counter() - t:.3f} s"
        )
        t = time.perf_counter()
        achados = busca.buscar("fermentacao massa")
        print(f"consulta ({len(achados)} resultados): {(time.perf_counter() - t) * 1000:.1f} ms")
        t = time.perf_counter()
        busca.buscar("acrescimo")
        print(f"consulta seguinte: {(time.perf_counter() - t) * 1000:.1f} ms")
        print(f"tamanho do índice: {busca.arquivo.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 5000)
