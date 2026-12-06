"""Cliente HTTP do Telegram (Bot API) atrás de uma interface, para testar sem rede.

- `Transporte` é a única parte que toca a rede; nos testes entra um transporte falso.
- Cada chamada tem tempo limite e novas tentativas com espera crescente.
- Mensagens longas são divididas (até 4.000 caracteres cada).
- O token mora só no `TransporteHttp`; toda mensagem de erro passa por `mascarar`.
"""

from __future__ import annotations

import http.client
import json
import logging
import time
from collections.abc import Callable, Mapping
from typing import Any, Protocol

from karu.telegram.formato import dividir_mensagem
from karu.telegram.token import mascarar

TENTATIVAS = 4
ESPERA_INICIAL = 1.0
ESPERA_MAXIMA = 30.0
TEMPO_LIMITE = 15.0
_LOG = logging.getLogger("karu.telegram")


class ErroTelegram(Exception):
    """Falha ao falar com o Telegram. A mensagem nunca traz o token nem a URL."""

    def __init__(self, mensagem: str, *, definitivo: bool = False) -> None:
        super().__init__(mensagem)
        self.definitivo = definitivo  # 4xx (exceto 429): repetir não adianta


class ErroArquivoGrande(ErroTelegram):
    """Arquivo acima do limite de bytes permitido."""

    def __init__(self, limite_bytes: int) -> None:
        super().__init__(f"arquivo maior que o limite de {limite_bytes} bytes.", definitivo=True)


class Transporte(Protocol):
    def chamar(self, metodo: str, parametros: Mapping[str, Any], tempo_limite: float) -> Any:
        """Chama um método da Bot API e devolve o campo `result`. Levanta `ErroTelegram`."""


class TransporteArquivo(Protocol):
    def baixar_arquivo(self, caminho: str, *, limite_bytes: int, tempo_limite: float) -> bytes:
        """Baixa um arquivo do Telegram respeitando `limite_bytes` e `tempo_limite`."""


