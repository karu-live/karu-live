"""Primitivas Linux: descritores sem atalhos, flock e publicação atômica.

Portado do caminho de escrita de propostas da v1, sem configuração global.
"""

import fcntl
import os
import stat
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path


class PublicacaoIncompleta(OSError):
    """A mudança está visível, mas sua sincronização/limpeza falhou."""


def validar_relativo(rel: str) -> None:
    if (
        not rel
        or Path(rel).is_absolute()
        or "\\" in rel
        or any(ord(c) < 32 or ord(c) == 127 for c in rel)
        or any(p in {"", ".", ".."} or p.startswith(".") for p in rel.split("/"))
    ):
        raise ValueError("Caminho relativo inválido")


@contextmanager
def pai(raiz: Path, rel: str, *, criar: bool = False) -> Iterator[tuple[int, str]]:
    # Abrir cada componente por descritor impede a corrida validar/depois seguir symlink.
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for componente in raiz.parts[1:]:
            proximo = os.open(componente, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = proximo
        for parte in rel.split("/")[:-1]:
            if criar:
                with suppress(FileExistsError):
                    os.mkdir(parte, mode=0o700, dir_fd=fd)
            proximo = os.open(parte, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = proximo
        yield fd, rel.split("/")[-1]
    finally:
        os.close(fd)


def ler(fd: int, nome: str) -> bytes | None:
    try:
        numero = os.open(nome, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except FileNotFoundError:
        return None
    with os.fdopen(numero, "rb") as arquivo:
        if not stat.S_ISREG(os.fstat(arquivo.fileno()).st_mode):
            raise ValueError("O alvo precisa ser arquivo regular")
        return arquivo.read()


@contextmanager
def trava(raiz: Path) -> Iterator[None]:
    with pai(raiz, "operacoes.lock") as (fd, nome):
        numero = os.open(nome, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        with os.fdopen(numero, "a") as arquivo:
            fcntl.flock(arquivo.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(arquivo.fileno(), fcntl.LOCK_UN)


def gravar(fd: int, nome: str, dados: bytes | None, esperado: bytes | None) -> None:
    """Compara antes de publicar; criação exclusiva nunca substitui arquivo existente."""
    temporario = ".karu-" + uuid.uuid4().hex
    publicado = False
    try:
        try:
            if dados is not None:
                numero = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
                with os.fdopen(numero, "wb") as arquivo:
                    arquivo.write(dados)
                    arquivo.flush()
                    os.fsync(arquivo.fileno())
            if ler(fd, nome) != esperado:
                raise ValueError("Arquivo desatualizado")
            if dados is None:
                os.unlink(nome, dir_fd=fd)
            elif esperado is None:
                os.link(temporario, nome, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            else:
                os.replace(temporario, nome, src_dir_fd=fd, dst_dir_fd=fd)
            publicado = True
            os.fsync(fd)
        finally:
            with suppress(FileNotFoundError):
                os.unlink(temporario, dir_fd=fd)
    except OSError as exc:
        if publicado:
            raise PublicacaoIncompleta(f"Falha após publicação: {exc}") from exc
        raise
