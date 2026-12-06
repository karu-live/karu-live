"""Testes da API de leitura do cofre (sem rede, via TestClient)."""

from __future__ import annotations

from pathlib import Path

import pytest

from karu.membros import ErroMembros, Pessoa, criar_configuracao
from tests.ajuda import cliente_logado


def _criar_cofre_pessoas(raiz: Path, quantidade: int) -> Path:
    cofre = raiz / "cofre"
    pessoas = [
        Pessoa(id=f"usuario{i}", ambiente=f"usuario{i}", nome=f"Usuario {i}")
        for i in range(1, quantidade + 1)
    ]
    criar_configuracao(cofre, pessoas)
    return cofre


def _escrever_nota(destino: Path, conteudo: bytes | str) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(conteudo, bytes):
        destino.write_bytes(conteudo)
    else:
        destino.write_text(conteudo, encoding="utf-8")


def test_arvore_um_ambiente_e_titulos(tmp_path: Path) -> None:
    cofre = _criar_cofre_pessoas(tmp_path, 1)
    _escrever_nota(
        cofre / "usuario1" / "notas" / "primeira.md",
        "---\ntipo: nota\nambiente: usuario1\nautor: usuario1\ncriado: 2026-11-17T10:00\n"
        "origem: portal\n---\n\n# Título da Primeira Nota\n\nTexto.\n",
    )
    _escrever_nota(
        cofre / "usuario1" / "notas" / "sub" / "sem-h1.md",
        "---\ntipo: nota\nambiente: usuario1\nautor: usuario1\ncriado: 2026-11-17T10:05\n"
        "origem: portal\n---\n\nApenas um parágrafo sem título.\n",
    )
    _escrever_nota(
        cofre / "compartilhado" / "acordo.md",
        "# Acordo do Compartilhado\n",
    )
    # Arquivo não-md e pasta ignorada fora de ambiente não entram na árvore
    _escrever_nota(cofre / "usuario1" / "notas" / "anexo.txt", "ignorar")
    _escrever_nota(cofre / "inbox" / "captura.md", "# Fora de ambiente")

    cliente = cliente_logado(cofre, tmp_path)
    resposta = cliente.get("/api/v1/cofre/arvore")
    assert resposta.status_code == 200
    dados = resposta.json()

    nomes_ambientes = [amb["nome"] for amb in dados["ambientes"]]
    assert nomes_ambientes == ["usuario1", "compartilhado"]

    amb_u1 = dados["ambientes"][0]
    assert amb_u1["estado"] == "pessoa"
    assert amb_u1["pessoa"] == {"id": "usuario1", "ambiente": "usuario1", "nome": "Usuario 1"}
    pasta_notas = next(p for p in amb_u1["pastas"] if p["nome"] == "notas")
    assert pasta_notas["notas"] == [
        {"titulo": "Título da Primeira Nota", "caminho": "usuario1/notas/primeira.md"}
    ]
    assert pasta_notas["pastas"] == [
        {
            "nome": "sub",
            "caminho": "usuario1/notas/sub",
            "pastas": [],
            "notas": [{"titulo": "sem-h1", "caminho": "usuario1/notas/sub/sem-h1.md"}],
        }
    ]

    amb_comp = dados["ambientes"][1]
    assert amb_comp["estado"] == "compartilhado"
    assert amb_comp["notas"] == [
        {"titulo": "Acordo do Compartilhado", "caminho": "compartilhado/acordo.md"}
    ]


def test_arvore_seis_ambientes(tmp_path: Path) -> None:
    cofre = _criar_cofre_pessoas(tmp_path, 5)  # 5 pessoas + compartilhado = 6 ambientes
    for i in range(1, 6):
        _escrever_nota(
            cofre / f"usuario{i}" / "notas" / "ola.md",
            f"# Nota do Usuario {i}\n",
        )
    _escrever_nota(cofre / "compartilhado" / "geral.md", "# Geral\n")

    cliente = cliente_logado(cofre, tmp_path)
    resposta = cliente.get("/api/v1/cofre/arvore")
    assert resposta.status_code == 200
    ambientes = resposta.json()["ambientes"]
    assert len(ambientes) == 6
    assert [a["nome"] for a in ambientes] == [
        "usuario1",
        "usuario2",
        "usuario3",
        "usuario4",
        "usuario5",
        "compartilhado",
    ]


def test_ler_nota_com_acentos_e_crlf(tmp_path: Path) -> None:
    cofre = _criar_cofre_pessoas(tmp_path, 1)
    conteudo_crlf = (
        "---\r\n"
        "tipo: nota\r\n"
        "ambiente: usuario1\r\n"
        "autor: usuario1\r\n"
        "criado: 2026-11-17T21:00\r\n"
        "origem: portal\r\n"
        "---\r\n"
        "\r\n"
        "# Coração, Ação e Café\r\n"
        "\r\n"
        "Linha com acentuação: é, ç, ã, õ, ü.\r\n"
    ).encode()
    _escrever_nota(cofre / "usuario1" / "notas" / "cafe.md", conteudo_crlf)

    cliente = cliente_logado(cofre, tmp_path)
    resposta = cliente.get("/api/v1/cofre/nota", params={"caminho": "usuario1/notas/cafe.md"})
    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["caminho"] == "usuario1/notas/cafe.md"
    assert dados["frontmatter"] == {
        "tipo": "nota",
        "ambiente": "usuario1",
        "autor": "usuario1",
        "criado": "2026-11-17T21:00",
        "origem": "portal",
    }
    assert "\r" not in dados["corpo"]
    assert "# Coração, Ação e Café" in dados["corpo"]
    assert "Linha com acentuação: é, ç, ã, õ, ü." in dados["corpo"]


