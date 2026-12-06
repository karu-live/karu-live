from pathlib import Path

import pytest

from karu.nucleo.cofre import Cofre


@pytest.fixture
def nucleo(tmp_path: Path) -> Cofre:
    cofre, dados = tmp_path / "cofre", tmp_path / "dados"
    cofre.mkdir()
    dados.mkdir()
    return Cofre(cofre, dados)
