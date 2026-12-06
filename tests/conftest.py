"""Configuração comum dos testes."""

from __future__ import annotations

from pathlib import Path

import pytest
from argon2 import PasswordHasher

from karu import configuracao, configurar, credenciais


@pytest.fixture(autouse=True)
def argon2_barato(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hash Argon2id com custo mínimo, só para os testes não demorarem. O teste que prova os
    parâmetros reais usa `credenciais._HASHER_PADRAO`."""
    barato = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    monkeypatch.setattr(credenciais, "_HASHER", barato)
    monkeypatch.setattr(credenciais, "_HASH_FALSO", barato.hash("hash-falso-de-teste"))


@pytest.fixture(autouse=True)
def configuracao_isolada(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pasta = tmp_path / "configuracao"
    monkeypatch.setattr(configuracao, "pasta_config", lambda: pasta)
    monkeypatch.setattr(configurar, "pasta_config", lambda: pasta)
    monkeypatch.delenv("KARU_IA_CHAVE", raising=False)
    monkeypatch.delenv("KARU_TELEGRAM_TOKEN", raising=False)
