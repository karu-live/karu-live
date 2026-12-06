"""O token do bot: de `KARU_TELEGRAM_TOKEN` ou de um arquivo fora do cofre com permissão 600.

Cada instalação cria o próprio bot no BotFather. O token nunca aparece em mensagem de erro, log
ou URL registrada; `mascarar` apaga qualquer rastro dele de um texto.
"""

from __future__ import annotations

import os
import re
import stat
from collections.abc import Mapping
from pathlib import Path

VARIAVEL = "KARU_TELEGRAM_TOKEN"
_FORMATO = re.compile(r"\d{5,20}:[A-Za-z0-9_-]{20,100}")
_RASTRO = re.compile(r"bot\d{5,20}:[A-Za-z0-9_-]{10,}")


class ErroToken(ValueError):
    """Token ausente, ilegível ou fora do formato. A mensagem nunca traz o token."""


def valido(token: str) -> bool:
    return _FORMATO.fullmatch(token) is not None


def mascarar(texto: str, token: str | None = None) -> str:
    """Troca o token (e qualquer `bot<id>:<segredo>` de URL) por `***`."""
    if token:
        texto = texto.replace(token, "***")
    return _RASTRO.sub("bot***", texto)


def _ler_arquivo(arquivo: Path, cofre: Path) -> str:
    # O arquivo do token não pode ficar dentro do cofre (iria para a sincronização).
    if Path(os.path.realpath(arquivo.parent)).is_relative_to(Path(os.path.realpath(cofre))):
        raise ErroToken("o arquivo do token precisa ficar fora do cofre.")
    try:
        descritor = os.open(arquivo, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as erro:
        raise ErroToken(f"não consegui abrir o arquivo do token ({erro.strerror}).") from None
    with os.fdopen(descritor, "rb") as aberto:
        info = os.fstat(aberto.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ErroToken("o arquivo do token precisa ser um arquivo comum.")
        if stat.S_IMODE(info.st_mode) != 0o600:
            raise ErroToken("o arquivo do token precisa ter permissão 600 (chmod 600 <arquivo>).")
        bruto = aberto.read(513)
    try:
        return bruto.decode("utf-8").strip() if len(bruto) <= 512 else ""
    except UnicodeDecodeError:
        raise ErroToken("o arquivo do token não é texto.") from None


def ler_token(arquivo: Path | None, cofre: Path, ambiente: Mapping[str, str] | None = None) -> str:
    """Token do bot. Com `arquivo`, vale o arquivo; sem ele, a variável de ambiente."""
    env = os.environ if ambiente is None else ambiente
    if arquivo is not None:
        token = _ler_arquivo(arquivo, cofre)
    else:
        token = env.get(VARIAVEL, "").strip()
        if not token:
            raise ErroToken(
                f"falta o token do bot: defina {VARIAVEL} ou use --token-arquivo <arquivo>."
            )
    if not valido(token):
        raise ErroToken("o token do bot está fora do formato esperado (123456:ABC...).")
    return token
