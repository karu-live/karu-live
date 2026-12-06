"""Grafo de notas: varredura confinada e cache incremental de metadados, sem corpos."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import stat
import threading
import uuid
from pathlib import Path
from typing import Literal, cast

import yaml
from pydantic import BaseModel, TypeAdapter, ValidationError

from karu.membros import ErroMembros, _abrir_cofre, _abrir_subpasta, _ambientes_fd
from karu.nomes import IndiceWikilinks

EXCLUIDAS = frozenset({"diario", "_sistema", "fontes", "tags", "inbox", "_karu"})
Tipo = Literal["nota", "projeto", "area", "tarefas_avulsas"]


class No(BaseModel):
    caminho: str
    titulo: str
    ambiente: str
    tipo: Tipo


class Aresta(BaseModel):
    origem: str
    destino: str


class RespostaGrafo(BaseModel):
    nos: list[No]
    arestas: list[Aresta]
    total_nos: int
    truncado: bool


class Entrada(BaseModel):
    assinatura: tuple[int, int, int, int, int]
    titulo: str
    tipo: Tipo
    aliases: list[str]
    links: list[str]


_ADAPTADOR = TypeAdapter(dict[str, Entrada])


def _assinatura(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _ler_nota(fd: int, nome: str, partes: list[str]) -> Entrada | None:
    arquivo = os.open(nome, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(arquivo, "rb") as entrada:
        info = os.fstat(entrada.fileno())
        if not stat.S_ISREG(info.st_mode):
            return None
        bruto = entrada.read()
    corpo = bruto.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    meta: dict[str, object] = {}
    fm = re.match(r"^---\n(.*?)\n---(?:\n|$)", corpo, re.S)
    if fm:
        try:
            dados = yaml.safe_load(fm[1])
            if isinstance(dados, dict):
                meta = dados
        except (yaml.YAMLError, RecursionError):
            pass
        corpo = corpo[fm.end() :]
    titulo = re.search(r"^#\s+(.+)$", corpo, re.M)
    tipo = meta.get("tipo")
    if tipo not in ("nota", "projeto", "area", "tarefas_avulsas"):
        tipo = "projeto" if "projetos" in partes else "area" if "areas" in partes else "nota"
    aliases = meta.get("aliases", [])
    if isinstance(aliases, str):
        aliases = [aliases]
    aliases = [a for a in aliases if isinstance(a, str)] if isinstance(aliases, list) else []
    sem_codigo = re.sub(r"^(```|~~~).*?^\1[^\n]*$", "", corpo, flags=re.M | re.S)
    sem_codigo = re.sub(r"`[^`\n]*`", "", sem_codigo)
    return Entrada(
        assinatura=_assinatura(info),
        titulo=titulo[1].strip() if titulo else nome[:-3],
        tipo=cast(Tipo, tipo),
        aliases=aliases,
        links=sorted(set(re.findall(r"\[\[([^\]\n]+)\]\]", sem_codigo))),
    )


class Grafo:
    def __init__(self, cofre: Path, estado: Path) -> None:
        self.cofre, self.estado = cofre, estado
        digest = hashlib.sha256(
            os.path.abspath(cofre).encode("utf-8", "surrogateescape")
        ).hexdigest()[:16]
        self.arquivo = f"grafo-v1-{digest}.json"
        self._trava = threading.RLock()
        self._cache: dict[str, Entrada] | None = None

    def _carregar(self) -> dict[str, Entrada]:
        with _abrir_cofre(self.estado, criar=True) as fd:
            try:
                arquivo = os.open(
                    self.arquivo, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd
                )
                with os.fdopen(arquivo, "rb") as entrada:
                    if not stat.S_ISREG(os.fstat(entrada.fileno()).st_mode):
                        return {}
                    return _ADAPTADOR.validate_json(entrada.read(64 * 1024 * 1024))
            except (OSError, ValidationError):
                return {}

    def _gravar(self, cache: dict[str, Entrada]) -> None:
        with _abrir_cofre(self.estado, criar=True) as fd:
            temporario = f".{self.arquivo}.{uuid.uuid4().hex}"
            try:
                arquivo = os.open(
                    temporario,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    0o600,
                    dir_fd=fd,
                )
                with os.fdopen(arquivo, "w") as saida:
                    json.dump({p: e.model_dump() for p, e in cache.items()}, saida)
                os.replace(temporario, self.arquivo, src_dir_fd=fd, dst_dir_fd=fd)
            finally:
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(temporario, dir_fd=fd)

    def _varrer(
        self,
        fd: int,
        partes: list[str],
        antes: dict[str, Entrada],
        depois: dict[str, Entrada],
        excluidas: frozenset[str] = EXCLUIDAS,
        incluir_index: bool = False,
    ) -> None:
        for nome in sorted(os.listdir(fd)):
            if (
                nome.startswith(".")
                or nome in excluidas
                or "\\" in nome
                or any(ord(c) < 32 for c in nome)
            ):
                continue
            caminho = "/".join([*partes, nome])
            try:
                info = os.stat(nome, dir_fd=fd, follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    sub = _abrir_subpasta(fd, nome)
                    if sub is not None:
                        try:
                            self._varrer(
                                sub, [*partes, nome], antes, depois, excluidas, incluir_index
                            )
                        finally:
                            os.close(sub)
                elif (
                    stat.S_ISREG(info.st_mode)
                    and nome.endswith(".md")
                    and (incluir_index or nome[:-3] != "index")
                ):
                    existente = antes.get(caminho)
                    if existente is not None and existente.assinatura == _assinatura(info):
                        depois[caminho] = existente
                    else:
                        nota = _ler_nota(fd, nome, partes)
                        if nota is not None:
                            depois[caminho] = nota
            except (OSError, ErroMembros, UnicodeError):
                continue

    def inventario(self, *, todos: bool = False) -> dict[str, Entrada]:
        """Metadados e links pelo mesmo leitor seguro do grafo, incluindo fontes no lint."""
        with self._trava, _abrir_cofre(self.cofre) as raiz:
            entradas: dict[str, Entrada] = {}
            excluidas = (
                frozenset({".git", ".obsidian", ".agents", ".trash", ".venv", "__pycache__"})
                if todos
                else EXCLUIDAS
            )
            self._varrer(raiz, [], {}, entradas, excluidas, todos)
            return entradas

    def arquivos(self) -> set[str]:
        """Caminhos reais de anexos e notas, sem seguir symlinks (para lint de links)."""
        ignoradas = {".git", ".obsidian", ".agents", ".trash", ".venv", "__pycache__"}
        encontrados: set[str] = set()

        def visitar(fd: int, partes: list[str]) -> None:
            for nome in os.listdir(fd):
                if nome in ignoradas or "\\" in nome or any(ord(c) < 32 for c in nome):
                    continue
                try:
                    info = os.stat(nome, dir_fd=fd, follow_symlinks=False)
                    if stat.S_ISDIR(info.st_mode):
                        sub = _abrir_subpasta(fd, nome)
                        if sub is not None:
                            try:
                                visitar(sub, [*partes, nome])
                            finally:
                                os.close(sub)
                    elif stat.S_ISREG(info.st_mode):
                        encontrados.add("/".join([*partes, nome]))
                except (OSError, ErroMembros):
                    continue

        with _abrir_cofre(self.cofre) as raiz:
            visitar(raiz, [])
        return encontrados

    def obter(
        self, ambiente: str | None = None, limite: int = 2000, atualizar: bool = False
    ) -> RespostaGrafo:
        if not 1 <= limite <= 2000:
            raise ValueError("Limite inválido")
        with self._trava, _abrir_cofre(self.cofre) as raiz:
            ambientes = {a.nome for a in _ambientes_fd(raiz)}
            if ambiente is not None and ambiente not in ambientes:
                raise LookupError("Ambiente não encontrado")
            antes = (
                {} if atualizar else self._cache if self._cache is not None else self._carregar()
            )
            depois: dict[str, Entrada] = {}
            self._varrer(raiz, [], antes, depois)
            if self._cache is None or depois != self._cache or atualizar:
                self._gravar(depois)
            self._cache = depois
            indice = IndiceWikilinks((p, e.titulo, e.aliases) for p, e in depois.items())
            selecionados = {p for p in depois if ambiente is None or p.split("/")[0] == ambiente}
            pares: set[tuple[str, str]] = set()
            for origem in selecionados:
                for link in depois[origem].links:
                    destino = indice.resolver(link.split("|", 1)[0])
                    if destino in selecionados and destino != origem:
                        assert destino is not None
                        pares.add((min(origem, destino), max(origem, destino)))
            graus = dict.fromkeys(selecionados, 0)
            for a, b in pares:
                graus[a] += 1
                graus[b] += 1
            caminhos = sorted(selecionados, key=lambda p: (-graus[p], p))[:limite]
            presentes = set(caminhos)
            return RespostaGrafo(
                nos=[
                    No(
                        caminho=p,
                        titulo=depois[p].titulo,
                        ambiente=p.split("/")[0] if "/" in p else "raiz",
                        tipo=depois[p].tipo,
                    )
                    for p in caminhos
                ],
                arestas=[
                    Aresta(origem=a, destino=b)
                    for a, b in sorted(pares)
                    if a in presentes and b in presentes
                ],
                total_nos=len(selecionados),
                truncado=len(selecionados) > limite,
            )
