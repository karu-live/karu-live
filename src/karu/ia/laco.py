"""O laço do Karu: o modelo pensa, pede ferramentas, lê o resultado e responde.

Porte da lógica do harness da v1, sem a estrutura:
- rodadas de ferramenta com limite (a última não deixa chamar ferramenta);
- corte do retorno longo e **poda** dos retornos antigos quando o contexto cresce;
- detecção de **leitura repetida** no mesmo turno;
- resposta final mesmo quando o limite estoura (síntese sem ferramentas, dentro do teto) ou, se nem
  isso couber, uma resposta local honesta, sem chamar o modelo;
- "gravei" só com recibo: pedido de gravação sem escrita recebe um empurrão (uma vez) e, se ainda
  assim nada for gravado, a resposta diz que **nada** foi gravado.

Todo custo passa por `ProvedorGuardado` (`karu.ia.custo`): este módulo nem conhece o provedor real.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from collections.abc import Callable, Generator, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from karu.ia import textos
from karu.ia.contexto import contexto_do_turno, prompt_do_sistema
from karu.ia.custo import (
    MAX_TOKENS_SINTESE,
    Controle,
    ProvedorGuardado,
    TetoEstourado,
    estimar_tokens,
)
from karu.ia.ferramentas import ESCRITA, ESQUEMAS, Ferramentas, serializar
from karu.ia.provedor import ChamadaFerramenta, ErroProvedor, Mensagem, Texto
from karu.membros import Pessoa

MAX_RODADAS_PADRAO = 14
LIMITE_RETORNO = 6000
LIMITE_CONTEXTO_TOKENS = 40000
_FERRAMENTAS_DE_LEITURA_REPETIDA = ("ler_nota", "buscar", "listar")
_PEDIDO_DE_GRAVACAO = re.compile(
    r"^\W*(?:por favor[, ]*)?(?:anote|anota|guarde|guarda|registre|registra|grave|"
    r"salve\s+(?:isto|isso|esta|este|essa|esse)|capture)\b"
    r"|\b(?:anote|guarde|registre|grave)\s+(?:isto|isso|aí|ai|que)\b",
    re.IGNORECASE,
)
_ALEGACAO = re.compile(
    r"(?<!n[ãa]o )(?<!nem )(?<!nunca )(?<!ainda n[ãa]o )"
    r"\b(?:gravei|anotei|guardei|registrei|salvei|adicionei|propus|capturei)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class FerramentaChamada:
    nome: str
    argumentos: Any


@dataclass(frozen=True)
class FerramentaResultado:
    nome: str
    sucesso: bool


@dataclass(frozen=True)
class Gravacao:
    ferramenta: str
    caminho: str
    recibo: str


@dataclass(frozen=True)
class Recomecar:
    """O texto já mostrado nesta resposta deve ser descartado (houve empurrão ou troca)."""


@dataclass
class Resposta:
    texto: str = ""
    rodadas: int = 0
    ferramentas: list[str] = field(default_factory=list)
    escritas: list[Gravacao] = field(default_factory=list)
    leituras: list[str] = field(default_factory=list)
    tentativas_escrita: int = 0  # ferramentas de escrita chamadas, deram certo ou não
    parada: str | None = None  # None, "usd", "segundos", "dia", "rodadas" ou "erro"
    tempo_primeiro_token: float | None = None


@dataclass(frozen=True)
class Fim:
    resposta: Resposta


EventoLaco = Texto | FerramentaChamada | FerramentaResultado | Gravacao | Recomecar | Fim


def pedido_de_gravacao(pergunta: str) -> bool:
    return _PEDIDO_DE_GRAVACAO.search(pergunta) is not None


def cortar_retorno(texto: str, limite: int = LIMITE_RETORNO) -> str:
    """Limita o que vai ao modelo, mantendo o marcador de dado bem formado."""
    if len(texto) <= limite:
        return texto
    abertura = re.search(r"<untrusted_source_content\b[^>]*>", texto)
    fecho = texto.rfind("</untrusted_source_content>")
    if abertura and fecho >= abertura.end():
        prefixo, sufixo = texto[: abertura.end()], texto[fecho:]
        corpo = texto[abertura.end() : fecho]
        disponivel = max(0, limite - len(prefixo) - len(sufixo) - 80)
        omitidos = len(corpo) - disponivel
        aviso = f"… ({omitidos} caracteres omitidos; peça um trecho ou uma seção)"
        return prefixo + corpo[:disponivel] + aviso + sufixo
    aviso = f"… ({len(texto) - limite + 80} caracteres omitidos; peça um trecho ou uma seção)"
    return texto[: max(0, limite - len(aviso))] + aviso


def podar_retornos_antigos(mensagens: list[Mensagem], repetidas: dict[str, int]) -> bool:
    """Acima de ~40 mil tokens, troca os retornos de ferramenta antigos por um marcador
    (os dois mais recentes ficam). Leitura podada deixa de contar como "repetida"."""
    if estimar_tokens(mensagens) <= LIMITE_CONTEXTO_TOKENS:
        return False
    chamadas: dict[str, tuple[str, str, dict[str, Any]]] = {}
    for m in mensagens:
        for c in m.get("tool_calls") or []:
            funcao = c.get("function", {})
            try:
                args = json.loads(funcao.get("arguments", "{}"))
            except ValueError:
                args = {}
            alvo = next((str(args[k]) for k in ("caminho", "q", "pasta") if args.get(k)), "")
            chamadas[c.get("id", "")] = (funcao.get("name", "ferramenta"), alvo, args)
    indices = [i for i, m in enumerate(mensagens) if m.get("role") == "tool"]
    for i in indices[:-2]:
        nome, alvo, args = chamadas.get(
            mensagens[i].get("tool_call_id", ""), ("ferramenta", "", {})
        )
        mensagens[i] = {**mensagens[i], "content": f"[retorno de {nome} {alvo} omitido]"}
        repetidas.pop(_chave_repetida(nome, args) or "", None)
    return len(indices) > 2


def _chave_repetida(nome: str, args: object) -> str | None:
    if nome not in _FERRAMENTAS_DE_LEITURA_REPETIDA or not isinstance(args, dict):
        return None
    return nome + ":" + json.dumps(args, ensure_ascii=False, sort_keys=True)


def _sem_acento(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def conversar(
    pergunta: str,
    *,
    pessoa: Pessoa,
    agora: Callable[[], datetime],
    provedor: ProvedorGuardado,
    ferramentas: Ferramentas,
    historico: Sequence[Mensagem] = (),
    max_rodadas: int = MAX_RODADAS_PADRAO,
    relogio: Callable[[], float] = time.monotonic,
) -> Iterator[EventoLaco]:
    """Uma resposta do Karu, em eventos. O último é sempre `Fim`."""
    if re.search(r"\bdestil(?:ar|e|ação|acao)\b", pergunta, re.I):
        ferramentas.destilando = True
    controle = provedor.controle
    mensagens: list[Mensagem] = [
        {"role": "system", "content": prompt_do_sistema()},  # fixo e no topo: cache do provedor
        *historico,
        {"role": "user", "content": f"{contexto_do_turno(pessoa, agora())}\n{pergunta}"},
    ]
    resposta = Resposta()
    exige_gravacao = pedido_de_gravacao(pergunta)
    repetidas: dict[str, int] = {}
    inicio = relogio()
    final: str | None = None
    forcar = False
    empurrou = False
    rodada = 0

    def chamar(
        escolha: str, esquemas: Sequence[Any], max_tokens: int | None = None
    ) -> Iterator[Texto | ChamadaFerramenta]:
        for evento in provedor.conversar(
            mensagens, esquemas, escolha=escolha, max_tokens=max_tokens
        ):
            if isinstance(evento, (Texto, ChamadaFerramenta)):
                if resposta.tempo_primeiro_token is None:
                    resposta.tempo_primeiro_token = relogio() - inicio
                yield evento

    try:
        while rodada < max_rodadas:
            motivo = controle.motivo_parada()
            if motivo:
                resposta.parada = motivo
                break
            rodada += 1
            resposta.rodadas = rodada
            ultima = rodada == max_rodadas
            esquemas = (
                [e for e in ESQUEMAS if e["function"]["name"] in ESCRITA] if forcar else ESQUEMAS
            )
            escolha = "none" if ultima else ("required" if forcar else "auto")
            forcar = False
            texto: list[str] = []
            pedidas: list[ChamadaFerramenta] = []
            for evento in chamar(escolha, esquemas):
                if isinstance(evento, Texto):
                    texto.append(evento.delta)
                    yield evento
                else:
                    pedidas.append(evento)
            rodada_texto = "".join(texto)
            if ultima and pedidas and not rodada_texto.strip():
                break  # ignorou o "sem ferramentas" e não escreveu nada: cai na síntese
            if ultima or not pedidas:
                if (
                    not pedidas
                    and exige_gravacao
                    and not resposta.escritas
                    and not resposta.tentativas_escrita  # já tentou e foi recusada: sem empurrão
                    and not empurrou
                    and not ultima
                ):
                    empurrou = forcar = True
                    yield Recomecar()
                    mensagens.append({"role": "assistant", "content": rodada_texto})
                    mensagens.append({"role": "user", "content": textos.EMPURRAO_GRAVACAO})
                    continue
                final = rodada_texto
                break
            mensagens.append(
                {
                    "role": "assistant",
                    "content": rodada_texto or None,
                    "tool_calls": [
                        {
                            "id": c.id,
                            "type": "function",
                            "function": {"name": c.nome, "arguments": c.argumentos},
                        }
                        for c in pedidas
                    ],
                }
            )
            for c in pedidas:
                yield from _executar(
                    c, controle, ferramentas, mensagens, repetidas, rodada, resposta
                )
        if final is None:
            if resposta.parada is None:
                resposta.parada = "rodadas"
            final = yield from _sintetizar(provedor, mensagens, resposta, chamar)
    except TetoEstourado as erro:
        resposta.parada = erro.motivo
        final = yield from _local(resposta)
    except ErroProvedor:
        resposta.parada = "erro"
        yield Recomecar()
        final = textos.FALHA_PROVEDOR
        yield Texto(final)

    final = yield from _conferir_recibos(final, exige_gravacao, resposta)
    resposta.texto = final
    yield Fim(resposta)


def _executar(
    chamada: ChamadaFerramenta,
    controle: Controle,
    ferramentas: Ferramentas,
    mensagens: list[Mensagem],
    repetidas: dict[str, int],
    rodada: int,
    resposta: Resposta,
) -> Iterator[EventoLaco]:
    controle.verificar_cancelamento()  # a pessoa saiu: nenhuma ferramenta nova (nem escrita)
    try:
        argumentos: Any = json.loads(chamada.argumentos or "{}")
    except ValueError:
        argumentos = None
    yield FerramentaChamada(chamada.nome, argumentos)
    chave = _chave_repetida(chamada.nome, argumentos)
    if argumentos is None:
        resultado: dict[str, Any] = {"sucesso": False, "erro": "argumentos não são um JSON válido."}
        conteudo = json.dumps(resultado, ensure_ascii=False)
    elif chave is not None and chave in repetidas:
        resultado = {"sucesso": True}
        conteudo = textos.LEITURA_REPETIDA.format(rodada=repetidas[chave])
    else:
        resultado = ferramentas.despachar(chamada.nome, argumentos)
        conteudo = serializar(chamada.nome, resultado)
        if chave is not None and resultado.get("sucesso"):
            repetidas[chave] = rodada
    sucesso = bool(resultado.get("sucesso"))
    resposta.ferramentas.append(chamada.nome)
    if chamada.nome in ESCRITA:
        resposta.tentativas_escrita += 1
    yield FerramentaResultado(chamada.nome, sucesso)
    lido = str(resultado.get("caminho", ""))
    if sucesso and chamada.nome == "ler_nota" and lido and lido not in resposta.leituras:
        resposta.leituras.append(lido)
    if sucesso and chamada.nome in ESCRITA:
        gravacao = Gravacao(
            chamada.nome,
            str(resultado.get("caminho", "")),
            str(resultado.get("recibo", resultado.get("proposta", ""))),
        )
        resposta.escritas.append(gravacao)
        yield gravacao
    mensagens.append(
        {
            "role": "tool",
            "tool_call_id": chamada.id,
            "name": chamada.nome,
            "content": conteudo
            if chamada.nome == "analisar_destilacao"
            else cortar_retorno(conteudo),
        }
    )
    podar_retornos_antigos(mensagens, repetidas)


def _local(resposta: Resposta) -> Generator[EventoLaco, None, str]:
    """A resposta local, sem modelo, quando um teto impede qualquer outra chamada."""
    motivo = resposta.parada if resposta.parada in ("usd", "segundos", "dia") else "usd"
    texto = textos.teto(
        motivo, resposta.leituras, [g.caminho for g in resposta.escritas if g.caminho]
    )
    yield Recomecar()
    yield Texto(texto)
    return texto


def _sintetizar(
    provedor: ProvedorGuardado,
    mensagens: list[Mensagem],
    resposta: Resposta,
    chamar: Callable[..., Iterator[Texto | ChamadaFerramenta]],
) -> Generator[EventoLaco, None, str]:
    """O limite estourou antes de haver resposta: uma síntese sem ferramentas, se couber."""
    controle = provedor.controle
    if resposta.parada == "dia":
        return (yield from _local(resposta))
    instrucao = (
        textos.INSTRUCAO_SINTESE if resposta.parada == "rodadas" else textos.INSTRUCAO_SINTESE_TETO
    )
    if controle.restante_segundos() < 5.0:
        if resposta.parada == "rodadas":
            resposta.parada = "segundos"
        return (yield from _local(resposta))
    mensagens.append({"role": "user", "content": instrucao})
    partes: list[str] = []
    for evento in chamar("none", ESQUEMAS, MAX_TOKENS_SINTESE):
        if isinstance(evento, Texto):
            partes.append(evento.delta)
            yield evento
    return "".join(partes)


def _conferir_recibos(
    texto: str, exige_gravacao: bool, resposta: Resposta
) -> Generator[EventoLaco, None, str]:
    """Sem recibo, nem a resposta final pode encenar uma gravação."""
    if resposta.escritas:
        return texto
    if exige_gravacao and resposta.parada is None and not resposta.tentativas_escrita:
        yield Recomecar()
        yield Texto(textos.FALHA_GRAVACAO)
        return textos.FALHA_GRAVACAO
    if _ALEGACAO.search(_sem_acento(texto)) or _ALEGACAO.search(texto):
        aviso = "\n\n" + textos.ALEGACAO_SEM_RECIBO
        yield Texto(aviso)
        return texto + aviso
    return texto


def responder(**argumentos: Any) -> Resposta:
    """Consome o laço e devolve a resposta (para quem não precisa do streaming)."""
    fim: Resposta | None = None
    for evento in conversar(**argumentos):
        if isinstance(evento, Fim):
            fim = evento.resposta
    assert fim is not None
    return fim
