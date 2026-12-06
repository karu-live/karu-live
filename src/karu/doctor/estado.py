"""A pasta de estado (sessões, índice de busca): fora do cofre, permissões e o índice íntegro."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from karu.busca import VERSAO_INDICE, caminho_indice
from karu.doctor import permissoes
from karu.doctor.modelo import Item, aviso, erro, ok
from karu.sessoes import ErroEstado, validar_estado

AREA = "A pasta de estado"
SUFIXOS = {".json", ".jsonl", ".sqlite", ".lock"}


def verificar(cofre: Path, estado: Path) -> list[Item]:
    try:
        validar_estado(estado, cofre)
    except ErroEstado:
        return [
            erro(
                "estado.fora_do_cofre",
                AREA,
                "A pasta de estado está dentro do cofre (ou o cofre dentro dela).",
                "Use outra pasta em --estado, fora do cofre e fora do Syncthing "
                "(o padrão é ~/.local/state/karu).",
            )
        ]
    itens = [ok("estado.fora_do_cofre", AREA, "A pasta de estado fica fora do cofre.")]
    situacao = permissoes.olhar(estado)
    if not situacao.existe:
        itens.append(
            ok(
                "estado.pasta",
                AREA,
                "A pasta de estado ainda não existe: ela nasce quando você abre o Karu.",
            )
        )
        return itens
    if not estado.is_dir():
        itens.append(
            erro(
                "estado.pasta",
                AREA,
                "O caminho do estado existe, mas não é uma pasta.",
                "Aponte --estado para uma pasta (ou apague esse arquivo).",
            )
        )
        return itens
    if not situacao.restrito:
        itens.append(
            aviso(
                "estado.permissao",
                AREA,
                f"A pasta de estado está aberta para outros usuários (permissão "
                f"{permissoes.modo_texto(situacao.modo)}).",
                f"Rode: chmod 700 {estado}",
            )
        )
    else:
        itens.append(ok("estado.permissao", AREA, "A pasta de estado tem permissão restrita."))
    abertos = [
        p.name
        for p in sorted(estado.iterdir())
        if p.is_file() and p.suffix in SUFIXOS and not permissoes.olhar(p).restrito
    ]
    if abertos:
        itens.append(
            aviso(
                "estado.arquivos",
                AREA,
                f"{len(abertos)} arquivo(s) de estado com permissão aberta.",
                f"Rode: chmod 600 {estado}/*.json {estado}/*.sqlite",
                *abertos[:5],
            )
        )
    itens.append(_indice(cofre, estado))
    return itens


def _indice(cofre: Path, estado: Path) -> Item:
    arquivo = caminho_indice(cofre, estado)
    if not arquivo.exists():
        return ok(
            "estado.indice",
            AREA,
            "O índice da busca ainda não foi criado: ele nasce na primeira busca.",
        )
    problema = _problema_do_indice(arquivo)
    if problema is None:
        return ok("estado.indice", AREA, "O índice da busca está íntegro.")
    return aviso(
        "estado.indice",
        AREA,
        f"O índice da busca {problema}.",
        "Não precisa fazer nada: ele é refeito sozinho na próxima busca. "
        f"Para forçar agora, apague {arquivo.name} da pasta de estado.",
    )


def _problema_do_indice(arquivo: Path) -> str | None:
    """`None` se está bom. Abre só para leitura; nunca altera nem refaz."""
    try:
        con = sqlite3.connect(f"file:{arquivo}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error:
        return "não abre"
    try:
        if con.execute("PRAGMA quick_check").fetchone() != ("ok",):
            return "está corrompido"
        linha = con.execute("SELECT valor FROM meta WHERE chave = 'versao'").fetchone()
        if linha is None or str(linha[0]) != str(VERSAO_INDICE):
            return "é de uma versão antiga"
    except sqlite3.Error:
        return "está corrompido ou fora do formato"
    finally:
        con.close()
    return None
