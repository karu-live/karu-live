"""Marcas de estado no cabeçalho da nota (arquivar e ativar/desativar), preservando o corpo."""

import re
import unicodedata

# `status` que tira o projeto ou a área do "a fazer" (comparação sem acento nem caixa).
STATUS_FORA_DO_A_FAZER = frozenset({"inativo", "pausado", "concluido", "arquivado"})
STATUS_ESCOLHIVEIS = ("ativo", "inativo")


def normalizar_status(valor: object) -> str:
    texto = unicodedata.normalize("NFD", str(valor if valor is not None else "").lower())
    return "".join(c for c in texto if not unicodedata.combining(c)).strip()


def fora_do_a_fazer(status: object) -> bool:
    """Inativo, pausado, concluído ou arquivado: não manda tarefa para o "a fazer"."""
    return normalizar_status(status) in STATUS_FORA_DO_A_FAZER


def _aplicar_marcas(antes: bytes, marcas_linhas: list[bytes], chaves: tuple[str, ...]) -> bytes:
    """Troca no cabeçalho as linhas de `chaves` por `marcas_linhas` (cria o cabeçalho se faltar)."""
    quebra = b"\r\n" if antes.startswith(b"---\r\n") else b"\n"
    marcas = quebra.join(marcas_linhas)
    frente = re.match(rb"\A---\r?\n(.*?)(^---(?:\r?\n|$))", antes, re.S | re.M)
    if frente is None:
        return b"---" + quebra + marcas + quebra + b"---" + quebra + quebra + antes
    padrao = re.compile(rb"^(?:" + b"|".join(c.encode() for c in chaves) + rb")\s*:")
    mantidas: list[bytes] = []
    posicao: int | None = None
    pular = False
    for linha in frente[1].splitlines():
        if padrao.match(linha):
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


def marcar_arquivamento(antes: bytes, quando: str, quem: str) -> bytes:
    return _aplicar_marcas(
        antes,
        [
            b"status: arquivado",
            f"arquivado_em: {quando}".encode(),
            f"arquivado_por: {quem}".encode(),
        ],
        ("status", "arquivado_em", "arquivado_por"),
    )


def marcar_status(antes: bytes, status: str) -> bytes:
    """Grava `status: ativo` ou `status: inativo`; o resto do cabeçalho e o corpo ficam iguais."""
    if status not in STATUS_ESCOLHIVEIS:
        raise ValueError("Estado inválido: use ativo ou inativo.")
    return _aplicar_marcas(antes, [f"status: {status}".encode()], ("status",))
