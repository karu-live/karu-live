"""O Syncthing: se a pasta é sincronizada (`.stfolder`) e quais arquivos estão em conflito."""

from __future__ import annotations

from pathlib import Path

from karu.doctor.modelo import Item, aviso, ok
from karu.doctor.varredura import Varredura

AREA = "O Syncthing"
MAXIMO_LISTADO = 20


def verificar(cofre: Path, varredura: Varredura) -> list[Item]:
    itens: list[Item] = []
    if (cofre / ".stfolder").exists():
        itens.append(
            ok("syncthing.pasta", AREA, "A pasta está marcada pelo Syncthing (.stfolder).")
        )
    else:
        itens.append(
            ok(
                "syncthing.pasta",
                AREA,
                "Não vi sinal do Syncthing (.stfolder) nesta pasta; tudo bem se você não "
                "sincroniza.",
            )
        )
    if varredura.conflitos:
        itens.append(
            aviso(
                "syncthing.conflitos",
                AREA,
                f"{len(varredura.conflitos)} arquivo(s) em conflito de sincronização.",
                "Abra o arquivo e a cópia `.sync-conflict-...`, fique com a versão "
                "certa e apague a outra.",
                *varredura.conflitos[:MAXIMO_LISTADO],
            )
        )
    else:
        itens.append(ok("syncthing.conflitos", AREA, "Nenhum conflito de sincronização."))
    return itens
