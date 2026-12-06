"""Credenciais das pessoas: `_karu/credenciais.json`, dentro do cofre.

O arquivo vai junto do cofre (Syncthing), para o login valer no computador e no servidor.

Garantias:
- a senha só existe como hash **Argon2id** (parâmetros recomendados da `argon2-cffi`);
- o convite só existe como hash; vale 7 dias e **uso único**; um convite novo invalida a senha e
  o convite anteriores (é assim que se recupera uma senha esquecida);
- cada pessoa tem uma `geracao`, que sobe a cada convite e a cada senha nova: as sessões guardam a
  geração em que nasceram e morrem quando ela muda, em qualquer máquina;
- escrita atômica (temporário exclusivo + `fsync` + `os.replace`), por descritor, sem seguir
  symlink, com permissão 600; leitura e escrita sob `flock` da pasta `_karu`;
- um arquivo ilegível ou fora do formato **nunca é sobrescrito**: o erro é levantado;
- nada aqui registra senha, código ou token: nem em mensagem de erro.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import secrets
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from karu.membros import (
    DIRETORIO_CONFIG,
    ErroMembros,
    Pessoa,
    _abrir_cofre,
    _abrir_subpasta,
    _ler_arquivo,
    _ler_pessoas_fd,
)

ARQUIVO_CREDENCIAIS = "credenciais.json"
VERSAO_CREDENCIAIS = 1
VALIDADE_CONVITE = timedelta(days=7)
SENHA_MINIMO = 10
SENHA_MAXIMO = 256

_ALFABETO_CONVITE = "ABCDEFGHJKMNPQRSTVWXYZ23456789"  # sem 0/O, 1/I/L
_TAMANHO_CONVITE = 16  # 16 x log2(30) ~ 78 bits

_HASHER_PADRAO = PasswordHasher()  # argon2id, parâmetros recomendados da biblioteca
_HASHER = _HASHER_PADRAO
# Hash de uma senha qualquer, para gastar o mesmo tempo quando a pessoa não existe ou ainda não
# tem senha (não revela quem existe pelo tempo de resposta).
_HASH_FALSO = _HASHER_PADRAO.hash("karu-sem-senha-" + secrets.token_hex(8))


class ErroCredenciais(ValueError):
    """Operação recusada ou arquivo de credenciais inválido. Nunca carrega segredo."""


class ConviteInvalido(ErroCredenciais):
    """Convite ausente, errado, vencido ou já usado (mensagem única, de propósito)."""


class PessoaSemSenha(ErroCredenciais):
    """O convite do Portal só vale para quem já tem senha (ainda sem senha: convite do terminal)."""


class SenhaInvalida(ErroCredenciais):
    """A senha não cumpre a regra de tamanho."""


@dataclass(frozen=True)
class _Registro:
    geracao: int
    senha: str | None
    convite_hash: str | None
    convite_expira: datetime | None
    convite_registro: str | None = None  # id do convite gerado pelo Portal (não é segredo)


def validar_senha(senha: str) -> None:
    if not SENHA_MINIMO <= len(senha) <= SENHA_MAXIMO:
        raise SenhaInvalida(f"A senha precisa ter de {SENHA_MINIMO} a {SENHA_MAXIMO} caracteres.")


def _hash_convite(codigo: str) -> str:
    normalizado = "".join(c for c in codigo.upper() if c not in "- \t")
    return hashlib.sha256(normalizado.encode("utf-8")).hexdigest()


def _novo_codigo() -> str:
    letras = "".join(secrets.choice(_ALFABETO_CONVITE) for _ in range(_TAMANHO_CONVITE))
    return "-".join(letras[i : i + 4] for i in range(0, _TAMANHO_CONVITE, 4))


def _data(texto: str) -> datetime:
    return datetime.strptime(texto, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def _texto_data(momento: datetime) -> str:
    return momento.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- leitura


def _registro_de(id_: str, bruto: object) -> _Registro:
    if not isinstance(bruto, dict) or set(bruto) - {"geracao", "senha", "convite"}:
        raise ErroCredenciais(f"credenciais: registro inválido para {id_!r}.")
    geracao = bruto.get("geracao")
    if type(geracao) is not int or geracao < 0:
        raise ErroCredenciais(f"credenciais: geração inválida para {id_!r}.")
    senha = bruto.get("senha")
    if senha is not None and not (isinstance(senha, str) and senha.startswith("$argon2id$")):
        raise ErroCredenciais(f"credenciais: senha fora do formato para {id_!r}.")
    convite = bruto.get("convite")
    chash: str | None = None
    expira: datetime | None = None
    if convite is not None:
        if (
            not isinstance(convite, dict)
            or not {"hash", "expira"} <= set(convite)
            or set(convite) - {"hash", "expira", "registro"}
        ):
            raise ErroCredenciais(f"credenciais: convite inválido para {id_!r}.")
        chash, texto = convite["hash"], convite["expira"]
        if not (isinstance(chash, str) and isinstance(texto, str)):
            raise ErroCredenciais(f"credenciais: convite inválido para {id_!r}.")
        try:
            expira = _data(texto)
        except ValueError as erro:
            raise ErroCredenciais(f"credenciais: data inválida para {id_!r}.") from erro
    registro = bruto["convite"].get("registro") if convite is not None else None
    if registro is not None and not (isinstance(registro, str) and 0 < len(registro) <= 64):
        raise ErroCredenciais(f"credenciais: convite inválido para {id_!r}.")
    return _Registro(geracao, senha, chash, expira, registro)


def _ler_fd(pasta: int | None) -> dict[str, _Registro]:
    bruto = _ler_arquivo(pasta, ARQUIVO_CREDENCIAIS) if pasta is not None else None
    if bruto is None:
        return {}
    try:
        dados = json.loads(bruto.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as erro:
        raise ErroCredenciais(f"{ARQUIVO_CREDENCIAIS} não é um JSON válido.") from erro
    if (
        not isinstance(dados, dict)
        or set(dados) != {"versao", "pessoas"}
        or type(dados["versao"]) is not int
        or dados["versao"] != VERSAO_CREDENCIAIS
        or not isinstance(dados["pessoas"], dict)
    ):
        raise ErroCredenciais(f"{ARQUIVO_CREDENCIAIS} está fora do formato esperado.")
    return {str(k): _registro_de(str(k), v) for k, v in dados["pessoas"].items()}


@contextlib.contextmanager
def _pasta_config(cofre: Path, *, criar: bool = False) -> Iterator[int | None]:
    try:
        with _abrir_cofre(cofre) as raiz:
            pasta = _abrir_subpasta(raiz, DIRETORIO_CONFIG, criar=criar)
            try:
                yield pasta
            finally:
                if pasta is not None:
                    os.close(pasta)
    except ErroMembros as erro:
        raise ErroCredenciais(str(erro)) from erro


def _ler(cofre: Path) -> dict[str, _Registro]:
    with _pasta_config(cofre) as pasta:
        return _ler_fd(pasta)


# --------------------------------------------------------------------------- escrita


def _gravar_fd(pasta: int, registros: dict[str, _Registro]) -> None:
    pessoas: dict[str, object] = {}
    for id_, r in sorted(registros.items()):
        item: dict[str, object] = {"geracao": r.geracao, "senha": r.senha}
        if r.convite_hash is not None and r.convite_expira is not None:
            convite: dict[str, str] = {
                "hash": r.convite_hash,
                "expira": _texto_data(r.convite_expira),
            }
            if r.convite_registro is not None:
                convite["registro"] = r.convite_registro
            item["convite"] = convite
        pessoas[id_] = item
    texto = json.dumps({"versao": VERSAO_CREDENCIAIS, "pessoas": pessoas}, indent=2) + "\n"
    escrever_atomico(pasta, ARQUIVO_CREDENCIAIS, texto)


def escrever_atomico(pasta: int, nome: str, texto: str) -> None:
    """Grava `nome` na pasta (descritor): temporário exclusivo, fsync e `os.replace`, 0600."""
    temporario = f".{nome}.{uuid.uuid4().hex}.tmp"
    try:
        numero = os.open(
            temporario, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=pasta
        )
        with os.fdopen(numero, "w", encoding="utf-8") as saida:
            with contextlib.suppress(OSError):
                os.fchmod(saida.fileno(), 0o600)
            saida.write(texto)
            saida.flush()
            os.fsync(saida.fileno())
        os.replace(temporario, nome, src_dir_fd=pasta, dst_dir_fd=pasta)
        os.fsync(pasta)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporario, dir_fd=pasta)


@contextlib.contextmanager
def _transacao(cofre: Path) -> Iterator[tuple[int, list[Pessoa], dict[str, _Registro]]]:
    """Trava a pasta `_karu`, devolve as pessoas do cofre e os registros lidos de novo."""
    try:
        with _abrir_cofre(cofre) as raiz:
            pessoas = _ler_pessoas_fd(raiz)
            pasta = _abrir_subpasta(raiz, DIRETORIO_CONFIG)
            if pasta is None:  # pragma: no cover - _ler_pessoas_fd já exige a pasta
                raise ErroCredenciais("configuração ausente.")
            try:
                fcntl.flock(pasta, fcntl.LOCK_EX)
                yield pasta, pessoas, _ler_fd(pasta)
            finally:
                os.close(pasta)  # fechar solta a trava
    except ErroMembros as erro:
        raise ErroCredenciais(str(erro)) from erro


# --------------------------------------------------------------------------- operações


def emitir_convite(
    cofre: Path, pessoa_id: str, *, agora: datetime | None = None
) -> tuple[str, datetime]:
    """Gera o convite de uso único (7 dias) da pessoa. Invalida a senha e o convite anteriores e
    as sessões abertas (sobe a geração). O código é devolvido **uma vez**; só o hash é guardado."""
    momento = agora or datetime.now(UTC)
    with _transacao(cofre) as (pasta, pessoas, registros):
        if not any(p.id == pessoa_id for p in pessoas):
            raise ErroCredenciais(f"não há pessoa com id {pessoa_id!r}.")
        codigo = _novo_codigo()
        expira = momento + VALIDADE_CONVITE
        anterior = registros.get(pessoa_id)
        registros[pessoa_id] = _Registro(
            geracao=(anterior.geracao + 1) if anterior else 1,
            senha=None,
            convite_hash=_hash_convite(codigo),
            convite_expira=expira,
        )
        _gravar_fd(pasta, registros)
    return codigo, expira


def emitir_convite_do_portal(
    cofre: Path,
    pessoa_id: str,
    registro: str,
    *,
    agora: datetime | None = None,
    travada: tuple[int, list[Pessoa]] | None = None,
) -> tuple[str, datetime]:
    """Convite gerado por outra pessoa, pelo Portal. **Não** invalida a senha nem as sessões da
    pessoa: elas só caem quando o convite for usado. Substitui o convite anterior. Só vale para
    quem já tem senha (`PessoaSemSenha`). `registro` liga o convite à linha de aviso.

    `travada` = (descritor da pasta `_karu`, pessoas) quando o chamador já tem a trava dela: usa
    esse descritor e não trava de novo (outro descritor bloquearia contra a própria trava)."""
    momento = agora or datetime.now(UTC)
    if travada is not None:
        return _emitir_do_portal(travada[0], travada[1], pessoa_id, registro, momento)
    with _transacao(cofre) as (pasta, pessoas, _):
        return _emitir_do_portal(pasta, pessoas, pessoa_id, registro, momento)


def _emitir_do_portal(
    pasta: int, pessoas: list[Pessoa], pessoa_id: str, registro: str, momento: datetime
) -> tuple[str, datetime]:
    registros = _ler_fd(pasta)
    if not any(p.id == pessoa_id for p in pessoas):
        raise ErroCredenciais(f"não há pessoa com id {pessoa_id!r}.")
    anterior = registros.get(pessoa_id)
    if anterior is None or anterior.senha is None:
        raise PessoaSemSenha("a pessoa ainda não tem senha.")
    codigo = _novo_codigo()
    expira = momento + VALIDADE_CONVITE
    registros[pessoa_id] = _Registro(
        geracao=anterior.geracao,
        senha=anterior.senha,
        convite_hash=_hash_convite(codigo),
        convite_expira=expira,
        convite_registro=registro,
    )
    _gravar_fd(pasta, registros)
    return codigo, expira


def convite_do_portal(cofre: Path, pessoa_id: str) -> tuple[str, datetime] | None:
    """(registro, expira) do convite do Portal que ainda espera uso; None se não há."""
    r = _ler(cofre).get(pessoa_id)
    if r is None or r.convite_registro is None or r.convite_expira is None:
        return None
    return r.convite_registro, r.convite_expira


def definir_senha_com_convite(
    cofre: Path, pessoa_id: str, codigo: str, senha: str, *, agora: datetime | None = None
) -> int:
    """Troca um convite válido pela primeira senha da pessoa. O convite é consumido. Devolve a
    nova geração. Qualquer defeito do convite dá `ConviteInvalido` (mesma mensagem)."""
    validar_senha(senha)
    momento = agora or datetime.now(UTC)
    novo_hash = _HASHER.hash(senha)
    with _transacao(cofre) as (pasta, pessoas, registros):
        registro = registros.get(pessoa_id)
        esperado = registro.convite_hash if registro else None
        # Compara sempre, mesmo sem convite: o tempo não diz se a pessoa existe.
        confere = hmac.compare_digest(_hash_convite(codigo), esperado or "0" * 64)
        valido = (
            registro is not None
            and esperado is not None
            and registro.convite_expira is not None
            and momento < registro.convite_expira
            and any(p.id == pessoa_id for p in pessoas)
        )
        if registro is None or not (confere and valido):
            raise ConviteInvalido("Convite inválido ou expirado.")
        geracao = registro.geracao + 1
        registros[pessoa_id] = _Registro(geracao, novo_hash, None, None)
        _gravar_fd(pasta, registros)
    return geracao


def gastar_hash(senha: str) -> None:
    """Gasta o mesmo custo de criar um hash, para que o primeiro acesso de uma pessoa que não
    existe leve o mesmo tempo que o de uma que existe."""
    _HASHER.hash(senha)


def verificar_senha(cofre: Path, pessoa_id: str, senha: str) -> int | None:
    """Geração da pessoa se a senha confere; None se não. Gasta o mesmo tempo nos dois casos."""
    registro = _ler(cofre).get(pessoa_id)
    alvo = registro.senha if registro and registro.senha else _HASH_FALSO
    try:
        _HASHER.verify(alvo, senha)
    except (VerificationError, InvalidHashError):
        return None
    if registro is None or registro.senha is None:
        return None
    return registro.geracao


def geracao_com_senha(cofre: Path, pessoa_id: str) -> int | None:
    """Geração atual da pessoa, ou None se ela não tem senha definida."""
    registro = _ler(cofre).get(pessoa_id)
    return registro.geracao if registro and registro.senha else None


def situacao_do_login(cofre: Path) -> list[tuple[str, bool, datetime | None]]:
    """Para o diagnóstico: (pessoa, tem senha, vencimento do convite pendente) de cada pessoa do
    cofre, na ordem do yaml. Só datas e verdadeiro/falso: nada de hash nem de código."""
    with _abrir_cofre(cofre) as raiz:
        try:
            pessoas = _ler_pessoas_fd(raiz)
        except ErroMembros as erro:
            raise ErroCredenciais(str(erro)) from erro
    registros = _ler(cofre)
    saida: list[tuple[str, bool, datetime | None]] = []
    for p in pessoas:
        r = registros.get(p.id)
        saida.append(
            (p.id, bool(r and r.senha), r.convite_expira if r and r.convite_hash else None)
        )
    return saida


def pessoas_com_senha(cofre: Path) -> list[str]:
    """Ids (na ordem do yaml) das pessoas do cofre que já têm senha definida."""
    with _abrir_cofre(cofre) as raiz:
        try:
            pessoas = _ler_pessoas_fd(raiz)
        except ErroMembros as erro:
            raise ErroCredenciais(str(erro)) from erro
    registros = _ler(cofre)
    return [p.id for p in pessoas if (r := registros.get(p.id)) is not None and r.senha]
