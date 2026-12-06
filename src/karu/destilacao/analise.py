"""Leitura integral de origens e consulta ao catálogo, sem alterar notas."""

from __future__ import annotations

import base64
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from karu.busca import Busca
from karu.destilacao.lotes import agrupar, tema
from karu.membros import Pessoa, _abrir_cofre, _ambientes_fd
from karu.nucleo.arquivos import ler, pai, validar_relativo
from karu.nucleo.bloco_humano import extrair_bloco_humano

EXTENSOES = {
    ".md",
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".mp3",
    ".wav",
    ".docx",
    ".xlsx",
    ".csv",
    ".txt",
    ".mp4",
}


def ler_origem(cofre: Path, caminho: str) -> bytes:
    validar_relativo(caminho)
    with _abrir_cofre(cofre) as fd:
        validos = {a.nome for a in _ambientes_fd(fd)} | {"inbox", "fontes", "arquivo"}
    if caminho.split("/")[0] not in validos or "_karu" in caminho.split("/"):
        raise ValueError("Origem fora dos locais de destilação")
    if Path(caminho).suffix.lower() not in EXTENSOES:
        raise ValueError("Formato não aceito na destilação")
    with pai(cofre, caminho) as (fd, nome):
        bruto = ler(fd, nome)
    if bruto is None:
        raise FileNotFoundError(caminho)
    if len(bruto) > 8 * 1024 * 1024:
        raise ValueError("Item grande demais: indique itens menores, sem leitura parcial")
    return bruto


def metadados(bruto: bytes) -> tuple[dict[str, Any], str]:
    texto = bruto.decode("utf-8")
    fm = re.match(r"^---\r?\n(.*?)\r?\n---(?:\r?\n|$)", texto, re.S)
    try:
        meta = yaml.safe_load(fm[1]) if fm else {}
    except (yaml.YAMLError, RecursionError):
        meta = {}
    return meta if isinstance(meta, dict) else {}, texto[fm.end() :] if fm else texto


def humano(bruto: bytes) -> bytes:
    bloco = extrair_bloco_humano(bruto)
    if bloco is not None:
        return b"".join(bloco.splitlines(keepends=True)[1:])
    # Uma nota bruta inteira continua literal, inclusive títulos internos e texto hostil.
    _, corpo = metadados(bruto)
    return corpo.encode("utf-8")


def analisar(cofre: Path, pessoa: Pessoa, busca: Busca, caminhos: list[str]) -> dict[str, Any]:
    if not 1 <= len(caminhos) <= 40 or len(set(caminhos)) != len(caminhos):
        raise ValueError("Indique de 1 a 40 itens distintos")
    itens = []
    vistos: dict[str, str] = {}
    for caminho in caminhos:
        bruto = ler_origem(cofre, caminho)
        digest = hashlib.sha256(bruto).hexdigest()
        binario = Path(caminho).suffix.lower() not in {".md", ".txt", ".csv"}
        meta: dict[str, Any] = {}
        texto = ""
        if not binario:
            meta, texto = metadados(bruto)
        elif caminho.lower().endswith(".pdf") and shutil.which("pdftotext"):
            try:
                resultado = subprocess.run(
                    ["pdftotext", "-", "-"],
                    input=bruto,
                    capture_output=True,
                    timeout=30,
                    check=False,
                )
                if resultado.returncode == 0:
                    texto = resultado.stdout.decode("utf-8")
            except subprocess.TimeoutExpired:
                pass
        titulo = re.search(r"^#\s+(.+)$", texto, re.M)
        criado = meta.get("criado")
        try:
            quando = datetime.fromisoformat(str(criado)).replace(tzinfo=UTC).isoformat()
        except ValueError:
            with pai(cofre, caminho) as (fd, nome):
                info = os.stat(nome, dir_fd=fd, follow_symlinks=False)
            quando = datetime.fromtimestamp(info.st_mtime, UTC).isoformat()
        assunto, correcoes = tema(texto)
        essencial = humano(bruto).decode("utf-8") if not binario else texto
        termos = [p for p in re.findall(r"\w+", essencial or Path(caminho).stem) if len(p) > 3][:6]
        candidatos = {}
        for termo in termos:
            for r in busca.buscar(termo, limite=10):
                if r.caminho not in caminhos:
                    candidatos[r.caminho] = r
        relacionados = list(candidatos.values())[:20]
        proximas = []
        for r in relacionados:
            try:
                vivo = ler_origem(cofre, r.caminho)
                comparavel = humano(vivo).decode("utf-8")
                if difflib.SequenceMatcher(None, essencial, comparavel).ratio() >= 0.85:
                    proximas.append(r.caminho)
            except (ValueError, OSError):
                pass
        itens.append(
            {
                "caminho": caminho,
                "hash": digest,
                "bruto": base64.b64encode(bruto).decode(),
                "texto": bruto.decode("utf-8") if not binario else texto,
                "essencial": essencial,
                "titulo": titulo[1] if titulo else Path(caminho).stem,
                "autor": str(meta.get("autor") or pessoa.id),
                "ambiente": str(meta.get("ambiente") or pessoa.ambiente),
                "quando": quando,
                "binario": binario,
                "leitura_semantica": bool(texto) or not binario,
                "duplicata_de": vistos.get(digest),
                "duplicatas_proximas": proximas,
                "tema": assunto,
                "interpretacoes": correcoes,
                "relacionadas": [
                    {"caminho": r.caminho, "titulo": r.titulo, "tipo": r.tipo}
                    for r in relacionados
                    if r.caminho not in caminhos
                ],
            }
        )
        vistos.setdefault(digest, caminho)
    if len(json.dumps(itens, ensure_ascii=False)) > 64 * 1024 * 1024:
        raise ValueError("Lote não cabe integralmente: divida os itens em lotes menores")
    catalogo = busca.catalogo()
    return {
        "itens": itens,
        "lotes": agrupar(itens),
        "catalogo": catalogo,
        "pediu_por": pessoa.id,
        "ambiente": pessoa.ambiente,
    }


def expandir(cofre: Path, caminhos: list[str]) -> list[str]:
    """Pastas indicadas são enumeradas integralmente; acima do lote, recusa sem truncar."""
    import stat

    from karu.membros import _abrir_subpasta

    saida: dict[str, None] = {}

    def visitar(fd: int, nome: str, rel: str) -> None:
        info = os.stat(nome, dir_fd=fd, follow_symlinks=False)
        if stat.S_ISLNK(info.st_mode):
            raise ValueError("Atalho não pode ser destilado")
        if stat.S_ISDIR(info.st_mode):
            sub = _abrir_subpasta(fd, nome)
            if sub is None:
                raise FileNotFoundError(rel)
            try:
                for filho in sorted(os.listdir(sub)):
                    if filho.startswith(".") or filho == "_karu":
                        continue
                    visitar(sub, filho, rel + "/" + filho)
            finally:
                os.close(sub)
        elif stat.S_ISREG(info.st_mode) and Path(nome).suffix.lower() in EXTENSOES:
            saida[rel] = None
            if len(saida) > 40:
                raise ValueError("Divida a pasta em lotes de até 40 itens; nada foi truncado")

    with _abrir_cofre(cofre) as raiz:
        validos = {a.nome for a in _ambientes_fd(raiz)} | {"inbox", "fontes", "arquivo"}
    for caminho in caminhos:
        validar_relativo(caminho)
        if caminho.split("/")[0] not in validos or "_karu" in caminho.split("/"):
            raise ValueError("Origem fora dos locais de destilação")
        with pai(cofre, caminho) as (fd, nome):
            visitar(fd, nome, caminho)
    return list(saida)
