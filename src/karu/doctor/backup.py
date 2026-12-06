"""Cadência pelo registro do backup, sem Git, snapshots, rede ou escrita do doctor."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from karu.doctor.modelo import Item, aviso, ok
from karu.nucleo.arquivos import pai
from karu.sessoes import validar_estado

AREA = "O backup"
JANELA = timedelta(hours=36)
LIMITE_BYTES = 4096
PASSO = "Confira a rotina de backup e seu registro; veja docs/backup.md."


def caminho_registro(cofre: Path, estado: Path) -> Path:
    """Um registro por cofre na pasta de estado, como o índice de busca."""
    real = os.path.realpath(cofre)
    identificador = hashlib.sha256(real.encode("utf-8", "surrogateescape")).hexdigest()[:16]
    return estado / f"backup-{identificador}.json"


@dataclass(frozen=True)
class Registro:
    iniciado: datetime
    ultimo_sucesso: datetime | None


def _data(valor: object) -> datetime:
    if not isinstance(valor, str):
        raise ValueError("Data inválida")
    data = datetime.fromisoformat(valor)
    if data.tzinfo is None:
        raise ValueError("Data sem fuso")
    return data.astimezone(UTC)


def _ler(cofre: Path, estado: Path, agora: datetime) -> Registro:
    nome = caminho_registro(cofre, estado).name
    # O_NOFOLLOW vale também nos diretórios. Não abra um segredo disfarçado de registro.
    with pai(Path(os.path.abspath(estado)), nome) as (fd, arquivo):
        numero = os.open(arquivo, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(numero, "rb") as entrada:
            if not stat.S_ISREG(os.fstat(entrada.fileno()).st_mode):
                raise ValueError("Registro não regular")
            bruto = entrada.read(LIMITE_BYTES + 1)
    if len(bruto) > LIMITE_BYTES:
        raise ValueError("Registro grande demais")
    dados = json.loads(bruto)
    if not isinstance(dados, dict) or set(dados) != {"versao", "iniciado_em", "ultimo_sucesso_em"}:
        raise ValueError("Formato inválido")
    if type(dados["versao"]) is not int or dados["versao"] != 1:
        raise ValueError("Versão inválida")
    inicio = _data(dados["iniciado_em"])
    ultimo = None if dados["ultimo_sucesso_em"] is None else _data(dados["ultimo_sucesso_em"])
    if inicio > agora or (ultimo is not None and not inicio <= ultimo <= agora):
        raise ValueError("Datas incompatíveis")
    return Registro(inicio, ultimo)


def verificar(cofre: Path, estado: Path, agora: datetime) -> list[Item]:
    agora = agora.astimezone(UTC)
    try:
        validar_estado(estado, cofre)
        registro = _ler(cofre, estado, agora)
    except FileNotFoundError:
        return [
            aviso(
                "backup.registro",
                AREA,
                "Ainda não há registro de backup deste cofre.",
                "Configure o registro da rotina de backup conforme docs/backup.md; "
                "sem ele, não consigo conferir a cadência.",
            )
        ]
    except (OSError, ValueError, RecursionError):
        return [
            aviso(
                "backup.registro",
                AREA,
                "Não consegui validar o registro de backup.",
                "Confira o formato, as datas e o acesso ao registro conforme docs/backup.md.",
            )
        ]
    if registro.ultimo_sucesso is None:
        if agora - registro.iniciado > JANELA:
            return [
                aviso(
                    "backup.primeira_noite",
                    AREA,
                    "Primeira noite sem backup: ainda não há sucesso registrado após 36 h.",
                    PASSO,
                )
            ]
        return [
            aviso(
                "backup.pendente",
                AREA,
                "Ainda não há backup concluído; o acompanhamento está nas primeiras 36 h.",
                "Acompanhe a primeira execução da rotina de backup.",
            )
        ]
    data = registro.ultimo_sucesso.strftime("%Y-%m-%d %H:%M:%S UTC")
    if agora - registro.ultimo_sucesso > JANELA:
        return [
            aviso(
                "backup.cadencia",
                AREA,
                "O último backup registrado foi há mais de 36 h.",
                PASSO,
                f"Último sucesso: {data}.",
            )
        ]
    return [
        ok(
            "backup.cadencia",
            AREA,
            "Há um backup registrado nas últimas 36 h.",
            f"Último sucesso: {data}.",
        )
    ]
