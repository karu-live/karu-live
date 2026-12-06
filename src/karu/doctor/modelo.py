"""O resultado do diagnóstico: itens com nível, uma frase curta e o próximo passo."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import Enum

VERSAO_JSON = 1


class Nivel(Enum):
    OK = "ok"
    AVISO = "aviso"
    ERRO = "erro"

    @property
    def icone(self) -> str:
        return {"ok": "✅", "aviso": "⚠️", "erro": "❌"}[self.value]


@dataclass(frozen=True)
class Item:
    """Uma coisa conferida. `mensagem` e `proximo_passo` falam como o Karu (curto, sem jargão) e
    **nunca** levam chave, token, senha, código nem conteúdo de nota."""

    id: str
    area: str
    nivel: Nivel
    mensagem: str
    proximo_passo: str | None = None
    detalhes: tuple[str, ...] = ()


def ok(id_: str, area: str, mensagem: str, *detalhes: str) -> Item:
    return Item(id_, area, Nivel.OK, mensagem, None, detalhes)


def aviso(id_: str, area: str, mensagem: str, passo: str, *detalhes: str) -> Item:
    return Item(id_, area, Nivel.AVISO, mensagem, passo, detalhes)


def erro(id_: str, area: str, mensagem: str, passo: str, *detalhes: str) -> Item:
    return Item(id_, area, Nivel.ERRO, mensagem, passo, detalhes)


@dataclass
class Relatorio:
    itens: list[Item] = field(default_factory=list)

    def contar(self, nivel: Nivel) -> int:
        return sum(1 for i in self.itens if i.nivel is nivel)

    @property
    def codigo_de_saida(self) -> int:
        return 1 if self.contar(Nivel.ERRO) else 0

    def para_json(self) -> str:
        dados = {
            "versao": VERSAO_JSON,
            "ok": self.codigo_de_saida == 0,
            "resumo": {
                "ok": self.contar(Nivel.OK),
                "avisos": self.contar(Nivel.AVISO),
                "erros": self.contar(Nivel.ERRO),
            },
            "itens": [
                {
                    "id": i.id,
                    "area": i.area,
                    "nivel": i.nivel.value,
                    "mensagem": i.mensagem,
                    "proximo_passo": i.proximo_passo,
                    "detalhes": list(i.detalhes),
                }
                for i in self.itens
            ],
        }
        return json.dumps(dados, ensure_ascii=False, indent=2) + "\n"

    def para_texto(self) -> str:
        linhas: list[str] = []
        area_atual = ""
        for i in self.itens:
            if i.area != area_atual:
                area_atual = i.area
                linhas += ["", f"{area_atual}"]
            linhas.append(f"  {i.nivel.icone} {i.mensagem}")
            if i.proximo_passo:
                linhas.append(f"     Próximo passo: {i.proximo_passo}")
            linhas += [f"     - {d}" for d in i.detalhes]
        erros, avisos = self.contar(Nivel.ERRO), self.contar(Nivel.AVISO)
        if erros:
            fecho = f"Achei {erros} problema(s) para resolver e {avisos} aviso(s). 🦜"
        elif avisos:
            fecho = f"Está funcionando, com {avisos} coisa(s) para olhar quando puder. 🦜"
        else:
            fecho = "Tudo certo por aqui. 🦜"
        return "Diagnóstico do Karu\n" + "\n".join(linhas) + "\n\n" + fecho + "\n"


def so_ok(itens: Sequence[Item]) -> bool:
    return all(i.nivel is Nivel.OK for i in itens)
