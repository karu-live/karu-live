import pytest

from karu.exemplo import saudacao


def test_saudacao_usa_o_nome() -> None:
    assert saudacao("  usuario1 ") == "Olá, usuario1! 🦜"


def test_saudacao_recusa_nome_vazio() -> None:
    with pytest.raises(ValueError, match="nome vazio"):
        saudacao("   ")
