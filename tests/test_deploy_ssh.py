"""deploy/servidor (ADR 014): o que a chave de deploy pode pedir e o que o servidor faz com isso.

O "GitHub" é um repositório git local; instalação, reinício e saúde são comandos de teste. Nada usa
rede, nenhum servidor e nenhum cofre real.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

PASTA = Path(__file__).resolve().parents[1] / "deploy" / "servidor"
DEPLOY = PASTA / "karu-deploy"
ENTRADA = PASTA / "karu-deploy-entry"
BOOTSTRAP = PASTA / "bootstrap.sh"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "usuario1",
    "GIT_AUTHOR_EMAIL": "usuario1@example.invalid",
    "GIT_COMMITTER_NAME": "usuario1",
    "GIT_COMMITTER_EMAIL": "usuario1@example.invalid",
}
SHA_FALSO = "0" * 40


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
    trabalho: Path
    servidor: Path
    estado: Path
    config: Path
    registro: Path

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

    def cabeca(self) -> str:
        return git(self.servidor, "rev-parse", "HEAD")

    def registro_texto(self) -> str:
        return self.registro.read_text() if self.registro.exists() else ""

    def rodar(
        self,
        *args: str,
        saude: str | None = "true",
        extra: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            **GIT_ENV,
            "HOME": str(self.raiz / "casa"),
            "KARU_DEPLOY_CONFIG": str(self.config),
            "KARU_DEPLOY_ESTADO": str(self.estado),
            "KARU_DEPLOY_INSTALAR": (
                f'echo "instalou $(git rev-parse --short HEAD)" >> {self.registro}'
            ),
            "KARU_DEPLOY_REINICIAR": f"echo reiniciou >> {self.registro}",
        }
        if saude is not None:
            env["KARU_DEPLOY_SAUDE"] = saude
        env.update(extra or {})
        return subprocess.run(
            ["bash", str(DEPLOY), *args], capture_output=True, text=True, env=env, check=False
        )


@pytest.fixture
def amb(tmp_path: Path) -> Ambiente:
    remoto = tmp_path / "remoto.git"
    trabalho = tmp_path / "trabalho"
    servidor = tmp_path / "servidor"
    (tmp_path / "casa").mkdir()
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    subprocess.run(
        ["git", "clone", "-q", str(remoto), str(trabalho)], check=True, capture_output=True
    )
    git(trabalho, "checkout", "-q", "-b", "main")
    config = tmp_path / "config"
    config.write_text(f"# teste\nREPO={servidor}\nESPERA=0\n")
    a = Ambiente(
        raiz=tmp_path,
        trabalho=trabalho,
        servidor=servidor,
        estado=tmp_path / "estado",
        config=config,
        registro=tmp_path / "registro.txt",
    )
    a.commit("base")
    a.tag("v0.1.0")
    subprocess.run(
        ["git", "clone", "-q", str(remoto), str(servidor)], check=True, capture_output=True
    )
    return a


# --- karu-deploy -----------------------------------------------------------------------------


def test_implanta_a_tag_pedida(amb: Ambiente) -> None:
    amb.commit("novo")
    sha = amb.tag("v0.1.1")
    r = amb.rodar("v0.1.1", sha)
    assert r.returncode == 0, r.stderr
    assert f"DEPLOY_OK v0.1.1 {sha}" in r.stdout
    assert amb.cabeca() == sha
    assert "instalou" in amb.registro_texto()
    assert "reiniciou" in amb.registro_texto()


@pytest.mark.parametrize(
    "args",
    [
        (),
        ("v0.1.1",),
        ("0.1.1", SHA_FALSO),
        ("v0.1.1", "abc"),
        ("v0.1.1", "G" * 40),
        ("v0.1", SHA_FALSO),
    ],
)
def test_uso_invalido(amb: Ambiente, args: tuple[str, ...]) -> None:
    r = amb.rodar(*args)
    assert r.returncode == 64
    assert amb.registro_texto() == ""


def test_tag_inexistente(amb: Ambiente) -> None:
    r = amb.rodar("v9.9.9", SHA_FALSO)
    assert r.returncode == 65
    assert "não existe" in r.stdout


def test_sha_diferente_do_verificado_pelo_workflow(amb: Ambiente) -> None:
    amb.commit("novo")
    amb.tag("v0.1.1")
    antes = amb.cabeca()
    r = amb.rodar("v0.1.1", SHA_FALSO)
    assert r.returncode == 65
    assert "o workflow verificou" in r.stdout
    assert amb.cabeca() == antes
    assert amb.registro_texto() == ""


def test_commit_fora_do_main_e_recusado(amb: Ambiente) -> None:
    amb.commit("lateral", ramo="lateral")
    sha = amb.tag("v0.1.1")
    antes = amb.cabeca()
    r = amb.rodar("v0.1.1", sha)
    assert r.returncode == 65
    assert "não está no main" in r.stdout
    assert amb.cabeca() == antes


def test_alteracao_local_recusa(amb: Ambiente) -> None:
    amb.commit("novo")
    sha = amb.tag("v0.1.1")
    (amb.servidor / "base").write_text("alterado no servidor")
    antes = amb.cabeca()
    r = amb.rodar("v0.1.1", sha)
    assert r.returncode == 66
    assert amb.cabeca() == antes
    assert amb.registro_texto() == ""


def test_ja_no_ar_so_confere_a_saude(amb: Ambiente) -> None:
    sha = git(amb.servidor, "rev-parse", "HEAD")
    r = amb.rodar("v0.1.0", sha)
    assert r.returncode == 0, r.stderr
    assert "sem mudança" in r.stdout
    assert amb.registro_texto() == ""


def test_ja_no_ar_com_saude_ruim_falha(amb: Ambiente) -> None:
    sha = git(amb.servidor, "rev-parse", "HEAD")
    r = amb.rodar("v0.1.0", sha, saude="false")
    assert r.returncode == 70
    assert amb.registro_texto() == ""


def test_falha_de_saude_volta_ao_commit_anterior(amb: Ambiente) -> None:
    amb.commit("novo")
    sha = amb.tag("v0.1.1")
    antes = amb.cabeca()
    r = amb.rodar("v0.1.1", sha, saude=f'test "$(git rev-parse HEAD)" != "{sha}"')
    assert r.returncode == 70
    assert "DEPLOY_FALHOU_E_VOLTOU" in r.stderr
    assert amb.cabeca() == antes
    assert amb.registro_texto().count("instalou") == 2  # a nova, depois a anterior


def test_falha_na_volta_tambem(amb: Ambiente) -> None:
    amb.commit("novo")
    sha = amb.tag("v0.1.1")
    r = amb.rodar("v0.1.1", sha, saude="false")
    assert r.returncode == 71
    assert "DEPLOY_FALHOU_E_A_VOLTA_TAMBEM" in r.stderr


def test_falha_na_instalacao_tambem_volta(amb: Ambiente) -> None:
    amb.commit("novo")
    sha = amb.tag("v0.1.1")
    antes = amb.cabeca()
    instalar = f'test "$(git rev-parse HEAD)" != "{sha}"'
    r = amb.rodar("v0.1.1", sha, extra={"KARU_DEPLOY_INSTALAR": instalar})
    assert r.returncode == 70
    assert amb.cabeca() == antes
    assert "reiniciou" in amb.registro_texto()  # só reiniciou ao voltar


def test_outro_deploy_em_andamento(amb: Ambiente) -> None:
    amb.commit("novo")
    sha = amb.tag("v0.1.1")
    amb.estado.mkdir(parents=True, exist_ok=True)
    segura = subprocess.Popen(["flock", str(amb.estado / "trava"), "sleep", "5"])
    try:
        r = amb.rodar("v0.1.1", sha)
    finally:
        segura.kill()
        segura.wait()
    assert r.returncode == 75
    assert amb.registro_texto() == ""


def test_sem_cofre_e_url_recusa_antes_de_mexer(amb: Ambiente) -> None:
    amb.commit("novo")
    sha = amb.tag("v0.1.1")
    antes = amb.cabeca()
    r = amb.rodar("v0.1.1", sha, saude=None)  # sem o comando de teste: exige COFRE e URL
    assert r.returncode == 78
    assert amb.cabeca() == antes
    assert amb.registro_texto() == ""


def test_configuracao_nunca_e_executada(amb: Ambiente) -> None:
    marca = amb.raiz / "executou"
    amb.config.write_text(
        f"REPO={amb.servidor}\nESPERA=0\nCOFRE=$(touch {marca})\nURL=`touch {marca}`\n"
        f"OUTRA=$(touch {marca})\n"
    )
    amb.commit("novo")
    sha = amb.tag("v0.1.1")
    assert amb.rodar("v0.1.1", sha).returncode == 0
    assert not marca.exists()


def test_status_mostra_a_versao(amb: Ambiente) -> None:
    r = amb.rodar("--status")
    assert r.returncode == 0, r.stderr
    assert "v0.1.0" in r.stdout
    assert amb.cabeca() in r.stdout


# --- karu-deploy-entry -----------------------------------------------------------------------


def entrada(tmp_path: Path, comando: str | None) -> tuple[subprocess.CompletedProcess[str], Path]:
    chamadas = tmp_path / "chamadas.txt"
    falso = tmp_path / "karu-deploy-falso"
    falso.write_text(f'#!/usr/bin/env bash\necho "$@" >> {chamadas}\n')
    falso.chmod(0o755)
    env = {**os.environ, "KARU_DEPLOY_BIN": str(falso)}
    env.pop("SSH_ORIGINAL_COMMAND", None)
    if comando is not None:
        env["SSH_ORIGINAL_COMMAND"] = comando
    r = subprocess.run(["bash", str(ENTRADA)], capture_output=True, text=True, env=env, check=False)
    return r, chamadas


def test_entrada_aceita_deploy_e_status(tmp_path: Path) -> None:
    sha = "a" * 40
    (tmp_path / "deploy").mkdir()
    r, chamadas = entrada(tmp_path / "deploy", f"deploy v1.2.3 {sha}")
    assert r.returncode == 0, r.stderr
    assert chamadas.read_text().strip() == f"v1.2.3 {sha}"
    (tmp_path / "status").mkdir()
    r, chamadas = entrada(tmp_path / "status", "status")
    assert r.returncode == 0, r.stderr
    assert chamadas.read_text().strip() == "--status"


@pytest.mark.parametrize(
    "comando",
    [
        None,
        "",
        "bash",
        "deploy",
        "deploy v1.2.3",
        f"deploy v1.2.3 {'a' * 39}",
        f"deploy v1.2.3 {'A' * 40}",
        f"deploy v1.2.3 {'a' * 40}; rm -rf /",
        f"deploy v1.2.3 {'a' * 40} extra",
        f"deploy main {'a' * 40}",
        f"deploy v1.2 {'a' * 40}",
        "status; id",
        "status extra",
        f"scp -t /tmp deploy v1.2.3 {'a' * 40}",
    ],
)
def test_entrada_recusa_o_resto(tmp_path: Path, comando: str | None) -> None:
    r, chamadas = entrada(tmp_path, comando)
    assert r.returncode == 64
    assert "não permitido" in r.stderr
    assert not chamadas.exists()


# --- bootstrap.sh ----------------------------------------------------------------------------

CHAVE = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIExemploDeChavePublicaApenasParaTeste karu-teste"


def bootstrap(*args: str, usuario: str = "karu") -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "KARU_USER": usuario}
    return subprocess.run(
        ["bash", str(BOOTSTRAP), *args], capture_output=True, text=True, env=env, check=False
    )


@pytest.mark.parametrize(
    "args",
    [
        (),
        ("abc", CHAVE),
        ("a" * 40, "ssh-rsa AAAA"),
        ("a" * 40, "ssh-ed25519 AAAA; rm -rf /"),
        ("a" * 40, 'ssh-ed25519 AAAA" restrict'),
    ],
)
def test_bootstrap_valida_os_argumentos(args: tuple[str, ...]) -> None:
    assert bootstrap(*args).returncode in (1, 64)


@pytest.mark.skipif(os.geteuid() == 0, reason="com root o bootstrap seguiria para a instalação")
def test_bootstrap_exige_root() -> None:
    r = bootstrap("a" * 40, CHAVE)
    assert r.returncode == 77
    assert "como root" in r.stderr
