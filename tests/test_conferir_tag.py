"""scripts/conferir-tag.sh (ADR 014): só tag vX.Y.Z no main, com `verificar` verde, vira Release.

O `gh` é um programa falso no PATH que devolve um JSON de arquivo. Sem rede e sem GitHub de verdade.
"""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "conferir-tag.sh"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "usuario1",
    "GIT_AUTHOR_EMAIL": "usuario1@example.invalid",
    "GIT_COMMITTER_NAME": "usuario1",
    "GIT_COMMITTER_EMAIL": "usuario1@example.invalid",
}


def git(pasta: Path, *args: str) -> str:
    resultado = subprocess.run(
        ["git", "-C", str(pasta), *args],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, **GIT_ENV},
    )
    return resultado.stdout.strip()


@dataclass
class Ambiente:
    clone: Path
    bin: Path
    resposta: Path

    def commit(self, nome: str, ramo: str = "main") -> str:
        (self.clone / nome).write_text(nome)
        git(self.clone, "add", nome)
        git(self.clone, "commit", "-q", "-m", nome)
        git(self.clone, "push", "-q", "origin", f"HEAD:{ramo}")
        git(self.clone, "fetch", "-q", "origin")
        return git(self.clone, "rev-parse", "HEAD")

    def check(self, conclusao: str | None, nome: str = "verificar") -> None:
        runs = [] if conclusao is None else [{"name": nome, "conclusion": conclusao}]
        self.resposta.write_text(json.dumps({"check_runs": runs}))

    def rodar(self, tag: str) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            **GIT_ENV,
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "GITHUB_REPOSITORY": "exemplo/projeto",
        }
        return subprocess.run(
            ["bash", str(SCRIPT), tag],
            cwd=self.clone,
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )


@pytest.fixture
def amb(tmp_path: Path) -> Ambiente:
    remoto = tmp_path / "remoto.git"
    clone = tmp_path / "clone"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    subprocess.run(["git", "clone", "-q", str(remoto), str(clone)], check=True, capture_output=True)
    git(clone, "checkout", "-q", "-b", "main")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    resposta = tmp_path / "resposta.json"
    gh = bin_ / "gh"
    gh.write_text(f'#!/usr/bin/env bash\n[ -r "{resposta}" ] || exit 1\ncat "{resposta}"\n')
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    a = Ambiente(clone=clone, bin=bin_, resposta=resposta)
    a.commit("base")
    return a


def test_tag_no_main_com_check_verde_passa(amb: Ambiente) -> None:
    sha = amb.commit("novo")
    git(amb.clone, "tag", "v0.1.1")
    amb.check("success")
    r = amb.rodar("v0.1.1")
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == ["tag=v0.1.1", f"sha={sha}"]


@pytest.mark.parametrize("nome", ["v0.1", "0.1.1", "v0.1.1-rc1", "main", "v1.2.3; rm -rf /", ""])
def test_nome_fora_do_formato_e_recusado(amb: Ambiente, nome: str) -> None:
    amb.check("success")
    r = amb.rodar(nome)
    assert r.returncode == 1
    assert "não é uma tag de versão" in r.stderr


def test_tag_inexistente(amb: Ambiente) -> None:
    amb.check("success")
    r = amb.rodar("v9.9.9")
    assert r.returncode == 1
    assert "não existe" in r.stderr


def test_tag_fora_do_main_e_recusada(amb: Ambiente) -> None:
    amb.commit("lateral", ramo="lateral")
    git(amb.clone, "tag", "v0.1.1")
    amb.check("success")
    r = amb.rodar("v0.1.1")
    assert r.returncode == 1
    assert "não está no main" in r.stderr


@pytest.mark.parametrize("conclusao", [None, "failure", "cancelled", "skipped"])
def test_check_que_nao_passou_e_recusado(amb: Ambiente, conclusao: str | None) -> None:
    amb.commit("novo")
    git(amb.clone, "tag", "v0.1.1")
    amb.check(conclusao)
    r = amb.rodar("v0.1.1")
    assert r.returncode == 1
    assert "não passou" in r.stderr


def test_so_vale_o_check_com_o_nome_certo(amb: Ambiente) -> None:
    amb.commit("novo")
    git(amb.clone, "tag", "v0.1.1")
    amb.check("success", nome="outro-check")
    r = amb.rodar("v0.1.1")
    assert r.returncode == 1


def test_falha_ao_consultar_o_github_e_recusada(amb: Ambiente) -> None:
    amb.commit("novo")
    git(amb.clone, "tag", "v0.1.1")
    # sem arquivo de resposta, o `gh` falso sai com erro
    r = amb.rodar("v0.1.1")
    assert r.returncode == 1
    assert "não consegui consultar" in r.stderr


WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def passos_com_tee() -> list[tuple[str, str]]:
    achados: list[tuple[str, str]] = []
    for arquivo in sorted(WORKFLOWS.glob("*.yml")):
        fluxo = yaml.safe_load(arquivo.read_text())
        for nome_job, job in fluxo["jobs"].items():
            for passo in job.get("steps", []):
                comando = passo.get("run", "")
                if re.search(r"\|\s*tee\b", comando):
                    achados.append((f"{arquivo.name}:{nome_job}", comando))
    return achados


@pytest.mark.parametrize(("onde", "comando"), passos_com_tee())
def test_passo_que_entrega_a_saida_ao_tee_usa_pipefail(onde: str, comando: str) -> None:
    # No GitHub Actions o shell padrão é `bash -e`, sem pipefail: o erro do primeiro comando do
    # pipe some e o passo termina verde (aconteceu com a conferência da tag).
    assert "pipefail" in comando, f"{onde}: falta `set -o pipefail` antes do tee"
