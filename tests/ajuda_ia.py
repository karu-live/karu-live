"""Ajudas dos testes do motor de IA: provedor falso (sem rede) e cofre sintético."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from karu.ia.provedor import (
    ChamadaFerramenta,
    ErroProvedor,
    Evento,
    Mensagem,
    Texto,
    Uso,
    UsoInformado,
)
from karu.membros import Pessoa, criar_configuracao

AGORA = datetime(2026, 11, 19, 10, 30)


def texto(t: str) -> tuple[Any, ...]:
    return ("texto", t)


def chamada(nome: str, args: object, id_: str | None = None) -> tuple[Any, ...]:
    return (
        "chamada",
        id_ or f"c-{nome}",
        nome,
        args if isinstance(args, str) else json.dumps(args),
    )


def uso(entrada: int = 100, saida: int = 20, cache: int = 0) -> tuple[Any, ...]:
    return ("uso", entrada, saida, cache)


@dataclass
class Chamado:
    mensagens: list[Mensagem]
    ferramentas: list[Mapping[str, Any]]
    escolha: str
    max_tokens: int | None
    tempo_limite: float


@dataclass
class Falso:
    """Provedor falso: cada chamada consome um turno do roteiro (lista de eventos)."""

    roteiro: list[list[tuple[Any, ...]]]
    chamados: list[Chamado] = field(default_factory=list)
    erro: Exception | None = None
    padrao: list[tuple[Any, ...]] | None = None  # repete quando o roteiro acaba

    def conversar(
        self,
        mensagens: Sequence[Mensagem],
        ferramentas: Sequence[Mapping[str, Any]],
        *,
        escolha: str = "auto",
        max_tokens: int | None = None,
        tempo_limite: float = 60.0,
    ) -> Iterator[Evento]:
        self.chamados.append(
            Chamado(
                json.loads(json.dumps(list(mensagens))),
                list(ferramentas),
                escolha,
                max_tokens,
                tempo_limite,
            )
        )
        if self.erro is not None:
            raise self.erro
        if self.roteiro:
            turno = self.roteiro.pop(0)
        elif self.padrao is not None:
            turno = self.padrao
        else:
            raise AssertionError("o roteiro do provedor falso acabou")
        for item in turno:
            if item[0] == "texto":
                yield Texto(item[1])
            elif item[0] == "chamada":
                yield ChamadaFerramenta(item[1], item[2], item[3])
            elif item[0] == "uso":
                yield UsoInformado(Uso(item[1], item[2], item[3]))


def criar_cofre(raiz: Path, pessoas: int = 3) -> Path:
    cofre = raiz / "cofre"
    criar_configuracao(
        cofre, [Pessoa(f"usuario{i}", f"usuario{i}", f"Usuario {i}") for i in range(1, pessoas + 1)]
    )
    return cofre


def nota(cofre: Path, rel: str, corpo: str, *, autor: str = "usuario1") -> Path:
    destino = cofre / rel
    destino.parent.mkdir(parents=True, exist_ok=True)
    ambiente = rel.split("/")[0]
    destino.write_text(
        f"---\ntipo: nota\nambiente: {ambiente}\nautor: {autor}\ncriado: 2026-11-10T08:00\n"
        f"origem: obsidian\n---\n\n{corpo}",
        encoding="utf-8",
    )
    return destino


__all__ = ["AGORA", "ErroProvedor", "Falso", "chamada", "criar_cofre", "nota", "texto", "uso"]
