from pathlib import Path

import pytest

from karu.nucleo.cofre import Cofre
from tests.contrato.ambientes import USUARIO1


@pytest.mark.parametrize(
    "rel",
    [
        "../fora.md",
        f"{USUARIO1}/../../fora.md",
        "/fora.md",
        f"{USUARIO1}/./nota.md",
        f"{USUARIO1}//nota.md",
        f"{USUARIO1}/nota\n.md",
        f"{USUARIO1}/nota\x00.md",
        f"{USUARIO1}/nota\x7f.md",
        f"{USUARIO1}\\nota.md",
        ".git/nota.md",
        "nota.txt",
    ],
)
def test_rejeita_caminho(nucleo: Cofre, rel: str) -> None:
    with pytest.raises(ValueError, match=r"inválido|Markdown"):
        nucleo.criar_nota(rel, "# Texto", ambiente=USUARIO1, origem="portal")
    assert list(nucleo.cofre.rglob("*.md")) == []


@pytest.mark.parametrize("folha", [False, True])
def test_symlink_nao_escreve_fora(nucleo: Cofre, tmp_path: Path, folha: bool) -> None:
    fora = tmp_path / "fora"
    fora.mkdir()
    alvo = fora / "nota.md"
    alvo.write_bytes(b"original")
    link = nucleo.cofre / ("nota.md" if folha else "atalho")
    link.symlink_to(alvo if folha else fora)
    with pytest.raises((ValueError, OSError)):
        nucleo.criar_nota(
            "nota.md" if folha else "atalho/nota.md", "# IA", ambiente=USUARIO1, origem="portal"
        )
    assert alvo.read_bytes() == b"original"
    assert list(fora.iterdir()) == [alvo]


def test_symlink_no_diario_e_na_trava(nucleo: Cofre, tmp_path: Path) -> None:
    fora = tmp_path / "fora"
    fora.write_bytes(b"intacto")
    diario = nucleo.dados / "recibos.jsonl"
    diario.symlink_to(fora)
    with pytest.raises(OSError, match="symbolic links"):
        nucleo.criar_nota("nota.md", "# IA", ambiente=USUARIO1, origem="portal")
    assert not (nucleo.cofre / "nota.md").exists()
    diario.unlink()
    (nucleo.cofre / "operacoes.lock").unlink()
    (nucleo.cofre / "operacoes.lock").symlink_to(fora)
    with pytest.raises(OSError, match="symbolic links"):
        nucleo.criar_nota("nota.md", "# IA", ambiente=USUARIO1, origem="portal")
    assert fora.read_bytes() == b"intacto"


def test_raiz_trocada_por_atalho_apos_construcao(nucleo: Cofre, tmp_path: Path) -> None:
    original = tmp_path / "original"
    nucleo.cofre.rename(original)
    fora = tmp_path / "fora"
    fora.mkdir()
    nucleo.cofre.symlink_to(fora)
    with pytest.raises(OSError, match="Not a directory"):
        nucleo.criar_nota("nota.md", "# IA", ambiente=USUARIO1, origem="portal")
    assert list(fora.iterdir()) == []
