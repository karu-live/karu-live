"""A chave da API do modelo: variável de ambiente ou arquivo fora do cofre (permissão 600).

Nunca aparece em log, erro ou recibo. `mascarar` tira a chave de qualquer texto antes de ele sair.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from pathlib import Path

VARIAVEL = "KARU_IA_CHAVE"
TAMANHO_MINIMO = 12
TAMANHO_MAXIMO = 512


class ErroChave(ValueError):
    """A chave não pôde ser lida. A mensagem nunca traz a chave."""


class SemChave(ErroChave):
    """Não há chave configurada (o provedor real não pode ser usado)."""


def valida(chave: str) -> bool:
    return (
        TAMANHO_MINIMO <= len(chave) <= TAMANHO_MAXIMO
        and chave.isascii()
        and chave.isprintable()
        and not any(c.isspace() for c in chave)
    )


def ler_chave(
    arquivo: Path | None,
    cofre: Path,
    ambiente: Mapping[str, str] | None = None,
) -> str:
    """O arquivo explícito vale primeiro, seguido pela variável de ambiente."""
    env = os.environ if ambiente is None else ambiente
    da_variavel = (env.get(VARIAVEL) or "").strip()
    if arquivo is None and da_variavel:
        if not valida(da_variavel):
            raise ErroChave(f"a variável {VARIAVEL} não tem uma chave válida.")
        return da_variavel
    if arquivo is None:
        raise SemChave(f"defina {VARIAVEL} ou aponte um arquivo de chave (--chave-arquivo).")
    real = Path(os.path.realpath(arquivo))
    raiz = Path(os.path.realpath(cofre))
    if real == raiz or real.is_relative_to(raiz):
        raise ErroChave("o arquivo da chave não pode ficar dentro do cofre.")
    try:
        fd = os.open(arquivo, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as aberto:
            info = os.fstat(aberto.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise ErroChave("o arquivo da chave precisa ser um arquivo comum (sem atalho).")
            if stat.S_IMODE(info.st_mode) != 0o600:
                raise ErroChave("o arquivo da chave precisa ter permissão 600 (chmod 600).")
            bruto = aberto.read(4097)
        texto = bruto.decode("utf-8").strip() if len(bruto) <= 4096 else ""
    except FileNotFoundError:
        raise ErroChave("o arquivo da chave não existe.") from None
    except (OSError, UnicodeDecodeError):
        raise ErroChave("não consegui ler o arquivo da chave.") from None
    if not valida(texto):
        raise ErroChave("o arquivo da chave não tem uma chave válida.")
    return texto


def mascarar(texto: str, chave: str | None) -> str:
    """O texto sem a chave (nem inteira nem em pedaços de 8+ caracteres)."""
    if not chave:
        return texto
    saida = texto.replace(chave, "[chave]")
    for tamanho in (len(chave) - 1, 16, 8):
        if 8 <= tamanho < len(chave):
            saida = saida.replace(chave[:tamanho], "[chave]").replace(chave[-tamanho:], "[chave]")
    return saida
