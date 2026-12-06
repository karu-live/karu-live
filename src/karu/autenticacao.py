"""Entrar no Karu: senha por pessoa, convite de uso único e sessão.

O login identifica **quem fez o quê** e barra quem é de fora; não cria privacidade entre as
pessoas (todas veem todo o cofre). Mensagens de erro são genéricas e nunca carregam segredo.
"""

from __future__ import annotations

import hashlib
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from karu import credenciais
from karu.credenciais import ConviteInvalido, ErroCredenciais, SenhaInvalida
from karu.limite import LimiteTentativas, Reserva, TentativaBloqueada
from karu.membros import ErroMembros, Pessoa, ler_pessoas
from karu.sessoes import RepositorioSessoes, Sessao, validar_estado

MSG_ENTRAR = "Pessoa ou senha incorretas."
MSG_CONVITE = "Convite inválido ou expirado."
MSG_REAUTENTICAR = "Senha incorreta."
TAMANHO_MAX_ID = 64
TAMANHO_MAX_CONVITE = 64

__all__ = [
    "Autenticador",
    "ConviteInvalido",
    "EntradaRecusada",
    "ExcessoDeTentativas",
    "SenhaInvalida",
]


class EntradaRecusada(Exception):
    """Pessoa ou senha (ou convite) incorretos. Mensagem única, para não revelar o motivo."""

    def __init__(self, mensagem: str = MSG_ENTRAR) -> None:
        super().__init__(mensagem)
        self.mensagem = mensagem


class ExcessoDeTentativas(Exception):
    def __init__(self, espera: float) -> None:
        super().__init__("Muitas tentativas.")
        self.espera = max(1, int(espera) + 1)


@dataclass(frozen=True)
class Entrada:
    token: str
    pessoa: Pessoa
    sessao: Sessao


class Autenticador:
    def __init__(
        self,
        cofre: Path,
        estado: Path,
        *,
        agora: Callable[[], float] = time.time,
    ) -> None:
        self.cofre = cofre
        self._agora = agora
        pasta = validar_estado(estado, cofre)
        self.estado = pasta  # a busca guarda o índice na mesma pasta de estado
        nome = hashlib.sha256(os.path.realpath(cofre).encode("utf-8")).hexdigest()[:16]
        self._sessoes = RepositorioSessoes(pasta / f"sessoes-{nome}.json", agora=agora)
        self._limite = LimiteTentativas(agora=agora)

    # -- consulta -------------------------------------------------------------------------

    def pessoas(self) -> list[Pessoa]:
        return ler_pessoas(self.cofre)

    def _pessoa(self, id_: str) -> Pessoa | None:
        return next((p for p in self.pessoas() if p.id == id_), None)

    # -- entrar ---------------------------------------------------------------------------

    def _chaves(self, id_: str, ip: str, rota: str) -> tuple[str, str]:
        """Limite pelo PAR pessoa+IP (quem erra o nome de alguém não a tranca para os outros
        aparelhos) e por IP. Vale igual para identificador existente ou não."""
        return f"{rota}:par:{id_[:TAMANHO_MAX_ID]}|{ip}", f"{rota}:ip:{ip}"

    def _reservar(self, chaves: tuple[str, str]) -> Reserva:
        try:
            return self._limite.reservar(*chaves)
        except TentativaBloqueada as erro:
            raise ExcessoDeTentativas(erro.espera) from None

    def _abrir(self, pessoa: Pessoa, geracao: int, lembrar: bool) -> Entrada:
        token, sessao = self._sessoes.criar(pessoa.id, geracao, lembrar=lembrar)
        return Entrada(token, pessoa, sessao)

    def entrar(self, id_: str, senha: str, *, lembrar: bool, ip: str) -> Entrada:
        chaves = self._chaves(id_, ip, "entrar")
        reserva = self._reservar(chaves)
        erro = False
        acerto = False
        try:
            pessoa = self._pessoa(id_) if len(id_) <= TAMANHO_MAX_ID else None
            # Senha fora do tamanho nunca chega ao hash.
            senha_ok = credenciais.SENHA_MINIMO <= len(senha) <= credenciais.SENHA_MAXIMO
            geracao = credenciais.verificar_senha(self.cofre, id_, senha if senha_ok else "")
            if pessoa is None or geracao is None or not senha_ok:
                erro = True
                raise EntradaRecusada
            acerto = True
            return self._abrir(pessoa, geracao, lembrar)
        finally:
            self._limite.finalizar(reserva, erro=erro, acerto=chaves[0] if acerto else None)

    def reautenticar(self, pessoa: Pessoa, senha: str, *, ip: str) -> None:
        """Confere de novo a senha de quem já está logado (antes de uma ação sensível).

        Usa o mesmo limite de tentativas (reserva atômica), por pessoa+IP e por IP, e o mesmo
        custo de hash. Uma sessão roubada sozinha não basta."""
        chaves = self._chaves(pessoa.id, ip, "reautenticar")
        reserva = self._reservar(chaves)
        erro = False
        acerto = False
        try:
            senha_ok = credenciais.SENHA_MINIMO <= len(senha) <= credenciais.SENHA_MAXIMO
            geracao = credenciais.verificar_senha(self.cofre, pessoa.id, senha if senha_ok else "")
            if geracao is None or not senha_ok:
                erro = True
                raise EntradaRecusada(MSG_REAUTENTICAR)
            acerto = True
        finally:
            self._limite.finalizar(reserva, erro=erro, acerto=chaves[0] if acerto else None)

    def primeiro_acesso(
        self, id_: str, convite: str, senha: str, *, lembrar: bool, ip: str
    ) -> Entrada:
        chaves = self._chaves(id_, ip, "convite")
        reserva = self._reservar(chaves)
        erro = False
        acerto = False
        try:
            credenciais.validar_senha(senha)  # não gasta o convite nem conta erro
            pessoa = self._pessoa(id_) if len(id_) <= TAMANHO_MAX_ID else None
            try:
                if pessoa is None or len(convite) > TAMANHO_MAX_CONVITE:
                    credenciais.gastar_hash(senha)  # mesmo custo para pessoa inexistente
                    raise ConviteInvalido(MSG_CONVITE)
                geracao = credenciais.definir_senha_com_convite(self.cofre, id_, convite, senha)
            except ConviteInvalido:
                erro = True
                raise EntradaRecusada(MSG_CONVITE) from None
            acerto = True
            return self._abrir(pessoa, geracao, lembrar)
        finally:
            self._limite.finalizar(reserva, erro=erro, acerto=chaves[0] if acerto else None)

    # -- sessão ---------------------------------------------------------------------------

    def pessoa_da_sessao(self, token: str) -> Pessoa | None:
        """A pessoa dona do token, se a sessão ainda vale: não expirou, a pessoa continua no
        cofre e a geração das credenciais não mudou (convite novo ou senha nova derrubam)."""
        if not token or len(token) > 128:
            return None
        sessao = self._sessoes.obter(token)
        if sessao is None:
            return None
        try:
            pessoa = self._pessoa(sessao.pessoa)
            geracao = credenciais.geracao_com_senha(self.cofre, sessao.pessoa)
        except (ErroMembros, ErroCredenciais, OSError):
            return None  # falha fechada
        if pessoa is None or geracao is None or geracao != sessao.geracao:
            return None
        return pessoa

    def sair(self, token: str) -> None:
        if token and len(token) <= 128:
            self._sessoes.encerrar(token)
