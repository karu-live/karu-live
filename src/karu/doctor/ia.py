"""A IA: a chave (fonte e formato), os tetos efetivos e o gasto do dia."""

from __future__ import annotations

import json
import math
import os
from collections.abc import Mapping
from datetime import date
from pathlib import Path

from karu.configuracao import fonte, leitura_ia, ler_ia
from karu.doctor.modelo import Item, aviso, erro, ok
from karu.doctor.segredos import avaliar_segredo
from karu.ia.chave import VARIAVEL, ErroChave, ler_chave, mascarar
from karu.ia.provedor import MODELO_PADRAO

AREA = "A conversa com o Karu (IA)"

# Os mesmos padrões de `karu.ia.custo.Tetos` (um teste confere os dois quando a IA está instalada).
PADRAO_USD_RESPOSTA = 0.15
PADRAO_SEGUNDOS = 90.0
PADRAO_USD_DIA = 2.0
_TETOS = (
    ("KARU_IA_TETO_USD", PADRAO_USD_RESPOSTA, "por resposta (US$)"),
    ("KARU_IA_TETO_SEGUNDOS", PADRAO_SEGUNDOS, "por resposta (segundos)"),
    ("KARU_IA_TETO_DIA_USD", PADRAO_USD_DIA, "por dia (US$)"),
)


def verificar(
    cofre: Path,
    estado: Path,
    chave_arquivo: Path | None,
    hoje: date,
    ambiente: Mapping[str, str] | None = None,
) -> list[Item]:
    env = os.environ if ambiente is None else ambiente

    def descrever(origem: str, chave: str) -> str:
        modelo = ler_ia(cofre).get("modelo", MODELO_PADRAO)
        return f"IA: configurada ({origem}, modelo {mascarar(modelo, chave)})."

    id_ = "ia.chave"
    passo = "Rode karu ia configurar ou indique um arquivo com --chave-arquivo."
    try:
        with leitura_ia() as tem_config:
            arquivo = chave_arquivo
            if tem_config:
                arquivo = fonte(arquivo, VARIAVEL, "ia.chave", env)
            situacao = avaliar_segredo(
                id_,
                AREA,
                "IA",
                VARIAVEL,
                arquivo,
                cofre,
                env,
                ler=ler_chave,
                descrever=descrever,
                ausente=("IA: não configurada.", passo),
            )
    except ErroChave:
        situacao = erro(id_, AREA, "Configuração da IA incompleta ou inacessível.", passo)
    itens = [situacao]
    tetos, invalidos = _tetos(env)
    texto_tetos = "; ".join(f"{rotulo}: {valor:g}" for rotulo, valor in tetos.items())
    if invalidos:
        itens.append(
            aviso(
                "ia.tetos",
                AREA,
                f"Limites de custo: {texto_tetos}.",
                f"Corrija o valor de {', '.join(invalidos)} (um número maior ou igual a "
                "zero); enquanto isso vale o padrão.",
            )
        )
    else:
        itens.append(ok("ia.tetos", AREA, f"Limites de custo: {texto_tetos}."))
    itens.append(_gasto(estado, tetos["por dia (US$)"], hoje))
    return itens


def _tetos(env: Mapping[str, str]) -> tuple[dict[str, float], list[str]]:
    valores: dict[str, float] = {}
    invalidos: list[str] = []
    for nome, padrao, rotulo in _TETOS:
        bruto = env.get(nome)
        valor = padrao
        if bruto is not None:
            try:
                candidato = float(bruto)
            except ValueError:
                candidato = -1.0
            if math.isfinite(candidato) and candidato >= 0:
                valor = candidato
            else:
                invalidos.append(nome)
        valores[rotulo] = valor
    return valores, invalidos


def _gasto(estado: Path, teto_dia: float, hoje: date) -> Item:
    gasto = _gasto_do_dia(estado, hoje)
    if gasto is None:
        return ok("ia.gasto", AREA, "Ainda não há gasto com a IA registrado hoje.")
    texto = f"Gasto de hoje com a IA: US$ {gasto:.4f} de US$ {teto_dia:g}."
    if teto_dia > 0 and gasto >= teto_dia:
        return erro(
            "ia.gasto",
            AREA,
            texto + " O limite do dia acabou: a conversa responde sem chamar o modelo.",
            "Espere o dia virar ou aumente KARU_IA_TETO_DIA_USD.",
        )
    if teto_dia > 0 and gasto >= 0.8 * teto_dia:
        return aviso(
            "ia.gasto",
            AREA,
            texto + " Já passou de 80% do limite do dia.",
            "Acompanhe com `karu medir-ia`.",
        )
    return ok("ia.gasto", AREA, texto)


def _gasto_do_dia(estado: Path, hoje: date) -> float | None:
    """Do livro do dia; se não houver, soma a medição. Só números: nunca o texto de nada."""
    dia = hoje.isoformat()
    try:
        livro = json.loads((estado / "ia-orcamento.json").read_text(encoding="utf-8"))
        if livro.get("dia") == dia:
            return float(livro["gasto"])
        if "dia" in livro:
            return None
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        linhas = (estado / "ia-medicao.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    total, achou = 0.0, False
    for linha in linhas:
        try:
            dados = json.loads(linha)
            if dados.get("dia") == dia:
                total += float(dados["custo_usd"])
                achou = True
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return total if achou else None
