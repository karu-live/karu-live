"""deploy/servidor (ADR 014): o que a chave de deploy pode pedir e o que o servidor faz com isso.

O "GitHub" é um repositório git local; instalação, reinício e saúde são comandos de teste. Nada usa
rede, nenhum servidor e nenhum cofre real.
"""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

PASTA = Path(__file__).resolve().parents[1] / "deploy" / "servidor"
DEPLOY = PASTA / "karu-deploy"
ENTRADA = PASTA / "karu-deploy-entry"
BOOTSTRAP = PASTA / "bootstrap.sh"
ALERTA = PASTA / "karu-alerta"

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

    def avisos(self) -> str:
        arquivo = self.raiz / "avisos.txt"
        return arquivo.read_text() if arquivo.exists() else ""

    def rodar(
        self,
        *args: str,
        saude: str | None = "true",
        extra: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        alerta = self.raiz / "karu-alerta-falso"
        alerta.write_text(f'#!/usr/bin/env bash\necho "$2" >> {self.raiz}/avisos.txt\n')
        alerta.chmod(0o755)
        env = {
            **os.environ,
            **GIT_ENV,
            "KARU_ALERTA_BIN": str(alerta),  # nunca o karu-alerta instalado na máquina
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


def nova_versao(amb: Ambiente) -> str:
    amb.commit("novo")
    return amb.tag("v0.1.1")


def so_falha_em(sha: str) -> str:
    return f'test "$(git rev-parse HEAD)" != "{sha}"'


def test_falha_de_saude_nao_volta_e_avisa(amb: Ambiente) -> None:
    sha = nova_versao(amb)
    r = amb.rodar("v0.1.1", sha, saude="false")
    assert r.returncode == 70
    assert "DEPLOY_FALHOU v0.1.1 (última versão boa: v0.1.0)" in r.stderr
    assert amb.cabeca() == sha  # sem volta automática
    assert amb.registro_texto().count("instalou") == 1
    assert "etapa de saúde" in amb.avisos()
    assert "Run workflow com v0.1.0" in amb.avisos()


@pytest.mark.parametrize(
    ("variavel", "etapa"),
    [("KARU_DEPLOY_INSTALAR", "instalação"), ("KARU_DEPLOY_REINICIAR", "reinício")],
)
def test_falha_antes_da_saude_diz_a_etapa(amb: Ambiente, variavel: str, etapa: str) -> None:
    sha = nova_versao(amb)
    r = amb.rodar("v0.1.1", sha, extra={variavel: "false"})
    assert r.returncode == 70
    assert amb.cabeca() == sha
    assert f"etapa de {etapa}" in amb.avisos()


def test_repetir_a_tag_que_falhou_reinstala(amb: Ambiente) -> None:
    sha = nova_versao(amb)
    assert amb.rodar("v0.1.1", sha, extra={"KARU_DEPLOY_INSTALAR": "false"}).returncode == 70
    r = amb.rodar("v0.1.1", sha)  # só conferir a saúde diria OK sem ter instalado
    assert r.returncode == 0, r.stderr
    assert "sem mudança" not in r.stdout
    assert "instalou" in amb.registro_texto()


def test_ultima_versao_boa_sobrevive_a_duas_falhas(amb: Ambiente) -> None:
    sha = nova_versao(amb)
    amb.rodar("v0.1.1", sha, saude="false")
    r = amb.rodar("v0.1.1", sha, saude="false")
    assert "última versão boa: v0.1.0" in r.stderr
    assert "Última versão boa: v0.1.0" in amb.rodar("--status").stdout


def test_voltar_a_mao_e_pedir_a_tag_boa(amb: Ambiente) -> None:
    antes = amb.cabeca()
    sha = nova_versao(amb)
    amb.rodar("v0.1.1", sha, saude=so_falha_em(sha))
    r = amb.rodar("v0.1.0", antes, saude=so_falha_em(sha))
    assert r.returncode == 0, r.stderr
    assert amb.cabeca() == antes
    assert "ATENÇÃO" not in amb.rodar("--status").stdout


def test_versao_no_ar_doente_avisa(amb: Ambiente) -> None:
    amb.rodar("v0.1.0", amb.cabeca(), saude="false")
    assert "não passou na checagem de saúde" in amb.avisos()


def test_deploy_bom_nao_avisa(amb: Ambiente) -> None:
    sha = nova_versao(amb)
    assert amb.rodar("v0.1.1", sha).returncode == 0
    assert amb.avisos() == ""


def test_aviso_que_nao_sai_fica_no_log(amb: Ambiente) -> None:
    sha = nova_versao(amb)
    r = amb.rodar("v0.1.1", sha, saude="false", extra={"KARU_ALERTA_BIN": "/nao/existe"})
    assert r.returncode == 70
    assert "AVISO não enviado" in (amb.estado / "deploy.log").read_text()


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


def test_bootstrap_instala_so_o_que_existe_no_repositorio() -> None:
    texto = BOOTSTRAP.read_text()
    for arquivo in PASTA.iterdir():
        if arquivo != BOOTSTRAP:
            assert arquivo.name in texto, f"o bootstrap não instala {arquivo.name}"


# --- karu-alerta -----------------------------------------------------------------------------

TOKEN = "123456:token-inventado_para-teste"


@dataclass
class Monitor:
    raiz: Path

    def preparar(self) -> None:
        pasta = self.raiz / "bin"
        pasta.mkdir()
        # curl falso: o envio (--config) registra argumentos e entrada; o resto é a sonda do Portal.
        (pasta / "curl").write_text(
            "#!/usr/bin/env bash\n"
            f'if [[ " $* " == *" --config "* ]]; then\n'
            f"    [ -e {self.raiz}/telegram-fora ] && exit 22\n"
            f"    cat >> {self.raiz}/entrada.txt\n"
            f'    printf "%s\\n" "$*" >> {self.raiz}/envios.txt\n'
            "else\n"
            f"    [ ! -e {self.raiz}/portal-fora ]\n"
            "fi\n"
        )
        (pasta / "systemctl").write_text(
            f'#!/usr/bin/env bash\n! grep -qx "${{@: -1}}" {self.raiz}/parados 2>/dev/null\n'
        )
        for falso in pasta.iterdir():
            falso.chmod(0o755)
        telegram = self.raiz / "telegram"
        telegram.mkdir()
        (telegram / "telegram-token").write_text(TOKEN + "\n")
        (telegram / "telegram-chat").write_text("42\n")
        (self.raiz / "config").write_text(
            f"URL=http://portal.invalid\nTELEGRAM={telegram}\nESPERA_MONITOR=0\n"
        )

    def rodar(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "PATH": f"{self.raiz / 'bin'}:{os.environ['PATH']}",
            "HOME": str(self.raiz),
            "KARU_DEPLOY_CONFIG": str(self.raiz / "config"),
            "KARU_DEPLOY_ESTADO": str(self.raiz / "estado"),
        }
        return subprocess.run(
            ["bash", str(ALERTA), *args], capture_output=True, text=True, env=env, check=False
        )

    def envios(self) -> list[str]:
        arquivo = self.raiz / "envios.txt"
        return arquivo.read_text().splitlines() if arquivo.exists() else []


@pytest.fixture
def monitor(tmp_path: Path) -> Monitor:
    m = Monitor(tmp_path)
    m.preparar()
    return m


def test_enviar_nao_expoe_o_token(monitor: Monitor) -> None:
    r = monitor.rodar("enviar", "mensagem de teste")
    assert r.returncode == 0, r.stderr
    assert "text=mensagem de teste" in monitor.envios()[0]
    assert TOKEN not in monitor.envios()[0] + r.stdout + r.stderr
    assert TOKEN in (monitor.raiz / "entrada.txt").read_text()


def test_enviar_sem_configuracao(monitor: Monitor) -> None:
    (monitor.raiz / "telegram" / "telegram-chat").unlink()
    r = monitor.rodar("enviar", "x")
    assert r.returncode == 78
    assert monitor.envios() == []


def test_tudo_bem_nao_avisa(monitor: Monitor) -> None:
    r = monitor.rodar("conferir")
    assert r.returncode == 0, r.stderr
    assert monitor.envios() == []


def test_queda_avisa_uma_vez_e_depois_a_volta(monitor: Monitor) -> None:
    (monitor.raiz / "parados").write_text("karu-telegram.service\n")
    (monitor.raiz / "portal-fora").touch()
    assert monitor.rodar("conferir").returncode == 0
    assert monitor.rodar("conferir").returncode == 0  # não repete antes de 12 h
    assert len(monitor.envios()) == 1
    assert "karu-telegram.service parado;Portal sem resposta" in monitor.envios()[0]
    (monitor.raiz / "parados").unlink()
    (monitor.raiz / "portal-fora").unlink()
    monitor.rodar("conferir")
    monitor.rodar("conferir")
    assert len(monitor.envios()) == 2
    assert "voltou a responder" in monitor.envios()[1]


def test_queda_longa_avisa_de_novo(monitor: Monitor) -> None:
    (monitor.raiz / "portal-fora").touch()
    monitor.rodar("conferir")
    (monitor.raiz / "estado" / "monitor-aviso").write_text("1\n")
    monitor.rodar("conferir")
    assert len(monitor.envios()) == 2


def test_aviso_nao_entregue_e_tentado_de_novo(monitor: Monitor) -> None:
    (monitor.raiz / "portal-fora").touch()
    (monitor.raiz / "telegram-fora").touch()
    assert monitor.rodar("conferir").returncode == 1
    (monitor.raiz / "telegram-fora").unlink()
    assert monitor.rodar("conferir").returncode == 0
    assert len(monitor.envios()) == 1


@pytest.mark.parametrize(("idade", "avisos"), [(0, 0), (3600, 1)])
def test_deploy_em_andamento_cala_o_monitor_por_um_tempo(
    monitor: Monitor, idade: int, avisos: int
) -> None:
    (monitor.raiz / "portal-fora").touch()
    estado = monitor.raiz / "estado"
    estado.mkdir()
    pendente = estado / "pendente"
    pendente.write_text("v0.1.0\n")
    quando = time.time() - idade
    os.utime(pendente, (quando, quando))
    segura = subprocess.Popen(["flock", str(estado / "trava"), "sleep", "5"])
    try:
        time.sleep(0.5)
        monitor.rodar("conferir")
    finally:
        segura.kill()
        segura.wait()
    assert len(monitor.envios()) == avisos
