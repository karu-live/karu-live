"""Varredura, aceites e descartes de Jardinagem em cofre sintético."""

from pathlib import Path

import pytest

from karu.nucleo.cofre import VersaoDesatualizada
from karu.vinculos import Vinculos
from tests.test_vinculos import _nota
from tests.test_vinculos_tela import QUEM, cenario

SESSAO = "sessao-sintetica"
ORFA = "usuario1/notas/solta.md"
INDICE = "usuario1/notas/indice-jardinagem.md"


def test_varre_tres_tipos_sem_ia_sem_escrita_e_sem_duplicar(tmp_path: Path) -> None:
    cofre, servico, alvo, origens = cenario(tmp_path)
    _nota(cofre, ORFA, "Solta", "[[Ausente|um]] [[Ausente|dois]] [[#Seção]]")
    arquivos = {p: p.read_bytes() for p in cofre.rglob("*") if p.is_file()}

    relatorio = servico.sugestoes_jardinagem(QUEM, SESSAO)
    sugestoes = relatorio["sugestoes"]
    assert [(s["caminho"], s["alvo"]) for s in sugestoes if s["tipo"] == "quebrado"] == [
        (ORFA, "Ausente")
    ]
    assert {(s["caminho"], s["alvo"]) for s in sugestoes if s["tipo"] == "volta"} == {
        (caminho, alvo) for caminho in origens
    }
    assert ORFA in {s["caminho"] for s in sugestoes if s["tipo"] == "orfa"}
    assert ORFA in {s["caminho"] for s in relatorio["candidatas"]}
    assert {p: p.read_bytes() for p in cofre.rglob("*") if p.is_file()} == arquivos


def test_aceita_orfa_e_quebrado_em_um_indice_com_recibo_e_desfazer(tmp_path: Path) -> None:
    cofre, servico, _, _ = cenario(tmp_path)
    _nota(cofre, ORFA, "Solta", "[[Ausente]]")
    antes = (cofre / ORFA).read_bytes()
    ids = [
        s["id"]
        for s in servico.sugestoes_jardinagem(QUEM, SESSAO)["sugestoes"]
        if s["caminho"] == ORFA
    ]
    assert len(ids) == 2
    gravada = servico.aceitar_jardinagem(QUEM, SESSAO, ids)
    assert gravada.caminho == INDICE
    assert gravada.recibo is not None
    assert len(servico.escritor.nucleo().recibos()) == 1
    assert "[[usuario1/notas/solta|Solta]]" in (cofre / INDICE).read_text()
    assert "revisar o link `Ausente`" in (cofre / INDICE).read_text()
    assert (cofre / ORFA).read_bytes() == antes
    assert not any(s["id"] in ids for s in servico.sugestoes_jardinagem(QUEM, SESSAO)["sugestoes"])
    servico.escritor.desfazer(QUEM, gravada.recibo)
    assert not (cofre / INDICE).exists()
    assert {s["id"] for s in servico.sugestoes_jardinagem(QUEM, SESSAO)["sugestoes"]} >= set(ids)


def test_descartes_de_sessao_isolados_e_aceite_so_da_selecao(tmp_path: Path) -> None:
    cofre, servico, alvo, origens = cenario(tmp_path)
    ids = {
        s["caminho"]: s["id"]
        for s in servico.sugestoes_jardinagem(QUEM, SESSAO)["sugestoes"]
        if s["tipo"] == "volta"
    }
    antes = (cofre / alvo).read_bytes()
    servico.descartar_jardinagem(QUEM, SESSAO, ids[origens[0]])
    nova_instancia = Vinculos(cofre, servico.estado)
    for sessao, visivel in [(SESSAO, False), ("outra-sessao", True)]:
        sugestoes = nova_instancia.sugestoes_jardinagem(QUEM, sessao)["sugestoes"]
        assert (ids[origens[0]] in {s["id"] for s in sugestoes}) is visivel
    with pytest.raises(ValueError, match="sugestões mudaram"):
        servico.aceitar_jardinagem(QUEM, SESSAO, list(ids.values()))
    assert (cofre / alvo).read_bytes() == antes
    gravada = servico.aceitar_jardinagem(QUEM, SESSAO, [ids[origens[1]]])
    assert gravada.recibo
    assert origens[1].removesuffix(".md") in (cofre / alvo).read_text()
    assert origens[0].removesuffix(".md") not in (cofre / alvo).read_text()
    servico.escritor.desfazer(QUEM, gravada.recibo)
    assert (cofre / alvo).read_bytes() == antes


def test_indice_existente_de_outro_tipo_fica_intacto(tmp_path: Path) -> None:
    cofre, servico, _, _ = cenario(tmp_path)
    _nota(cofre, ORFA, "Solta")
    _nota(cofre, INDICE, "Índice pessoal", "Conteúdo pessoal")
    antes = (cofre / INDICE).read_bytes()
    item = next(
        s for s in servico.sugestoes_jardinagem(QUEM, SESSAO)["sugestoes"] if s["caminho"] == ORFA
    )
    with pytest.raises(FileExistsError):
        servico.aceitar_jardinagem(QUEM, SESSAO, [item["id"]])
    assert (cofre / INDICE).read_bytes() == antes


def test_enriquecer_rejeita_nota_alterada_durante_a_ia(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cofre, servico, _, _ = cenario(tmp_path)
    _nota(cofre, ORFA, "Solta")
    assert servico.conversas is not None

    def editar(*args: object) -> str:
        caminho = cofre / ORFA
        caminho.write_bytes(caminho.read_bytes() + b"Edicao concorrente.\n")
        return '{"sintese":["Uma ideia."]}'

    monkeypatch.setattr(servico.conversas, "chamada_de_apoio", editar)
    with pytest.raises(VersaoDesatualizada):
        servico.enriquecer(ORFA, QUEM.id)
    assert (cofre / ORFA).read_bytes().endswith(b"Edicao concorrente.\n")
    assert not servico.escritor.nucleo().propostas_pendentes()
