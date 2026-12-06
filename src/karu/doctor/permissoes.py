"""Leitura de permissões **sem abrir** o arquivo: `stat` e nada mais (nunca o conteúdo)."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Situacao:
    existe: bool
    regular: bool = False
    e_link: bool = False
    modo: int = 0

    @property
    def grupo_ou_outros_leem(self) -> bool:
        return bool(self.modo & 0o044)

    @property
    def grupo_ou_outros_escrevem(self) -> bool:
        return bool(self.modo & 0o022)

    @property
    def restrito(self) -> bool:
        """Sem nenhum acesso para o grupo e para os outros (600 ou 700)."""
        return not self.modo & 0o077


def olhar(caminho: Path) -> Situacao:
    try:
        info = os.lstat(caminho)
    except FileNotFoundError:
        return Situacao(False)
    return Situacao(
        True, stat.S_ISREG(info.st_mode), stat.S_ISLNK(info.st_mode), stat.S_IMODE(info.st_mode)
    )


def dentro_de(caminho: Path, pasta: Path) -> bool:
    real = Path(os.path.realpath(caminho))
    raiz = Path(os.path.realpath(pasta))
    return real == raiz or real.is_relative_to(raiz)


def modo_texto(modo: int) -> str:
    return f"{modo:03o}"
