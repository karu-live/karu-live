"""A guarda falha com um termo da lista, passa sem ele e nunca imprime o termo."""

import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
TERMO = "zeta-quimera-4821"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    (r / "scripts").mkdir(parents=True)
    shutil.copy(RAIZ / "scripts" / "guarda_dados_pessoais.sh", r / "scripts")
    _git(r, "init", "-q", "-b", "main")
    (r / "limpo.md").write_text("nada de pessoal aqui\n", encoding="utf-8")
    _git(r, "add", "-A")
    return r


def _rodar(repo: Path, termos: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(repo / "scripts" / "guarda_dados_pessoais.sh")],
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin", "HOME": str(repo), "KARU_TERMOS_ARQUIVO": str(termos)},
        check=False,
    )


@pytest.fixture
def termos(tmp_path: Path) -> Path:
    t = tmp_path / "termos.txt"
    t.write_text(f"# comentário\n\n{TERMO}\n", encoding="utf-8")
    return t


def test_passa_sem_o_termo(repo: Path, termos: Path) -> None:
    r = _rodar(repo, termos)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "limpa" in r.stdout


def test_falha_com_o_termo_no_conteudo_sem_imprimi_lo(repo: Path, termos: Path) -> None:
    (repo / "vazou.md").write_text(f"contém {TERMO.upper()} no meio\n", encoding="utf-8")
    r = _rodar(repo, termos)
    assert r.returncode == 1
    assert "vazou.md" in r.stdout
    assert TERMO not in (r.stdout + r.stderr).lower()


def test_falha_com_o_termo_no_nome_sem_imprimir_nem_o_caminho(repo: Path, termos: Path) -> None:
    (repo / f"{TERMO}.md").write_text("conteúdo inocente\n", encoding="utf-8")
    r = _rodar(repo, termos)
    assert r.returncode == 1
    assert TERMO not in (r.stdout + r.stderr).lower()


def test_arquivo_ignorado_pelo_git_nao_conta(repo: Path, termos: Path) -> None:
    (repo / ".gitignore").write_text("segredo.txt\n", encoding="utf-8")
    (repo / "segredo.txt").write_text(TERMO, encoding="utf-8")
    assert _rodar(repo, termos).returncode == 0


def test_sem_a_lista_pula_com_aviso(repo: Path, tmp_path: Path) -> None:
    r = _rodar(repo, tmp_path / "nao-existe.txt")
    assert r.returncode == 0
    assert "PULADA" in r.stdout


def test_lista_vazia_e_erro(repo: Path, tmp_path: Path) -> None:
    vazia = tmp_path / "vazia.txt"
    vazia.write_text("# só comentário\n\n", encoding="utf-8")
    assert _rodar(repo, vazia).returncode == 2


def _saida(r: subprocess.CompletedProcess[str]) -> str:
    return (r.stdout + r.stderr).lower()


def test_nome_e_conteudo_juntos_nao_vazam_o_termo(repo: Path, termos: Path) -> None:
    (repo / f"{TERMO}.md").write_text(f"conteúdo com {TERMO}\n", encoding="utf-8")
    r = _rodar(repo, termos)
    assert r.returncode == 1
    assert TERMO not in _saida(r)


def test_termo_so_no_diretorio_e_no_conteudo_nao_vaza_o_caminho(repo: Path, termos: Path) -> None:
    pasta = repo / f"pasta-{TERMO.upper()}"
    pasta.mkdir()
    (pasta / "inocente.md").write_text(f"traz {TERMO}\n", encoding="utf-8")
    r = _rodar(repo, termos)
    assert r.returncode == 1
    assert TERMO not in _saida(r)
    assert "inocente.md" not in _saida(r)


def test_binario_no_indice_com_o_termo_falha(repo: Path, termos: Path) -> None:
    (repo / "dados.bin").write_bytes(b"\x00\x01\x02" + TERMO.encode() + b"\x00\xff")
    _git(repo, "add", "dados.bin")
    r = _rodar(repo, termos)
    assert r.returncode == 1
    assert "dados.bin" in r.stdout
    assert TERMO not in _saida(r)


def test_binario_sem_o_termo_passa(repo: Path, termos: Path) -> None:
    (repo / "dados.bin").write_bytes(b"\x00\x01\x02\xff\xfe")
    _git(repo, "add", "dados.bin")
    assert _rodar(repo, termos).returncode == 0
