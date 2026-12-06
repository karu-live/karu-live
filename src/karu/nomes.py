"""Nomes portáveis de arquivos e pastas criados a partir de títulos."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from datetime import UTC, datetime

LIMITE = 100
_RESERVADOS = {"con", "prn", "aux", "nul"} | {
    f"{prefixo}{i}" for prefixo in ("com", "lpt") for i in range(1, 10)
}


def nome_do_titulo(
    titulo: str, *, repeticao: int = 0, pasta: bool = False, agora: datetime | None = None
) -> str:
    """Não acessa disco. O chamador tenta a criação exclusiva e repete em colisão."""
    if repeticao < 0:
        raise ValueError("Repetição inválida")
    decomposto = unicodedata.normalize("NFKD", titulo).lower()
    sem_acentos = "".join(c for c in decomposto if not unicodedata.combining(c))
    base = re.sub("[^a-z0-9]+", "-", sem_acentos).strip("-")
    if not re.search("[a-z]", base):
        base = f"nota-{(agora or datetime.now(UTC)):%Y%m%d-%H%M}"
    if base in _RESERVADOS:
        base = f"nota-{base}"
    sufixo = f"-{repeticao + 1}" if repeticao else ""
    extensao = "" if pasta else ".md"
    return base[: LIMITE - len(sufixo) - len(extensao)].rstrip("-") + sufixo + extensao


def wikilink(caminho: str, titulo: str) -> str:
    """Alvo real, sem extensão, e rótulo humano sem delimitadores de wikilink."""
    rotulo = re.sub(r"[\[\]|\r\n]", " ", titulo).strip()
    return f"[[{caminho.removesuffix('.md')}|{rotulo}]]"


class IndiceWikilinks:
    """Resolução do servidor: mesma precedência de indice-cofre.ts do Portal."""

    def __init__(self, notas: Iterable[tuple[str, str, list[str]]]) -> None:
        self.exatos: set[str] = set()
        self.canonicos: dict[str, set[str]] = {}
        self.alvos: dict[str, set[str]] = {}
        for caminho, titulo, aliases in notas:
            self.exatos.add(caminho)
            self.canonicos.setdefault(unicodedata.normalize("NFC", caminho), set()).add(caminho)
            for alvo in (caminho, caminho.rsplit("/", 1)[-1], titulo, *aliases):
                self.alvos.setdefault(self._chave(alvo), set()).add(caminho)

    @staticmethod
    def _chave(alvo: str) -> str:
        chave = alvo.strip().replace("\\", "/").strip("/")
        return unicodedata.normalize("NFC", re.sub(r"\.md$", "", chave, flags=re.I).lower())

    @staticmethod
    def _unico(destinos: set[str] | None) -> str | None:
        return next(iter(destinos)) if destinos and len(destinos) == 1 else None

    def _resolver(self, alvo: str) -> str | None:
        completo = alvo if alvo.endswith(".md") else alvo + ".md"
        if completo in self.exatos:
            return completo
        return self._unico(
            self.canonicos.get(unicodedata.normalize("NFC", completo))
        ) or self._unico(self.alvos.get(self._chave(alvo)))

    def resolver(self, alvo: str) -> str | None:
        literal = alvo.strip()
        return self._resolver(literal) or self._resolver(literal.split("#", 1)[0])
