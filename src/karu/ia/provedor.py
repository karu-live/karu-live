"""O provedor de modelo: uma interface pequena e uma implementação compatível com a API da OpenAI.

- `Provedor.conversar(...)` recebe mensagens e ferramentas e devolve **eventos** em streaming:
  pedaços de texto, chamadas de ferramenta e o uso de tokens.
- `ProvedorOpenAI` fala com qualquer servidor compatível (OpenRouter é o padrão), por trás de um
  `Transporte`: nos testes entra um transporte falso (ou um provedor falso) e nunca há rede.
- A chave mora só no `TransporteHttp`; toda mensagem de erro passa por `mascarar`.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from karu.ia.chave import mascarar

MODELO_PADRAO = "deepseek/deepseek-v4.1-flash"
URL_PADRAO = "https://openrouter.ai/api/v1"
TEMPERATURA = 0.3


class ErroProvedor(Exception):
    """Falha ao falar com o modelo. A mensagem nunca traz a chave nem a URL com credencial."""


@dataclass(frozen=True)
class Uso:
    entrada: int = 0
    saida: int = 0
    cache: int = 0  # parte da entrada servida do cache do provedor


@dataclass(frozen=True)
class Texto:
    delta: str


@dataclass(frozen=True)
class ChamadaFerramenta:
    id: str
    nome: str
    argumentos: str  # JSON como veio do modelo


@dataclass(frozen=True)
class UsoInformado:
    uso: Uso


@dataclass(frozen=True)
class Parcial:
    """Saída de ferramenta **ainda incompleta** que o modelo acabou de gerar (nome e argumentos).

    Existe só para o guarda contar o consumo: a ferramenta nunca é executada por causa dele (a
    chamada só vale quando chega inteira, como `ChamadaFerramenta`)."""

    caracteres: int


Evento = Texto | ChamadaFerramenta | UsoInformado | Parcial
Mensagem = dict[str, Any]


class Provedor(Protocol):
    def conversar(
        self,
        mensagens: Sequence[Mensagem],
        ferramentas: Sequence[Mapping[str, Any]],
        *,
        escolha: str = "auto",
        max_tokens: int | None = None,
        tempo_limite: float = 60.0,
    ) -> Iterator[Evento]:
        """Uma chamada ao modelo, em streaming. `escolha`: `auto`, `none` ou `required`."""


@dataclass(frozen=True)
class Configuracao:
    modelo: str = MODELO_PADRAO
    url_base: str = URL_PADRAO

    @property
    def openrouter(self) -> bool:
        return "openrouter.ai" in self.url_base


class Transporte(Protocol):
    def abrir(
        self, url: str, cabecalhos: Mapping[str, str], corpo: bytes, tempo_limite: float
    ) -> Iterator[str]:
        """POST em streaming; devolve as linhas (já decodificadas) da resposta."""


class TransporteHttp:
    def __init__(self, chave: str) -> None:
        self._chave = chave

    def abrir(
        self, url: str, cabecalhos: Mapping[str, str], corpo: bytes, tempo_limite: float
    ) -> Iterator[str]:
        pedido = urllib.request.Request(
            url,
            data=corpo,
            headers=dict(cabecalhos),
            method="POST",
        )
        # urllib copia cabeçalhos comuns para redirecionamentos, inclusive entre hosts.
        pedido.add_unredirected_header("Authorization", f"Bearer {self._chave}")
        deadline = time.monotonic() + tempo_limite
        try:
            # A URL base é configuração do operador, sem entrada de nota ou de sessão.
            with urllib.request.urlopen(pedido, timeout=min(tempo_limite, 30.0)) as resposta:  # nosec B310
                for linha in resposta:
                    if time.monotonic() > deadline:
                        raise ErroProvedor("o modelo demorou além do tempo limite.")
                    yield linha.decode("utf-8", errors="replace").rstrip("\r\n")
        except urllib.error.HTTPError as erro:
            raise ErroProvedor(f"o modelo respondeu HTTP {erro.code}.") from None
        except ErroProvedor:
            raise
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ErroProvedor("sem resposta do modelo.") from None


def _int(valor: object) -> int:
    return valor if type(valor) is int and valor >= 0 else 0


def _uso(dados: Mapping[str, Any]) -> Uso:
    detalhes = dados.get("prompt_tokens_details")
    cache = _int(detalhes.get("cached_tokens")) if isinstance(detalhes, dict) else 0
    return Uso(_int(dados.get("prompt_tokens")), _int(dados.get("completion_tokens")), cache)


class ProvedorOpenAI:
    """`/chat/completions` em streaming, no formato da OpenAI."""

    def __init__(
        self, configuracao: Configuracao, transporte: Transporte, *, chave: str | None = None
    ) -> None:
        self._config = configuracao
        self._transporte = transporte
        self._chave = chave

    def conversar(
        self,
        mensagens: Sequence[Mensagem],
        ferramentas: Sequence[Mapping[str, Any]],
        *,
        escolha: str = "auto",
        max_tokens: int | None = None,
        tempo_limite: float = 60.0,
    ) -> Iterator[Evento]:
        corpo: dict[str, Any] = {
            "model": self._config.modelo,
            "messages": list(mensagens),
            "temperature": TEMPERATURA,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if ferramentas:
            corpo["tools"] = list(ferramentas)
            corpo["tool_choice"] = escolha
        if max_tokens is not None:
            corpo["max_tokens"] = max_tokens
        cabecalhos = {"Content-Type": "application/json"}
        if self._config.openrouter:
            corpo["provider"] = {"data_collection": "deny"}  # sem retenção nem treino
            if not ferramentas:
                # Chamadas de apoio (triagem, curadoria) não precisam de raciocínio: sem ele
                # a resposta sai em ~1 s, em vez de gastar o teto de tokens e tempo pensando.
                corpo["reasoning"] = {"enabled": False}
            cabecalhos["X-Data-Collection"] = "deny"
        url = self._config.url_base.rstrip("/") + "/chat/completions"
        pendentes: dict[int, dict[str, str]] = {}
        try:
            linhas = self._transporte.abrir(
                url, cabecalhos, json.dumps(corpo).encode("utf-8"), tempo_limite
            )
            for linha in linhas:
                if not linha.startswith("data:"):
                    continue
                bruto = linha[5:].strip()
                if bruto == "[DONE]":
                    break
                try:
                    pedaco = json.loads(bruto)
                except ValueError:
                    continue
                if not isinstance(pedaco, dict):
                    continue
                if isinstance(pedaco.get("usage"), dict):
                    yield UsoInformado(_uso(pedaco["usage"]))
                escolhas = pedaco.get("choices")
                if not isinstance(escolhas, list) or not escolhas:
                    continue
                delta = escolhas[0].get("delta") if isinstance(escolhas[0], dict) else None
                if not isinstance(delta, dict):
                    continue
                if isinstance(delta.get("content"), str) and delta["content"]:
                    yield Texto(delta["content"])
                for chamada in delta.get("tool_calls") or []:
                    if not isinstance(chamada, dict):
                        continue
                    indice = chamada.get("index", 0) if type(chamada.get("index")) is int else 0
                    atual = pendentes.setdefault(indice, {"id": "", "nome": "", "args": ""})
                    funcao = chamada.get("function") or {}
                    if isinstance(chamada.get("id"), str):
                        atual["id"] = chamada["id"]
                    recebido = 0
                    if isinstance(funcao.get("name"), str):
                        atual["nome"] += funcao["name"]
                        recebido += len(funcao["name"])
                    if isinstance(funcao.get("arguments"), str):
                        atual["args"] += funcao["arguments"]
                        recebido += len(funcao["arguments"])
                    if recebido:
                        yield Parcial(recebido)  # o guarda conta; nada é executado ainda
        except ErroProvedor as erro:
            raise ErroProvedor(mascarar(str(erro), self._chave)) from None
        for indice in sorted(pendentes):
            p = pendentes[indice]
            yield ChamadaFerramenta(p["id"] or f"chamada-{indice}", p["nome"], p["args"] or "{}")
