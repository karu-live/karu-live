"""A nota de caixa de entrada que nasce de uma mensagem livre (`inbox/<nome-ascii>.md`).

Só texto, sem IA: o título é a primeira linha, e a mensagem inteira fica, sem mudar um caractere,
em `## Nas minhas palavras`. A curadoria vem depois e é de outro pacote.
"""

from __future__ import annotations

import re
from datetime import datetime

from karu.membros import Pessoa
from karu.nomes import nome_do_titulo

LIMITE_TITULO = 80
PASTA = "inbox"


def titulo_da(texto: str) -> str:
    primeira = next((linha.strip() for linha in texto.splitlines() if linha.strip()), "Nota")
    primeira = re.sub(r"^#+\s*", "", primeira)
    primeira = re.sub("[\x00-\x1f\x7f\x85\u2028\u2029]", " ", primeira).strip()
    if len(primeira) > LIMITE_TITULO:
        primeira = primeira[: LIMITE_TITULO - 1].rstrip() + "…"
    return primeira or "Nota"


def caminho_da(texto: str, agora: datetime, repeticao: int = 0) -> str:
    titulo = titulo_da(texto)
    nome = nome_do_titulo(titulo, repeticao=repeticao, agora=agora)
    return f"{PASTA}/{nome}"


def montar(texto: str, pessoa: Pessoa, agora: datetime, *, recebida: bool = False) -> bytes:
    """O arquivo: 5 campos (`autor` = a pessoa, `origem: telegram`) e a voz dela intacta."""
    corpo = texto.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if recebida:
        corpo = f"> *Mensagem recebida*\n\n{corpo}"
    complemento = (
        "- **Procedência:** mensagem recebida\n\n*(aguardando curadoria)*"
        if recebida
        else "*(aguardando curadoria)*"
    )
    conteudo = (
        f"---\ntipo: nota\nambiente: {pessoa.ambiente}\nautor: {pessoa.id}\n"
        f'criado: "{agora:%Y-%m-%dT%H:%M}"\norigem: telegram\n---\n\n'
        f"# {titulo_da(texto)}\n\n## Nas minhas palavras\n\n{corpo}\n\n"
        f"## Complemento da IA\n\n{complemento}\n"
    )
    return conteudo.encode("utf-8")
