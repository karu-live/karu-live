"""Busca local nas notas do cofre, com um índice SQLite FTS5.

Portado da lógica de `busca_unificada.py` da v1 (FTS5, bm25, trechos), sem nomes fixos de
pessoa: os ambientes vêm de `karu.membros`. O índice é uma cópia descartável do cofre: mora na
pasta de estado local (fora do cofre e do Syncthing), um arquivo por cofre, e pode ser apagado
ou recriado a qualquer momento sem perda.

Segurança:
- o cofre é percorrido e lido por descritores com `O_NOFOLLOW` (nada de symlink, nada fora do
  cofre), como no resto do núcleo;
- o texto digitado vira termos entre aspas; nunca vai cru para a sintaxe do FTS5;
- os trechos marcam o termo com `MARCA_INICIO`/`MARCA_FIM` (caracteres de controle), nunca HTML.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
import sqlite3
import stat
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import yaml

from karu.membros import (
    TAREFAS_COMUNS,
    TAREFAS_PESSOA,
    ErroMembros,
    _abrir_cofre,
    _abrir_subpasta,
    _ambientes_fd,
)
from karu.sessoes import estado_padrao, validar_estado

VERSAO_INDICE = 2  # 2: `criado` e `origem` no índice (colunas e texto pesquisável)
LIMITE_BYTES = 1_000_000  # nota acima disso não entra no índice
PROFUNDIDADE_MAXIMA = 24
MAXIMO_ARQUIVOS = 200_000
INTERVALO_PADRAO = 2.0  # segundos entre varreduras do cofre
LIMITE_PADRAO = 20
LIMITE_MAXIMO = 100
ORIGEM_MAXIMA = 64
CONSULTA_MAXIMA = 200
TERMOS_MAXIMOS = 16
TERMO_MAXIMO = 64
AMBIENTE_FONTES = "fontes"
TIPOS = ("nota", "projeto", "area", "fonte", "tarefas_avulsas")

# Delimitadores do trecho: caracteres de controle que não existem em texto (são retirados do
# conteúdo ao indexar). O Portal separa por eles e desenha o destaque com nós DOM.
MARCA_INICIO = "\x02"
MARCA_FIM = "\x03"

_TIPO_POR_PASTA = {"notas": "nota", "projetos": "projeto", "areas": "area"}
_ARQUIVOS_TAREFAS = (TAREFAS_PESSOA, TAREFAS_COMUNS)
_ABRIR_ARQUIVO = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
_RE_FRONTMATTER = re.compile(r"^---\n(.*?)\n---(?:\n|$)", re.S)
_RE_TITULO_H1 = re.compile(r"^#\s+(.+)$", re.MULTILINE)
_RE_TERMO = re.compile(r"\w+")
_RE_CONTROLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_RE_DATA = re.compile(r"(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}))?")


class ErroBusca(ValueError):
    """Pedido de busca recusado (mensagem própria para o usuário)."""


@dataclass(frozen=True)
class Recente:
    caminho: str
    titulo: str
    ambiente: str
    tipo: str
    criado: str | None
    origem: str | None


@dataclass(frozen=True)
class Resultado:
    caminho: str
    titulo: str
    ambiente: str
    tipo: str
    trecho: str
    pontuacao: float


def caminho_indice(cofre: Path, estado: Path) -> Path:
    """Um arquivo por cofre, identificado por um hash do caminho real do cofre."""
    real = os.path.realpath(cofre)
    identificador = hashlib.sha256(real.encode("utf-8", "surrogateescape")).hexdigest()[:16]
    return estado / f"busca-{identificador}.sqlite"


# --------------------------------------------------------------------------- consulta


def termos_da_consulta(texto: str) -> list[str]:
    """Palavras do texto digitado, em minúsculas, sem nenhuma sintaxe do FTS5."""
    termos: list[str] = []
    for achado in _RE_TERMO.findall(texto.lower()):
        termo = achado[:TERMO_MAXIMO]
        if termo not in termos:
            termos.append(termo)
        if len(termos) >= TERMOS_MAXIMOS:
            break
    return termos


def montar_consulta(termos: list[str]) -> str:
    """Todos os termos (E), cada um entre aspas; o último também casa por prefixo.

    Os termos só têm letras, números e `_` (ver `_RE_TERMO`), então as aspas nunca se fecham
    antes da hora: aspas, `NEAR`, `*`, `-`, `:` e parênteses digitados viram só separadores.
    """
    partes = [f'"{termo}"' for termo in termos]
    if partes:
        partes[-1] += "*"
    return " ".join(partes)


# --------------------------------------------------------------------------- leitura do cofre


def _separar_frontmatter(texto: str) -> tuple[dict[str, object], str]:
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    m = _RE_FRONTMATTER.match(texto)
    if not m:
        return {}, texto
    try:
        dados = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return {}, texto
    if not isinstance(dados, dict):
        return {}, texto
    return {str(k): v for k, v in dados.items()}, texto[m.end() :]


def _tipo_de(frontmatter: dict[str, object], partes: list[str]) -> str:
    declarado = frontmatter.get("tipo")
    if isinstance(declarado, str) and declarado in TIPOS:
        return declarado
    if partes[-1] in _ARQUIVOS_TAREFAS:
        return "tarefas_avulsas"
    if partes[0] == AMBIENTE_FONTES:
        return "fonte"
    if len(partes) >= 3:
        return _TIPO_POR_PASTA.get(partes[1], "nota")
    return "nota"


def _titulo_de(corpo: str, nome: str) -> str:
    m = _RE_TITULO_H1.search(corpo)
    if m and m.group(1).strip():
        return m.group(1).strip()
    return nome[:-3] if nome.endswith(".md") else nome


def _limpar(texto: str) -> str:
    """Tira os caracteres de controle (inclusive as marcas do trecho) antes de indexar."""
    return _RE_CONTROLE.sub(" ", texto)


def data_de_criacao(valor: object) -> str | None:
    """`criado` do frontmatter como `AAAA-MM-DD` ou `AAAA-MM-DDTHH:MM`; None se não for data.

    O YAML entrega data e hora já convertidas; texto só vale se começar como data ISO. Assim a
    ordenação por texto é a ordenação por tempo.
    """
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%dT%H:%M")
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, str):
        m = _RE_DATA.match(valor.strip())
        if m:
            return f"{m.group(1)}T{m.group(2)}" if m.group(2) else m.group(1)
    return None


def origem_de(valor: object) -> str | None:
    """`origem` do frontmatter como texto curto e sem caracteres de controle."""
    if not isinstance(valor, str):
        return None
    limpo = " ".join(_limpar(valor).split())[:ORIGEM_MAXIMA]
    return limpo or None


def datas_do_arquivo(bruto: bytes) -> tuple[str | None, str | None]:
    """`(criado, origem)` de uma nota, lidos do frontmatter. Sem frontmatter, `(None, None)`."""
    try:
        texto = bruto.decode("utf-8")
    except UnicodeDecodeError:
        return None, None
    frontmatter, _ = _separar_frontmatter(texto)
    return data_de_criacao(frontmatter.get("criado")), origem_de(frontmatter.get("origem"))


@dataclass
class _Documento:
    caminho: str
    ambiente: str
    tipo: str
    titulo: str
    corpo: str
    mtime_ns: int
    tamanho: int
    hash: str
    criado: str | None = None
    origem: str | None = None


def _ler_regular(pasta: int, nome: str) -> tuple[bytes, os.stat_result] | None:
    """Bytes de um arquivo regular pequeno, sem seguir symlink; None se não serve."""
    try:
        numero = os.open(nome, _ABRIR_ARQUIVO, dir_fd=pasta)
    except OSError:
        return None
    with os.fdopen(numero, "rb") as arquivo:
        info = os.fstat(arquivo.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > LIMITE_BYTES:
            return None
        bruto = arquivo.read(LIMITE_BYTES + 1)
    if len(bruto) > LIMITE_BYTES:
        return None
    return bruto, info


def _montar_documento(
    caminho: str, ambiente: str, bruto: bytes, info: os.stat_result
) -> _Documento | None:
    try:
        texto = bruto.decode("utf-8")
    except UnicodeDecodeError:
        return None
    partes = caminho.split("/")
    frontmatter, corpo = _separar_frontmatter(texto)
    return _Documento(
        caminho=caminho,
        ambiente=ambiente,
        tipo=_tipo_de(frontmatter, partes),
        titulo=_limpar(_titulo_de(corpo, partes[-1])),
        corpo=_limpar(corpo),
        mtime_ns=info.st_mtime_ns,
        tamanho=len(bruto),
        hash=hashlib.sha256(bruto).hexdigest(),
        criado=data_de_criacao(frontmatter.get("criado")),
        origem=origem_de(frontmatter.get("origem")),
    )


# --------------------------------------------------------------------------- índice


_ESQUEMA = """
CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE docs (
    id INTEGER PRIMARY KEY,
    caminho TEXT NOT NULL UNIQUE,
    ambiente TEXT NOT NULL,
    tipo TEXT NOT NULL,
    mtime_ns INTEGER NOT NULL,
    tamanho INTEGER NOT NULL,
    hash TEXT NOT NULL,
    criado TEXT,
    origem TEXT
);
CREATE INDEX docs_ambiente ON docs (ambiente);
CREATE INDEX docs_tipo ON docs (tipo);
CREATE INDEX docs_criado ON docs (criado);
CREATE VIRTUAL TABLE fts USING fts5(
    titulo, corpo, meta, tokenize = 'unicode61 remove_diacritics 2'
);
"""


class Busca:
    """Índice de busca de um cofre. Seguro para uso por várias threads."""

    def __init__(
        self,
        cofre: Path,
        estado: Path | None = None,
        *,
        intervalo: float = INTERVALO_PADRAO,
    ) -> None:
        self._cofre = cofre
        pedido = estado if estado is not None else estado_padrao()
        self._estado = validar_estado(pedido, cofre)  # antes de criar ou gravar qualquer coisa
        self._recriado = False
        self._intervalo = intervalo
        self._arquivo = caminho_indice(cofre, self._estado)
        self._trava = threading.Lock()
        self._ultima: float | None = None

    @property
    def arquivo(self) -> Path:
        return self._arquivo

    # -- conexão e recuperação

    def _preparar_pasta(self) -> None:
        # Confere de novo: o estado ou um pai dele pode ter virado symlink para dentro do cofre.
        self._estado = validar_estado(self._estado, self._cofre)
        self._arquivo = caminho_indice(self._cofre, self._estado)
        self._estado.mkdir(parents=True, exist_ok=True, mode=0o700)

    def _remover_arquivos(self) -> None:
        self._estado = validar_estado(self._estado, self._cofre)
        self._arquivo = caminho_indice(self._cofre, self._estado)
        for sufixo in ("", "-wal", "-shm", "-journal"):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(f"{self._arquivo}{sufixo}")

    def _criar(self) -> sqlite3.Connection:
        self._recriado = True
        self._remover_arquivos()
        descritor = os.open(self._arquivo, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(descritor)
        con = sqlite3.connect(self._arquivo, timeout=10, isolation_level=None)
        try:
            con.executescript(_ESQUEMA)
            con.execute("INSERT INTO meta VALUES ('versao', ?)", (str(VERSAO_INDICE),))
        except BaseException:
            con.close()
            raise
        return con

    def _abrir(self) -> sqlite3.Connection:
        """Abre o índice; se faltar, estiver corrompido ou for de outra versão, recria."""
        self._preparar_pasta()
        if not os.path.lexists(self._arquivo) or os.path.islink(self._arquivo):
            self._ultima = None
            return self._criar()
        try:
            con = sqlite3.connect(self._arquivo, timeout=10, isolation_level=None)
        except sqlite3.Error:
            self._ultima = None
            return self._criar()
        try:
            linha = con.execute("SELECT valor FROM meta WHERE chave = 'versao'").fetchone()
            if linha is None or linha[0] != str(VERSAO_INDICE):
                raise sqlite3.DatabaseError("versão do índice")
            con.execute("SELECT count(*) FROM docs").fetchone()
            con.execute("SELECT count(*) FROM fts").fetchone()
        except sqlite3.Error:
            con.close()
            self._ultima = None
            return self._criar()
        return con

    @contextlib.contextmanager
    def _conexao(self) -> Iterator[sqlite3.Connection]:
        con = self._abrir()
        try:
            yield con
        finally:
            con.close()

    # -- atualização

    def atualizar(self, *, forcar: bool = False) -> int:
        """Reindexa só o que mudou. Devolve quantas notas foram (re)indexadas.

        Sem `forcar`, respeita o intervalo mínimo entre varreduras.
        """
        with self._trava:
            agora = time.monotonic()
            if (
                not forcar
                and self._ultima is not None
                and agora - self._ultima < self._intervalo
                and self._arquivo.exists()
            ):
                return 0
            try:
                with self._conexao() as con:
                    mudadas = self._varrer(con)
            except sqlite3.DatabaseError:
                # O arquivo quebrou no meio do caminho: recomeça do zero, uma vez.
                self._remover_arquivos()
                self._ultima = None
                with self._conexao() as con:
                    mudadas = self._varrer(con)
            self._ultima = time.monotonic()
            self._recriado = False
            return mudadas

    def _varrer(self, con: sqlite3.Connection) -> int:
        existentes = {
            caminho: (mtime, tamanho, hash_)
            for caminho, mtime, tamanho, hash_ in con.execute(
                "SELECT caminho, mtime_ns, tamanho, hash FROM docs"
            )
        }
        vistos: set[str] = set()
        mudadas = 0
        con.execute("BEGIN IMMEDIATE")
        try:
            with _abrir_cofre(self._cofre) as raiz:
                pontos: list[tuple[str, str]] = [(a.nome, a.nome) for a in _ambientes_fd(raiz)] + [
                    (AMBIENTE_FONTES, AMBIENTE_FONTES)
                ]
                for pasta, ambiente in pontos:
                    try:
                        pasta_fd = _abrir_subpasta(raiz, pasta)
                    except ErroMembros:
                        continue
                    if pasta_fd is None:
                        continue
                    try:
                        mudadas += self._percorrer(
                            con, pasta_fd, pasta, ambiente, 0, existentes, vistos
                        )
                    finally:
                        os.close(pasta_fd)
            for caminho in existentes.keys() - vistos:
                self._apagar(con, caminho)
            con.execute("COMMIT")
        except BaseException:
            with contextlib.suppress(sqlite3.Error):
                con.execute("ROLLBACK")
            raise
        return mudadas

    def _percorrer(
        self,
        con: sqlite3.Connection,
        pasta: int,
        prefixo: str,
        ambiente: str,
        profundidade: int,
        existentes: dict[str, tuple[int, int, str]],
        vistos: set[str],
    ) -> int:
        if profundidade > PROFUNDIDADE_MAXIMA:
            return 0
        mudadas = 0
        with os.scandir(pasta) as entradas:
            lista = sorted(entradas, key=lambda e: e.name)
        for entrada in lista:
            nome = entrada.name
            if nome.startswith(".") or entrada.is_symlink():
                continue
            rel = f"{prefixo}/{nome}"
            if entrada.is_dir(follow_symlinks=False):
                try:
                    sub = _abrir_subpasta(pasta, nome)
                except (ErroMembros, OSError):
                    continue
                if sub is None:
                    continue
                try:
                    mudadas += self._percorrer(
                        con, sub, rel, ambiente, profundidade + 1, existentes, vistos
                    )
                finally:
                    os.close(sub)
            elif nome.endswith(".md") and entrada.is_file(follow_symlinks=False):
                if len(vistos) >= MAXIMO_ARQUIVOS:
                    break
                mudadas += self._indexar(con, pasta, nome, rel, ambiente, existentes, vistos)
        return mudadas

    def _indexar(
        self,
        con: sqlite3.Connection,
        pasta: int,
        nome: str,
        rel: str,
        ambiente: str,
        existentes: dict[str, tuple[int, int, str]],
        vistos: set[str],
    ) -> int:
        try:
            info = os.stat(nome, dir_fd=pasta, follow_symlinks=False)
        except OSError:
            return 0
        if not stat.S_ISREG(info.st_mode) or info.st_size > LIMITE_BYTES:
            return 0
        anterior = existentes.get(rel)
        if anterior is not None and anterior[:2] == (info.st_mtime_ns, info.st_size):
            vistos.add(rel)
            return 0
        lido = _ler_regular(pasta, nome)
        if lido is None:
            return 0
        bruto, info = lido
        documento = _montar_documento(rel, ambiente, bruto, info)
        if documento is None:
            return 0
        vistos.add(rel)
        if anterior is not None and anterior[2] == documento.hash:
            con.execute(
                "UPDATE docs SET mtime_ns = ?, tamanho = ? WHERE caminho = ?",
                (documento.mtime_ns, documento.tamanho, rel),
            )
            return 0
        self._gravar(con, documento, existe=anterior is not None)
        return 1

    @staticmethod
    def _apagar(con: sqlite3.Connection, caminho: str) -> None:
        linha = con.execute("SELECT id FROM docs WHERE caminho = ?", (caminho,)).fetchone()
        if linha is None:
            return
        con.execute("DELETE FROM fts WHERE rowid = ?", (linha[0],))
        con.execute("DELETE FROM docs WHERE id = ?", (linha[0],))

    def _gravar(self, con: sqlite3.Connection, doc: _Documento, *, existe: bool) -> None:
        if existe:
            self._apagar(con, doc.caminho)
        cursor = con.execute(
            "INSERT INTO docs (caminho, ambiente, tipo, mtime_ns, tamanho, hash, criado, origem) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                doc.caminho,
                doc.ambiente,
                doc.tipo,
                doc.mtime_ns,
                doc.tamanho,
                doc.hash,
                doc.criado,
                doc.origem,
            ),
        )
        # `criado` e `origem` também são texto pesquisável: "telegram" ou a data acham a ficha.
        meta = " ".join(p for p in (doc.criado, doc.origem) if p).replace("T", " ")
        con.execute(
            "INSERT INTO fts (rowid, titulo, corpo, meta) VALUES (?, ?, ?, ?)",
            (cursor.lastrowid, doc.titulo, doc.corpo, meta),
        )

    # -- consulta

    def ambientes_validos(self) -> set[str]:
        with _abrir_cofre(self._cofre) as raiz:
            return {a.nome for a in _ambientes_fd(raiz)} | {AMBIENTE_FONTES}

    def catalogo(self) -> list[dict[str, str]]:
        """Notas vivas do índice para diagnóstico e deduplicação, sem corpo."""
        self.atualizar(forcar=True)
        with self._conexao() as con:
            linhas = con.execute(
                "SELECT docs.caminho, fts.titulo, docs.tipo FROM docs "
                "JOIN fts ON docs.id=fts.rowid ORDER BY docs.caminho"
            ).fetchall()
        return [{"caminho": p, "titulo": t, "tipo": tipo} for p, t, tipo in linhas]

    def recentes(
        self,
        *,
        ambiente: str | None = None,
        tipo: str | None = None,
        origem: str | None = None,
        pasta: str | None = None,
        desde: str | None = None,
        limite: int = LIMITE_PADRAO,
    ) -> list[Recente]:
        """Notas por data de criação, das mais novas para as mais antigas.

        Sem `criado` no frontmatter, a nota vai para o fim. Sem `tipo`, as listas de tarefas
        ficam de fora (não são entradas). `desde` é `AAAA-MM-DD`. Levanta `ErroBusca` para
        pedido inválido.
        """
        if not 1 <= limite <= LIMITE_MAXIMO:
            raise ErroBusca(f"O limite vai de 1 a {LIMITE_MAXIMO}.")
        if tipo is not None and tipo not in TIPOS:
            raise ErroBusca("Tipo desconhecido.")
        if desde is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", desde):
            raise ErroBusca("A data precisa ser AAAA-MM-DD.")
        if desde is not None:
            try:
                date.fromisoformat(desde)
            except ValueError:
                raise ErroBusca("A data precisa ser AAAA-MM-DD.") from None
        prefixo = _validar_pasta(pasta)
        self.atualizar()

        filtros = ["1 = 1"]
        parametros: list[object] = []
        if ambiente is not None:
            filtros.append("docs.ambiente = ?")
            parametros.append(ambiente)
        if tipo is not None:
            filtros.append("docs.tipo = ?")
            parametros.append(tipo)
        else:
            filtros.append("docs.tipo <> 'tarefas_avulsas'")
        if origem is not None:
            filtros.append("lower(docs.origem) = ?")
            parametros.append(origem.strip().lower())
        if prefixo is not None:
            filtros.append("substr(docs.caminho, 1, ?) = ?")
            parametros += [len(prefixo) + 1, prefixo + "/"]
        if desde is not None:
            filtros.append("docs.criado >= ?")
            parametros.append(desde)
        # Os fragmentos SQL são fixos e os valores seguem em parâmetros.
        sql = (
            "SELECT docs.caminho, fts.titulo, docs.ambiente, docs.tipo, docs.criado, "  # nosec B608
            "docs.origem FROM docs JOIN fts ON docs.id = fts.rowid "
            f"WHERE {' AND '.join(filtros)} "
            "ORDER BY docs.criado IS NULL, docs.criado DESC, docs.mtime_ns DESC, docs.caminho "
            "LIMIT ?"
        )
        parametros.append(limite)
        try:
            with self._conexao() as con:
                linhas = con.execute(sql, parametros).fetchall()
            if self._recriado:
                self.atualizar(forcar=True)
                with self._conexao() as con:
                    linhas = con.execute(sql, parametros).fetchall()
        except sqlite3.DatabaseError:
            with self._trava:
                self._remover_arquivos()
                self._ultima = None
            self.atualizar(forcar=True)
            with self._conexao() as con:
                linhas = con.execute(sql, parametros).fetchall()
        return [Recente(*linha) for linha in linhas]

    def buscar(
        self,
        texto: str,
        *,
        ambiente: str | None = None,
        tipo: str | None = None,
        pasta: str | None = None,
        limite: int = LIMITE_PADRAO,
    ) -> list[Resultado]:
        """Resultados por relevância. Levanta `ErroBusca` para pedido inválido."""
        if not texto.strip():
            raise ErroBusca("Digite o que procurar.")
        if len(texto) > CONSULTA_MAXIMA:
            raise ErroBusca(f"A busca aceita até {CONSULTA_MAXIMA} caracteres.")
        if not 1 <= limite <= LIMITE_MAXIMO:
            raise ErroBusca(f"O limite vai de 1 a {LIMITE_MAXIMO}.")
        if tipo is not None and tipo not in TIPOS:
            raise ErroBusca("Tipo desconhecido.")
        prefixo = _validar_pasta(pasta)
        consulta = montar_consulta(termos_da_consulta(texto))
        if not consulta:
            return []
        self.atualizar()

        filtros = ["fts MATCH ?"]
        parametros: list[object] = [consulta]
        if ambiente is not None:
            filtros.append("docs.ambiente = ?")
            parametros.append(ambiente)
        if tipo is not None:
            filtros.append("docs.tipo = ?")
            parametros.append(tipo)
        if prefixo is not None:
            filtros.append("substr(docs.caminho, 1, ?) = ?")
            parametros += [len(prefixo) + 1, prefixo + "/"]
        # Os fragmentos SQL são fixos e o texto da busca segue em parâmetros.
        sql = (
            "SELECT docs.caminho, docs.ambiente, docs.tipo, "  # nosec B608
            f"snippet(fts, -1, '{MARCA_INICIO}', '{MARCA_FIM}', '…', 24), "
            "bm25(fts, 10.0, 1.0, 1.0), fts.titulo "
            "FROM fts JOIN docs ON docs.id = fts.rowid "
            f"WHERE {' AND '.join(filtros)} "
            "ORDER BY bm25(fts, 10.0, 1.0, 1.0), docs.caminho LIMIT ?"
        )
        parametros.append(limite)
        try:
            with self._conexao() as con:
                linhas = con.execute(sql, parametros).fetchall()
            if self._recriado:
                # O índice foi recriado agora há pouco: reindexa antes de responder.
                self.atualizar(forcar=True)
                with self._conexao() as con:
                    linhas = con.execute(sql, parametros).fetchall()
        except sqlite3.DatabaseError:
            # Índice quebrado depois de aberto: recria, reindexa e tenta uma vez mais.
            with self._trava:
                self._remover_arquivos()
                self._ultima = None
            self.atualizar(forcar=True)
            with self._conexao() as con:
                linhas = con.execute(sql, parametros).fetchall()
        return [
            Resultado(
                caminho=caminho,
                titulo=titulo,
                ambiente=amb,
                tipo=tipo_doc,
                trecho=" ".join(trecho.split()),
                pontuacao=round(-pontuacao, 4),
            )
            for caminho, amb, tipo_doc, trecho, pontuacao, titulo in linhas
        ]


def _validar_pasta(pasta: str | None) -> str | None:
    if pasta is None or pasta == "":
        return None
    pasta = pasta.rstrip("/")
    partes = pasta.split("/")
    if (
        "\x00" in pasta
        or "\\" in pasta
        or pasta.startswith("/")
        or any(not p or p in (".", "..") or any(ord(c) < 32 for c in p) for p in partes)
    ):
        raise ErroBusca("Pasta inválida.")
    return pasta
