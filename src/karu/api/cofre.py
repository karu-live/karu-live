"""Rotas de leitura do cofre: a árvore de notas e uma nota.

Os modelos e os leitores ficam aqui porque são o contrato HTTP dessas duas rotas (a forma do JSON
e as regras de caminho); o acesso ao disco em si usa só as primitivas de `karu.membros`.
"""

from __future__ import annotations

import hashlib
import os
import re
from datetime import date, datetime
from pathlib import Path

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, SerializerFunctionWrapHandler, model_serializer

from karu.arquivamento import fora_do_a_fazer
from karu.membros import (
    ErroMembros,
    Estado,
    _abrir_cofre,
    _abrir_subpasta,
    _ambientes_fd,
    _ler_arquivo,
)

CAMPOS_FRONTMATTER = ("tipo", "ambiente", "autor", "criado", "origem")
_RE_FRONTMATTER = re.compile(r"^---\n(.*?)\n---(?:\n|$)", re.S)
_RE_TITULO_H1 = re.compile(r"^#\s+(.+)$", re.MULTILINE)


class PessoaResumo(BaseModel):
    id: str
    ambiente: str
    nome: str


class NotaResumo(BaseModel):
    titulo: str
    caminho: str
    # Só para projetos e áreas: `True` quando o `status` os tira do "a fazer" (inativo etc.).
    inativo: bool = False


class PastaArvore(BaseModel):
    nome: str
    caminho: str
    pastas: list[PastaArvore]
    notas: list[NotaResumo]


class AmbienteArvore(BaseModel):
    nome: str
    estado: Estado
    pessoa: PessoaResumo | None
    pastas: list[PastaArvore]
    notas: list[NotaResumo]


class ArvoreResponse(BaseModel):
    ambientes: list[AmbienteArvore]


class FrontmatterNota(BaseModel):
    tipo: str | None = None
    ambiente: str | None = None
    autor: str | None = None
    criado: str | None = None
    origem: str | None = None
    status: str | None = None  # só projetos e áreas o usam (ativo, inativo, arquivado...)

    @model_serializer(mode="wrap")
    def _sem_status_vazio(self, proximo: SerializerFunctionWrapHandler) -> dict[str, object]:
        """Sem `status` no cabeçalho, o campo some: o formato dos 5 campos não muda."""
        dados: dict[str, object] = proximo(self)
        if dados.get("status") is None:
            dados.pop("status", None)
        return dados


class NotaResponse(BaseModel):
    caminho: str
    frontmatter: FrontmatterNota
    corpo: str
    versao: str  # sha256 dos bytes do arquivo: a escrita devolve isto para provar o que leu
    conteudo: str  # o arquivo inteiro, como está (frontmatter e quebras de linha originais)


class _ErroCaminho(ValueError):
    """Caminho recusado pelas regras de segurança."""


def _normalizar_quebras(texto: str) -> str:
    return texto.replace("\r\n", "\n").replace("\r", "\n")


def _valor_campo(valor: object) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, (str, int, float, bool)):
        return str(valor)
    return None


def _separar_frontmatter(texto: str) -> tuple[FrontmatterNota, str]:
    normalizado = _normalizar_quebras(texto)
    m = _RE_FRONTMATTER.match(normalizado)
    if not m:
        return FrontmatterNota(), normalizado
    try:
        dados = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return FrontmatterNota(), normalizado
    if not isinstance(dados, dict):
        return FrontmatterNota(), normalizado
    campos = {campo: _valor_campo(dados.get(campo)) for campo in (*CAMPOS_FRONTMATTER, "status")}
    return FrontmatterNota(**campos), normalizado[m.end() :]


def _titulo_da_nota(corpo: str, nome_arquivo: str) -> str:
    m = _RE_TITULO_H1.search(corpo)
    if m:
        titulo = m.group(1).strip()
        if titulo:
            return titulo
    return nome_arquivo[:-3] if nome_arquivo.endswith(".md") else nome_arquivo


def _validar_caminho_nota(caminho: str, ambientes_validos: set[str]) -> list[str]:
    if not caminho or "\x00" in caminho or "\\" in caminho:
        raise _ErroCaminho("Caminho inválido.")
    if caminho.startswith("/") or (len(caminho) >= 2 and caminho[1] == ":"):
        raise _ErroCaminho("Caminho inválido.")
    partes = caminho.split("/")
    if len(partes) < 2:
        raise _ErroCaminho("Caminho inválido.")
    for parte in partes:
        if not parte or parte in (".", "..") or any(ord(c) < 32 for c in parte):
            raise _ErroCaminho("Caminho inválido.")
    if partes[0] not in ambientes_validos and not (partes[0] == "fontes" and len(partes) == 2):
        raise _ErroCaminho("Caminho fora dos ambientes do cofre.")
    nome_arquivo = partes[-1]
    if not nome_arquivo.endswith(".md") or nome_arquivo == ".md":
        raise _ErroCaminho("Apenas arquivos Markdown (.md) podem ser lidos.")
    return partes


