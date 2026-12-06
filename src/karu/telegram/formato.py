"""Formatação das mensagens do bot: divisão, escape do MarkdownV2 e as respostas de leitura.

O texto das notas é **dado**, nunca marcação: todo caractere especial do MarkdownV2 que vem da
nota é escapado com `\\`, então um trecho não quebra a formatação nem injeta link. As únicas
marcas geradas aqui são o negrito (`*...*`) e o itálico (`_..._`) do próprio bot, sempre dentro
de uma única linha.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from urllib.parse import quote

from karu.busca import MARCA_FIM, MARCA_INICIO, Resultado
from karu.tarefas import Tarefa

LIMITE_MENSAGEM = 4000
MAXIMO_TRECHO = 240
_ESPECIAIS = set("_*[]()~`>#+-=|{}.!\\")
_CONTROLE = re.compile(r"[\x00-\x01\x04-\x08\x0b\x0c\x0e-\x1f\x7f]")


def link_nota(portal_url: str, caminho: str) -> str:
    """Link do Portal para a nota."""
    return f"{portal_url.rstrip('/')}/#/nota/{quote(caminho, safe='/')}"


def escapar(texto: str) -> str:
    """Escapa para o MarkdownV2: o texto aparece como está, sem virar marcação."""
    limpo = _CONTROLE.sub(" ", texto.replace("\r", " ").replace("\n", " "))
    return "".join(f"\\{c}" if c in _ESPECIAIS else c for c in limpo)


def destacar(trecho: str) -> str:
    """Trecho da busca: o texto escapado e os termos (entre as marcas da busca) em negrito."""
    limpo = trecho.replace("\r", " ").replace("\n", " ")
    if len(limpo) > MAXIMO_TRECHO:
        corte = limpo[:MAXIMO_TRECHO]
        limpo = (corte[: corte.rfind(" ")] if " " in corte else corte) + "…"
    segmentos: list[tuple[str, bool]] = []
    negrito = False
    for pedaco in re.split(f"([{MARCA_INICIO}{MARCA_FIM}])", limpo):
        if pedaco == MARCA_INICIO:
            negrito = True
        elif pedaco == MARCA_FIM:
            negrito = False
        elif pedaco:
            texto = escapar(pedaco)
            # negrito só com texto de verdade (e sem espaço nas pontas, que o Telegram recusa)
            vale = negrito and bool(texto.strip()) and texto == texto.strip()
            if segmentos and segmentos[-1][1] == vale:
                segmentos[-1] = (segmentos[-1][0] + texto, vale)  # junta vizinhos iguais
            else:
                segmentos.append((texto, vale))
    return "".join(f"*{t}*" if em_negrito else t for t, em_negrito in segmentos)


def dividir_mensagem(texto: str, limite: int = LIMITE_MENSAGEM) -> list[str]:
    """Divide em mensagens de até `limite` caracteres, preferindo quebrar entre linhas.

    Uma linha maior que o limite é cortada, sem deixar uma barra de escape sozinha no fim.
    """
    if not texto:
        return []
    partes: list[str] = []
    atual = ""
    for linha in texto.split("\n"):
        while len(linha) > limite:
            if atual:
                partes.append(atual)
                atual = ""
            corte = linha[:limite]
            barras = len(corte) - len(corte.rstrip("\\"))
            if barras % 2:  # a barra final escaparia o caractere que ficou na outra parte
                corte = corte[:-1]
            partes.append(corte)
            linha = linha[len(corte) :]
        candidata = linha if not atual else f"{atual}\n{linha}"
        if len(candidata) > limite:
            partes.append(atual)
            atual = linha
        else:
            atual = candidata
    if atual or not partes:
        partes.append(atual)
    return [p for p in partes if p.strip()]


def _linha_tarefa(numero: int, t: Tarefa, mostrar_ambiente: bool) -> str:
    extra = []
    if t.prazo:
        extra.append(escapar(t.prazo))
    if t.horario:
        extra.append(escapar(t.horario))
    if mostrar_ambiente:
        extra.append(f"_{escapar(t.ambiente)}_")
    sufixo = f" \\({', '.join(extra)}\\)" if extra else ""
    return f"{numero}\\. {escapar(t.texto)}{sufixo}"


def formatar_hoje(tarefas: Sequence[Tarefa], titulo: str) -> str:
    """Exibe a mesma sequência numerada que /feito usa."""
    mostrar_ambiente = len({t.ambiente for t in tarefas}) > 1
    linhas = [_linha_tarefa(i, tarefa, mostrar_ambiente) for i, tarefa in enumerate(tarefas, 1)]
    return "\n".join([f"*{escapar(titulo)}*", "", *linhas])


def formatar_busca(resultados: Sequence[Resultado]) -> str:
    """Até os resultados dados: título, ambiente e trecho com o termo em negrito."""
    blocos: list[str] = []
    for numero, r in enumerate(resultados, 1):
        titulo = escapar((r.titulo or r.caminho)[:MAXIMO_TRECHO])
        cabecalho = f"{numero}\\. *{titulo}* · _{escapar(r.ambiente)}_"
        blocos.append(f"{cabecalho}\n{destacar(r.trecho)}")
    return "\n\n".join(blocos)
