"""Como o servidor escuta: só no computador, pelo Tailscale ou com HTTPS.

Qualquer outra forma é recusada. Sem `--rede`, só `127.0.0.1`.
"""

from __future__ import annotations

import ipaddress
import json
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

HOST_LOCAL = "127.0.0.1"
HOSTS_LOCAIS = ("127.0.0.1", "localhost")
FAIXA_TAILSCALE = ipaddress.ip_network("100.64.0.0/10")
# Os endereços abaixo são expressamente recusados no modo HTTPS.
_CORINGAS = {"0.0.0.0", "::", "", "*"}  # nosec B104


class ErroRede(ValueError):
    """Configuração de rede recusada, com a mensagem clara do que fazer."""


@dataclass(frozen=True)
class ConfigRede:
    host: str
    hosts_aceitos: tuple[str, ...]
    seguro: bool = False
    cert: Path | None = None
    chave: Path | None = None


def descobrir_tailscale() -> tuple[str, str | None]:
    """IP do Tailscale (`tailscale ip -4`) e nome MagicDNS da máquina, se houver."""
    try:
        saida = subprocess.run(
            ["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=10, check=True
        ).stdout
    except (OSError, subprocess.SubprocessError) as erro:
        raise ErroRede(
            "não consegui obter o IP do Tailscale (`tailscale ip -4`). "
            "Confirme que o Tailscale está instalado e conectado."
        ) from erro
    ip = saida.split()[0] if saida.split() else ""
    nome: str | None = None
    try:
        estado = subprocess.run(
            ["tailscale", "status", "--json"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout
        dns = json.loads(estado).get("Self", {}).get("DNSName")
        if isinstance(dns, str) and dns:
            nome = dns.rstrip(".")
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        nome = None
    return ip, nome


def _ip_tailscale_valido(ip: str) -> str:
    try:
        endereco = ipaddress.ip_address(ip)
    except ValueError as erro:
        raise ErroRede(f"o Tailscale devolveu um endereço inválido: {ip!r}.") from erro
    if endereco.version != 4 or endereco not in FAIXA_TAILSCALE:
        raise ErroRede(
            f"o endereço {ip!r} não está na faixa do Tailscale (100.64.0.0/10); recusado."
        )
    return str(endereco)


def _arquivo_legivel(caminho: Path | None, rotulo: str) -> Path:
    if caminho is None:
        raise ErroRede(f"--rede https exige {rotulo}.")
    try:
        ok = caminho.is_file() and caminho.stat().st_size > 0
        if ok:
            with caminho.open("rb"):
                pass
    except OSError:
        ok = False
    if not ok:
        raise ErroRede(f"{rotulo}: o arquivo {str(caminho)!r} não existe ou não pode ser lido.")
    return caminho


def resolver_rede(
    rede: str | None,
    host: str | None,
    cert: Path | None,
    chave: Path | None,
    *,
    descobrir: Callable[[], tuple[str, str | None]] | None = None,
) -> ConfigRede:
    if rede is None:
        if cert is not None or chave is not None:
            raise ErroRede("--cert e --chave só valem com --rede https.")
        if host not in (None, HOST_LOCAL):
            raise ErroRede(
                f"recusado: o endereço {host!r} abriria o Karu para a rede. "
                f"Sem --rede só é aceito {HOST_LOCAL}; para a rede use --rede tailscale ou "
                "--rede https."
            )
        return ConfigRede(HOST_LOCAL, HOSTS_LOCAIS)
    if rede == "tailscale":
        if cert is not None or chave is not None:
            raise ErroRede("--cert e --chave só valem com --rede https.")
        if host is not None:
            raise ErroRede("com --rede tailscale o endereço é o do Tailscale; não informe --host.")
        ip, nome = (descobrir or descobrir_tailscale)()
        ip = _ip_tailscale_valido(ip)
        aceitos = (*HOSTS_LOCAIS, ip, *([nome.lower()] if nome else []))
        return ConfigRede(ip, aceitos)
    if rede == "https":
        if host is None or host.strip().lower() in _CORINGAS:
            raise ErroRede(
                "--rede https exige --host com o nome ou o IP pelo qual as pessoas acessam "
                "(não aceito 0.0.0.0)."
            )
        arquivo_cert = _arquivo_legivel(cert, "--cert")
        arquivo_chave = _arquivo_legivel(chave, "--chave")
        nome = host.strip().lower()
        return ConfigRede(
            nome,
            tuple(dict.fromkeys((*HOSTS_LOCAIS, nome))),
            seguro=True,
            cert=arquivo_cert,
            chave=arquivo_chave,
        )
    raise ErroRede(f"--rede {rede!r} não existe; use tailscale ou https.")