def _ler_nota_resumo_fd(fd: int, nome: str, prefixo: str) -> NotaResumo:
    """Título da nota e, em projetos e áreas, se o `status` a tira do "a fazer"."""
    rel = f"{prefixo}/{nome}"
    fallback = nome[:-3] if nome.endswith(".md") else nome
    resumo = NotaResumo(titulo=fallback, caminho=rel)
    try:
        bruto = _ler_arquivo(fd, nome)
    except (OSError, ErroMembros):
        return resumo
    if bruto is None:
        return resumo
    try:
        texto = bruto.decode("utf-8")
    except UnicodeDecodeError:
        return resumo
    frontmatter, corpo = _separar_frontmatter(texto)
    resumo.titulo = _titulo_da_nota(corpo, nome)
    partes = rel.split("/")
    if len(partes) > 2 and partes[1] in ("projetos", "areas"):
        resumo.inativo = fora_do_a_fazer(frontmatter.status)
    return resumo


def _varrer_pasta_fd(fd: int, prefixo: str) -> tuple[list[PastaArvore], list[NotaResumo]]:
    pastas: list[PastaArvore] = []
    notas: list[NotaResumo] = []
    with os.scandir(fd) as entradas:
        ordenadas = sorted(entradas, key=lambda item: item.name)
    for entrada in ordenadas:
        if entrada.is_symlink():
            continue
        rel = f"{prefixo}/{entrada.name}"
        if entrada.is_dir(follow_symlinks=False):
            try:
                sub_fd = _abrir_subpasta(fd, entrada.name)
            except ErroMembros:
                continue
            if sub_fd is None:
                continue
            try:
                subpastas, subnotas = _varrer_pasta_fd(sub_fd, rel)
            finally:
                os.close(sub_fd)
            pastas.append(
                PastaArvore(nome=entrada.name, caminho=rel, pastas=subpastas, notas=subnotas)
            )
        elif entrada.is_file(follow_symlinks=False) and entrada.name.endswith(".md"):
            notas.append(_ler_nota_resumo_fd(fd, entrada.name, prefixo))
    # Inativos no fim da lista (a ordem por nome se mantém dentro de cada grupo).
    notas.sort(key=lambda nota: nota.inativo)
    return pastas, notas


def _ler_arvore(cofre: Path) -> ArvoreResponse:
    resultado: list[AmbienteArvore] = []
    with _abrir_cofre(cofre) as raiz:
        for amb in _ambientes_fd(raiz):
            pessoa = (
                PessoaResumo(id=amb.pessoa.id, ambiente=amb.pessoa.ambiente, nome=amb.pessoa.nome)
                if amb.pessoa is not None
                else None
            )
            pastas: list[PastaArvore] = []
            notas: list[NotaResumo] = []
            try:
                amb_fd = _abrir_subpasta(raiz, amb.nome)
            except ErroMembros:
                amb_fd = None
            if amb_fd is not None:
                try:
                    pastas, notas = _varrer_pasta_fd(amb_fd, amb.nome)
                finally:
                    os.close(amb_fd)
            resultado.append(
                AmbienteArvore(
                    nome=amb.nome,
                    estado=amb.estado,
                    pessoa=pessoa,
                    pastas=pastas,
                    notas=notas,
                )
            )
    return ArvoreResponse(ambientes=resultado)


def _ler_nota(cofre: Path, caminho: str) -> NotaResponse:
    with _abrir_cofre(cofre) as raiz:
        ambientes_validos = {a.nome for a in _ambientes_fd(raiz)}
        partes = _validar_caminho_nota(caminho, ambientes_validos)
        pasta_fd = os.dup(raiz)
        try:
            for componente in partes[:-1]:
                proximo = _abrir_subpasta(pasta_fd, componente)
                if proximo is None:
                    raise FileNotFoundError("Nota não encontrada.")
                os.close(pasta_fd)
                pasta_fd = proximo
            bruto = _ler_arquivo(pasta_fd, partes[-1])
        finally:
            os.close(pasta_fd)
    if bruto is None:
        raise FileNotFoundError("Nota não encontrada.")
    try:
        texto = bruto.decode("utf-8")
    except UnicodeDecodeError as erro:
        raise ValueError("Codificação inválida: esperado UTF-8.") from erro
    frontmatter, corpo = _separar_frontmatter(texto)
    return NotaResponse(
        caminho=caminho,
        frontmatter=frontmatter,
        corpo=corpo,
        versao=hashlib.sha256(bruto).hexdigest(),
        conteudo=texto,
    )


def criar_rotas_cofre(cofre: Path) -> APIRouter:
    roteador = APIRouter()

    # `inativo` só aparece quando é verdadeiro: o formato antigo da árvore não muda.
    @roteador.get(
        "/api/v1/cofre/arvore", response_model=ArvoreResponse, response_model_exclude_defaults=True
    )
    def obter_arvore() -> ArvoreResponse:
        try:
            return _ler_arvore(cofre)
        except (ErroMembros, OSError) as erro:
            raise HTTPException(
                status_code=500,
                detail="Configuração do cofre indisponível.",
            ) from erro

    @roteador.get("/api/v1/cofre/nota", response_model=NotaResponse)
    def obter_nota(caminho: str = "") -> NotaResponse:
        try:
            return _ler_nota(cofre, caminho)
        except _ErroCaminho as erro:
            raise HTTPException(status_code=400, detail=str(erro)) from erro
        except (FileNotFoundError, ErroMembros) as erro:
            raise HTTPException(status_code=404, detail="Nota não encontrada.") from erro
        except ValueError as erro:
            raise HTTPException(status_code=400, detail=str(erro)) from erro
        except OSError as erro:
            raise HTTPException(
                status_code=500,
                detail="Erro ao ler a nota.",
            ) from erro

    return roteador
