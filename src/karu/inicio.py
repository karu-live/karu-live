"""`karu init`: cria um cofre novo com a estrutura inicial de cada ambiente."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from importlib.resources import files
from pathlib import Path

from karu.credenciais import ErroCredenciais, emitir_convite
from karu.membros import (
    COMPARTILHADO,
    ErroMembros,
    Pessoa,
    _abrir_cofre,
    _abrir_subpasta,
    _criar_pastas_fd,
    criar_configuracao,
    validar_nome_ambiente,
)


class ErroInicio(ValueError):
    """Entrada recusada pelo `karu init`; a mensagem diz o que corrigir."""


NOME_GUIA = "sobre-o-karu.md"


def _texto_guia() -> bytes:
    """Lê a nota inicial incluída no pacote Python."""
    return files("karu").joinpath("conteudo/sobre-o-karu.md").read_bytes()


def _criar_guia(cofre: Path) -> bool:
    """Cria a nota padrão uma vez, sem seguir links nem substituir bytes existentes."""
    texto = _texto_guia()
    with _abrir_cofre(cofre) as raiz:
        _criar_pastas_fd(raiz, COMPARTILHADO)
        pasta = _abrir_subpasta(raiz, COMPARTILHADO)
        assert pasta is not None
        try:
            notas = _abrir_subpasta(pasta, "notas")
            assert notas is not None
            try:
                try:
                    numero = os.open(
                        NOME_GUIA,
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                        0o644,
                        dir_fd=notas,
                    )
                except FileExistsError:
                    return False
                with os.fdopen(numero, "wb") as saida:
                    saida.write(texto)
                    saida.flush()
                    os.fsync(saida.fileno())
            finally:
                os.close(notas)
        finally:
            os.close(pasta)
    return True


def pessoa_de_texto(texto: str) -> Pessoa:
    """`id:Nome de exibição` -> Pessoa. O identificador é também o nome da pasta do ambiente."""
    identificador, separador, nome = texto.partition(":")
    if not separador:
        raise ErroInicio(f"pessoa {texto!r}: use o formato id:Nome de exibição.")
    identificador = identificador.strip()
    nome = nome.strip()
    try:
        validar_nome_ambiente(identificador)
    except ErroMembros as erro:
        raise ErroInicio(f"pessoa {texto!r}: {erro}") from erro
    if not nome:
        raise ErroInicio(f"pessoa {texto!r}: falta o nome de exibição.")
    return Pessoa(id=identificador, ambiente=identificador, nome=nome)


def validar_conjunto(pessoas: Sequence[Pessoa]) -> None:
    if not pessoas:
        raise ErroInicio("informe pelo menos uma pessoa.")
    vistos: set[str] = set()
    for p in pessoas:
        if p.id in vistos:
            raise ErroInicio(f"identificador repetido: {p.id!r}.")
        vistos.add(p.id)


def validar_destino(pasta: Path) -> None:
    """Recusa o que existe e não está vazio (ou não é uma pasta comum). Nunca sobrescreve."""
    if os.path.islink(pasta):
        raise ErroInicio(f"{str(pasta)!r} é um link simbólico; escolha uma pasta comum.")
    if not os.path.lexists(pasta):
        return
    if not pasta.is_dir():
        raise ErroInicio(f"{str(pasta)!r} já existe e não é uma pasta.")
    if any(pasta.iterdir()):
        raise ErroInicio(f"a pasta {str(pasta)!r} já existe e não está vazia; nada foi criado.")


def _perguntar(
    pergunta: str,
    entrada: Callable[[str], str],
    saida: Callable[[str], None],
    validar: Callable[[str], object],
) -> str:
    while True:
        resposta = entrada(pergunta).strip()
        try:
            validar(resposta)
        except ErroInicio as erro:
            saida(f"  {erro}")
            continue
        return resposta


def perguntar_pessoas(
    entrada: Callable[[str], str] | None = None, saida: Callable[[str], None] | None = None
) -> list[Pessoa]:
    """Modo interativo: quantas pessoas e, para cada uma, o identificador e o nome."""
    entrada = entrada or input
    saida = saida or print

    def _quantidade(texto: str) -> int:
        if not texto.isascii() or not texto.isdigit() or int(texto) < 1:
            raise ErroInicio("digite um número, 1 ou mais.")
        return int(texto)

    quantas = int(_perguntar("Quantas pessoas usam o Karu? ", entrada, saida, _quantidade))
    pessoas: list[Pessoa] = []
    usados: set[str] = set()
    for i in range(1, quantas + 1):

        def _id(texto: str, usados: set[str] = usados) -> str:
            try:
                validar_nome_ambiente(texto)
            except ErroMembros as erro:
                raise ErroInicio(str(erro)) from erro
            if texto in usados:
                raise ErroInicio(f"identificador repetido: {texto!r}.")
            return texto

        def _nome(texto: str) -> str:
            if not texto:
                raise ErroInicio("falta o nome de exibição.")
            return texto

        identificador = _perguntar(
            f"Pessoa {i}: identificador (minúsculas, sem acento e sem espaço): ",
            entrada,
            saida,
            _id,
        )
        nome = _perguntar(f"Pessoa {i}: nome de exibição: ", entrada, saida, _nome)
        usados.add(identificador)
        pessoas.append(Pessoa(id=identificador, ambiente=identificador, nome=nome))
    return pessoas


@dataclass(frozen=True)
class Convite:
    pessoa: Pessoa
    codigo: str
    expira: datetime


@dataclass(frozen=True)
class ResultadoInit:
    criados: list[str]
    convites: list[Convite]


def iniciar_cofre(pasta: Path, pessoas: Sequence[Pessoa]) -> ResultadoInit:
    """Cria o cofre e um convite de primeiro acesso por pessoa. Devolve o que foi criado e os
    convites (os códigos só existem aqui: no disco fica apenas o hash)."""
    validar_conjunto(pessoas)
    validar_destino(pasta)
    try:
        criar_configuracao(pasta, list(pessoas))
        _criar_guia(pasta)
        convites = []
        for p in pessoas:
            codigo, expira = emitir_convite(pasta, p.id)
            convites.append(Convite(p, codigo, expira))
    except (ErroMembros, ErroCredenciais) as erro:
        raise ErroInicio(str(erro)) from erro
    criados: list[str] = []
    for dirpath, dirnames, filenames in os.walk(pasta):
        dirnames.sort()
        base = Path(dirpath).relative_to(pasta)
        criados.extend(f"{(base / n).as_posix()}/" for n in dirnames)
        criados.extend((base / n).as_posix() for n in sorted(filenames))
    return ResultadoInit(sorted(criados), convites)