class TransporteHttp:
    """Uma conexão HTTPS persistente, usada sequencialmente pelo laço do bot."""

    def __init__(self, token: str) -> None:
        self._token = token
        self._conexao: http.client.HTTPSConnection | None = None

    def fechar(self) -> None:
        if self._conexao is not None:
            self._conexao.close()
            self._conexao = None

    def chamar(self, metodo: str, parametros: Mapping[str, Any], tempo_limite: float) -> Any:
        try:
            if self._conexao is None:
                self._conexao = http.client.HTTPSConnection(
                    "api.telegram.org", timeout=tempo_limite
                )
            conexao = self._conexao
            conexao.timeout = tempo_limite
            if conexao.sock is not None:
                conexao.sock.settimeout(tempo_limite)
            conexao.request(
                "POST",
                f"/bot{self._token}/{metodo}",
                body=json.dumps(parametros).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            resposta = conexao.getresponse()
            corpo = resposta.read()  # consumir tudo libera a conexão para a próxima chamada
            codigo = resposta.status
            if codigo >= 400:
                raise ErroTelegram(
                    f"o Telegram respondeu HTTP {codigo} em {metodo}.",
                    definitivo=400 <= codigo < 500 and codigo != 429,
                ) from None
            dados = json.loads(corpo.decode("utf-8"))
        except (http.client.HTTPException, OSError):
            self.fechar()
            raise ErroTelegram(f"sem resposta do Telegram em {metodo}.") from None
        except (ValueError, UnicodeDecodeError):
            self.fechar()
            raise ErroTelegram(f"resposta ilegível do Telegram em {metodo}.") from None
        if not isinstance(dados, dict) or dados.get("ok") is not True:
            raise ErroTelegram(f"o Telegram recusou {metodo}.", definitivo=True) from None
        return dados.get("result")

    def baixar_arquivo(self, caminho: str, *, limite_bytes: int, tempo_limite: float) -> bytes:
        limpo = caminho.lstrip("/")
        if (
            not limpo
            or ".." in limpo.split("/")
            or any(c in limpo for c in ("\r", "\n", "\x00", " "))
        ):
            raise ErroTelegram("caminho de arquivo inválido no Telegram.", definitivo=True)
        conexao = http.client.HTTPSConnection("api.telegram.org", timeout=tempo_limite)
        try:
            conexao.request("GET", f"/file/bot{self._token}/{limpo}")
            resposta = conexao.getresponse()
            codigo = resposta.status
            if codigo >= 400:
                resposta.read(1024)
                raise ErroTelegram(
                    f"o Telegram respondeu HTTP {codigo} ao baixar arquivo.",
                    definitivo=400 <= codigo < 500 and codigo != 429,
                ) from None
            header_tam = resposta.getheader("Content-Length")
            if header_tam is not None:
                try:
                    if int(header_tam) > limite_bytes:
                        raise ErroArquivoGrande(limite_bytes)
                except ValueError:
                    pass
            acumulado = bytearray()
            while True:
                bloco = resposta.read(65_536)
                if not bloco:
                    break
                acumulado.extend(bloco)
                if len(acumulado) > limite_bytes:
                    raise ErroArquivoGrande(limite_bytes)
            return bytes(acumulado)
        except ErroTelegram:
            raise
        except (http.client.HTTPException, OSError):
            raise ErroTelegram("sem resposta do Telegram ao baixar arquivo.") from None
        finally:
            conexao.close()


class ClienteTelegram:
    def __init__(
        self,
        transporte: Transporte,
        *,
        token: str | None = None,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._transporte = transporte
        self._token = token
        self._dormir = dormir

    def _medir_chamada(
        self, metodo: str, parametros: Mapping[str, Any], tempo_limite: float, tentativa: int
    ) -> Any:
        inicio = time.perf_counter()
        try:
            return self._transporte.chamar(metodo, parametros, tempo_limite)
        finally:
            _LOG.info(
                "telegram: chamada metodo=%s tentativa=%d duracao_ms=%.3f",
                metodo,
                tentativa,
                (time.perf_counter() - inicio) * 1000,
            )

    def _chamar(self, metodo: str, parametros: Mapping[str, Any], tempo_limite: float) -> Any:
        espera = ESPERA_INICIAL
        for tentativa in range(1, TENTATIVAS + 1):
            try:
                return self._medir_chamada(metodo, parametros, tempo_limite, tentativa)
            except ErroTelegram as erro:
                texto = mascarar(str(erro), self._token)
                if erro.definitivo or tentativa == TENTATIVAS:
                    raise ErroTelegram(texto, definitivo=erro.definitivo) from None
                _LOG.warning("telegram: %s (tentativa %d); nova tentativa", texto, tentativa)
                self._dormir(espera)
                espera = min(espera * 2, ESPERA_MAXIMA)
        raise AssertionError("inalcançável")  # pragma: no cover

    def buscar_atualizacoes(self, offset: int, *, espera: int = 30) -> list[dict[str, Any]]:
        """Long polling: devolve as novidades desde `offset` (mensagens e toques em botão)."""
        resultado = self._chamar(
            "getUpdates",
            {
                "offset": offset,
                "timeout": espera,
                "allowed_updates": ["message", "callback_query"],
            },
            espera + TEMPO_LIMITE,
        )
        if not isinstance(resultado, list):
            raise ErroTelegram("resposta inesperada do Telegram em getUpdates.")
        return [u for u in resultado if isinstance(u, dict)]

    def enviar(
        self,
        chat_id: int,
        texto: str,
        *,
        markdown: bool = False,
        botao: tuple[str, str] | None = None,
        botoes: list[tuple[str, str]] | None = None,
    ) -> None:
        """Envia o texto, dividido em mensagens de até 4.000 caracteres. `botao` = (rótulo,
        `callback_data`) vai na última parte; `botoes` coloca um botão por linha na última parte."""
        partes = dividir_mensagem(texto)
        for numero, parte in enumerate(partes):
            parametros: dict[str, Any] = {
                "chat_id": chat_id,
                "text": parte,
                "disable_web_page_preview": True,
            }
            if markdown:
                parametros["parse_mode"] = "MarkdownV2"
            if numero == len(partes) - 1:
                if botoes:
                    parametros["reply_markup"] = {
                        "inline_keyboard": [
                            [{"text": rotulo, "callback_data": dados}] for rotulo, dados in botoes
                        ]
                    }
                elif botao is not None:
                    parametros["reply_markup"] = {
                        "inline_keyboard": [[{"text": botao[0], "callback_data": botao[1]}]]
                    }
            self._chamar("sendMessage", parametros, TEMPO_LIMITE)

    def responder_toque(self, toque_id: str, texto: str) -> None:
        """Fecha o "carregando" do botão (e mostra `texto` rapidamente)."""
        self._chamar(
            "answerCallbackQuery",
            {"callback_query_id": toque_id, "text": texto[:190]},
            TEMPO_LIMITE,
        )

    def tirar_botao(self, chat_id: int, mensagem_id: int) -> None:
        """Tira o botão da mensagem (para não ser tocado de novo)."""
        self._chamar(
            "editMessageReplyMarkup",
            {
                "chat_id": chat_id,
                "message_id": mensagem_id,
                "reply_markup": {"inline_keyboard": []},
            },
            TEMPO_LIMITE,
        )

    def obter_arquivo(self, file_id: str) -> tuple[str, int | None]:
        """Chama `getFile` e devolve `(file_path, file_size)` validados."""
        resultado = self._chamar("getFile", {"file_id": file_id}, TEMPO_LIMITE)
        if not isinstance(resultado, dict):
            raise ErroTelegram("resposta inesperada do Telegram em getFile.", definitivo=True)
        caminho = resultado.get("file_path")
        if (
            not isinstance(caminho, str)
            or not caminho.strip()
            or ".." in caminho.split("/")
            or any(c in caminho for c in ("\r", "\n", "\x00"))
        ):
            raise ErroTelegram("caminho de arquivo indisponível no Telegram.", definitivo=True)
        tamanho = resultado.get("file_size")
        tam_int = tamanho if type(tamanho) is int and tamanho >= 0 else None
        return caminho.lstrip("/"), tam_int

    def baixar_arquivo(
        self,
        caminho: str,
        *,
        limite_bytes: int,
        tempo_limite: float = 30.0,
    ) -> bytes:
        """Baixa os bytes de um arquivo do Telegram com limite e novas tentativas."""
        baixar = getattr(self._transporte, "baixar_arquivo", None)
        if not callable(baixar):
            raise ErroTelegram(
                "download de arquivo indisponível neste transporte.", definitivo=True
            )
        espera = ESPERA_INICIAL
        for tentativa in range(1, TENTATIVAS + 1):
            inicio = time.perf_counter()
            try:
                dados = baixar(caminho, limite_bytes=limite_bytes, tempo_limite=tempo_limite)
                if not isinstance(dados, bytes):
                    raise ErroTelegram("resposta ilegível ao baixar arquivo.", definitivo=True)
                if len(dados) > limite_bytes:
                    raise ErroArquivoGrande(limite_bytes)
                return dados
            except ErroArquivoGrande:
                raise
            except ErroTelegram as erro:
                texto = mascarar(str(erro), self._token)
                if erro.definitivo or tentativa == TENTATIVAS:
                    raise ErroTelegram(texto, definitivo=erro.definitivo) from None
                _LOG.warning("telegram: %s (tentativa %d); nova tentativa", texto, tentativa)
                self._dormir(espera)
                espera = min(espera * 2, ESPERA_MAXIMA)
            finally:
                _LOG.info(
                    "telegram: download tentativa=%d duracao_ms=%.3f",
                    tentativa,
                    (time.perf_counter() - inicio) * 1000,
                )
        raise AssertionError("inalcançável")  # pragma: no cover
