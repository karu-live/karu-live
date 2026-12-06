"""Marcas do arquivamento da v1, preservando o corpo e as quebras originais."""

import re


def marcar_arquivamento(antes: bytes, quando: str, quem: str) -> bytes:
    quebra = b"\r\n" if antes.startswith(b"---\r\n") else b"\n"
    marcas = quebra.join(
        [
            b"status: arquivado",
            f"arquivado_em: {quando}".encode(),
            f"arquivado_por: {quem}".encode(),
        ]
    )
    frente = re.match(rb"\A---\r?\n(.*?)(^---(?:\r?\n|$))", antes, re.S | re.M)
    if frente is None:
        return b"---" + quebra + marcas + quebra + b"---" + quebra + quebra + antes
    mantidas: list[bytes] = []
    posicao: int | None = None
    pular = False
    for linha in frente[1].splitlines():
        if re.match(rb"^(?:status|arquivado_em|arquivado_por)\s*:", linha):
            if posicao is None:
                posicao = len(mantidas)
            pular = True
            continue
        if pular and linha[:1] in (b" ", b"\t", b"-") and linha.strip():
            continue
        pular = False
        mantidas.append(linha)
    indice = posicao if posicao is not None else 0
    meta = quebra.join([*mantidas[:indice], marcas, *mantidas[indice:]])
    return b"---" + quebra + meta + quebra + antes[frente.start(2) :]