@pytest.mark.parametrize(
    "caminho_invalido",
    [
        "",
        "usuario1",
        "usuario1/../_karu/karu.yaml",
        "../fora.md",
        "usuario1/notas/../../segredo.md",
        "usuario1/./notas/a.md",
        "/etc/passwd",
        "/usuario1/notas/a.md",
        "C:\\usuario1\\notas\\a.md",
        "C:/usuario1/notas/a.md",
        "usuario1\\notas\\a.md",
        "usuario1//notas/a.md",
        "usuario1/notas/a.md\x00.md",
        "_karu/karu.yaml",
        "_karu/nota.md",
        "inbox/captura.md",
        "fontes/artigo.md",
        "desconhecido/notas/a.md",
        "usuario1/notas/foto.png",
        "usuario1/notas/texto.txt",
        "usuario1/notas/.md",
    ],
)
def test_recusa_caminhos_invalidos_sem_vazar_disco(tmp_path: Path, caminho_invalido: str) -> None:
    cofre = _criar_cofre_pessoas(tmp_path, 1)
    _escrever_nota(cofre / "inbox" / "captura.md", "# Captura")
    _escrever_nota(cofre / "usuario1" / "notas" / "texto.txt", "nao eh md")

    cliente = cliente_logado(cofre, tmp_path)
    resposta = cliente.get("/api/v1/cofre/nota", params={"caminho": caminho_invalido})
    assert resposta.status_code in (400, 404)
    corpo_texto = resposta.text
    assert str(tmp_path) not in corpo_texto
    assert str(cofre) not in corpo_texto


def test_recusa_symlink_para_arquivo_existente_fora_do_cofre(tmp_path: Path) -> None:
    cofre = _criar_cofre_pessoas(tmp_path, 1)
    segredo_externo = tmp_path / "segredo-externo.md"
    segredo_externo.write_text("# Segredo fora do cofre\n", encoding="utf-8")

    pasta_externa = tmp_path / "pasta-externa"
    pasta_externa.mkdir()
    (pasta_externa / "vazada.md").write_text("# Pasta externa\n", encoding="utf-8")

    (cofre / "usuario1" / "notas" / "atalho.md").symlink_to(segredo_externo)
    (cofre / "usuario1" / "pasta-link").symlink_to(pasta_externa)

    cliente = cliente_logado(cofre, tmp_path)

    # Symlink não aparece na árvore
    arvore = cliente.get("/api/v1/cofre/arvore")
    assert arvore.status_code == 200
    assert "atalho" not in arvore.text
    assert "pasta-link" not in arvore.text

    # Symlink de arquivo e symlink de pasta são recusados sem vazar o caminho do disco
    for alvo in ("usuario1/notas/atalho.md", "usuario1/pasta-link/vazada.md"):
        resp = cliente.get("/api/v1/cofre/nota", params={"caminho": alvo})
        assert resp.status_code in (400, 404)
        assert str(tmp_path) not in resp.text
        assert "Segredo fora do cofre" not in resp.text
        assert "Pasta externa" not in resp.text


def test_nota_inexistente_e_erro_de_cofre_nao_vazam_disco(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cofre = _criar_cofre_pessoas(tmp_path, 1)
    cliente = cliente_logado(cofre, tmp_path)

    resp_404 = cliente.get("/api/v1/cofre/nota", params={"caminho": "usuario1/notas/falta.md"})
    assert resp_404.status_code == 404
    assert str(tmp_path) not in resp_404.text

    def falha(_: Path) -> None:
        raise ErroMembros(f"falha em {tmp_path}")

    monkeypatch.setattr("karu.api.cofre._ler_arvore", falha)
    resp_arvore = cliente.get("/api/v1/cofre/arvore")
    assert resp_arvore.status_code == 500
    assert str(tmp_path) not in resp_arvore.text


def test_sem_cors_aberto_e_sem_escrita_na_arvore(tmp_path: Path) -> None:
    cofre = _criar_cofre_pessoas(tmp_path, 1)
    cliente = cliente_logado(cofre, tmp_path)

    resp = cliente.get(
        "/api/v1/cofre/arvore",
        headers={"Origin": "https://externo.example"},
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") != "*"
    assert "access-control-allow-origin" not in resp.headers

    for metodo in ("patch", "delete"):
        assert getattr(cliente, metodo)("/api/v1/cofre/nota").status_code == 405
    for metodo in ("post", "put", "patch", "delete"):
        r_arvore = getattr(cliente, metodo)("/api/v1/cofre/arvore")
        assert r_arvore.status_code == 405
