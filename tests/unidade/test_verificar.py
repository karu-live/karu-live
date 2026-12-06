"""Testes do verificar.sh (UV_NO_SYNC) e da etapa de autoria dos commits."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
NOREPLY = "1+x@users.noreply.github.com"
SEGREDO = "pessoa.reservada@exemplo.invalid"


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        env={**os.environ, **(env or {})},
    )


def _commit(repo: Path, nome: str, autor: str, committer: str) -> None:
    (repo / nome).write_text(nome, encoding="utf-8")
    _git(repo, "add", nome)
    _git(
        repo,
        "commit",
        "-q",
        "-m",
        nome,
        env={
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": autor,
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": committer,
        },
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    (r / "scripts").mkdir(parents=True)
    for s in (
        "verificar_autoria.sh",
        "guarda_dados_pessoais.sh",
        "guarda_material_interno.sh",
        "verificar.sh",
    ):
        shutil.copy(RAIZ / "scripts" / s, r / "scripts")
    _git(r, "init", "-q", "-b", "main")
    return r


def _autoria(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(repo / "scripts" / "verificar_autoria.sh")],
        capture_output=True,
        text=True,
        check=False,
    )


def test_autoria_aceita_noreply_do_github_e_do_anthropic(repo: Path) -> None:
    _commit(repo, "a", NOREPLY, NOREPLY)
    _commit(repo, "b", "noreply@anthropic.com", NOREPLY.upper())
    _commit(repo, "c", NOREPLY, "noreply@github.com")
    r = _autoria(repo)
    assert r.returncode == 0, r.stdout + r.stderr


def test_autoria_falha_com_email_de_autor_fora_da_regra_sem_imprimi_lo(repo: Path) -> None:
    _commit(repo, "a", NOREPLY, NOREPLY)
    _commit(repo, "b", SEGREDO, NOREPLY)
    r = _autoria(repo)
    assert r.returncode == 1
    assert SEGREDO not in r.stdout + r.stderr
    assert "autor" in r.stdout


def test_autoria_falha_com_email_de_committer_fora_da_regra(repo: Path) -> None:
    _commit(repo, "a", NOREPLY, SEGREDO)
    r = _autoria(repo)
    assert r.returncode == 1
    assert SEGREDO not in r.stdout + r.stderr
    assert "committer" in r.stdout


def test_autoria_nao_aceita_sufixo_parecido(repo: Path) -> None:
    _commit(repo, "a", "x@users.noreply.github.com.evil.invalid", NOREPLY)
    _commit(repo, "b", "outro-noreply@anthropic.com", NOREPLY)
    assert _autoria(repo).returncode == 1


def test_sem_instalar_tambem_desliga_a_sincronizacao_implicita_do_uv(
    repo: Path, tmp_path: Path
) -> None:
    """Com KARU_VERIFICAR_SEM_INSTALAR=1, toda chamada do `uv run` enxerga UV_NO_SYNC=1."""
    _commit(repo, "a", NOREPLY, NOREPLY)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    log = tmp_path / "uv.log"
    for nome in ("uv", "npm", "gitleaks"):
        f = bin_ / nome
        f.write_text(f'#!/bin/sh\necho "{nome} UV_NO_SYNC=${{UV_NO_SYNC:-nao}}" >> "{log}"\n')
        f.chmod(0o755)
    base = {"PATH": f"{bin_}:/usr/bin:/bin", "HOME": str(tmp_path)}

    subprocess.run(
        ["bash", str(repo / "scripts" / "verificar.sh")],
        capture_output=True,
        env={**base, "KARU_VERIFICAR_SEM_INSTALAR": "1"},
        check=False,
    )
    uv_com = [x for x in log.read_text().splitlines() if x.startswith("uv ")]
    assert uv_com
    assert all(x == "uv UV_NO_SYNC=1" for x in uv_com)

    log.unlink()
    subprocess.run(
        ["bash", str(repo / "scripts" / "verificar.sh")],
        capture_output=True,
        env=base,
        check=False,
    )
    uv_sem = [x for x in log.read_text().splitlines() if x.startswith("uv ")]
    assert uv_sem
    assert all(x == "uv UV_NO_SYNC=nao" for x in uv_sem)


@pytest.fixture
def ferramentas(repo: Path) -> Path:
    bin_ = repo / "bin"
    bin_.mkdir()
    comandos = {
        "uv": 'if [ "$1" = audit ]; then printf "%s\n" "$AUDIT_UV"; exit "$STATUS_UV"; fi',
        "npm": (
            'if [ "$3" = config ]; then echo "${OFFLINE_NPM:-false}"; '
            'elif [ "$3" = audit ]; then printf "%s\n" "$AUDIT_NPM"; exit "$STATUS_NPM"; fi'
        ),
        "gitleaks": "exit 0",
    }
    for nome, comando in comandos.items():
        arquivo = bin_ / nome
        arquivo.write_text(f"#!/bin/sh\n{comando}\n")
        arquivo.chmod(0o755)
    return bin_


def _verificar(repo: Path, ferramentas: Path, **variaveis: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(repo / "scripts" / "verificar.sh")],
        capture_output=True,
        text=True,
        env={
            "PATH": f"{ferramentas}:/usr/bin:/bin",
            "HOME": str(repo),
            "KARU_VERIFICAR_SEM_INSTALAR": "1",
            "AUDIT_UV": "",
            "AUDIT_NPM": "",
            "STATUS_UV": "0",
            "STATUS_NPM": "0",
            **variaveis,
        },
        check=False,
    )


def test_resumo_mostra_guarda_pulada_sem_lista(repo: Path, ferramentas: Path) -> None:
    r = _verificar(repo, ferramentas)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PULADA: guarda de dados pessoais" in r.stdout
    assert "[OK] guarda de dados pessoais" not in r.stdout
    assert "VERDE" not in r.stdout.splitlines()


@pytest.mark.parametrize("ci", ["", "true"])
def test_auditorias_so_pulam_falha_de_rede_no_notebook(
    repo: Path, ferramentas: Path, ci: str
) -> None:
    r = _verificar(
        repo,
        ferramentas,
        CI=ci,
        AUDIT_UV="  cause: dns error",
        STATUS_UV="2",
        AUDIT_NPM="npm warn audit request ao registro failed, reason: getaddrinfo EAI_AGAIN",
        STATUS_NPM="1",
    )
    resultado = "FALHA" if ci else "PULADA"
    assert r.returncode == int(bool(ci))
    assert f"[{resultado}] auditoria de dependências Python" in r.stdout
    assert f"[{resultado}] auditoria de dependências do Portal" in r.stdout


def test_resultado_negativo_do_auditor_falha_mesmo_no_notebook(
    repo: Path, ferramentas: Path
) -> None:
    r = _verificar(
        repo, ferramentas, AUDIT_UV="Dependency has a known vulnerability", STATUS_UV="1"
    )
    assert r.returncode == 1
    assert "[FALHA] auditoria de dependências Python" in r.stdout
    assert "VERMELHO" in r.stdout


def test_auditorias_em_modo_offline_nao_aparecem_como_aprovadas(
    repo: Path, ferramentas: Path
) -> None:
    r = _verificar(
        repo,
        ferramentas,
        AUDIT_UV="error: Auditing requires network access and cannot be performed in offline mode",
        STATUS_UV="2",
        OFFLINE_NPM="true",
        AUDIT_NPM="found 0 vulnerabilities",
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PULADA: auditoria de dependências Python" in r.stdout
    assert "PULADA: auditoria de dependências do Portal" in r.stdout
    assert "found 0 vulnerabilities" not in r.stdout
