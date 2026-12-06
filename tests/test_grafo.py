"""Grafo sobre cofres sintéticos: exclusões, identidade, cache e limites."""

import os
import unicodedata
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from karu.api.grafo import criar_rotas_grafo
from karu.grafo import EXCLUIDAS, Grafo, _ler_nota
from karu.membros import Pessoa, criar_configuracao


@pytest.fixture
def mundo(tmp_path: Path) -> tuple[Path, Path, Grafo]:
    cofre, estado = tmp_path / "cofre", tmp_path / "estado"
    criar_configuracao(
        cofre,
        [Pessoa("usuario1", "usuario1", "Usuario 1"), Pessoa("usuario2", "usuario2", "Usuario 2")],
    )
    return cofre, estado, Grafo(cofre, estado)


def escrever(cofre: Path, caminho: str, texto: str = "# Nota\n") -> Path:
    p = cofre / caminho
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto)
    return p


def pares(grafo: Grafo) -> set[tuple[str, str]]:
    return {(a.origem, a.destino) for a in grafo.obter().arestas}


def test_exclusao_e_campos_sem_corpo(mundo, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    cofre, estado, grafo = mundo
    for pasta in EXCLUIDAS - {"_karu"}:
        escrever(cofre, f"{pasta}/ignorar.md", "TEXTO QUE NÃO PODE SAIR")
        escrever(cofre, f"usuario1/{pasta}/ignorar.md")
    escrever(cofre, "usuario1/_karu/ignorar.md")
    for p in ["index.md", "usuario1/index.md", "usuario1/.oculta.md", "usuario1/.pasta/a.md"]:
        escrever(cofre, p)
    externo = escrever(tmp_path, "externo/a.md", "# Não ler\n")
    (cofre / "atalho.md").symlink_to(externo)
    (cofre / "usuario1/atalho").symlink_to(externo.parent, target_is_directory=True)
    os.mkfifo(cofre / "fila.md")
    for p in [
        "arquivo/a.md",
        "conceitos/b.md",
        "usuario1/arquivo/c.md",
        "usuario1/conceitos/d.md",
        "raiz.md",
    ]:
        escrever(cofre, p, "# Visível\n\nCORPO NÃO RETORNADO\n")
    resposta = grafo.obter()
    caminhos = {n.caminho for n in resposta.nos}
    assert {
        "arquivo/a.md",
        "conceitos/b.md",
        "usuario1/arquivo/c.md",
        "usuario1/conceitos/d.md",
        "raiz.md",
    } <= caminhos
    assert not any(
        "ignorar" in p or "index" in p or "atalho" in p or ".oculta" in p or "fila" in p
        for p in caminhos
    )
    assert set(resposta.model_dump()) == {"nos", "arestas", "total_nos", "truncado"}
    assert all(
        set(n.model_dump()) == {"caminho", "titulo", "ambiente", "tipo"} for n in resposta.nos
    )
    assert "CORPO NÃO RETORNADO" not in resposta.model_dump_json()
    assert str(cofre) not in resposta.model_dump_json()
    assert "CORPO NÃO RETORNADO" not in (estado / grafo.arquivo).read_text()


def test_links_nfc_titulo_alias_ancora_duplicatas_e_quebrados(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, grafo = mundo
    origem = "usuario1/notas/origem.md"
    destino = "usuario1/notas/cafe.md"
    escrever(
        cofre,
        origem,
        "# Origem\n[[Café]] [[Café]] [[Alias]] [[cafe#Seção]] [[Origem]] [[Ausente]] [[fontes/a]]\n"
        + f"[[{unicodedata.normalize('NFD', 'Café')}]]\n",
    )
    escrever(cofre, destino, "---\naliases: [Alias]\ntipo: area\n---\n# Café\n[[Origem]]\n")
    assert pares(grafo) == {tuple(sorted((origem, destino)))}
    assert next(n for n in grafo.obter().nos if n.caminho == destino).tipo == "area"


def test_identidade_exata_e_literal_com_cerquilha(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, grafo = mundo
    a = "usuario1/notas/Café.md"
    b = "usuario1/notas/café.md"
    origem = "usuario1/notas/origem.md"
    escrever(cofre, a, "# Título repetido\n")
    escrever(cofre, b, "# Título repetido\n")
    escrever(cofre, "usuario1/notas/Plano.md", "# Plano\n")
    escrever(cofre, "usuario1/notas/Plano #1.md", "# Plano #1\n")
    escrever(cofre, origem, "# Origem\n[[usuario1/notas/Café]] [[Título repetido]] [[Plano #1]]\n")
    edges = pares(grafo)
    assert tuple(sorted((origem, a))) in edges
    assert tuple(sorted((origem, b))) not in edges
    assert tuple(sorted((origem, "usuario1/notas/Plano #1.md"))) in edges
    assert tuple(sorted((origem, "usuario1/notas/Plano.md"))) not in edges


def test_cache_incremental_remocao_e_forcar(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, estado, grafo = mundo
    a = escrever(cofre, "usuario1/notas/a.md", "# A\n[[B]]")
    b = escrever(cofre, "usuario1/notas/b.md", "# B\n")
    with patch("karu.grafo._ler_nota", wraps=_ler_nota) as ler:
        primeira = grafo.obter()
        total = ler.call_count
        assert total >= 2
        ler.reset_mock()
        assert grafo.obter() == primeira
        ler.assert_not_called()
        a.write_text("# A\n[[C]]")
        grafo.obter()
        assert ler.call_count == 1
        ler.reset_mock()
        b.unlink()
        resposta = grafo.obter()
        ler.assert_not_called()
        assert not any(n.caminho.endswith("/b.md") for n in resposta.nos)
        assert resposta.arestas == []
        escrever(cofre, "usuario1/notas/c.md", "# C")
        assert len(grafo.obter().arestas) == 1
        assert ler.call_count == 1
        ler.reset_mock()
        grafo.obter(atualizar=True)
        assert ler.call_count == len(grafo.obter().nos)
        ler.reset_mock()
        assert Grafo(cofre, estado).obter() == grafo.obter()
        ler.assert_not_called()
        assert not list(estado.glob(".*"))


def test_troca_de_nota_por_symlink_remove_no(mundo, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    cofre, _, grafo = mundo
    p = escrever(cofre, "usuario1/notas/a.md", "# A")
    grafo.obter()
    p.unlink()
    p.symlink_to(escrever(tmp_path, "fora.md", "# FORA"))
    assert not any(n.caminho.endswith("/a.md") for n in grafo.obter().nos)


def test_alteracao_do_alias_recalcula_links_de_notas_nao_alteradas(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, grafo = mundo
    escrever(cofre, "usuario1/notas/a.md", "# A\n[[Apelido]]\n")
    destino = escrever(cofre, "usuario1/notas/b.md", "---\naliases: [Apelido]\n---\n# B")
    assert len(grafo.obter().arestas) == 1
    with patch("karu.grafo._ler_nota", wraps=_ler_nota) as ler:
        destino.write_text("---\naliases: [Outro]\n---\n# B")
        assert grafo.obter().arestas == []
        assert ler.call_count == 1


def test_cache_corrompido_ou_symlink_nao_le_dados_externos(mundo, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    cofre, estado, grafo = mundo
    escrever(cofre, "usuario1/notas/a.md", "# A")
    esperado = grafo.obter()
    arquivo = estado / grafo.arquivo
    arquivo.write_text("{invalido")
    assert Grafo(cofre, estado).obter() == esperado
    externo = escrever(tmp_path, "externo.json", "NAO MODIFICAR")
    arquivo.unlink()
    arquivo.symlink_to(externo)
    assert Grafo(cofre, estado).obter() == esperado
    assert externo.read_text() == "NAO MODIFICAR"
    assert not arquivo.is_symlink()


def test_limite_padrao_2000_e_prioridade(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, grafo = mundo
    for i in range(2001):
        escrever(cofre, f"usuario1/conceitos/n{i:04}.md", f"# {i}\n[[n2000]]\n")
    r = grafo.obter()
    assert r.total_nos >= 2001
    assert len(r.nos) == 2000
    assert r.truncado
    assert r.nos[0].caminho == "usuario1/conceitos/n2000.md"
    reduzido = grafo.obter(limite=2)
    assert len(reduzido.nos) == 2
    assert len(reduzido.arestas) == 1


def test_rota_parametros_filtro_e_forcar(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, estado, _ = mundo
    escrever(cofre, "usuario1/notas/a.md", "# A\n[[B]]")
    escrever(cofre, "usuario2/notas/b.md", "# B\n")
    endpoint = criar_rotas_grafo(cofre, estado).routes[0].endpoint
    assert len(endpoint().arestas) == 1
    r = endpoint(ambiente="usuario1")
    assert all(n.ambiente == "usuario1" for n in r.nos)
    assert not r.arestas
    assert endpoint(atualizar="1") == endpoint()
    with pytest.raises(HTTPException) as erro:
        endpoint(ambiente="ausente")
    assert erro.value.status_code == 404
    for limite in ["0", "2001", "x", "-1", "1.5", "99999999999999999"]:
        with pytest.raises(HTTPException) as erro:
            endpoint(limite=limite)
        assert erro.value.status_code == 400
    with pytest.raises(HTTPException) as erro:
        endpoint(atualizar="sim")
    assert erro.value.status_code == 400
