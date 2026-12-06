"""Vínculo entre uma pessoa do Karu e uma conversa privada do Telegram: `_karu/telegram.json`.

O arquivo vai junto do cofre (Syncthing), para o vínculo valer no computador e no servidor.

Garantias:
- o código de vínculo (8 caracteres sem ambiguidade, 10 minutos, uso único) só existe como hash
  SHA-256; um código novo da mesma pessoa substitui o anterior;
- do Telegram guarda-se **só o id numérico** da conversa, nunca o nome de usuário;
- uma pessoa tem no máximo uma conversa, e uma conversa pertence a no máximo uma pessoa;
- escrita atômica, por descritor, sem seguir symlink, 0600, sob `flock` da pasta `_karu`;
  um arquivo ilegível ou fora do formato **nunca é sobrescrito**;
- nada aqui registra código nem hash em mensagem de erro.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import secrets
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

from karu.credenciais import ErroCredenciais, escrever_atomico
from karu.membros import (
    DIRETORIO_CONFIG,
    ErroMembros,
    Pessoa,
    _abrir_cofre,
    _abrir_subpasta,
    _ler_arquivo,
    _ler_pessoas_fd,
)

ARQUIVO = "telegram.json"
VERSAO = 1
VALIDADE_CODIGO = timedelta(minutes=10)
_ALFABETO = "ABCDEFGHJKMNPQRSTVWXYZ23456789"  # sem 0/O, 1/I/L
_TAMANHO = 8
_FORMATO_DATA = "%Y-%m-%dT%H:%M:%SZ"


class ErroVinculo(ValueError):
    """Operação recusada ou arquivo inválido. Nunca carrega segredo."""


class CodigoInvalido(ErroVinculo):
    """Código ausente, errado, vencido ou já usado (mensagem única, de propósito)."""


def _hash(codigo: str) -> str:
    normalizado = "".join(c for c in codigo.upper() if c not in "- \t")
    return hashlib.sha256(normalizado.encode("utf-8")).hexdigest()


def _novo_codigo() -> str:
    letras = "".join(secrets.choice(_ALFABETO) for _ in range(_TAMANHO))
    return f"{letras[:4]}-{letras[4:]}"


def _texto(momento: datetime) -> str:
    return momento.astimezone(UTC).strftime(_FORMATO_DATA)


def _data(texto: object) -> datetime:
    if not isinstance(texto, str):
        raise ErroVinculo(f"{ARQUIVO}: data inválida.")
    try:
        return datetime.strptime(texto, _FORMATO_DATA).replace(tzinfo=UTC)
    except ValueError as erro:
        raise ErroVinculo(f"{ARQUIVO}: data inválida.") from erro


def _ler(pasta: int) -> tuple[dict[str, int], dict[str, tuple[str, datetime]]]:
    """(vinculos pessoa -> chat_id, codigos pessoa -> (hash, expira))."""
    bruto = _ler_arquivo(pasta, ARQUIVO)
    if bruto is None:
        return {}, {}
    try:
        dados = json.loads(bruto.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as erro:
        raise ErroVinculo(f"{ARQUIVO} não é um JSON válido.") from erro
    if (
        not isinstance(dados, dict)
        or set(dados) != {"versao", "vinculos", "codigos"}
        or type(dados["versao"]) is not int
        or dados["versao"] != VERSAO
        or not isinstance(dados["vinculos"], dict)
        or not isinstance(dados["codigos"], dict)
    ):
        raise ErroVinculo(f"{ARQUIVO} está fora do formato esperado.")
    vinculos: dict[str, int] = {}
    for pessoa, chat in dados["vinculos"].items():
        if type(chat) is not int:
            raise ErroVinculo(f"{ARQUIVO}: vínculo fora do formato.")
        vinculos[str(pessoa)] = chat
    if len(set(vinculos.values())) != len(vinculos):
        raise ErroVinculo(f"{ARQUIVO}: uma conversa em mais de uma pessoa.")
    codigos: dict[str, tuple[str, datetime]] = {}
    for pessoa, item in dados["codigos"].items():
        if (
            not isinstance(item, dict)
            or set(item) != {"hash", "expira"}
            or not isinstance(item["hash"], str)
        ):
            raise ErroVinculo(f"{ARQUIVO}: código fora do formato.")
        codigos[str(pessoa)] = (item["hash"], _data(item["expira"]))
    return vinculos, codigos


def _gravar(pasta: int, vinculos: dict[str, int], codigos: dict[str, tuple[str, datetime]]) -> None:
    dados = {
        "versao": VERSAO,
        "vinculos": dict(sorted(vinculos.items())),
        "codigos": {p: {"hash": h, "expira": _texto(e)} for p, (h, e) in sorted(codigos.items())},
    }
    escrever_atomico(pasta, ARQUIVO, json.dumps(dados, indent=2) + "\n")


@contextlib.contextmanager
def _transacao(
    cofre: Path,
) -> Iterator[tuple[int, list[Pessoa], dict[str, int], dict[str, tuple[str, datetime]]]]:
    """Trava `_karu`; devolve as pessoas do cofre e o conteúdo lido de novo."""
    try:
        with _abrir_cofre(cofre) as raiz:
            pessoas = _ler_pessoas_fd(raiz)
            pasta = _abrir_subpasta(raiz, DIRETORIO_CONFIG)
            if pasta is None:  # pragma: no cover - _ler_pessoas_fd já exige a pasta
                raise ErroVinculo("configuração ausente.")
            try:
                fcntl.flock(pasta, fcntl.LOCK_EX)
                vinculos, codigos = _ler(pasta)
                yield pasta, pessoas, vinculos, codigos
            finally:
                os.close(pasta)
    except (ErroMembros, ErroCredenciais) as erro:
        raise ErroVinculo(str(erro)) from erro


# --------------------------------------------------------------------------- operações


def gerar_codigo(
    cofre: Path, pessoa_id: str, *, agora: datetime | None = None
) -> tuple[str, datetime]:
    """Código de vínculo da pessoa (10 min, uso único). Substitui o anterior. Devolvido uma vez."""
    momento = agora or datetime.now(UTC)
    with _transacao(cofre) as (pasta, pessoas, vinculos, codigos):
        if not any(p.id == pessoa_id for p in pessoas):
            raise ErroVinculo(f"não há pessoa com id {pessoa_id!r}.")
        codigo = _novo_codigo()
        expira = momento + VALIDADE_CODIGO
        codigos[pessoa_id] = (_hash(codigo), expira)
        _limpar_vencidos(codigos, momento)
        _gravar(pasta, vinculos, codigos)
    return codigo, expira


def _limpar_vencidos(codigos: dict[str, tuple[str, datetime]], momento: datetime) -> None:
    for pessoa in [p for p, (_, e) in codigos.items() if momento >= e]:
        del codigos[pessoa]


def vincular(cofre: Path, chat_id: int, codigo: str, *, agora: datetime | None = None) -> Pessoa:
    """Liga a conversa à pessoa dona do código. O código é consumido; `CodigoInvalido` para
    qualquer defeito (errado, vencido, usado), com a mesma mensagem."""
    momento = agora or datetime.now(UTC)
    procurado = _hash(codigo)
    with _transacao(cofre) as (pasta, pessoas, vinculos, codigos):
        dono: str | None = None
        for pessoa, (hash_, expira) in codigos.items():  # compara todos: tempo igual
            if hmac.compare_digest(hash_, procurado) and momento < expira:
                dono = pessoa
        achada = next((p for p in pessoas if p.id == dono), None)
        if dono is None or achada is None:
            raise CodigoInvalido("Código inválido ou vencido.")
        del codigos[dono]
        for outra in [p for p, c in vinculos.items() if c == chat_id]:
            del vinculos[outra]  # a conversa passa a ser desta pessoa
        vinculos[dono] = chat_id
        _limpar_vencidos(codigos, momento)
        _gravar(pasta, vinculos, codigos)
    return achada


def desvincular_pessoa(cofre: Path, pessoa_id: str) -> bool:
    """Desfaz o vínculo e o código pendente da pessoa. True se havia algo."""
    with _transacao(cofre) as (pasta, _, vinculos, codigos):
        havia = pessoa_id in vinculos or pessoa_id in codigos
        if havia:
            vinculos.pop(pessoa_id, None)
            codigos.pop(pessoa_id, None)
            _gravar(pasta, vinculos, codigos)
    return havia


def desvincular_conversa(cofre: Path, chat_id: int) -> bool:
    """Desfaz o vínculo da conversa. True se havia."""
    with _transacao(cofre) as (pasta, _, vinculos, codigos):
        donas = [p for p, c in vinculos.items() if c == chat_id]
        for pessoa in donas:
            del vinculos[pessoa]
        if donas:
            _gravar(pasta, vinculos, codigos)
    return bool(donas)


def pessoa_da_conversa(cofre: Path, chat_id: int) -> Pessoa | None:
    """A pessoa ligada à conversa, se ela ainda está no cofre."""
    with _transacao(cofre) as (_, pessoas, vinculos, _codigos):
        dona = next((p for p, c in vinculos.items() if c == chat_id), None)
        return next((p for p in pessoas if p.id == dona), None)


def conversa_da_pessoa(cofre: Path, pessoa_id: str) -> int | None:
    """Id numérico do chat vinculado, sem expor dados ou alterar o vínculo."""
    with _transacao(cofre) as (_, pessoas, vinculos, _codigos):
        if not any(p.id == pessoa_id for p in pessoas):
            return None
        return vinculos.get(pessoa_id)


def esta_vinculada(cofre: Path, pessoa_id: str) -> bool:
    with _transacao(cofre) as (_, pessoas, vinculos, _codigos):
        return pessoa_id in vinculos and any(p.id == pessoa_id for p in pessoas)
