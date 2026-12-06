"""Histórico de propostas decididas: aplicada, recusada e desfeita (como na v1)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from karu.api.propostas import criar_rotas_propostas
from karu.busca import Busca
from karu.membros import Pessoa, caminho_config, ler_pessoas
from karu.nucleo.cofre import AUTORIA_IA, PropostaNegada
from tests.test_curador_inbox import _cofre, _nucleo

_NOTA = (
    b'---\ntipo: nota\nambiente: usuario1\nautor: ia\ncriado: "2026-11-26T10:00"\n'
    b"origem: obsidian\n---\n\n"
)


def test_historico_lista_decididas_e_filtra_por_estado(tmp_path: Path) -> None:
    cofre, pessoa = _cofre(tmp_path)
    estado = tmp_path / "estado"
    nucleo = _nucleo(cofre, estado)
    nucleo.propor("usuario1/notas/a.md", _NOTA + b"# A\n", pediu_por=pessoa.id)
    nucleo.propor("usuario1/notas/b.md", _NOTA + b"# B\n", pediu_por=pessoa.id)
    a, b = [p["id"] for p in nucleo.propostas_pendentes()]
    nucleo.aprovar(a, aprovador=pessoa.id)
    nucleo.recusar(b, por=pessoa.id)
    rotas = criar_rotas_propostas(cofre, estado, Busca(cofre, estado)).routes
    historico = next(r.endpoint for r in rotas if r.path == "/api/v1/propostas/historico")
    request = SimpleNamespace(state=SimpleNamespace(pessoa=pessoa))
    todas = json.loads(historico(request).body)["propostas"]
    assert {(i["id"], i["estado"]) for i in todas} == {(a, "aplicada"), (b, "recusada")}
    so_recusadas = json.loads(historico(request, estado="recusada").body)["propostas"]
    assert [i["id"] for i in so_recusadas] == [b]


def test_proposta_nova_exige_solicitante(tmp_path: Path) -> None:
    cofre, _ = _cofre(tmp_path)
    nucleo = _nucleo(cofre, tmp_path / "estado")
    caminho = "usuario1/notas/nova.md"
    conteudo = _NOTA + b"# Nova\n"

    with pytest.raises(TypeError, match="pediu_por"):
        nucleo.propor(caminho, conteudo)  # type: ignore[call-arg]
    with pytest.raises(ValueError, match="quem pediu"):
        nucleo.propor(caminho, conteudo, pediu_por=" ")
    evento = nucleo._evento("proposta", caminho, None, conteudo, AUTORIA_IA)
    with pytest.raises(ValueError, match="quem pediu"):
        nucleo._registrar(evento)
    assert nucleo.recibos() == []
    assert not (cofre / caminho).exists()


@pytest.mark.parametrize("decisao", ["aprovar", "recusar"])
@pytest.mark.parametrize("campo", ["ausente", "nulo", "preenchido"])
@pytest.mark.parametrize("dono_explicito", [False, True])
def test_quem_pode_decidir_propostas(
    tmp_path: Path, decisao: str, campo: str, dono_explicito: bool
) -> None:
    cofre, primeira = _cofre(tmp_path)
    _, segunda = ler_pessoas(cofre)
    config = caminho_config(cofre)
    dados = yaml.safe_load(config.read_text(encoding="utf-8"))
    dados.pop("dono", None)
    if dono_explicito:
        dados["dono"] = segunda.id
    config.write_text(yaml.safe_dump(dados), encoding="utf-8")
    estado = tmp_path / "estado"
    nucleo = _nucleo(cofre, estado)
    caminho = "usuario1/notas/nova.md"
    conteudo = _NOTA + b"# Nova\n"
    if campo == "preenchido":
        identificador = nucleo.propor(caminho, conteudo, pediu_por=primeira.id)
        permitida = primeira
    else:
        # Um recibo importado anterior à regra de autoria obrigatória.
        campos = {"pediu_por": None} if campo == "nulo" else {}
        evento = nucleo._evento("proposta", caminho, None, conteudo, AUTORIA_IA, **campos)
        with (nucleo.dados / nucleo._diario).open("a", encoding="utf-8") as diario:
            diario.write(json.dumps(evento) + "\n")
        identificador = evento["id"]
        permitida = segunda if dono_explicito else None

    rotas = criar_rotas_propostas(cofre, estado, Busca(cofre, estado)).routes
    listar = next(r.endpoint for r in rotas if r.path == "/api/v1/propostas")
    decidir = next(r.endpoint for r in rotas if r.path.endswith("/" + decisao))

    def requisicao(pessoa: Pessoa) -> SimpleNamespace:
        return SimpleNamespace(state=SimpleNamespace(pessoa=pessoa))

    antes = nucleo.recibos()
    for pessoa in (primeira, segunda):
        if pessoa == permitida:
            continue
        if decisao == "aprovar":
            with pytest.raises(PropostaNegada):
                nucleo.aprovar(identificador, aprovador=pessoa.id)
        else:
            with pytest.raises(PropostaNegada):
                nucleo.recusar(identificador, por=pessoa.id)
        propostas = json.loads(listar(requisicao(pessoa)).body)["propostas"]
        assert propostas[0]["id"] == identificador
        assert propostas[0]["pode_aprovar"] is False
        assert decidir(identificador, requisicao(pessoa)).status_code == 403

    assert nucleo.recibos() == antes
    assert not (cofre / caminho).exists()
    assert [p["id"] for p in nucleo.propostas_pendentes()] == [identificador]

    if permitida is None:
        # A confirmação explícita libera a mesma proposta que estava pendente.
        dados["dono"] = segunda.id
        config.write_text(yaml.safe_dump(dados), encoding="utf-8")
        permitida = segunda
    assert json.loads(listar(requisicao(permitida)).body)["propostas"][0]["pode_aprovar"] is True
    assert decidir(identificador, requisicao(permitida)).status_code == 200
    assert (cofre / caminho).exists() == (decisao == "aprovar")
    assert nucleo.propostas_pendentes() == []
