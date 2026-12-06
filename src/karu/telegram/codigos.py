"""Dicionário único dos códigos rápidos, empacotado para Telegram e Portal."""

from __future__ import annotations

from importlib.resources import files
from typing import Any

import yaml

from karu.busca import Busca
from karu.escrita import Escritor
from karu.membros import Pessoa
from karu.nucleo.cofre import autoria_pessoa


class SemListaDeCompras(ValueError):
    """O ambiente compartilhado e o pessoal não têm lista de compras."""


def anotar_compra(escritor: Escritor, pessoa: Pessoa, texto: str, *, canal: str) -> str:
    nucleo = escritor.nucleo()
    for ambiente in dict.fromkeys(("compartilhado", pessoa.ambiente)):
        caminho = f"{ambiente}/Lista de compras.md"
        if nucleo.conteudo_atual(caminho) is not None:
            if canal == "portal":
                escritor.validar_caminho(caminho)
            return nucleo.anotar_afazer(
                pessoa.ambiente,
                texto,
                compras=caminho,
                autoria=autoria_pessoa(pessoa.id),
                canal=canal,
            )
    raise SemListaDeCompras()


def ler_codigos() -> dict[str, Any]:
    fonte = files("karu").joinpath("conteudo/codigos-rapidos.yaml")
    dados = yaml.safe_load(fonte.read_text(encoding="utf-8"))
    if not isinstance(dados, dict) or dados.get("versao") != 1:
        raise ValueError("Tabela de códigos inválida")
    codigos = dados.get("codigos")
    esperados = {"#": "tarefa", "$": "compra", "@": "anotar", "%": "avancado"}
    if not isinstance(codigos, dict) or set(codigos) != set(esperados):
        raise ValueError("Tabela de códigos inválida")
    for simbolo, acao in esperados.items():
        item = codigos[simbolo]
        if (
            not isinstance(item, dict)
            or item.get("acao") != acao
            or not isinstance(item.get("descricao"), str)
        ):
            raise ValueError("Tabela de códigos inválida")
    return dados


def interpretar_codigo(texto: str) -> tuple[str, str] | None:
    limpo = texto.strip()
    if not limpo:
        return None
    codigo = ler_codigos()["codigos"].get(limpo[0])
    if codigo is None:
        return None
    return str(codigo["acao"]), limpo[1:].strip()


def separar_anotacao(texto: str) -> tuple[str, str]:
    """`@alvo texto` ou `@[[caminho com espaços]] texto`."""
    if texto.startswith("[["):
        fim = texto.find("]]", 2)
        if fim < 0:
            raise ValueError("Alvo da anotação inválido")
        return texto[2:fim].split("|", 1)[0].strip(), texto[fim + 2 :].strip()
    alvo, _, corpo = texto.partition(" ")
    return alvo.strip(), corpo.strip()


def propor_anotacao(
    escritor: Escritor, busca: Busca, pessoa: Pessoa, alvo: str, texto: str
) -> tuple[str, str]:
    """Anota na seção da IA de arquivo existente; só a proposta é gravada."""
    if not alvo or len(alvo) > 1000 or not texto or len(texto) > 400:
        raise ValueError("Anotação inválida")
    if any(ord(c) < 32 for c in texto):
        raise ValueError("Anotação inválida")
    caminho = alvo if alvo.endswith(".md") else alvo + ".md"
    nucleo = escritor.nucleo()
    if "/" in caminho:
        escritor.validar_caminho(caminho)
    else:
        # Um nome curto só vale se resolver para um único arquivo.
        nome = alvo.casefold()
        sem_extensao = nome.removesuffix(".md")
        achados = busca.buscar(alvo[:-3] if sem_extensao != nome else alvo, limite=100)
        exatos = [
            r.caminho
            for r in achados
            if r.caminho.rsplit("/", 1)[-1].casefold().removesuffix(".md") == sem_extensao
            or r.titulo.casefold() == nome
        ]
        if len(set(exatos)) != 1:
            raise ValueError("Alvo não encontrado ou ambíguo")
        caminho = exatos[0]
        escritor.validar_caminho(caminho)
    bruto = nucleo.conteudo_atual(caminho)
    if bruto is None:
        raise FileNotFoundError(caminho)
    linhas = bruto.splitlines(keepends=True)
    indices = [
        i for i, linha in enumerate(linhas) if linha.rstrip(b"\r\n") == b"## Complemento da IA"
    ]
    if len(indices) > 1:
        raise ValueError("Seção ambígua")
    quebra = b"\r\n" if b"\r\n" in bruto else b"\n"
    linha = f"- {texto}".encode() + quebra
    if indices:
        fim = indices[0] + 1
        while fim < len(linhas) and not linhas[fim].startswith(b"## "):
            fim += 1
        bloco = b"".join(linhas[indices[0] + 1 : fim])
        separador = b"" if bloco.endswith(b"\n") else quebra
        depois = b"".join(linhas[:fim]) + separador + linha + b"".join(linhas[fim:])
    else:
        separador = b"" if bruto.endswith(b"\n") else quebra
        depois = bruto + separador + b"## Complemento da IA" + quebra * 2 + linha
    proposta = nucleo.propor(
        caminho, depois, pediu_por=pessoa.id, esperado=bruto, validar_links=True
    )
    return proposta, caminho
