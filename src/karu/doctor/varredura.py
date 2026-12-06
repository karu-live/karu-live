"""Uma varredura só do cofre (sem seguir links): symlinks que saem dele, conflitos do Syncthing e
o total de notas. Compartilhada pelos verificadores do cofre e do Syncthing."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

LIMITE_ENTRADAS = 300_000
PULAR = {".git", ".stversions"}


@dataclass
class Varredura:
    notas: int = 0
    links_para_fora: list[str] = field(default_factory=list)
    conflitos: list[str] = field(default_factory=list)
    truncada: bool = False


def varrer(cofre: Path) -> Varredura:
    raiz = os.path.realpath(cofre)
    achado = Varredura()
    vistas = 0
    pilha = [raiz]
    while pilha:
        atual = pilha.pop()
        try:
            with os.scandir(atual) as entradas:
                lista = sorted(entradas, key=lambda e: e.name)
        except OSError:
            continue
        for e in lista:
            vistas += 1
            if vistas > LIMITE_ENTRADAS:
                achado.truncada = True
                return achado
            relativo = os.path.relpath(e.path, raiz)
            if e.is_symlink():
                alvo = os.path.realpath(e.path)
                if alvo != raiz and not alvo.startswith(raiz + os.sep):
                    achado.links_para_fora.append(relativo)
                continue
            if e.is_dir(follow_symlinks=False):
                if e.name not in PULAR:
                    pilha.append(e.path)
                continue
            if ".sync-conflict-" in e.name:
                achado.conflitos.append(relativo)
            if e.name.endswith(".md"):
                achado.notas += 1
    achado.conflitos.sort()
    achado.links_para_fora.sort()
    return achado
