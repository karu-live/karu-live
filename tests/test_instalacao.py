"""Contratos dos scripts, com executáveis simulados e sem rede."""

import os
import shlex
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.mark.parametrize(
    ("opcoes", "sync"),
    [
        ([], "sync --frozen --no-dev --extra voz"),
        (["--sem-voz"], "sync --frozen --no-dev"),
        (["--dev", "--sem-voz"], "sync --frozen --extra voz"),
    ],
)
def test_instalar_opcoes(tmp_path: Path, opcoes: list[str], sync: str) -> None:
    programas = {
        "uv": 'if [ "$1" = sync ]; then echo "$*"; fi',
        "node": "echo 22",
        "npm": "exit 0",
    }
    for nome, corpo in programas.items():
        caminho = tmp_path / nome
        caminho.write_text("#!/bin/sh\n" + corpo + "\n")
        caminho.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "CI": "false"}
    resultado = subprocess.run(
        ["bash", str(SCRIPTS / "instalar.sh"), *opcoes],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert sync in resultado.stdout.splitlines()


def test_opcao_desconhecida() -> None:
    resultado = subprocess.run(
        ["bash", str(SCRIPTS / "instalar.sh"), "--desconhecida"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert resultado.returncode == 2
    assert "Opção desconhecida" in resultado.stderr


def test_atualizar_tarball(tmp_path: Path) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    atualizar = scripts / "atualizar.sh"
    atualizar.write_bytes((SCRIPTS / "atualizar.sh").read_bytes())
    resultado = subprocess.run(
        ["bash", str(atualizar)], capture_output=True, text=True, check=False
    )
    assert resultado.returncode == 2
    assert ".tar.gz" in resultado.stderr
    assert "fatal:" not in resultado.stderr


@pytest.mark.parametrize(
    ("unidade", "comando", "rede"),
    [
        ("karu", "servir", []),
        ("karu-tailscale", "servir", ["--rede", "tailscale"]),
        ("karu-telegram", "telegram", []),
    ],
)
def test_unidade_systemd(unidade: str, comando: str, rede: list[str]) -> None:
    modelo = SCRIPTS.parent / "docs" / "exemplos" / "systemd" / f"{unidade}.service"
    linhas = modelo.read_text().replace("\\\n", " ").splitlines()
    exec_start = next(linha for linha in linhas if linha.startswith("ExecStart="))
    argv = shlex.split(exec_start.removeprefix("ExecStart="))
    assert argv[:6] == [
        "%h/karu/.venv/bin/karu",
        comando,
        "--cofre",
        "%h/meu-cofre",
        "--estado",
        "%h/.local/state/karu",
    ]
    portal = ["--portal", "%h/karu/portal/dist"] if comando == "servir" else []
    assert argv[6:] == portal + rede
    assert "Restart=on-failure" in linhas
