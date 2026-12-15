"""Ativar e desativar projeto ou área: cabeçalho, recibo, desfazer e árvore da lateral."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from karu.arquivamento import fora_do_a_fazer, marcar_status
from tests.ajuda import BASE, definir_senha, montar, novo_cliente
from tests.test_escrita import montar_cofre, recibos

ROTA = "/api/v1/cofre/nota/status"
PROJETO = "usuario1/projetos/Reforma.md"
CORPO = "# Reforma\n\n## Nas minhas palavras\nTexto meu.\n\n- [ ] Comprar tinta\n"


def projeto(status: str | None) -> bytes:
    marca = f"status: {status}\n" if status is not None else ""
    return f"---\ntipo: projeto\nambiente: usuario1\n{marca}tags: [casa]\n---\n{CORPO}".encode()


@pytest.fixture
def ambiente(tmp_path: Path) -> tuple[Path, TestClient]:
    cofre = montar_cofre(tmp_path)
    (cofre / "usuario1/projetos").mkdir(parents=True, exist_ok=True)
    (cofre / PROJETO).write_bytes(projeto("ativo"))
    app, _ = montar(cofre, tmp_path / "estado")
    cliente = novo_cliente(app)
    definir_senha(cliente, cofre, "usuario2")
    return cofre, cliente


def pedido(cliente: TestClient, status: str, caminho: str = PROJETO) -> dict[str, str]:
    nota = cliente.get("/api/v1/cofre/nota", params={"caminho": caminho}).json()
    return {"caminho": caminho, "versao": nota["versao"], "status": status}


def test_marcar_status_troca_so_a_linha_e_preserva_o_resto() -> None:
    antes = projeto("ativo")
    assert marcar_status(antes, "inativo") == projeto("inativo")
    assert marcar_status(projeto("inativo"), "ativo") == antes


@pytest.mark.parametrize("quebra", [b"\n", b"\r\n"])
def test_marcar_status_sem_campo_ou_sem_cabecalho(quebra: bytes) -> None:
    sem_campo = quebra.join([b"---", b"tipo: projeto", b"---", b"# P"])
    assert marcar_status(sem_campo, "inativo") == quebra.join(
        [b"---", b"status: inativo", b"tipo: projeto", b"---", b"# P"]
    )
    assert marcar_status(b"# P\n", "inativo") == b"---\nstatus: inativo\n---\n\n# P\n"


def test_marcar_status_recusa_valor_fora_da_lista() -> None:
    with pytest.raises(ValueError, match="inválido"):
        marcar_status(projeto("ativo"), "arquivado")


@pytest.mark.parametrize(
    ("status", "fora"),
    [
        ("inativo", True),
        ("Inativo", True),
        ("arquivado", True),
        ("Concluído", True),
        ("ativo", False),
        (None, False),
        ("", False),
    ],
)
def test_quais_status_saem_do_a_fazer(status: str | None, fora: bool) -> None:
    assert fora_do_a_fazer(status) is fora


def test_desativar_e_reativar_com_recibo_e_autoria(ambiente: tuple[Path, TestClient]) -> None:
    cofre, cliente = ambiente
    r = cliente.post(ROTA, json=pedido(cliente, "inativo"))
    assert r.status_code == 200, r.text
    assert r.json()["alterou"] is True
    assert (cofre / PROJETO).read_bytes() == projeto("inativo")
    evento = recibos(cofre)[-1]
    assert (evento["quem"], evento["como"], evento["tipo"]) == (
        "usuario2",
        "humano",
        "definir_status",
    )
    nota = cliente.get("/api/v1/cofre/nota", params={"caminho": PROJETO}).json()
    assert nota["frontmatter"]["status"] == "inativo"
    r = cliente.post(ROTA, json=pedido(cliente, "ativo"))
    assert r.status_code == 200, r.text
    assert (cofre / PROJETO).read_bytes() == projeto("ativo")


def test_repetir_o_mesmo_estado_nao_grava_recibo(ambiente: tuple[Path, TestClient]) -> None:
    cofre, cliente = ambiente
    antes = len(recibos(cofre))
    r = cliente.post(ROTA, json=pedido(cliente, "ativo"))
    assert r.status_code == 200
    assert r.json()["alterou"] is False
    assert len(recibos(cofre)) == antes


def test_desfazer_volta_ao_estado_anterior(ambiente: tuple[Path, TestClient]) -> None:
    cofre, cliente = ambiente
    recibo = cliente.post(ROTA, json=pedido(cliente, "inativo")).json()["recibo"]
    r = cliente.post("/api/v1/escrita/desfazer", json={"recibo": recibo})
    assert r.status_code == 200, r.text
    assert (cofre / PROJETO).read_bytes() == projeto("ativo")


def test_area_tambem_pode_ser_desativada(ambiente: tuple[Path, TestClient]) -> None:
    cofre, cliente = ambiente
    (cofre / "usuario1/areas").mkdir(exist_ok=True)
    (cofre / "usuario1/areas/Saude.md").write_bytes(b"---\nstatus: ativo\n---\n# Saude\n")
    r = cliente.post(ROTA, json=pedido(cliente, "inativo", "usuario1/areas/Saude.md"))
    assert r.status_code == 200, r.text
    assert b"status: inativo" in (cofre / "usuario1/areas/Saude.md").read_bytes()


@pytest.mark.parametrize(
    "caminho",
    ["usuario1/notas/Receita.md", "usuario1/projetos.md", "inbox/x.md", "_karu/x.md"],
)
def test_so_projeto_e_area_mudam_de_estado(ambiente: tuple[Path, TestClient], caminho: str) -> None:
    _cofre, cliente = ambiente
    r = cliente.post(ROTA, json={"caminho": caminho, "versao": "a" * 64, "status": "inativo"})
    assert r.status_code in (400, 403, 404)


def test_versao_desatualizada_status_invalido_e_csrf(
    ambiente: tuple[Path, TestClient],
) -> None:
    cofre, cliente = ambiente
    corpo = pedido(cliente, "inativo")
    assert cliente.post(ROTA, json={**corpo, "versao": "0" * 64}).status_code == 409
    assert cliente.post(ROTA, json={**corpo, "status": "arquivado"}).status_code == 422
    assert cliente.post(ROTA, json={**corpo, "autor": "usuario1"}).status_code == 422
    sem_origin = TestClient(cliente.app, base_url=BASE, cookies=cliente.cookies)
    assert sem_origin.post(ROTA, json=corpo).status_code == 403
    assert novo_cliente(cliente.app).post(ROTA, json=corpo).status_code == 401
    assert (cofre / PROJETO).read_bytes() == projeto("ativo")


def test_arvore_marca_inativo_e_manda_para_o_fim(ambiente: tuple[Path, TestClient]) -> None:
    cofre, cliente = ambiente
    pasta = cofre / "usuario1/projetos"
    (pasta / "Antigo.md").write_bytes(projeto("inativo"))
    (pasta / "Zeta.md").write_bytes(projeto("ativo"))
    (pasta / "Sem-status.md").write_bytes(projeto(None))
    (cofre / "usuario1/notas").mkdir(exist_ok=True)
    (cofre / "usuario1/notas/Comum.md").write_bytes(projeto("inativo"))
    arvore = cliente.get("/api/v1/cofre/arvore").json()
    usuario1 = next(a for a in arvore["ambientes"] if a["nome"] == "usuario1")
    projetos = next(p for p in usuario1["pastas"] if p["nome"] == "projetos")
    assert [(n["caminho"].split("/")[-1], n.get("inativo", False)) for n in projetos["notas"]] == [
        ("Reforma.md", False),
        ("Sem-status.md", False),
        ("Zeta.md", False),
        ("Antigo.md", True),
    ]
    notas = next(p for p in usuario1["pastas"] if p["nome"] == "notas")
    assert all("inativo" not in n for n in notas["notas"])  # só projetos e áreas contam
