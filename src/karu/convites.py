"""Convites gerados por outra pessoa, pelo Portal: o registro que impede que sejam silenciosos.

Cada convite deixa uma linha em `_karu/convites-gerados.json` (quem gerou, para quem, quando e a
validade). **Nunca** o código nem o hash dele. O aviso para a pessoa-alvo existe enquanto o
convite correspondente ainda espera uso (nas credenciais), não venceu e a pessoa ainda não o
viu; quando o convite é usado, substituído ou vence, o aviso some sozinho.

A leitura e a escrita seguem as garantias do núcleo: por descritor, sem seguir symlink, sob
`flock` da pasta `_karu`, escrita atômica e arquivo ilegível nunca sobrescrito.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from karu import credenciais
from karu.credenciais import ErroCredenciais, escrever_atomico
from karu.membros import (
    DIRETORIO_CONFIG,
    ErroMembros,
    _abrir_cofre,
    _abrir_subpasta,
    _ler_arquivo,
    ler_pessoas,
)

ARQUIVO_REGISTRO = "convites-gerados.json"
VERSAO_REGISTRO = 1
MAXIMO_LINHAS = 200  # teto do registro; nunca se descarta um registro ativo para caber nele
_CHAVES = {"id", "por", "para", "em", "expira", "visto"}


class RegistroCheio(ErroCredenciais):
    """O registro está no teto só com convites ainda ativos: recusa gerar mais um."""


@dataclass(frozen=True)
class Aviso:
    id: str
    por: str
    por_nome: str
    em: datetime
    expira: datetime


def _texto(momento: datetime) -> str:
    return momento.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _data(texto: object) -> datetime:
    if not isinstance(texto, str):
        raise ErroCredenciais("registro de convites: data inválida.")
    try:
        return datetime.strptime(texto, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError as erro:
        raise ErroCredenciais("registro de convites: data inválida.") from erro


def _ler(pasta: int) -> list[dict[str, object]]:
    bruto = _ler_arquivo(pasta, ARQUIVO_REGISTRO)
    if bruto is None:
        return []
    try:
        dados = json.loads(bruto.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as erro:
        raise ErroCredenciais(f"{ARQUIVO_REGISTRO} não é um JSON válido.") from erro
    if (
        not isinstance(dados, dict)
        or set(dados) != {"versao", "convites"}
        or dados["versao"] != VERSAO_REGISTRO
        or not isinstance(dados["convites"], list)
    ):
        raise ErroCredenciais(f"{ARQUIVO_REGISTRO} está fora do formato esperado.")
    linhas: list[dict[str, object]] = []
    for item in dados["convites"]:
        if (
            not isinstance(item, dict)
            or set(item) != _CHAVES
            or not all(isinstance(item[k], str) for k in _CHAVES - {"visto"})
            or type(item["visto"]) is not bool
        ):
            raise ErroCredenciais(f"{ARQUIVO_REGISTRO} tem uma linha fora do formato.")
        _data(item["em"])
        _data(item["expira"])
        linhas.append(dict(item))
    return linhas


def _gravar(pasta: int, linhas: list[dict[str, object]]) -> None:
    texto = (
        json.dumps(
            {"versao": VERSAO_REGISTRO, "convites": linhas},
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
    escrever_atomico(pasta, ARQUIVO_REGISTRO, texto)


@contextlib.contextmanager
def _transacao(cofre: Path) -> Iterator[tuple[int, list[dict[str, object]]]]:
    try:
        with _abrir_cofre(cofre) as raiz:
            pasta = _abrir_subpasta(raiz, DIRETORIO_CONFIG)
            if pasta is None:
                raise ErroCredenciais("configuração ausente.")
            try:
                fcntl.flock(pasta, fcntl.LOCK_EX)
                yield pasta, _ler(pasta)
            finally:
                os.close(pasta)
    except ErroMembros as erro:
        raise ErroCredenciais(str(erro)) from erro


def _ativos(cofre: Path, linhas: list[dict[str, object]], momento: datetime) -> set[str]:
    """Ids dos registros cujo convite ainda é utilizável (não usado, substituído nem vencido)."""
    ativos: set[str] = set()
    for para in {str(x["para"]) for x in linhas}:
        atual = credenciais.convite_do_portal(cofre, para)
        if atual is not None and momento < atual[1]:
            ativos.add(atual[0])
    return ativos


def _podar(
    cofre: Path, linhas: list[dict[str, object]], momento: datetime
) -> list[dict[str, object]]:
    """Só saem registros de convite usado, substituído ou vencido; o ativo (e o seu aviso) fica."""
    ativos = _ativos(cofre, linhas, momento)
    return [x for x in linhas if x["id"] in ativos]


def gerar(
    cofre: Path, por: str, para: str, *, agora: datetime | None = None
) -> tuple[str, datetime]:
    """`por` gera um convite para `para`. Devolve (código, validade); o código só existe aqui.

    Tudo sob a trava da pasta `_karu`: a linha do registro é gravada **antes** do convite e sai
    de novo se a emissão falhar, então nunca há convite sem registro nem poda no meio.
    Não invalida a senha de `para`.
    """
    momento = agora or datetime.now(UTC)
    registro = uuid.uuid4().hex
    # Uma única trava cobre poda, linha do registro e emissão: nenhuma outra geração enxerga a
    # linha "ainda sem convite" e a confunde com um convite usado ou substituído.
    with _transacao(cofre) as (pasta, linhas):
        if len(linhas) >= MAXIMO_LINHAS:
            podadas = _podar(cofre, linhas, momento)
            if len(podadas) >= MAXIMO_LINHAS:
                raise RegistroCheio(
                    "Há convites ativos demais para registrar mais um. "
                    "Espere algum ser usado ou vencer."
                )
            linhas = podadas
        original = list(linhas)
        linhas.append(
            {
                "id": registro,
                "por": por,
                "para": para,
                "em": _texto(momento),
                "expira": _texto(momento + credenciais.VALIDADE_CONVITE),
                "visto": False,
            }
        )
        _gravar(pasta, linhas)
        try:
            return credenciais.emitir_convite_do_portal(
                cofre, para, registro, agora=momento, travada=(pasta, ler_pessoas(cofre))
            )
        except BaseException:
            _gravar(pasta, original)  # ainda sob a trava: o convite não nasceu, a linha sai
            raise


def _linha_pendente(cofre: Path, pessoa: str, momento: datetime) -> dict[str, object] | None:
    """A linha do convite do Portal que ainda espera uso e ainda não foi vista."""
    ativo = credenciais.convite_do_portal(cofre, pessoa)
    if ativo is None or momento >= ativo[1]:
        return None
    with _transacao(cofre) as (_, linhas):
        for linha in reversed(linhas):
            if linha["id"] == ativo[0] and linha["para"] == pessoa:
                return None if linha["visto"] else linha
    return None


def aviso_para(cofre: Path, pessoa: str, *, agora: datetime | None = None) -> Aviso | None:
    """O aviso "convite gerado por X em tal data" para `pessoa`, se houver um pendente."""
    linha = _linha_pendente(cofre, pessoa, agora or datetime.now(UTC))
    if linha is None:
        return None
    por = str(linha["por"])
    nome = next((p.nome for p in ler_pessoas(cofre) if p.id == por), por)
    return Aviso(str(linha["id"]), por, nome, _data(linha["em"]), _data(linha["expira"]))


def marcar_visto(cofre: Path, pessoa: str, aviso: str) -> None:
    """A pessoa viu o aviso `aviso` (o `id` do `GET /sessao`): só ele é marcado e não volta.
    O convite continua valendo até vencer. Um id antigo ou alheio não marca nada."""
    ativo = credenciais.convite_do_portal(cofre, pessoa)
    if ativo is None or ativo[0] != aviso:
        return
    with _transacao(cofre) as (pasta, linhas):
        mudou = False
        for linha in linhas:
            if linha["id"] == ativo[0] and linha["para"] == pessoa and not linha["visto"]:
                linha["visto"] = True
                mudou = True
        if mudou:
            _gravar(pasta, linhas)
