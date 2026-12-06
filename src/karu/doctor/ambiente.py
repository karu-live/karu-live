"""O ambiente: versões de Python e do Karu, e o espaço em disco do cofre e do estado."""

from __future__ import annotations

import shutil
import sys
from collections.abc import Callable
from importlib.util import find_spec
from pathlib import Path

from karu import __version__
from karu.doctor.modelo import Item, aviso, erro, ok

AREA = "O ambiente"
MINIMO_PYTHON = (3, 12)
GIB = 1024**3
MIB = 1024**2


def _onde_medir(caminho: Path) -> Path:
    atual = caminho
    while not atual.exists() and atual != atual.parent:
        atual = atual.parent
    return atual


def verificar(
    cofre: Path,
    estado: Path,
    versao_python: tuple[int, int, int] | None = None,
    livre: Callable[[Path], int] | None = None,
) -> list[Item]:
    v = versao_python or (sys.version_info.major, sys.version_info.minor, sys.version_info.micro)
    texto_py = ".".join(map(str, v))
    itens: list[Item] = []
    if v[:2] < MINIMO_PYTHON:
        itens.append(
            erro(
                "ambiente.python",
                AREA,
                f"O Python {texto_py} é antigo demais (preciso do 3.12).",
                "Instale o Python 3.12 e rode o Karu por ele (`uv sync` cuida disso).",
            )
        )
    else:
        itens.append(ok("ambiente.python", AREA, f"Python {texto_py}."))
    itens.append(ok("ambiente.karu", AREA, f"Karu {__version__}."))
    voz = "instalada" if find_spec("edge_tts") else "desligada, usando a voz do navegador"
    itens.append(ok("ambiente.voz", AREA, f"Voz neural (edge-tts): {voz}"))
    medir = livre or (lambda p: shutil.disk_usage(_onde_medir(p)).free)
    for id_, nome, pasta in (("cofre", "do cofre", cofre), ("estado", "do estado", estado)):
        try:
            sobra = medir(pasta)
        except OSError:
            itens.append(
                aviso(
                    f"ambiente.disco_{id_}",
                    AREA,
                    f"Não consegui medir o espaço em disco {nome}.",
                    "Confira se o disco está montado.",
                )
            )
            continue
        texto = f"{sobra / GIB:.1f} GiB livres no disco {nome}."
        if sobra < 200 * MIB:
            itens.append(
                erro(
                    f"ambiente.disco_{id_}",
                    AREA,
                    f"Quase sem espaço: {texto}",
                    "Libere espaço: sem ele, as notas e os recibos não são gravados com segurança.",
                )
            )
        elif sobra < GIB:
            itens.append(
                aviso(
                    f"ambiente.disco_{id_}",
                    AREA,
                    f"Pouco espaço: {texto}",
                    "Libere espaço antes que acabe.",
                )
            )
        else:
            itens.append(ok(f"ambiente.disco_{id_}", AREA, texto))
    return itens
