"""`deploy/servidor/karu-reinicio`: reinicia só com atualização esperando e sem deploy rodando.

`systemctl` e `runuser` são executáveis simulados que só anotam o que foram mandados fazer.
Nada reinicia a máquina de verdade.
"""

from __future__ import annotations

import fcntl
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "deploy" / "servidor" / "karu-reinicio"
UNIDADES = Path(__file__).resolve().parents[1] / "deploy" / "servidor"


@dataclass
class Mundo:
    raiz: Path
    sinal: Path
    estado: Path
    registro: Path

    def rodar(self, **extra: str) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "PATH": f"{self.raiz / 'bin'}:{os.environ['PATH']}",
            "KARU_REINICIO_SINAL": str(self.sinal),
            "KARU_DEPLOY_ESTADO": str(self.estado),
            "KARU_USER": "root",
            **extra,
        }
        return subprocess.run(
            ["bash", str(SCRIPT)], env=env, capture_output=True, text=True, check=False
        )

    def chamadas(self) -> list[str]:
        return self.registro.read_text().splitlines() if self.registro.exists() else []


@pytest.fixture
def mundo(tmp_path: Path) -> Mundo:
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    registro = tmp_path / "chamadas.log"
    for nome in ("systemctl", "runuser"):
        programa = bin_ / nome
        programa.write_text(f'#!/bin/sh\necho "{nome} $*" >> "{registro}"\n')
        programa.chmod(0o755)
    estado = tmp_path / "estado"
    estado.mkdir()
    return Mundo(tmp_path, tmp_path / "reboot-required", estado, registro)


def test_sem_atualizacao_esperando_nao_faz_nada(mundo: Mundo) -> None:
    r = mundo.rodar()
    assert r.returncode == 0
    assert mundo.chamadas() == []


def test_com_atualizacao_avisa_e_reinicia(mundo: Mundo) -> None:
    mundo.sinal.write_text("*** System restart required ***\n")
    r = mundo.rodar()
    assert r.returncode == 0
    linhas = mundo.chamadas()
    assert len(linhas) == 2
    assert linhas[0].startswith("runuser -u root -- /usr/local/bin/karu-alerta enviar Karu:")
    assert "reiniciando o servidor" in linhas[0]
    assert linhas[1] == "systemctl reboot"


def test_deploy_em_andamento_adia_o_reinicio(mundo: Mundo) -> None:
    mundo.sinal.write_text("x")
    trava = mundo.estado / "trava"
    trava.write_text("")
    with trava.open("w") as aberta:
        fcntl.flock(aberta, fcntl.LOCK_EX)
        r = mundo.rodar()
    assert r.returncode == 0
    assert "deploy em andamento" in r.stdout
    assert mundo.chamadas() == []


def test_trava_solta_nao_impede_o_reinicio(mundo: Mundo) -> None:
    mundo.sinal.write_text("x")
    (mundo.estado / "trava").write_text("")
    r = mundo.rodar()
    assert r.returncode == 0
    assert mundo.chamadas()[-1] == "systemctl reboot"


def test_falha_no_aviso_nao_impede_o_reinicio(mundo: Mundo) -> None:
    mundo.sinal.write_text("x")
    runuser = mundo.raiz / "bin" / "runuser"
    runuser.write_text(f'#!/bin/sh\necho "runuser $*" >> "{mundo.registro}"\nexit 1\n')
    r = mundo.rodar()
    assert r.returncode == 0
    assert "reinicio mesmo assim" in r.stderr
    assert mundo.chamadas()[-1] == "systemctl reboot"


def test_unidades_chamam_o_script_e_nao_repetem_ao_ligar() -> None:
    servico = (UNIDADES / "karu-reinicio.service").read_text()
    timer = (UNIDADES / "karu-reinicio.timer").read_text()
    assert "ExecStart=/usr/local/bin/karu-reinicio" in servico
    assert "OnCalendar=Sun *-*-* 21:00:00 America/Sao_Paulo" in timer
    assert "Persistent=false" in timer
