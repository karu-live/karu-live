"""Leitura de tarefas Markdown, sem escrita nem configuração global."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

import yaml

from karu.apelidos import chave
from karu.membros import (
    ErroMembros,
    _abrir_cofre,
    _abrir_subpasta,
    _ambientes_fd,
    nome_arquivo_tarefas,
)

ARQUIVO_DOMESTICO = "lembretes_casa.md"
SECAO_COMPRAS = "🛒 Compras & Mercado"
SECAO_CASA = "🏡 Casa & Família"

Origem = Literal["avulsa", "projeto", "area", "compra"]
_SECOES_DOMESTICAS: dict[str, Origem] = {SECAO_COMPRAS: "compra", SECAO_CASA: "avulsa"}

# Vocabulário normalizado da seção de compras do Organizador da v1.
_ITENS_DA_CASA = (
    "comprar",
    "compra",
    "mercado",
    "feira",
    "acucar",
    "aveia",
    "leite",
    "presunto",
    "queijo",
    "iogurte",
    "suco",
    "ovos",
    "ovo",
    "pao",
    "cafe",
    "arroz",
    "feijao",
    "manteiga",
    "fruta",
    "frutas",
    "verdura",
    "verduras",
    "carne",
    "frango",
    "peixe",
    "sabao",
    "detergente",
    "papel higienico",
    "shampoo",
    "sabonete",
    "racao",
    "h2o",
    "agua",
    "supermercado",
    "farmacia",
    "pirex",
    "panela",
    "prato",
    "copo",
    "talher",
    "utensilio",
    "utensilios",
    "lote",
    "tomate",
    "tomates",
    "macarrao",
    "massa",
)


LIMITE_ARQUIVO = 1024 * 1024
_CHECKBOX = re.compile(r"^\s*-\s*\[([ xX])\]\s*(.*)$")
_PRAZO = re.compile(r"(?:📅|⏳)\s*(\d{4}-\d{2}-\d{2})")
_CONCLUSAO = re.compile(r"✅\s*(\d{4}-\d{2}-\d{2})")
_HORARIO = re.compile(r"(?:⏰|\bàs|\bas)\s*([01]?\d|2[0-3]):([0-5]\d)\b")
_CERCA = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_PASTAS: tuple[tuple[str, Literal["projeto", "area"]], ...] = (
    ("projetos", "projeto"),
    ("areas", "area"),
)


def secao_domestica(texto: str) -> str:
    normalizado = chave(" ".join(texto.split()))
    return SECAO_COMPRAS if any(item in normalizado for item in _ITENS_DA_CASA) else SECAO_CASA


class AmbienteInexistente(ValueError):
    """O filtro não corresponde a um ambiente do cofre."""


@dataclass(frozen=True)
class LinhaTarefa:
    concluida: bool
    texto: str
    prazo: str | None
    data_conclusao: str | None
    horario: str | None
    linha: int


@dataclass(frozen=True)
class Tarefa(LinhaTarefa):
    id: str
    ambiente: str
    caminho: str
    titulo: str
    origem: Origem


@dataclass(frozen=True)
class Projeto:
    ambiente: str
    caminho: str
    titulo: str
    prazo: str


@dataclass(frozen=True)
class ItemAtivo:
    ambiente: str
    caminho: str
    titulo: str
    prazo: str | None
    origem: Literal["projeto", "area"]


@dataclass(frozen=True)
class BlocoAtivo(ItemAtivo):
    tarefas: list[Tarefa]
    abertas: int


@dataclass
class Coleta:
    tarefas: list[Tarefa] = field(default_factory=list)
    projetos: list[Projeto] = field(default_factory=list)
    versoes: dict[str, str] = field(default_factory=dict)
    itens_ativos: list[ItemAtivo] = field(default_factory=list)


@dataclass
class Painel:
    data: str
    total_pendentes: int
    contagens: dict[str, int]
    atrasadas: list[Tarefa]
    hoje: list[Tarefa]
    avulsas: list[Tarefa]
    projetos: list[Tarefa]
    projetos_vencidos: list[Projeto]
    compras: list[Tarefa] = field(default_factory=list)
    cronograma: dict[str, list[Tarefa]] = field(default_factory=dict)
    projetos_ativos: list[BlocoAtivo] = field(default_factory=list)
    areas_ativas: list[BlocoAtivo] = field(default_factory=list)


def _data(valor: object) -> str | None:
    if isinstance(valor, date):
        valor = valor.isoformat()
    if not isinstance(valor, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor):
        return None
    try:
        return date.fromisoformat(valor).isoformat()
    except ValueError:
        return None


def extrair_tarefa(linha: str, numero_linha: int = 1) -> LinhaTarefa | None:
    """Extrai uma linha; o chamador informa sua posição (base 1) no arquivo."""
    match = _CHECKBOX.fullmatch(linha.rstrip("\r\n"))
    if match is None:
        return None
    resto = match[2].strip()
    prazo = _PRAZO.search(resto)
    conclusao = _CONCLUSAO.search(resto)
    horario = _HORARIO.search(resto)
    texto = _HORARIO.sub("", _CONCLUSAO.sub("", _PRAZO.sub("", resto))).strip()
    if not texto or (texto.startswith("*(") and texto.endswith(")*")):
        return None
    return LinhaTarefa(
        concluida=match[1].lower() == "x",
        texto=texto,
        prazo=_data(prazo[1]) if prazo else None,
        data_conclusao=_data(conclusao[1]) if conclusao else None,
        horario=f"{int(horario[1]):02d}:{horario[2]}" if horario else None,
        linha=numero_linha,
    )


def _normalizar(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto.lower()) if not unicodedata.combining(c)
    ).strip()


def _ler_limitado(fd: int, nome: str) -> bytes | None:
    try:
        numero = os.open(nome, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(numero, "rb") as arquivo:
            info = os.fstat(arquivo.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > LIMITE_ARQUIVO:
                return None
            bruto = arquivo.read(LIMITE_ARQUIVO + 1)
        if len(bruto) > LIMITE_ARQUIVO:
            return None
        return bruto
    except OSError:
        return None


def _escanear(
    texto: str,
    caminho: str,
    ambiente: str,
    origem: Origem,
    coleta: Coleta,
    *,
    domestica: bool = False,
) -> None:
    linhas = texto.splitlines()
    inicio = 0
    meta: dict[str, object] = {}
    if linhas and linhas[0] == "---":
        try:
            fim = linhas.index("---", 1)
            dados = yaml.safe_load("\n".join(linhas[1:fim]))
        except (ValueError, yaml.YAMLError):
            return
        if dados is None:
            dados = {}
        if not isinstance(dados, dict):
            return
        meta = dados
        inicio = fim + 1
    if origem != "avulsa" and _normalizar(str(meta.get("status", ""))) in {
        "concluido",
        "arquivado",
        "pausado",
    }:
        return
    titulo = Path(caminho).stem
    titulo_encontrado = False
    cerca = ""
    tamanho_cerca = 0
    secao_ignorada: int | None = None
    em_lista = False
    origem_item: Origem | None = None if domestica else origem
    itens: list[tuple[LinhaTarefa, Origem]] = []
    for numero, linha in enumerate(linhas[inicio:], inicio + 1):
        # Quatro espaços/tab iniciam código fora de listas. Dentro de uma lista,
        # a mesma indentação é usada por subtarefas Markdown.
        indentada = linha.startswith(("    ", "\t"))
        if indentada and not em_lista:
            continue
        fence = _CERCA.match(linha)
        if cerca:
            if (
                fence
                and fence[1][0] == cerca
                and len(fence[1]) >= tamanho_cerca
                and not fence[2].strip()
            ):
                cerca = ""
            continue
        if fence:
            cerca, tamanho_cerca = fence[1][0], len(fence[1])
            em_lista = False
            continue
        cabecalho = re.match(r"^ {0,3}(#{1,6})\s+(.+)$", linha)
        if cabecalho:
            em_lista = False
            nivel = len(cabecalho[1])
            if domestica and nivel <= 2:
                secao = cabecalho[2].strip()
                origem_item = _SECOES_DOMESTICAS.get(secao) if nivel == 2 else None
            if nivel == 1 and not titulo_encontrado:
                titulo, titulo_encontrado = cabecalho[2].strip(), True
            if secao_ignorada is not None and nivel <= secao_ignorada:
                secao_ignorada = None
            if any(
                t in _normalizar(cabecalho[2]) for t in ("backlog", "ideias futuras", "historico")
            ):
                secao_ignorada = nivel
            continue
        if linha.strip() and not indentada:
            em_lista = re.match(r"^ {0,3}(?:[-+*]|\d+[.)])\s+", linha) is not None
        if origem_item is not None and secao_ignorada is None and "💡" not in linha:
            tarefa = extrair_tarefa(linha, numero)
            if tarefa:
                itens.append((tarefa, origem_item))
    prazo_projeto = _data(meta.get("prazo"))
    if origem in ("projeto", "area"):
        coleta.itens_ativos.append(ItemAtivo(ambiente, caminho, titulo, prazo_projeto, origem))
    if origem == "projeto" and prazo_projeto:
        coleta.projetos.append(Projeto(ambiente, caminho, titulo, prazo_projeto))
    for item, origem_item in itens:
        identidade = json.dumps([caminho, item.linha, item.texto], ensure_ascii=False)
        coleta.tarefas.append(
            Tarefa(
                concluida=item.concluida,
                texto=item.texto,
                prazo=item.prazo,
                data_conclusao=item.data_conclusao,
                horario=item.horario,
                linha=item.linha,
                id=hashlib.sha256(identidade.encode()).hexdigest(),
                ambiente=ambiente,
                caminho=caminho,
                titulo=titulo,
                origem=origem_item,
            )
        )


def _ler_tarefas(
    fd: int, caminho: str, ambiente: str, origem: Origem, coleta: Coleta, *, domestica: bool = False
) -> None:
    bruto = _ler_limitado(fd, caminho.rsplit("/", 1)[-1])
    if bruto is None:
        return
    try:
        texto = bruto.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        return
    inicio = len(coleta.tarefas)
    _escanear(texto, caminho, ambiente, origem, coleta, domestica=domestica)
    if len(coleta.tarefas) > inicio:
        coleta.versoes[caminho] = hashlib.sha256(bruto).hexdigest()


def _varrer(
    fd: int,
    prefixo: str,
    ambiente: str,
    origem: Literal["projeto", "area"],
    coleta: Coleta,
) -> None:
    with os.scandir(fd) as entradas:
        nomes = sorted(e.name for e in entradas if not e.is_symlink())
    for nome in nomes:
        # A decisão de seguir uma pasta também é feita por descritor, não por Path.resolve.
        try:
            info = os.stat(nome, dir_fd=fd, follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                sub = _abrir_subpasta(fd, nome)
                if sub is not None:
                    try:
                        _varrer(sub, f"{prefixo}/{nome}", ambiente, origem, coleta)
                    finally:
                        os.close(sub)
            elif stat.S_ISREG(info.st_mode) and nome.endswith(".md"):
                _ler_tarefas(fd, f"{prefixo}/{nome}", ambiente, origem, coleta)
        except (OSError, ErroMembros):
            continue


def coletar(cofre: Path, ambiente: str | None = None) -> Coleta:
    """Lê tarefas e prazos de projetos, preservando metadados até de projetos sem ações."""
    coleta = Coleta()
    with _abrir_cofre(cofre) as raiz:
        ambientes = _ambientes_fd(raiz)
        if ambiente is not None and ambiente not in {a.nome for a in ambientes}:
            raise AmbienteInexistente("Ambiente não encontrado.")
        for amb in ambientes:
            if ambiente is not None and amb.nome != ambiente:
                continue
            pasta = _abrir_subpasta(raiz, amb.nome)
            if pasta is None:
                continue
            try:
                nome = nome_arquivo_tarefas(amb.nome)
                _ler_tarefas(pasta, f"{amb.nome}/{nome}", amb.nome, "avulsa", coleta)
                _ler_tarefas(pasta, f"{amb.nome}/Lista de compras.md", amb.nome, "compra", coleta)
                if amb.estado == "compartilhado":
                    _ler_tarefas(
                        pasta,
                        f"{amb.nome}/{ARQUIVO_DOMESTICO}",
                        amb.nome,
                        "avulsa",
                        coleta,
                        domestica=True,
                    )
                for subpasta, origem in _PASTAS:
                    try:
                        sub = _abrir_subpasta(pasta, subpasta)
                    except (OSError, ErroMembros):
                        continue
                    if sub is not None:
                        try:
                            _varrer(sub, f"{amb.nome}/{subpasta}", amb.nome, origem, coleta)
                        finally:
                            os.close(sub)
            finally:
                os.close(pasta)
    return coleta


def painel(tarefas: Coleta, data_ref: date) -> Painel:
    """Agrupa pendências sem consultar o disco. Prazos futuros ficam na coleta."""
    grupos: dict[str, list[Tarefa]] = {
        k: [] for k in ("atrasadas", "hoje", "avulsas", "projetos", "compras")
    }
    hoje = data_ref.isoformat()
    limite = (data_ref + timedelta(days=14)).isoformat()
    cronograma: dict[str, list[Tarefa]] = {}
    abertas_por_nota: dict[str, list[Tarefa]] = {}
    for tarefa in tarefas.tarefas:
        if tarefa.concluida:
            continue
        if tarefa.origem in ("projeto", "area"):
            abertas_por_nota.setdefault(tarefa.caminho, []).append(tarefa)
        if tarefa.prazo and hoje < tarefa.prazo <= limite:
            cronograma.setdefault(tarefa.prazo, []).append(tarefa)
        if tarefa.origem == "compra":
            grupos["compras"].append(tarefa)
            continue
        if tarefa.prazo:
            if tarefa.prazo < hoje:
                grupos["atrasadas"].append(tarefa)
            elif tarefa.prazo == hoje:
                grupos["hoje"].append(tarefa)
        else:
            grupos["avulsas" if tarefa.origem == "avulsa" else "projetos"].append(tarefa)
    for grupo in grupos.values():
        grupo.sort(key=lambda t: (t.prazo or "", t.horario or "99:99", t.caminho, t.linha))
    cronograma = {
        dia: sorted(itens, key=lambda t: (t.horario or "99:99", t.caminho, t.linha))
        for dia, itens in sorted(cronograma.items())
    }
    vencidos = sorted(
        (p for p in tarefas.projetos if p.prazo < hoje),
        key=lambda p: (p.prazo, p.caminho),
    )
    contagens = {nome: len(itens) for nome, itens in grupos.items()}
    total = sum(contagens.values())
    contagens["projetos_vencidos"] = len(vencidos)
    projetos_ativos: list[BlocoAtivo] = []
    areas_ativas: list[BlocoAtivo] = []
    for item in tarefas.itens_ativos:
        abertas = abertas_por_nota.get(item.caminho, [])
        abertas.sort(key=lambda t: (t.prazo is None, t.prazo or "", t.horario or "99:99", t.linha))
        bloco = BlocoAtivo(
            item.ambiente, item.caminho, item.titulo, item.prazo, item.origem, abertas, len(abertas)
        )
        (projetos_ativos if item.origem == "projeto" else areas_ativas).append(bloco)
    return Painel(
        hoje,
        total,
        contagens,
        grupos["atrasadas"],
        grupos["hoje"],
        grupos["avulsas"],
        grupos["projetos"],
        vencidos,
        grupos["compras"],
        cronograma,
        projetos_ativos,
        areas_ativas,
    )


def tarefas_do_texto(texto: str, caminho: str, ambiente: str) -> list[Tarefa]:
    """As tarefas que o painel enxerga num texto (mesma regra de `coletar`, sem tocar o disco)."""
    coleta = Coleta()
    _escanear(texto, caminho, ambiente, "avulsa", coleta)
    return coleta.tarefas
