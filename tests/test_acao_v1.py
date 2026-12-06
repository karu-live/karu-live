"""Paridade com a v1: ação inserida na lista de hoje e regra fixa de natureza."""

from __future__ import annotations

from pathlib import Path

import pytest

from karu.membros import Pessoa, criar_configuracao
from karu.natureza import classificar_natureza
from karu.nucleo.acoes import inserir_acao
from karu.nucleo.cofre import Cofre, Conflito

LISTA = "---\ntipo: tarefas_avulsas\n---\n\n# Lista\n\n## Próximas ações\n\n- [ ] Antiga\n"


def _nucleo(tmp_path: Path) -> tuple[Cofre, Path]:
    cofre = tmp_path / "cofre"
    criar_configuracao(cofre, [Pessoa("usuario1", "usuario1", "Usuario 1")])
    (cofre / "_karu" / "recibos").mkdir()
    arquivo = cofre / "usuario1" / "tarefas.md"
    arquivo.parent.mkdir(exist_ok=True)
    arquivo.write_text(LISTA, encoding="utf-8")
    return Cofre(cofre, cofre / "_karu" / "recibos", maquina="a" * 16), arquivo


def test_aprovar_acao_reaplica_sobre_o_arquivo_que_mudou(tmp_path: Path) -> None:
    nucleo, arquivo = _nucleo(tmp_path)
    caminho = "usuario1/tarefas.md"
    bruto = arquivo.read_bytes()
    a = nucleo.propor(
        caminho,
        inserir_acao(bruto, "Pagar luz", "Próximas ações"),
        pediu_por="usuario1",
        acao=("Pagar luz", "Próximas ações"),
    )
    b = nucleo.propor(
        caminho,
        inserir_acao(bruto, "Ligar dentista", "Próximas ações"),
        pediu_por="usuario1",
        acao=("Ligar dentista", "Próximas ações"),
    )
    nucleo.aprovar(a, aprovador="usuario1")
    nucleo.aprovar(b, aprovador="usuario1")
    texto = arquivo.read_text(encoding="utf-8")
    for linha in ("- [ ] Antiga", "- [ ] Pagar luz", "- [ ] Ligar dentista"):
        assert linha in texto


def test_proposta_comum_desatualizada_continua_conflito(tmp_path: Path) -> None:
    nucleo, arquivo = _nucleo(tmp_path)
    caminho = "usuario1/tarefas.md"
    bruto = arquivo.read_bytes()
    a = nucleo.propor(caminho, bruto + b"- [ ] X\n", pediu_por="usuario1")
    b = nucleo.propor(caminho, bruto + b"- [ ] Y\n", pediu_por="usuario1")
    nucleo.aprovar(a, aprovador="usuario1")
    with pytest.raises(Conflito):
        nucleo.aprovar(b, aprovador="usuario1")


@pytest.mark.parametrize(
    ("corpo", "meta", "esperado"),
    [
        ("Comprar leite", {}, "acao"),
        ("- [ ] a\n- [ ] b", {}, "acao"),
        ("qualquer", {"tipo": "tarefa"}, "acao"),
        ("qualquer", {"tipo": "fonte"}, "conhecimento"),
        ("## Parte 1\ntexto", {}, "conhecimento"),
        ("x" * 300, {}, "conhecimento"),
        ("Uma reflexão curta sobre o dia.", {"tipo": "nota"}, "conhecimento"),
    ],
)
def test_natureza_segue_a_regra_fixa_da_v1(corpo: str, meta: dict[str, str], esperado: str) -> None:
    assert classificar_natureza(corpo, meta) == esperado


def test_preferencia_aprendida_casa_por_tag_e_palavra() -> None:
    from karu.preferencias import casar, ler_regras

    arquivo = (
        "# P\n\n## Regras\n"
        "- tag #2027 → área [[u/areas/Rafa|Rafa]] (aprendido em 2026-11-11)\n"
        '- palavra "horta" → projeto [[u/projetos/Horta]] (aprendido em 2026-11-12)\n'
        "- tag #x → área [[u/areas/Inexistente]] (aprendido em 2026-11-12)\n"
        "- texto solto sem formato\n"
        "## Nas minhas palavras\n"
        "- tag #y → área [[u/areas/Rafa]] (aprendido em 2026-11-13)\n"
    ).encode()
    existentes = {"u/areas/Rafa.md", "u/projetos/Horta.md"}
    regras = ler_regras(
        "u",
        lambda c: c in existentes,
        lambda c: arquivo if c.endswith("preferencias_destilacao.md") else None,
    )
    assert [r.alvo for r in regras] == ["u/projetos/Horta.md", "u/areas/Rafa.md"]
    assert casar(regras, "Ver a Horta hoje").alvo == "u/projetos/Horta.md"  # type: ignore[union-attr]
    assert casar(regras, "plano #2027").alvo == "u/areas/Rafa.md"  # type: ignore[union-attr]
    assert casar(regras, "nada a ver") is None
