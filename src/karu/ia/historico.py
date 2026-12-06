"""O histórico das conversas com o Karu: SQLite local em `--estado`, fora do cofre e do Syncthing.

- Cada conversa é da pessoa que a criou: para qualquer outra, ela **não existe** (`NaoEncontrada`).
  É privacidade de conversa, não de cofre (o cofre continua visível para todos).
- Escrita em transação (tudo ou nada), arquivo 0600, com limites de tamanho: conversas por pessoa,
  mensagens por conversa e caracteres por conversa.
- Guarda o texto das conversas (é o seu trabalho), mas **nunca** a chave nem conteúdo de ferramenta.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import unicodedata
import uuid
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from karu.sessoes import validar_estado

MAX_CONVERSAS_POR_PESSOA = 100
MAX_MENSAGENS = 300
MAX_CARACTERES = 400_000
MAX_MENSAGEM = 4000
_ESQUEMA = """
CREATE TABLE IF NOT EXISTS conversas (
    id TEXT PRIMARY KEY,
    pessoa TEXT NOT NULL,
    titulo TEXT,
    criada TEXT NOT NULL,
    atualizada TEXT NOT NULL,
    resumo TEXT,
    coberto_ate INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS conversas_pessoa ON conversas (pessoa, atualizada);
CREATE TABLE IF NOT EXISTS mensagens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversa TEXT NOT NULL REFERENCES conversas (id) ON DELETE CASCADE,
    papel TEXT NOT NULL CHECK (papel IN ('user', 'assistant')),
    conteudo TEXT NOT NULL,
    acoes TEXT NOT NULL DEFAULT '[]',
    quando TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS mensagens_conversa ON mensagens (conversa, id);
"""


_MIGRACAO_ARQUIVO_E_COMANDOS = (
    "ALTER TABLE conversas ADD COLUMN arquivada INTEGER NOT NULL DEFAULT 0",
    """CREATE TABLE mensagens_novas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        conversa TEXT NOT NULL REFERENCES conversas (id) ON DELETE CASCADE,
        papel TEXT NOT NULL CHECK (papel IN ('user', 'assistant', 'system')),
        conteudo TEXT NOT NULL,
        acoes TEXT NOT NULL DEFAULT '[]',
        quando TEXT NOT NULL,
        recibo_comando TEXT,
        proposta_comando INTEGER NOT NULL DEFAULT 0
    )""",
    "INSERT INTO mensagens_novas (id, conversa, papel, conteudo, acoes, quando) "
    "SELECT id, conversa, papel, conteudo, acoes, quando FROM mensagens",
    "INSERT INTO sqlite_sequence (name, seq) SELECT 'mensagens_novas', seq FROM sqlite_sequence "
    "WHERE name = 'mensagens' AND NOT EXISTS "
    "(SELECT 1 FROM sqlite_sequence WHERE name = 'mensagens_novas')",
    "UPDATE sqlite_sequence SET seq = MAX(seq, COALESCE("
    "(SELECT seq FROM sqlite_sequence WHERE name = 'mensagens'), 0)) "
    "WHERE name = 'mensagens_novas'",
    "DROP TABLE mensagens",
    "ALTER TABLE mensagens_novas RENAME TO mensagens",
    "CREATE INDEX mensagens_conversa ON mensagens (conversa, id)",
    "PRAGMA user_version = 1",
)


def _normalizar_busca(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto.casefold()) if unicodedata.category(c) != "Mn"
    )


class NaoEncontrada(LookupError):
    """A conversa não existe **para esta pessoa** (inexistente ou de outra)."""


class ConversaCheia(ValueError):
    """A conversa (ou o total da pessoa) chegou ao limite de tamanho."""


@dataclass(frozen=True)
class Conversa:
    id: str
    titulo: str | None
    criada: str
    atualizada: str


@dataclass(frozen=True)
class MensagemSalva:
    id: int
    papel: str
    conteudo: str
    acoes: list[str]
    quando: str
    desfazivel: bool = False


class Historico:
    def __init__(self, cofre: Path, estado: Path) -> None:
        self._estado = validar_estado(estado, cofre)  # antes de criar ou gravar qualquer coisa
        real = os.path.realpath(cofre)
        identificador = hashlib.sha256(real.encode("utf-8", "surrogateescape")).hexdigest()[:16]
        self._arquivo = self._estado / f"conversas-{identificador}.sqlite"
        self._pronto = False

    @property
    def arquivo(self) -> Path:
        return self._arquivo

    @contextmanager
    def _con(self) -> Iterator[sqlite3.Connection]:
        if not self._pronto:
            self._estado.mkdir(parents=True, exist_ok=True, mode=0o700)
            descritor = os.open(self._arquivo, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            os.close(descritor)
        with closing(sqlite3.connect(self._arquivo, timeout=30)) as con:
            con.execute("PRAGMA foreign_keys = ON")
            if not self._pronto:
                con.executescript(_ESQUEMA)
                with con:
                    con.execute("BEGIN IMMEDIATE")
                    if not con.execute("PRAGMA user_version").fetchone()[0]:
                        for instrucao in _MIGRACAO_ARQUIVO_E_COMANDOS:
                            con.execute(instrucao)
                self._pronto = True
            try:
                yield con
                con.commit()
            except BaseException:
                con.rollback()
                raise

    @staticmethod
    def _agora() -> str:
        return datetime.now().astimezone().isoformat(timespec="seconds")

    # -- conversas ----------------------------------------------------------------------------

    def criar(self, pessoa: str) -> Conversa:
        identificador = uuid.uuid4().hex
        agora = self._agora()
        with self._con() as con:
            con.execute("BEGIN IMMEDIATE")
            total = con.execute(
                "SELECT COUNT(*) FROM conversas WHERE pessoa = ? AND arquivada = 0", (pessoa,)
            ).fetchone()[0]
            if total >= MAX_CONVERSAS_POR_PESSOA:
                raise ConversaCheia(
                    "Você chegou ao limite de conversas ativas. Arquive uma para começar outra."
                )
            con.execute(
                "INSERT INTO conversas (id, pessoa, criada, atualizada) VALUES (?, ?, ?, ?)",
                (identificador, pessoa, agora, agora),
            )
        return Conversa(identificador, None, agora, agora)

    def listar(self, pessoa: str, *, arquivadas: bool = False, termo: str = "") -> list[Conversa]:
        busca = _normalizar_busca(termo.strip())
        sql = (
            "SELECT c.id, c.titulo, c.criada, c.atualizada FROM conversas c "
            "WHERE c.pessoa = ? AND c.arquivada = ?"
        )
        parametros: tuple[str | bool, ...] = (pessoa, arquivadas)
        if busca:
            sql += (
                " AND (instr(normalizar(COALESCE(c.titulo, 'Conversa nova')), ?) > 0 OR EXISTS ("
                "SELECT 1 FROM mensagens m WHERE m.conversa = c.id "
                "AND instr(normalizar(m.conteudo), ?) > 0))"
            )
            parametros += (busca, busca)
        with self._con() as con:
            if busca:
                con.create_function("normalizar", 1, _normalizar_busca, deterministic=True)
            linhas = con.execute(sql + " ORDER BY c.atualizada DESC, c.criada DESC", parametros)
            return [Conversa(*linha) for linha in linhas]

    def _dona(
        self, con: sqlite3.Connection, pessoa: str, conversa: str, *, ativa: bool = False
    ) -> tuple[Any, ...]:
        linha = con.execute(
            "SELECT id, titulo, criada, atualizada, resumo, coberto_ate, arquivada FROM conversas "
            "WHERE id = ? AND pessoa = ?",
            (conversa, pessoa),
        ).fetchone()
        if linha is None or (ativa and linha[6]):
            raise NaoEncontrada(conversa)
        return tuple(linha)

    def obter(self, pessoa: str, conversa: str, *, ativa: bool = False) -> Conversa:
        with self._con() as con:
            linha = self._dona(con, pessoa, conversa, ativa=ativa)
        return Conversa(*linha[:4])

    def arquivar(self, pessoa: str, conversa: str, arquivada: bool = True) -> None:
        with self._con() as con:
            cursor = con.execute(
                "UPDATE conversas SET arquivada = ? WHERE id = ? AND pessoa = ?",
                (arquivada, conversa, pessoa),
            )
            if not cursor.rowcount:
                raise NaoEncontrada(conversa)

    # -- mensagens ----------------------------------------------------------------------------

    def mensagens(self, pessoa: str, conversa: str) -> list[MensagemSalva]:
        with self._con() as con:
            self._dona(con, pessoa, conversa)
            linhas = con.execute(
                "SELECT id, papel, conteudo, acoes, quando, recibo_comando IS NOT NULL "
                "FROM mensagens WHERE conversa = ? ORDER BY id",
                (conversa,),
            ).fetchall()
        return [MensagemSalva(i, p, c, json.loads(a), q, bool(r)) for i, p, c, a, q, r in linhas]

    def anexar(
        self,
        pessoa: str,
        conversa: str,
        papel: str,
        conteudo: str,
        acoes: list[str] | None = None,
        limitar: bool = False,
    ) -> MensagemSalva:
        if len(conteudo) > MAX_MENSAGEM * 4:  # resposta do modelo: folga, mas com teto
            conteudo = conteudo[: MAX_MENSAGEM * 4]
        with self._con() as con:
            con.execute("BEGIN IMMEDIATE")
            self._dona(con, pessoa, conversa, ativa=papel == "user" or limitar)
            if papel == "user" or limitar:
                self._conferir_limite(con, conversa, len(conteudo))
            return self._inserir(con, conversa, papel, conteudo, acoes or [])

    @staticmethod
    def _conferir_limite(con: sqlite3.Connection, conversa: str, tamanho: int) -> None:
        quantas, caracteres = con.execute(
            "SELECT COUNT(*), COALESCE(SUM(LENGTH(conteudo)), 0) FROM mensagens WHERE conversa = ?",
            (conversa,),
        ).fetchone()
        if quantas >= MAX_MENSAGENS or caracteres + tamanho > MAX_CARACTERES:
            raise ConversaCheia("Esta conversa ficou longa demais. Comece uma nova.")

    def _inserir(
        self,
        con: sqlite3.Connection,
        conversa: str,
        papel: str,
        conteudo: str,
        acoes: list[str],
        recibo: str | None = None,
        proposta: bool = False,
    ) -> MensagemSalva:
        agora = self._agora()
        cursor = con.execute(
            "INSERT INTO mensagens (conversa, papel, conteudo, acoes, quando, "
            "recibo_comando, proposta_comando) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                conversa,
                papel,
                conteudo,
                json.dumps(acoes, ensure_ascii=False),
                agora,
                recibo,
                proposta,
            ),
        )
        con.execute("UPDATE conversas SET atualizada = ? WHERE id = ?", (agora, conversa))
        identificador = cursor.lastrowid
        assert identificador is not None
        return MensagemSalva(identificador, papel, conteudo, acoes, agora, recibo is not None)

    def registrar_comando(
        self,
        pessoa: str,
        conversa: str,
        executar: Callable[[], tuple[str, str | None, bool]],
    ) -> MensagemSalva:
        with self._con() as con:
            con.execute("BEGIN IMMEDIATE")
            self._dona(con, pessoa, conversa, ativa=True)
            self._conferir_limite(con, conversa, MAX_MENSAGEM)
            texto, recibo, proposta = executar()
            return self._inserir(con, conversa, "system", texto, [], recibo, proposta)

    def desfazer_comando(
        self,
        pessoa: str,
        conversa: str,
        mensagem: int,
        desfazer: Callable[[str, bool], None],
        confirmacao: str,
    ) -> MensagemSalva:
        with self._con() as con:
            con.execute("BEGIN IMMEDIATE")
            self._dona(con, pessoa, conversa, ativa=True)
            linha = con.execute(
                "SELECT conteudo, quando, recibo_comando, proposta_comando FROM mensagens "
                "WHERE conversa = ? AND id = ? AND papel = 'system'",
                (conversa, mensagem),
            ).fetchone()
            if linha is None:
                raise NaoEncontrada(conversa)
            texto, quando, recibo, proposta = linha
            if recibo is not None:
                desfazer(recibo, bool(proposta))
                texto = confirmacao
                con.execute(
                    "UPDATE mensagens SET conteudo = ?, recibo_comando = NULL WHERE id = ?",
                    (texto, mensagem),
                )
            return MensagemSalva(mensagem, "system", texto, [], quando)

    def definir_titulo(
        self, pessoa: str, conversa: str, titulo: str, *, automatico: bool = False
    ) -> bool:
        with self._con() as con:
            con.execute("BEGIN IMMEDIATE")
            self._dona(con, pessoa, conversa, ativa=not automatico)
            sql = "UPDATE conversas SET titulo = ? WHERE id = ?"
            if automatico:
                sql += " AND titulo IS NULL"
            return bool(con.execute(sql, (titulo, conversa)).rowcount)

    # -- compactação --------------------------------------------------------------------------

    def contexto(self, pessoa: str, conversa: str) -> tuple[str | None, list[MensagemSalva]]:
        """O resumo (se houver) e as mensagens que ele ainda não cobre."""
        with self._con() as con:
            linha = self._dona(con, pessoa, conversa)
            resumo, coberto = linha[4], linha[5]
            linhas = con.execute(
                "SELECT id, papel, conteudo, acoes, quando FROM mensagens "
                "WHERE conversa = ? AND id > ? AND papel != 'system' ORDER BY id",
                (conversa, coberto),
            ).fetchall()
        return resumo, [MensagemSalva(i, p, c, json.loads(a), q) for i, p, c, a, q in linhas]

    def definir_resumo(self, pessoa: str, conversa: str, resumo: str, coberto_ate: int) -> None:
        """Nada é apagado: as mensagens resumidas só ficam marcadas como cobertas."""
        with self._con() as con:
            self._dona(con, pessoa, conversa)
            con.execute(
                "UPDATE conversas SET resumo = ?, coberto_ate = ? WHERE id = ?",
                (resumo, coberto_ate, conversa),
            )
