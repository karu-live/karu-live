"""Testes da busca local (FTS5): índice, consulta segura, filtros, incremental e rota."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from karu import busca as modulo
from karu.busca import (
    MARCA_FIM,
    MARCA_INICIO,
    Busca,
    ErroBusca,
    montar_consulta,
)
from karu.membros import ErroMembros, Pessoa, criar_configuracao
from karu.sessoes import ErroEstado, estado_padrao, validar_estado
from tests.ajuda import app_servidor, cliente_logado, montar, novo_cliente

CABECALHO = (
    "---\ntipo: {tipo}\nambiente: {amb}\nautor: ia\ncriado: 2026-11-19T10:00\norigem: teste\n---\n"
)


def _cofre(raiz: Path, quantidade: int = 2) -> Path:
    cofre = raiz / "cofre"
    criar_configuracao(
        cofre,
        [
            Pessoa(id=f"usuario{i}", ambiente=f"usuario{i}", nome=f"Usuario {i}")
            for i in range(1, quantidade + 1)
        ],
    )
    return cofre


def _nota(cofre: Path, rel: str, titulo: str, corpo: str = "", tipo: str = "nota") -> Path:
    destino = cofre / rel
    destino.parent.mkdir(parents=True, exist_ok=True)
    amb = rel.split("/")[0]
    destino.write_text(
        CABECALHO.format(tipo=tipo, amb=amb) + f"\n# {titulo}\n\n{corpo}\n", encoding="utf-8"
    )
    return destino


@pytest.fixture
def estado(tmp_path: Path) -> Path:
    return tmp_path / "estado"


def _busca(cofre: Path, estado: Path) -> Busca:
    return Busca(cofre, estado, intervalo=0)


def _caminhos(busca: Busca, texto: str, **filtros: object) -> list[str]:
    return [r.caminho for r in busca.buscar(texto, **filtros)]  # type: ignore[arg-type]


# ---------------------------------------------------------------------------- consulta


def test_ignora_acentos_e_caixa(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "Fermentação natural", "Pão de AÇÚCAR")
    b = _busca(cofre, estado)
    assert _caminhos(b, "fermentacao") == ["usuario1/notas/a.md"]
    assert _caminhos(b, "FERMENTAÇÃO") == ["usuario1/notas/a.md"]
    assert _caminhos(b, "acucar") == ["usuario1/notas/a.md"]


def test_prefixo_so_no_ultimo_termo(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "Fermentação natural")
    b = _busca(cofre, estado)
    assert _caminhos(b, "ferment") == ["usuario1/notas/a.md"]
    assert _caminhos(b, "ferment natural") == []  # só o último termo casa por prefixo
    assert _caminhos(b, "fermentacao natur") == ["usuario1/notas/a.md"]


def test_titulo_pesa_mais_que_corpo(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/corpo.md", "Outro assunto", "farinha " * 3)
    _nota(cofre, "usuario1/notas/titulo.md", "Farinha", "texto")
    b = _busca(cofre, estado)
    achados = b.buscar("farinha")
    assert achados[0].caminho == "usuario1/notas/titulo.md"
    assert achados[0].pontuacao > achados[1].pontuacao > 0


def test_trecho_marca_o_termo_sem_html(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "Receita", "Misture <b>bem</b> a farinha com a água.")
    (resultado,) = _busca(cofre, estado).buscar("farinha")
    assert f"{MARCA_INICIO}farinha{MARCA_FIM}" in resultado.trecho
    assert "<mark>" not in resultado.trecho
    assert "\n" not in resultado.trecho


def test_marcas_no_conteudo_nao_forjam_destaque(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "T", f"antes {MARCA_INICIO}falso{MARCA_FIM} depois farinha")
    (resultado,) = _busca(cofre, estado).buscar("farinha")
    assert resultado.trecho.count(MARCA_INICIO) == 1


@pytest.mark.parametrize(
    "texto",
    [
        '"',
        '"aspas',
        "NEAR(a b)",
        "a NEAR b",
        "a OR b",
        "a AND NOT b",
        "farin*",
        "-farinha",
        "titulo:farinha",
        "{corpo}: farinha",
        "(((",
        ")",
        "^farinha",
        "farinha'; DROP TABLE docs; --",
        "\\",
        "%_",
        "💥",
    ],
)
def test_sintaxe_fts5_digitada_nao_quebra(tmp_path: Path, estado: Path, texto: str) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "Farinha", "farinha de trigo")
    b = _busca(cofre, estado)
    b.buscar(texto)  # não levanta
    assert b.buscar("farinha")  # índice intacto


def test_so_pontuacao_devolve_vazio_e_branco_e_recusado(tmp_path: Path, estado: Path) -> None:
    b = _busca(_cofre(tmp_path), estado)
    assert b.buscar("(((") == []
    for texto in ("", "   ", "\n"):
        with pytest.raises(ErroBusca):
            b.buscar(texto)
    with pytest.raises(ErroBusca):
        b.buscar("a" * 201)


def test_montar_consulta_so_gera_termos_entre_aspas() -> None:
    assert montar_consulta(
        modulo.termos_da_consulta('NEAR("a*" -b) c')
    ) == '"near"  "a" "b" "c"*'.replace("  ", " ")
    assert modulo.termos_da_consulta("a " * 100) == ["a"]
    assert len(modulo.termos_da_consulta(" ".join(f"t{i}" for i in range(50)))) == 16


# ---------------------------------------------------------------------------- filtros


def _cofre_variado(raiz: Path) -> Path:
    cofre = _cofre(raiz, 3)
    _nota(cofre, "usuario1/notas/n.md", "Pão", "pão", "nota")
    _nota(cofre, "usuario1/projetos/p.md", "Pão", "pão", "projeto")
    _nota(cofre, "usuario1/areas/a.md", "Pão", "pão", "area")
    _nota(cofre, "usuario2/notas/sub/fundo.md", "Pão", "pão", "nota")
    _nota(
        cofre, "compartilhado/tarefas-comuns.md", "Tarefas comuns", "comprar pão", "tarefas_avulsas"
    )
    _nota(cofre, "fontes/f.md", "Pão", "pão", "fonte")
    return cofre


def test_filtros(tmp_path: Path, estado: Path) -> None:
    b = _busca(_cofre_variado(tmp_path), estado)
    assert len(b.buscar("pao")) == 7 - 1  # 6 arquivos com a palavra
    assert set(_caminhos(b, "pao", ambiente="usuario1")) == {
        "usuario1/notas/n.md",
        "usuario1/projetos/p.md",
        "usuario1/areas/a.md",
    }
    assert _caminhos(b, "pao", ambiente="fontes") == ["fontes/f.md"]
    assert _caminhos(b, "pao", tipo="projeto") == ["usuario1/projetos/p.md"]
    assert _caminhos(b, "pao", tipo="area") == ["usuario1/areas/a.md"]
    assert _caminhos(b, "pao", tipo="fonte") == ["fontes/f.md"]
    assert _caminhos(b, "pao", tipo="tarefas_avulsas") == ["compartilhado/tarefas-comuns.md"]
    assert set(_caminhos(b, "pao", tipo="nota")) == {
        "usuario1/notas/n.md",
        "usuario2/notas/sub/fundo.md",
    }
    assert _caminhos(b, "pao", pasta="usuario2/notas") == ["usuario2/notas/sub/fundo.md"]
    assert _caminhos(b, "pao", pasta="usuario2/notas/sub/") == ["usuario2/notas/sub/fundo.md"]
    assert _caminhos(b, "pao", pasta="usuario") == []  # pasta é por componente, não por prefixo
    assert _caminhos(b, "pao", ambiente="usuario1", tipo="area") == ["usuario1/areas/a.md"]


def test_limite(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    for i in range(30):
        _nota(cofre, f"usuario1/notas/n{i:02}.md", f"Pão {i}", "pão")
    b = _busca(cofre, estado)
    assert len(b.buscar("pao")) == 20
    assert len(b.buscar("pao", limite=5)) == 5
    assert len(b.buscar("pao", limite=100)) == 30
    for ruim in (0, 101, -1):
        with pytest.raises(ErroBusca):
            b.buscar("pao", limite=ruim)


@pytest.mark.parametrize("pasta", ["..", "a/../b", "/abs", "a//b", "a\\b", "a/./b", "x\x00"])
def test_pasta_invalida(tmp_path: Path, estado: Path, pasta: str) -> None:
    with pytest.raises(ErroBusca):
        _busca(_cofre(tmp_path), estado).buscar("a", pasta=pasta)


def test_tipo_desconhecido(tmp_path: Path, estado: Path) -> None:
    with pytest.raises(ErroBusca):
        _busca(_cofre(tmp_path), estado).buscar("a", tipo="diario")


def test_tipo_inferido_sem_frontmatter(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    for rel in (
        "usuario1/projetos/x.md",
        "usuario1/areas/y.md",
        "fontes/z.md",
        "usuario1/tarefas.md",
    ):
        (cofre / rel).parent.mkdir(parents=True, exist_ok=True)
        (cofre / rel).write_text("# Titulo\n\nlivro\n", encoding="utf-8")
    tipos = {r.caminho: r.tipo for r in _busca(cofre, estado).buscar("livro")}
    assert tipos == {
        "usuario1/projetos/x.md": "projeto",
        "usuario1/areas/y.md": "area",
        "fontes/z.md": "fonte",
        "usuario1/tarefas.md": "tarefas_avulsas",
    }


def test_frontmatter_fora_do_texto_pesquisavel_menos_criado_e_origem(
    tmp_path: Path, estado: Path
) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "Algo", "texto")
    b = _busca(cofre, estado)
    # Nomes de campo e os outros valores do cabeçalho continuam fora da busca.
    assert b.buscar("autor") == []
    assert b.buscar("tipo") == []
    assert b.buscar("usuario1") == []
    # `origem` e `criado` são pesquisáveis: é assim que "o que veio do Telegram hoje" é achado.
    assert _caminhos(b, "teste") == ["usuario1/notas/a.md"]  # origem: teste
    assert _caminhos(b, "2026-11-19") == ["usuario1/notas/a.md"]  # criado: 2026-11-19T10:00


def test_um_e_seis_ambientes(tmp_path: Path) -> None:
    for quantidade in (1, 6):
        raiz = tmp_path / f"c{quantidade}"
        cofre = _cofre(raiz, quantidade)
        for i in range(1, quantidade + 1):
            _nota(cofre, f"usuario{i}/notas/n.md", "Café", "café forte")
        b = _busca(cofre, raiz / "estado")
        assert len(b.buscar("cafe")) == quantidade
        assert b.ambientes_validos() >= {f"usuario{i}" for i in range(1, quantidade + 1)}
        assert ("compartilhado" in b.ambientes_validos()) is (quantidade >= 2)


# ---------------------------------------------------------------------------- incremental


def test_incremental_nova_mudada_apagada(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    a = _nota(cofre, "usuario1/notas/a.md", "Alfa", "abacate")
    b = _busca(cofre, estado)
    assert _caminhos(b, "abacate") == ["usuario1/notas/a.md"]

    _nota(cofre, "usuario1/notas/nova.md", "Nova", "abacate")
    assert set(_caminhos(b, "abacate")) == {"usuario1/notas/a.md", "usuario1/notas/nova.md"}

    a.write_text("# Alfa\n\nbanana e mais texto\n", encoding="utf-8")
    assert _caminhos(b, "abacate") == ["usuario1/notas/nova.md"]
    assert _caminhos(b, "banana") == ["usuario1/notas/a.md"]

    a.unlink()
    assert _caminhos(b, "banana") == []


def test_so_reindexa_o_que_mudou(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    for i in range(5):
        _nota(cofre, f"usuario1/notas/n{i}.md", f"N{i}", "texto")
    b = _busca(cofre, estado)
    base = b.atualizar(forcar=True)
    assert base == 5 + 3  # as 5 notas e os 3 arquivos de tarefas criados pelo init
    assert b.atualizar(forcar=True) == 0
    (cofre / "usuario1/notas/n2.md").write_text("# N2\n\noutro\n", encoding="utf-8")
    assert b.atualizar(forcar=True) == 1


def test_mesma_conteudo_com_mtime_novo_nao_reindexa(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    nota = _nota(cofre, "usuario1/notas/a.md", "A", "texto")
    b = _busca(cofre, estado)
    b.atualizar(forcar=True)
    os.utime(nota, ns=(1, 1))
    assert b.atualizar(forcar=True) == 0  # o hash é igual
    assert b.atualizar(forcar=True) == 0


def test_limite_de_frequencia(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    b = Busca(cofre, estado, intervalo=3600)
    _nota(cofre, "usuario1/notas/a.md", "A", "abacate")
    assert len(b.buscar("abacate")) == 1
    _nota(cofre, "usuario1/notas/b.md", "B", "abacate")
    assert len(b.buscar("abacate")) == 1  # dentro do intervalo, não varre de novo
    assert b.atualizar(forcar=True) == 1
    assert len(b.buscar("abacate")) == 2


def test_ambiente_arquivado_continua_buscavel(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path, 2)
    _nota(cofre, "usuario2/notas/a.md", "A", "abacate")
    from karu.membros import retirar_pessoa

    retirar_pessoa(cofre, "usuario2")
    assert _caminhos(_busca(cofre, estado), "abacate") == ["usuario2/notas/a.md"]


# ---------------------------------------------------------------------------- o que não entra


def test_fora_do_indice(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/ok.md", "Ok", "uva")
    _nota(cofre, "inbox/captura.md", "Captura", "uva")
    (cofre / "_karu" / "segredo.md").write_text("# S\n\nuva\n", encoding="utf-8")
    _nota(cofre, "usuario1/notas/.oculta/x.md", "X", "uva")
    _nota(cofre, "usuario1/notas/.escondida.md", "X", "uva")
    (cofre / "usuario1/notas/anexo.txt").write_text("uva", encoding="utf-8")
    (cofre / "usuario1/notas/binario.md").write_bytes(b"\xff\xfe uva \x00")
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "x.md").write_text("# Fora\n\nuva\n", encoding="utf-8")
    (cofre / "usuario1/notas/link.md").symlink_to(fora / "x.md")
    (cofre / "usuario1/notas/pasta-link").symlink_to(fora)
    _nota(cofre, "compartilhado/n.md", "Comum", "uva")
    assert set(_caminhos(_busca(cofre, estado), "uva")) == {
        "usuario1/notas/ok.md",
        "compartilhado/n.md",
    }


def test_arquivo_enorme_fica_de_fora(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    (cofre / "usuario1/notas/grande.md").write_text(
        "# G\n\nuva " + "x" * modulo.LIMITE_BYTES, encoding="utf-8"
    )
    _nota(cofre, "usuario1/notas/ok.md", "Ok", "uva")
    assert _caminhos(_busca(cofre, estado), "uva") == ["usuario1/notas/ok.md"]


def test_symlink_trocado_depois_da_indexacao_some(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    nota = _nota(cofre, "usuario1/notas/a.md", "A", "uva")
    b = _busca(cofre, estado)
    assert b.buscar("uva")
    fora = tmp_path / "fora.md"
    fora.write_text("# Fora\n\nuva\n", encoding="utf-8")
    nota.unlink()
    nota.symlink_to(fora)
    assert b.buscar("uva") == []


def test_ambiente_com_symlink_e_recusado_pelo_nucleo(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path, 2)
    fora = tmp_path / "fora"
    (fora / "notas").mkdir(parents=True)
    (fora / "notas" / "x.md").write_text("# X\n\nuva\n", encoding="utf-8")
    import shutil

    shutil.rmtree(cofre / "usuario2")
    (cofre / "usuario2").symlink_to(fora)
    _nota(cofre, "usuario1/notas/ok.md", "Ok", "uva")
    b = _busca(cofre, estado)
    with pytest.raises(ErroMembros):  # o núcleo recusa o cofre inteiro; nada de fora é lido
        b.buscar("uva")
    if b.arquivo.exists():
        con = sqlite3.connect(b.arquivo)
        assert con.execute("SELECT count(*) FROM docs").fetchone() == (0,)
        con.close()


# ---------------------------------------------------------------------------- índice no disco


def test_indice_fica_fora_do_cofre_e_com_permissao(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "A", "uva")
    b = _busca(cofre, estado)
    b.buscar("uva")
    assert b.arquivo.parent == estado
    assert estado not in cofre.parents
    assert (b.arquivo.stat().st_mode & 0o777) == 0o600
    assert (estado.stat().st_mode & 0o777) == 0o700
    assert not any(p.suffix == ".sqlite" for p in cofre.rglob("*"))


def test_um_arquivo_por_cofre(tmp_path: Path, estado: Path) -> None:
    c1, c2 = _cofre(tmp_path / "um"), _cofre(tmp_path / "dois")
    assert modulo.caminho_indice(c1, estado) != modulo.caminho_indice(c2, estado)
    assert modulo.caminho_indice(c1, estado) == modulo.caminho_indice(c1, estado)


def test_estado_padrao(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "x"))
    assert modulo.estado_padrao() == tmp_path / "x" / "karu"
    monkeypatch.delenv("XDG_STATE_HOME")
    assert modulo.estado_padrao() == Path.home() / ".local" / "state" / "karu"


def test_indice_apagado_e_recriado(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "A", "uva")
    b = _busca(cofre, estado)
    assert b.buscar("uva")
    b.arquivo.unlink()
    assert len(b.buscar("uva")) == 1


@pytest.mark.parametrize(
    "conteudo", [b"isto nao e sqlite" * 100, b"", b"SQLite format 3\x00" + b"\x00" * 50]
)
def test_indice_corrompido_e_recriado(tmp_path: Path, estado: Path, conteudo: bytes) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "A", "uva")
    b = _busca(cofre, estado)
    assert b.buscar("uva")
    b.arquivo.write_bytes(conteudo)
    b2 = _busca(cofre, estado)
    assert len(b2.buscar("uva")) == 1
    assert (b2.arquivo.stat().st_mode & 0o777) == 0o600


def test_indice_corrompido_no_meio(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    for i in range(50):
        _nota(cofre, f"usuario1/notas/n{i}.md", f"N{i}", "uva " * 200)
    b = _busca(cofre, estado)
    assert b.buscar("uva")
    dados = bytearray(b.arquivo.read_bytes())
    for i in range(len(dados) // 2, len(dados) // 2 + 4096):
        dados[i] = 0xAB
    b.arquivo.write_bytes(bytes(dados))
    assert len(_busca(cofre, estado).buscar("uva", limite=100)) == 50


def test_indice_de_outra_versao_e_recriado(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "A", "uva")
    b = _busca(cofre, estado)
    b.buscar("uva")
    con = sqlite3.connect(b.arquivo)
    con.execute("UPDATE meta SET valor = '999' WHERE chave = 'versao'")
    con.commit()
    con.close()
    assert len(_busca(cofre, estado).buscar("uva")) == 1


def test_indice_que_virou_symlink_e_substituido(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "A", "uva")
    b = _busca(cofre, estado)
    estado.mkdir(parents=True)
    alvo = tmp_path / "alvo.sqlite"
    alvo.write_bytes(b"nao mexer")
    b.arquivo.symlink_to(alvo)
    assert len(b.buscar("uva")) == 1
    assert alvo.read_bytes() == b"nao mexer"
    assert not b.arquivo.is_symlink()


def test_sem_rede(tmp_path: Path, estado: Path) -> None:
    import socket

    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "A", "uva")
    with pytest.raises(Exception):  # noqa: B017, PT011 - pytest-socket levanta SocketBlockedError
        socket.socket().connect(("127.0.0.1", 9))
    assert _busca(cofre, estado).buscar("uva")  # a busca funciona com a rede bloqueada


# ---------------------------------------------------------------------------- rota


def _cliente(cofre: Path, estado: Path) -> TestClient:
    """Cliente já com sessão (a rota é de dados); o estado é o mesmo das sessões."""
    return cliente_logado(cofre, estado.parent)


def test_rota_devolve_resultados_sem_caminho_absoluto(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre_variado(tmp_path)
    resposta = _cliente(cofre, estado).get("/api/v1/busca", params={"q": "pão"})
    assert resposta.status_code == 200
    dados = resposta.json()["resultados"]
    assert len(dados) == 6
    assert set(dados[0]) == {"caminho", "titulo", "ambiente", "tipo", "trecho", "pontuacao"}
    assert str(tmp_path) not in resposta.text
    assert all(not r["caminho"].startswith("/") for r in dados)


def test_rota_filtros_e_limite(tmp_path: Path, estado: Path) -> None:
    c = _cliente(_cofre_variado(tmp_path), estado)
    r = c.get("/api/v1/busca", params={"q": "pao", "ambiente": "usuario1", "tipo": "area"})
    assert [x["caminho"] for x in r.json()["resultados"]] == ["usuario1/areas/a.md"]
    r = c.get("/api/v1/busca", params={"q": "pao", "pasta": "usuario1/notas"})
    assert [x["caminho"] for x in r.json()["resultados"]] == ["usuario1/notas/n.md"]
    assert len(c.get("/api/v1/busca", params={"q": "pao", "limite": "2"}).json()["resultados"]) == 2


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"q": ""},
        {"q": "   "},
        {"q": "a" * 201},
        {"q": "a", "limite": "0"},
        {"q": "a", "limite": "101"},
        {"q": "a", "limite": "-1"},
        {"q": "a", "limite": "x"},
        {"q": "a", "tipo": "diario"},
        {"q": "a", "pasta": "../x"},
    ],
)
def test_rota_400(tmp_path: Path, estado: Path, params: dict[str, str]) -> None:
    resposta = _cliente(_cofre(tmp_path), estado).get("/api/v1/busca", params=params)
    assert resposta.status_code == 400
    assert str(tmp_path) not in resposta.text


def test_rota_ambiente_inexistente_404(tmp_path: Path, estado: Path) -> None:
    c = _cliente(_cofre(tmp_path), estado)
    for nome in ("nao-existe", "_karu", "inbox", "../x"):
        assert c.get("/api/v1/busca", params={"q": "a", "ambiente": nome}).status_code == 404


def test_rota_q_com_sintaxe_maliciosa(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "A", "uva")
    c = _cliente(cofre, estado)
    for q in ('"', "NEAR(", "uva OR", "*", "uva*)(", "-uva"):
        assert c.get("/api/v1/busca", params={"q": q}).status_code == 200


def test_rota_falha_interna_da_500_generico(
    tmp_path: Path, estado: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def quebrar(*_: object, **__: object) -> list[object]:
        raise OSError(f"falha em {tmp_path}")

    monkeypatch.setattr(Busca, "buscar", quebrar)
    resposta = _cliente(_cofre(tmp_path), estado).get("/api/v1/busca", params={"q": "a"})
    assert resposta.status_code == 500
    assert str(tmp_path) not in resposta.text


def test_cofre_inexistente_levanta_erro_do_nucleo(tmp_path: Path, estado: Path) -> None:
    with pytest.raises(ErroMembros):
        Busca(tmp_path / "nao-existe", estado, intervalo=0).buscar("a")


def test_rota_nao_cria_indice_dentro_do_cofre(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    cliente = _cliente(cofre, estado)  # o login grava as credenciais em _karu
    antes = set(cofre.rglob("*"))
    cliente.get("/api/v1/busca", params={"q": "a"})
    assert set(cofre.rglob("*")) == antes
    assert _sem_arquivos_de_indice(cofre)


# ---------------------------------------------------------------------- R1: estado fora do cofre


def _sem_arquivos_de_indice(cofre: Path) -> bool:
    return not any(p.name.startswith("busca-") for p in cofre.rglob("*"))


def test_estado_dentro_do_cofre_e_recusado_sem_criar_nada(tmp_path: Path) -> None:
    cofre = _cofre(tmp_path)
    antes = set(cofre.rglob("*"))
    for interno in (cofre / "_karu/estado", cofre, cofre / "usuario1" / "x" / "y"):
        with pytest.raises(ErroEstado, match="fora do cofre"):
            Busca(cofre, interno)
    assert set(cofre.rglob("*")) == antes


def test_cofre_dentro_do_estado_e_recusado(tmp_path: Path) -> None:
    cofre = _cofre(tmp_path / "estado")
    with pytest.raises(ErroEstado):
        Busca(cofre, tmp_path / "estado")


def test_estado_por_alias_de_symlink_e_recusado(tmp_path: Path) -> None:
    cofre = _cofre(tmp_path)
    interno = cofre / "_karu/estado"
    interno.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(interno, target_is_directory=True)
    with pytest.raises(ErroEstado):
        Busca(cofre, alias)
    with pytest.raises(ErroEstado):
        Busca(cofre, alias / "mais" / "fundo")
    # cofre acessado por um alias também conta
    alias_cofre = tmp_path / "alias-cofre"
    alias_cofre.symlink_to(cofre, target_is_directory=True)
    with pytest.raises(ErroEstado):
        Busca(alias_cofre, cofre / "_karu/estado")
    assert _sem_arquivos_de_indice(cofre)


def test_estado_padrao_via_xdg_dentro_do_cofre_e_recusado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cofre = _cofre(tmp_path)
    monkeypatch.setenv("XDG_STATE_HOME", str(cofre / "_karu/padrao"))
    with pytest.raises(ErroEstado):
        Busca(cofre)
    assert _sem_arquivos_de_indice(cofre)


def test_estado_fora_do_cofre_continua_valido(tmp_path: Path) -> None:
    cofre = _cofre(tmp_path)
    assert validar_estado(tmp_path / "estado", cofre) == tmp_path / "estado"
    assert validar_estado(tmp_path / "cofre-irmao", cofre)  # prefixo de texto não é pai


def test_estado_que_vira_symlink_para_dentro_do_cofre_depois(tmp_path: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "A", "uva")
    estado = tmp_path / "estado"
    b = Busca(cofre, estado, intervalo=0)
    assert b.buscar("uva")
    interno = cofre / "_karu/estado"
    interno.mkdir()
    for arq in estado.iterdir():
        arq.unlink()
    estado.rmdir()
    estado.symlink_to(interno, target_is_directory=True)
    with pytest.raises(ErroEstado):
        b.buscar("uva")
    assert list(interno.iterdir()) == []


def test_estado_interno_e_recusado_antes_de_montar_o_app(tmp_path: Path) -> None:
    cofre = _cofre(tmp_path)
    with pytest.raises(ErroEstado):
        montar(cofre, cofre / "_karu/estado")
    assert _sem_arquivos_de_indice(cofre)


def test_o_app_guarda_o_indice_na_pasta_de_estado_das_sessoes(tmp_path: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "A", "uva")
    cliente = cliente_logado(cofre, tmp_path)
    assert cliente.get("/api/v1/busca", params={"q": "uva"}).status_code == 200
    nomes = {p.name.split("-")[0] for p in (tmp_path / "estado").iterdir()}
    assert {"busca", "sessoes"} <= nomes
    assert _sem_arquivos_de_indice(cofre)


def test_rota_de_busca_exige_sessao(tmp_path: Path) -> None:
    cofre = _cofre(tmp_path)
    app, _ = montar(cofre, tmp_path / "estado")
    anonimo = novo_cliente(app)
    for url in (
        "/api/v1/busca",
        "/api/v1/busca?q=uva",
        "/api/v1/busca/?q=uva",
        "/api/v1/busca?q=uva&ambiente=nao-existe",
        "/api/v1/busca?q=" + "a" * 500,
    ):
        resposta = anonimo.get(url)
        assert resposta.status_code == 401, url
        assert "resultados" not in resposta.text
    assert not (tmp_path / "estado").exists() or not any(
        p.name.startswith("busca-") for p in (tmp_path / "estado").iterdir()
    )


def test_servidor_completo_busca_so_com_sessao(tmp_path: Path) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "A", "uva")
    portal = _portal(tmp_path)
    app = app_servidor(cofre, portal)
    anonimo = novo_cliente(app)
    assert anonimo.get("/api/v1/busca?q=uva").status_code == 401
    from tests.ajuda import definir_senha

    logado = novo_cliente(app)
    definir_senha(logado, cofre, "usuario1")
    assert len(logado.get("/api/v1/busca?q=uva").json()["resultados"]) == 1


def _portal(raiz: Path) -> Path:
    portal = raiz / "portal"
    portal.mkdir()
    (portal / "index.html").write_text("<!doctype html>", encoding="utf-8")
    return portal


def test_cli_recusa_estado_interno_sem_criar_nada(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from karu import cli

    cofre = _cofre(tmp_path)
    antes = set(cofre.rglob("*"))
    argv = ["servir", "--cofre", str(cofre), "--portal", str(_portal(tmp_path))]
    assert cli.principal([*argv, "--estado", str(cofre / "_karu/estado")]) == 2
    assert "fora do cofre" in capsys.readouterr().err
    assert set(cofre.rglob("*")) == antes


def test_cli_recusa_padrao_via_xdg_interno(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from karu import cli

    cofre = _cofre(tmp_path)
    monkeypatch.setenv("XDG_STATE_HOME", str(cofre / "_karu/padrao"))
    argv = ["servir", "--cofre", str(cofre), "--portal", str(_portal(tmp_path))]
    assert cli.principal(argv) == 2
    assert "fora do cofre" in capsys.readouterr().err
    assert _sem_arquivos_de_indice(cofre)


def test_indice_recriado_entre_atualizar_e_consultar_nao_responde_vazio(
    tmp_path: Path, estado: Path
) -> None:
    cofre = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "A", "uva")
    b = Busca(cofre, estado, intervalo=3600)
    assert b.buscar("uva")  # varredura feita; as próximas consultas não varrem (intervalo)
    b.arquivo.unlink()  # some depois da atualização
    assert len(b.buscar("uva")) == 1
    b.arquivo.write_bytes(b"lixo" * 50)
    assert len(b.buscar("uva")) == 1


def test_estado_padrao_so_resolve_o_caminho(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "fora"))
    assert estado_padrao() == tmp_path / "fora" / "karu"
    assert issubclass(ErroEstado, ValueError)


# ---------------------------------------------------------------------------- recentes


def _ficha(cofre: Path, rel: str, titulo: str, criado: str | None, origem: str | None) -> None:
    destino = cofre / rel
    destino.parent.mkdir(parents=True, exist_ok=True)
    linhas = ["---", "tipo: fonte", "ambiente: compartilhado", "autor: ia"]
    if criado is not None:
        linhas.append(f"criado: {criado}")
    if origem is not None:
        linhas.append(f"origem: {origem}")
    linhas += ["---", "", f"# {titulo}", "", "Ficha."]
    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def test_recentes_ordena_pela_data_de_criacao_e_nao_pelo_nome(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _ficha(cofre, "fontes/20261116-antiga.md", "Antiga", "2026-11-16T18:58", "telegram")
    _ficha(cofre, "fontes/Zeta de hoje.md", "Zeta de hoje", "2026-12-14T13:39", "telegram")
    _ficha(cofre, "fontes/Alfa do meio.md", "Alfa do meio", "2026-12-01T09:00", "web")
    b = _busca(cofre, estado)
    achados = b.recentes(tipo="fonte")
    assert [r.titulo for r in achados] == ["Zeta de hoje", "Alfa do meio", "Antiga"]
    assert achados[0].criado == "2026-12-14T13:39"
    assert achados[0].origem == "telegram"
    assert achados[0].ambiente == "fontes"


def test_recentes_sem_data_vai_para_o_fim_e_aceita_so_a_data(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _ficha(cofre, "fontes/Sem data.md", "Sem data", None, None)
    _ficha(cofre, "fontes/Só dia.md", "Só dia", "2026-12-02", "web")
    _ficha(cofre, "fontes/Texto.md", "Texto torto", "'ontem de manhã'", "web")
    achados = _busca(cofre, estado).recentes(tipo="fonte")
    assert achados[0].titulo == "Só dia"
    assert achados[0].criado == "2026-12-02"
    assert {r.titulo for r in achados[1:]} == {"Sem data", "Texto torto"}
    assert all(r.criado is None for r in achados[1:])


def test_recentes_filtra_por_origem_desde_pasta_e_ambiente(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _ficha(cofre, "fontes/a.md", "A", "2026-12-14T13:39", "Telegram")
    _ficha(cofre, "fontes/b.md", "B", "2026-12-10T08:00", "telegram")
    _ficha(cofre, "fontes/c.md", "C", "2026-12-14T09:00", "web")
    _nota(cofre, "usuario1/notas/n.md", "Nota", "texto")
    b = _busca(cofre, estado)
    assert [r.titulo for r in b.recentes(origem="telegram")] == ["A", "B"]
    assert [r.titulo for r in b.recentes(origem="telegram", desde="2026-12-14")] == ["A"]
    assert [r.titulo for r in b.recentes(desde="2026-12-14", tipo="fonte")] == ["A", "C"]
    assert [r.titulo for r in b.recentes(pasta="fontes")] == ["A", "C", "B"]
    assert [r.caminho for r in b.recentes(ambiente="usuario1")] == ["usuario1/notas/n.md"]
    assert len(b.recentes(limite=2)) == 2


def test_recentes_deixa_as_tarefas_de_fora_a_menos_que_peca(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _ficha(cofre, "fontes/a.md", "A", "2026-12-14T13:39", "telegram")
    b = _busca(cofre, estado)
    assert all(r.tipo != "tarefas_avulsas" for r in b.recentes())
    assert {r.tipo for r in b.recentes(tipo="tarefas_avulsas")} == {"tarefas_avulsas"}


def test_recentes_recusa_pedido_invalido(tmp_path: Path, estado: Path) -> None:
    b = _busca(_cofre(tmp_path), estado)
    for pedido in (
        {"limite": 0},
        {"limite": 101},
        {"tipo": "outro"},
        {"desde": "ontem"},
        {"desde": "2026-13-45"},
        {"pasta": "../fora"},
    ):
        with pytest.raises(ErroBusca):
            b.recentes(**pedido)  # type: ignore[arg-type]


def test_busca_acha_ficha_pela_origem_e_pela_data(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _ficha(cofre, "fontes/relatorio.md", "Relatório", "2026-12-14T13:39", "telegram")
    b = _busca(cofre, estado)
    assert _caminhos(b, "telegram") == ["fontes/relatorio.md"]
    assert _caminhos(b, "2026-12-14") == ["fontes/relatorio.md"]
    assert _caminhos(b, "telegram 2026-12-14") == ["fontes/relatorio.md"]
    assert _caminhos(b, "telegram 2026-12-15") == []


def test_indice_antigo_e_recriado_com_criado_e_origem(tmp_path: Path, estado: Path) -> None:
    cofre = _cofre(tmp_path)
    _ficha(cofre, "fontes/a.md", "A", "2026-12-14T13:39", "telegram")
    b = _busca(cofre, estado)
    b.atualizar(forcar=True)
    con = sqlite3.connect(b.arquivo)
    con.execute("UPDATE meta SET valor = '1' WHERE chave = 'versao'")
    con.commit()
    con.close()
    achados = _busca(cofre, estado).recentes(tipo="fonte")
    assert [(r.titulo, r.criado, r.origem) for r in achados] == [
        ("A", "2026-12-14T13:39", "telegram")
    ]


def test_rota_recentes_lista_as_fichas_do_mais_novo_ao_mais_antigo(
    tmp_path: Path, estado: Path
) -> None:
    cofre = _cofre(tmp_path)
    _ficha(cofre, "fontes/Antiga.md", "Antiga", "2026-11-16T18:58", "telegram")
    _ficha(cofre, "fontes/Nova.md", "Nova", "2026-12-14T13:39", "telegram")
    c = _cliente(cofre, estado)
    resposta = c.get("/api/v1/recentes", params={"tipo": "fonte"})
    assert resposta.status_code == 200
    dados = resposta.json()["resultados"]
    assert [r["titulo"] for r in dados] == ["Nova", "Antiga"]
    assert set(dados[0]) == {"caminho", "titulo", "ambiente", "tipo", "criado", "origem"}
    assert dados[0]["criado"] == "2026-12-14T13:39"
    assert str(tmp_path) not in resposta.text
    filtrado = c.get("/api/v1/recentes", params={"tipo": "fonte", "desde": "2026-12-01"})
    assert [r["titulo"] for r in filtrado.json()["resultados"]] == ["Nova"]


@pytest.mark.parametrize(
    "params",
    [
        {"limite": "0"},
        {"limite": "101"},
        {"limite": "x"},
        {"tipo": "diario"},
        {"desde": "ontem"},
        {"pasta": "../x"},
    ],
)
def test_rota_recentes_400(tmp_path: Path, estado: Path, params: dict[str, str]) -> None:
    resposta = _cliente(_cofre(tmp_path), estado).get("/api/v1/recentes", params=params)
    assert resposta.status_code == 400
    assert str(tmp_path) not in resposta.text


def test_rota_recentes_ambiente_inexistente_404(tmp_path: Path, estado: Path) -> None:
    c = _cliente(_cofre(tmp_path), estado)
    for nome in ("nao-existe", "_karu", "inbox"):
        assert c.get("/api/v1/recentes", params={"ambiente": nome}).status_code == 404


def test_rota_recentes_exige_sessao(tmp_path: Path) -> None:
    cofre = _cofre(tmp_path)
    _ficha(cofre, "fontes/Segredo.md", "Segredo", "2026-12-14T13:39", "telegram")
    app, _ = montar(cofre, tmp_path / "estado")
    anonimo = novo_cliente(app)
    for url in ("/api/v1/recentes", "/api/v1/recentes?tipo=fonte", "/api/v1/recentes/"):
        resposta = anonimo.get(url)
        assert resposta.status_code == 401, url
        assert "Segredo" not in resposta.text
