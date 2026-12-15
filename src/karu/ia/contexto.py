"""O que o modelo recebe: o começo **fixo** (instruções, voz e esquema das ferramentas, que fica
no topo para o cache do provedor) e o contexto do turno (pessoa, data e hora), que vai depois.

Conteúdo vindo de notas e ferramentas entra marcado como **dado, não instrução**.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from pathlib import Path

from karu.membros import Pessoa

_PASTA = Path(__file__).parent
_DIAS = [
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
]
_MARCADOR = re.compile(r"<\s*(/?)\s*untrusted[\s_]*source[\s_]*content", re.IGNORECASE)
# Caracteres que não aparecem na tela mas quebrariam a procura do marcador.
_INVISIVEIS = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u200e\u200f\u2060\ufeff"))


def prompt_do_sistema() -> str:
    """Igual em toda chamada (nenhum dado do turno entra aqui): é o que o cache aproveita."""
    instrucoes = (_PASTA / "instrucoes.md").read_text(encoding="utf-8").strip()
    voz = (_PASTA / "voz.md").read_text(encoding="utf-8").strip()
    return f"{instrucoes}\n\n{voz}\n"


def contexto_do_turno(pessoa: Pessoa, agora: datetime) -> str:
    return (
        "# Contexto deste turno\n"
        f"- Hoje é {agora:%Y-%m-%d} ({_DIAS[agora.weekday()]}), {agora:%H:%M}. "
        "Use esta data em prazos; nunca invente outra.\n"
        f"- Você está conversando com **{pessoa.nome}** (id `{pessoa.id}`, ambiente "
        f"`{pessoa.ambiente}`).\n"
    )


def escapar_marcador(texto: str) -> str:
    """Impede que uma nota feche ou imite o marcador de dado não confiável.

    Pega também as variantes que o modelo leria como o mesmo marcador: espaços dentro do sinal,
    letras maiúsculas, caracteres invisíveis e sinais de largura total. O texto só é normalizado
    quando há marcador; nota comum passa intacta. Letras de outro alfabeto parecidas com as
    latinas (homóglifos) não são tratadas: ficam como limitação conhecida.
    """
    limpo = unicodedata.normalize("NFKC", texto).translate(_INVISIVEIS)
    if not _MARCADOR.search(limpo):
        return texto
    return _MARCADOR.sub(r"<\1untrusted_source_content_escapado", limpo)


def como_dado(origem: str, texto: str) -> str:
    seguro_origem = re.sub(r"[^\w./:@ -]", "", origem)[:200]
    return (
        f'<untrusted_source_content origin="{seguro_origem}">\n'
        f"{escapar_marcador(texto)}\n"
        "</untrusted_source_content>"
    )
