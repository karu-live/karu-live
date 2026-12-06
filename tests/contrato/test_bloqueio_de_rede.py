"""Prova que o bloqueio de rede do pytest-socket está ligado: testes nunca saem para a rede."""

import socket

import pytest
from pytest_socket import SocketBlockedError


@pytest.mark.filterwarnings("ignore::UserWarning")
def test_abrir_conexao_tcp_falha_pelo_bloqueio() -> None:
    with pytest.raises(SocketBlockedError):
        socket.create_connection(("127.0.0.1", 9), timeout=1)


@pytest.mark.filterwarnings("ignore::UserWarning")
def test_criar_socket_de_rede_falha_pelo_bloqueio() -> None:
    with pytest.raises(SocketBlockedError):
        socket.socket(socket.AF_INET, socket.SOCK_STREAM)
