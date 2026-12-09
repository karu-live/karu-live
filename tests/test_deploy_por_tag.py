"""scripts/karu-deploy.sh (ADR 014): o servidor só atualiza para tag aprovada, e volta se falhar.

O "GitHub" é uma pasta de arquivos (`file://`) e o "remoto" é um repositório git local. Instalação,
reinício, saúde e aviso são substituídos por comandos de teste. Nada usa rede nem cofre real.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "karu-deploy.sh"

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
    raiz: Path
    remoto: Path
    trabalho: Path
    servidor: Path
    api: Path
    estado: Path
    registro: Path
    avisos: Path

    def commit(self, nome: str, ramo: str = "main") -> str:
        (self.trabalho / nome).write_text(nome)
        git(self.trabalho, "add", nome)
        git(self.trabalho, "commit", "-q", "-m", nome)
        git(self.trabalho, "push", "-q", "origin", f"HEAD:{ramo}")
        return git(self.trabalho, "rev-parse", "HEAD")

    def tag(self, nome: str) -> str:
        git(self.trabalho, "tag", nome)
        git(self.trabalho, "push", "-q", "origin", nome)
        return git(self.trabalho, "rev-parse", f"{nome}^{{commit}}")

    def aprovar(self, nome: str, *, release: bool = True, check: str | None = "success") -> None:
        sha = git(self.trabalho, "rev-parse", f"{nome}^{{commit}}")
        if release:
            destino = self.api / "releases" / "tags" / nome
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(json.dumps({"tag_name": nome, "draft": False, "prerelease": False}))
        if check is not None:
            destino = self.api / "commits" / sha / "check-runs"
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(
                json.dumps({"check_runs": [{"name": "verificar", "conclusion": check}]})
            )

    def rodar(
        self, *args: str, saude: str = "true", extra: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "KARU_DEPLOY_REPO": str(self.servidor),
            "KARU_DEPLOY_ESTADO": str(self.estado),
            "KARU_DEPLOY_API": f"file://{self.api}",
            "KARU_DEPLOY_INSTALAR": (
                f'echo "instalou $(git rev-parse --short HEAD)" >> {self.registro}'
            ),
            "KARU_DEPLOY_REINICIAR": f"echo reiniciou >> {self.registro}",
            "KARU_DEPLOY_SAUDE": saude,
            "KARU_DEPLOY_AVISAR": f'printf "%s\\n" "$1" >> {self.avisos}',
            "KARU_DEPLOY_ESPERA": "0",
            **GIT_ENV,
            **(extra or {}),
        }
        return subprocess.run(
            ["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env, check=False
        )

    def cabeca(self) -> str:
        return git(self.servidor, "rev-parse", "HEAD")

    def registro_texto(self) -> str:
        return self.registro.read_text() if self.registro.exists() else ""

    def avisos_texto(self) -> str:
        return self.avisos.read_text() if self.avisos.exists() else ""


@pytest.fixture
def amb(tmp_path: Path) -> Ambiente:
    remoto = tmp_path / "remoto.git"
    trabalho = tmp_path / "trabalho"
    servidor = tmp_path / "servidor"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    subprocess.run(
        ["git", "clone", "-q", str(remoto), str(trabalho)], check=True, capture_output=True
    )
    git(trabalho, "checkout", "-q", "-b", "main")
    a = Ambiente(
        raiz=tmp_path,
        remoto=remoto,
        trabalho=trabalho,
        servidor=servidor,
        api=tmp_path / "api",
        estado=tmp_path / "estado",
        registro=tmp_path / "registro.txt",
        avisos=tmp_path / "avisos.txt",
    )
    a.commit("base")
    a.tag("v0.1.0")
    subprocess.run(
        ["git", "clone", "-q", str(remoto), str(servidor)], check=True, capture_output=True
    )
    return a


def test_sem_tag_nova_nao_faz_nada(amb: Ambiente) -> None:
    r = amb.rodar()
    assert r.returncode == 0, r.stderr
    assert amb.registro_texto() == ""
    assert (amb.estado / "atual").read_text().split()[0] == "v0.1.0"


def test_atualiza_para_tag_aprovada(amb: Ambiente) -> None:
    amb.commit("novo")
    sha = amb.tag("v0.1.1")
    amb.aprovar("v0.1.1")
    r = amb.rodar()
    assert r.returncode == 0, r.stderr
    assert amb.cabeca() == sha
    assert (amb.estado / "atual").read_text().split() == ["v0.1.1", sha]
    assert "instalou" in amb.registro_texto()
    assert "reiniciou" in amb.registro_texto()
    assert "v0.1.0 -> v0.1.1" in amb.avisos_texto()


def test_sem_release_espera(amb: Ambiente) -> None:
    amb.commit("novo")
    amb.tag("v0.1.1")
    amb.aprovar("v0.1.1", release=False)
    antes = amb.cabeca()
    assert amb.rodar().returncode == 0
    assert amb.cabeca() == antes
    assert amb.registro_texto() == ""


@pytest.mark.parametrize("check", [None, "failure", "cancelled"])
def test_check_que_nao_passou_espera(amb: Ambiente, check: str | None) -> None:
    amb.commit("novo")
    amb.tag("v0.1.1")
    amb.aprovar("v0.1.1", check=check)
    antes = amb.cabeca()
    assert amb.rodar().returncode == 0
    assert amb.cabeca() == antes
    assert amb.registro_texto() == ""


def test_tag_fora_do_main_e_rejeitada(amb: Ambiente) -> None:
    amb.commit("lateral", ramo="lateral")
    amb.tag("v0.1.1")
    amb.aprovar("v0.1.1")
    antes = amb.cabeca()
    r = amb.rodar()
    assert r.returncode == 1
    assert amb.cabeca() == antes
    assert "não está no main" in amb.avisos_texto()
    # não tenta de novo a mesma tag
    assert amb.rodar().returncode == 0


def test_falha_de_saude_volta_ao_commit_anterior(amb: Ambiente) -> None:
    amb.commit("novo")
    sha = amb.tag("v0.1.1")
    amb.aprovar("v0.1.1")
    antes = amb.cabeca()
    # a saúde só falha quando o código está no commit novo
    saude = f'test "$(git rev-parse HEAD)" != "{sha}"'
    r = amb.rodar(saude=saude)
    assert r.returncode == 1
    assert amb.cabeca() == antes
    assert (amb.estado / "atual").read_text().split()[0] == "v0.1.0"
    assert (amb.estado / "rejeitada").read_text().strip() == "v0.1.1"
    assert "Voltei para v0.1.0" in amb.avisos_texto()
    # tag rejeitada não é repetida; uma tag nova volta a ser considerada
    registro = amb.registro_texto()
    assert amb.rodar(saude=saude).returncode == 0
    assert amb.registro_texto() == registro


def test_falha_na_volta_tambem_e_avisada(amb: Ambiente) -> None:
    amb.commit("novo")
    amb.tag("v0.1.1")
    amb.aprovar("v0.1.1")
    r = amb.rodar(saude="false")
    assert r.returncode == 1
    assert "TAMBÉM falhou" in amb.avisos_texto()


def test_tag_nova_depois_de_rejeitada_e_considerada(amb: Ambiente) -> None:
    amb.commit("ruim")
    ruim = amb.tag("v0.1.1")
    amb.aprovar("v0.1.1")
    amb.rodar(saude=f'test "$(git rev-parse HEAD)" != "{ruim}"')
    amb.commit("conserto")
    bom = amb.tag("v0.1.2")
    amb.aprovar("v0.1.2")
    r = amb.rodar()
    assert r.returncode == 0, r.stderr
    assert amb.cabeca() == bom
    assert not (amb.estado / "rejeitada").exists()


def test_alteracao_local_para_o_deploy(amb: Ambiente) -> None:
    amb.commit("novo")
    amb.tag("v0.1.1")
    amb.aprovar("v0.1.1")
    (amb.servidor / "base").write_text("alterado no servidor")
    antes = amb.cabeca()
    r = amb.rodar()
    assert r.returncode == 1
    assert amb.cabeca() == antes
    assert "alterações locais" in amb.avisos_texto()
    assert amb.registro_texto() == ""


def test_nao_volta_sozinho_para_versao_mais_antiga(amb: Ambiente) -> None:
    amb.commit("novo")
    amb.tag("v0.1.1")
    amb.aprovar("v0.1.1")
    assert amb.rodar().returncode == 0
    (amb.estado / "atual").write_text(f"v0.2.0 {amb.cabeca()}\n")
    registro = amb.registro_texto()
    assert amb.rodar().returncode == 0
    assert amb.registro_texto() == registro


def test_volta_manual_nao_deixa_o_timer_reinstalar_a_tag_abandonada(amb: Ambiente) -> None:
    amb.commit("um")
    amb.tag("v0.1.1")
    amb.aprovar("v0.1.1")
    amb.commit("dois")
    amb.tag("v0.1.2")
    amb.aprovar("v0.1.2")
    assert amb.rodar().returncode == 0  # vai direto para a mais alta (v0.1.2)
    assert (amb.estado / "atual").read_text().split()[0] == "v0.1.2"
    r = amb.rodar("--para", "v0.1.1")
    assert r.returncode == 0, r.stderr
    assert (amb.estado / "atual").read_text().split()[0] == "v0.1.1"
    registro = amb.registro_texto()
    assert amb.rodar().returncode == 0  # o timer não volta para v0.1.2
    assert amb.registro_texto() == registro
    assert (amb.estado / "atual").read_text().split()[0] == "v0.1.1"


def test_argumento_invalido(amb: Ambiente) -> None:
    assert amb.rodar("--para", "main").returncode == 64
    assert amb.rodar("qualquer").returncode == 64


def test_nao_aceita_tag_fora_do_formato(amb: Ambiente) -> None:
    amb.commit("novo")
    amb.tag("v0.1.1-rc1")
    amb.tag("teste")
    antes = amb.cabeca()
    assert amb.rodar().returncode == 0
    assert amb.cabeca() == antes
