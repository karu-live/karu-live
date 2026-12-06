"""O que o Karu diz sozinho, sem chamar o modelo (limites, falhas), na voz dele: curto, honesto."""

from __future__ import annotations

TETO_USD = "O limite de custo desta resposta foi atingido, então parei por aqui. 🦜"
TETO_SEGUNDOS = "O limite de tempo desta resposta foi atingido, então parei por aqui. 🦜"
TETO_DIA = (
    "Por hoje eu já usei tudo o que estava reservado para conversar. 🦜 "
    "Amanhã eu volto, ou quem cuida do Karu pode ajustar o limite diário."
)
SEM_CONFIRMACAO = "Nenhuma leitura ou gravação foi confirmada nesta resposta."
FALHA_GRAVACAO = "Não consegui gravar isto agora: nenhuma gravação foi feita."
FALHA_PROVEDOR = "Não consegui falar com o modelo agora. Tente de novo daqui a pouco. 🦜"
SEM_CHAVE = (
    "Ainda não tenho a chave do modelo configurada, então não consigo conversar. "
    "Defina KARU_IA_CHAVE (ou use --chave-arquivo) e tente de novo."
)
ALEGACAO_SEM_RECIBO = (
    "(Aviso do sistema: o texto acima diz que algo foi gravado, mas nenhuma gravação foi "
    "confirmada nesta resposta.)"
)
LEITURA_REPETIDA = "já lido na rodada {rodada}; o conteúdo está acima"
INSTRUCAO_SINTESE = (
    "Com base em tudo o que foi consultado acima, escreva agora a resposta final, sem ferramentas."
)
INSTRUCAO_SINTESE_TETO = (
    "O limite desta resposta foi atingido. Encerre agora, sem ferramentas: responda com franqueza "
    "só o que já foi confirmado acima e diga o que não deu para verificar. "
    "Não afirme leitura ou gravação que não aconteceu."
)
EMPURRAO_GRAVACAO = (
    "AVISO DO SISTEMA: a pessoa pediu para guardar ou propor algo e NENHUMA gravação aconteceu. "
    "Use agora a ferramenta certa: `escrever_inbox` para captura solta, `anotar_afazer` para "
    "tarefa ou compra, `propor_alteracao` para mudar uma nota, `propor_projeto` para um projeto "
    "novo. Só depois do retorno de sucesso diga o que foi feito. "
    "Não escreva texto antes da ferramenta."
)


def teto(motivo: str, leituras: list[str], escritas: list[str]) -> str:
    """A resposta local quando um limite estoura: honesta sobre o que foi confirmado."""
    base = {"usd": TETO_USD, "segundos": TETO_SEGUNDOS, "dia": TETO_DIA}[motivo]
    partes = []
    if leituras:
        partes.append("Leituras confirmadas: " + ", ".join(leituras) + ".")
    if escritas:
        partes.append("Gravações confirmadas: " + ", ".join(escritas) + ".")
    if not partes and motivo != "dia":
        partes.append(SEM_CONFIRMACAO)
    return " ".join([base, *partes])
