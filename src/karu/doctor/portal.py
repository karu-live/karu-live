"""O Portal: o build existe, está inteiro e acompanha a versão instalada."""

from __future__ import annotations

import json
import re
from pathlib import Path

from karu import __version__
from karu.doctor import permissoes
from karu.doctor.modelo import Item, aviso, erro, ok

AREA = "O Portal"
_REFERENCIA = re.compile(r"""(?:src|href)=["'](/[^"'#?]+)["']""")
PASSO = "Gere o build com: npm --prefix portal run build"


def _mais_novo(pasta: Path) -> float:
    mtime = 0.0
    for p in pasta.rglob("*"):
        if p.is_file() and "node_modules" not in p.parts:
            mtime = max(mtime, p.stat().st_mtime)
    return mtime


def verificar(portal: Path) -> list[Item]:
    index = portal / "index.html"
    if not permissoes.olhar(index).regular:
        return [
            erro("portal.build", AREA, "O Portal ainda não foi gerado (falta o index.html).", PASSO)
        ]
    try:
        html = index.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return [erro("portal.build", AREA, "Não consegui ler o index.html do Portal.", PASSO)]
    ausentes = [
        r
        for r in dict.fromkeys(_REFERENCIA.findall(html))
        if not permissoes.olhar(portal / r.lstrip("/")).regular
    ]
    if ausentes:
        return [
            erro(
                "portal.build",
                AREA,
                f"O build do Portal está incompleto: faltam {len(ausentes)} arquivo(s).",
                PASSO,
                *ausentes[:5],
            )
        ]
    itens = [ok("portal.build", AREA, "O build do Portal existe e está inteiro.")]
    itens.append(_versao(portal))
    return [i for i in itens if i is not None]


def _versao(portal: Path) -> Item:
    """Compara com o código-fonte do Portal e com a versão instalada, quando ele está por perto."""
    fonte = portal.parent  # `portal/` ao lado de `portal/dist`
    pacote = fonte / "package.json"
    src = fonte / "src"
    tem_pacote = permissoes.olhar(pacote).regular
    if not tem_pacote and not src.is_dir():
        return ok(
            "portal.versao", AREA, "Sem o código-fonte do Portal ao lado, não comparei versões."
        )
    if tem_pacote:
        try:
            versao_fonte = str(json.loads(pacote.read_text(encoding="utf-8")).get("version", ""))
        except (OSError, ValueError, AttributeError):
            versao_fonte = ""
        if versao_fonte and versao_fonte != __version__:
            return aviso(
                "portal.versao",
                AREA,
                f"O Portal é da versão {versao_fonte} e o Karu instalado é o {__version__}.",
                "Atualize os dois juntos e gere o build de novo.",
            )
    if src.is_dir() and _mais_novo(src) > (portal / "index.html").stat().st_mtime:
        return aviso(
            "portal.versao", AREA, "O build do Portal é mais antigo que o código-fonte.", PASSO
        )
    return ok("portal.versao", AREA, f"O Portal acompanha a versão instalada ({__version__}).")
