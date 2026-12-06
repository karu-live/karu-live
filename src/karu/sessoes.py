"""Sessões de entrada: estado **local**, fora do cofre e fora do Syncthing.

O token (32 bytes aleatórios) só existe no cookie; o servidor guarda apenas o hash SHA-256. Sem
"lembrar este aparelho" a sessão vale no máximo 12 horas no servidor; com ele, 30 dias.
O arquivo de estado fica em `~/.local/state/karu/` (configurável), com permissão 600.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import secrets
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

DURACAO_LEMBRAR = 30 * 24 * 3600
DURACAO_SESSAO = 12 * 3600
MAX_SESSOES_POR_PESSOA = 20


class ErroEstado(ValueError):
    """Pasta de estado recusada (por exemplo, dentro do cofre)."""


def estado_padrao() -> Path:
    base = os.environ.get("XDG_STATE_HOME")
    if base and os.path.isabs(base):
        return Path(base) / "karu"
    return Path.home() / ".local" / "state" / "karu"


def validar_estado(estado: Path, cofre: Path) -> Path:
    """O estado precisa ficar fora do cofre (e o cofre fora do estado). Compara `realpath`.

    Única regra, usada pelas sessões e pelo índice de busca. Não cria nada."""
    estado_abs = Path(os.path.realpath(estado))
    cofre_abs = Path(os.path.realpath(cofre))
    if (
        estado_abs == cofre_abs
        or estado_abs.is_relative_to(cofre_abs)
        or cofre_abs.is_relative_to(estado_abs)
    ):
        raise ErroEstado(
            "a pasta de estado (sessões e índice de busca) precisa ficar fora do cofre "
            "(e fora do Syncthing)."
        )
    return estado_abs


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Sessao:
    pessoa: str
    geracao: int
    criada: float
    expira: float
    lembrar: bool


class RepositorioSessoes:
    def __init__(self, arquivo: Path, *, agora: Callable[[], float] = time.time) -> None:
        self._arquivo = arquivo
        self._agora = agora
        self._trava = threading.Lock()
        self._sessoes: dict[str, Sessao] = {}
        self._carregar()

    # -- persistência -------------------------------------------------------------------

    def _carregar(self) -> None:
        try:
            fd = os.open(self._arquivo, os.O_RDONLY | os.O_NOFOLLOW)
        except OSError:
            return
        try:
            with os.fdopen(fd, "r", encoding="utf-8") as entrada:
                dados = json.load(entrada)
            for chave, bruto in dados["sessoes"].items():
                self._sessoes[str(chave)] = Sessao(
                    pessoa=str(bruto["pessoa"]),
                    geracao=int(bruto["geracao"]),
                    criada=float(bruto["criada"]),
                    expira=float(bruto["expira"]),
                    lembrar=bool(bruto["lembrar"]),
                )
        except (OSError, ValueError, KeyError, TypeError):
            self._sessoes = {}  # estado ilegível: ninguém continua logado (falha fechada)

    def _gravar(self) -> None:
        pasta = self._arquivo.parent
        pasta.mkdir(parents=True, exist_ok=True, mode=0o700)
        dados = {
            "versao": 1,
            "sessoes": {
                chave: {
                    "pessoa": s.pessoa,
                    "geracao": s.geracao,
                    "criada": s.criada,
                    "expira": s.expira,
                    "lembrar": s.lembrar,
                }
                for chave, s in self._sessoes.items()
            },
        }
        temporario = pasta / f".{self._arquivo.name}.{uuid.uuid4().hex}.tmp"
        try:
            fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as saida:
                json.dump(dados, saida)
                saida.flush()
                os.fsync(saida.fileno())
            os.replace(temporario, self._arquivo)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(temporario)

    def _limpar(self) -> None:
        agora = self._agora()
        for chave in [k for k, s in self._sessoes.items() if s.expira <= agora]:
            del self._sessoes[chave]

    # -- operações ----------------------------------------------------------------------

    def criar(self, pessoa: str, geracao: int, *, lembrar: bool) -> tuple[str, Sessao]:
        """Abre uma sessão. Devolve o token (só aqui) e a sessão."""
        token = secrets.token_urlsafe(32)
        agora = self._agora()
        sessao = Sessao(
            pessoa=pessoa,
            geracao=geracao,
            criada=agora,
            expira=agora + (DURACAO_LEMBRAR if lembrar else DURACAO_SESSAO),
            lembrar=lembrar,
        )
        with self._trava:
            self._limpar()
            da_pessoa = sorted(
                (k for k, s in self._sessoes.items() if s.pessoa == pessoa),
                key=lambda k: self._sessoes[k].criada,
            )
            for antiga in da_pessoa[: max(0, len(da_pessoa) - MAX_SESSOES_POR_PESSOA + 1)]:
                del self._sessoes[antiga]
            self._sessoes[hash_token(token)] = sessao
            self._gravar()
        return token, sessao

    def obter(self, token: str) -> Sessao | None:
        with self._trava:
            sessao = self._sessoes.get(hash_token(token))
            if sessao is None:
                return None
            if sessao.expira <= self._agora():
                self._limpar()
                self._gravar()
                return None
            return sessao

    def encerrar(self, token: str) -> None:
        with self._trava:
            if self._sessoes.pop(hash_token(token), None) is not None:
                self._gravar()
