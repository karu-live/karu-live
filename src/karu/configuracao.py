"""Arquivos de configuração da instalação e seleção de fonte de segredos."""

from __future__ import annotations

import fcntl
import json
import os
import re
import stat
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from karu.ia.chave import ErroChave

PENDENCIA_IA = ".ia-pendente"


def pasta_config() -> Path:
    return Path.home() / ".config" / "karu"


def fonte(
    explicito: Path | None, variavel: str, nome: str, ambiente: Mapping[str, str]
) -> Path | None:
    if explicito is not None or ambiente.get(variavel, "").strip():
        return explicito
    padrao = pasta_config() / nome
    return padrao if os.path.lexists(padrao) else None


@contextmanager
def leitura_ia() -> Iterator[bool]:
    try:
        fd = os.open(pasta_config(), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        # A busca dos padrões usa a próxima invocação se a pasta ainda não existe.
        yield False
        return
    except OSError:
        raise ErroChave("não consegui abrir a pasta de configuração.") from None
    try:
        fcntl.flock(fd, fcntl.LOCK_SH)
        if os.path.lexists(pasta_config() / PENDENCIA_IA):
            raise ErroChave("configuração da IA incompleta: rode karu ia configurar novamente.")
        yield True
    finally:
        os.close(fd)


def validar_ia(url: str, modelo: str) -> None:
    try:
        partes = urlsplit(url)
        porta = partes.port
        if (
            partes.scheme != "https"
            or not partes.hostname
            or partes.username is not None
            or (porta is not None and porta == 0)
            or not re.fullmatch(r"https://[A-Za-z0-9.:[\]_-]+(?:/[A-Za-z0-9._~/-]*)?", url)
        ):
            raise ValueError
        if not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,200}", modelo):
            raise ValueError
    except ValueError:
        raise ErroChave(
            "informe uma URL HTTPS sem credenciais e um identificador de modelo válido."
        ) from None


def ler_ia(cofre: Path | None) -> dict[str, str]:
    caminho = pasta_config() / "ia.conf"
    if not os.path.lexists(caminho):
        return {}
    try:
        if cofre is not None and caminho.resolve().is_relative_to(cofre.resolve()):
            raise ValueError
        fd = os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as arquivo:
            info = os.fstat(arquivo.fileno())
            if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
                raise ValueError
            dados = json.loads(arquivo.read(4096))
        url, modelo = dados["url"], dados["modelo"]
        validar_ia(url, modelo)
        return {"url": url, "modelo": modelo}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ErroChave("não consegui ler a configuração do provedor (ia.conf).") from None
