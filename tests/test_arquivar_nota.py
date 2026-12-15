"""Arquivo da nota: fluxo humano da v1 em cofre temporário, nunca no acervo real."""

import hashlib
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from karu.arquivamento import marcar_arquivamento
from karu.escrita import Escritor
from karu.membros import Pessoa, nome_arquivo_tarefas
from karu.nucleo.arquivos import PublicacaoIncompleta, gravar
from karu.nucleo.cofre import Cofre
from tests.ajuda import BASE, definir_senha, montar, novo_cliente
from tests.test_escrita import CORPO, FRONT, montar_cofre, recibos

ROTA = "/api/v1/cofre/nota/arquivar"
CAMINHO = "usuario1/notas/Receita.md"


@pytest.fixture
def ambiente(tmp_path: Path) -> tuple[Path, TestClient]:
    cofre = montar_cofre(tmp_path)
    (cofre / CAMINHO).write_bytes((FRONT + CORPO).encode())
    app, _ = montar(cofre, tmp_path / "estado")
    cliente = novo_cliente(app)
    definir_senha(cliente, cofre, "usuario2")
    return cofre, cliente


def pedido(cliente: TestClient, caminho: str = CAMINHO, **extras: str) -> dict[str, str]:
    nota = cliente.get("/api/v1/cofre/nota", params={"caminho": caminho}).json()
    return {"caminho": caminho, "versao": nota["versao"], **extras}


@pytest.mark.parametrize("quebra", [b"\n", b"\r\n"])
def test_move_com_marcas_corpo_intacto_sessao_e_saida_dos_indices(
    ambiente: tuple[Path, TestClient], quebra: bytes
) -> None:
    cofre, cliente = ambiente
    origem = cofre / CAMINHO
    antes = (FRONT + CORPO).encode().replace(b"\n", quebra)
    origem.write_bytes(antes)
    assert cliente.get("/api/v1/busca", params={"q": "Receita"}).status_code == 200
    r = cliente.post(ROTA, json=pedido(cliente))
    assert r.status_code == 200, r.text
    assert not origem.exists()
    destino = cofre / "arquivo/usuario1/notas-arquivadas/Receita.md"
    depois = destino.read_bytes()
    assert (quebra + b"---" + quebra).join(depois.split(quebra + b"---" + quebra)[1:]) == (
        quebra + b"---" + quebra
    ).join(antes.split(quebra + b"---" + quebra)[1:])
    assert b"status: arquivado" in depois
    assert b"arquivado_por: usuario2" in depois
    evento = recibos(cofre)[-1]
    assert (evento["quem"], evento["como"], evento["tipo"]) == (
        "usuario2",
        "humano",
        "arquivar_nota",
    )
    assert evento["hash_antes"] == hashlib.sha256(antes).hexdigest()
    assert CAMINHO not in cliente.get("/api/v1/cofre/arvore").text
    assert CAMINHO not in cliente.get("/api/v1/busca", params={"q": "Receita"}).text
    assert not list((cofre / "inbox").glob("_propostas/*"))


def test_colisao_preserva_historico(ambiente: tuple[Path, TestClient]) -> None:
    cofre, cliente = ambiente
    pasta = cofre / "arquivo/usuario1/notas-arquivadas"
    pasta.mkdir(parents=True)
    (pasta / "Receita.md").write_bytes(b"historico")
    r = cliente.post(ROTA, json=pedido(cliente))
    assert r.status_code == 200
    assert (pasta / "Receita.md").read_bytes() == b"historico"
    assert r.json()["caminho_arquivado"] != "arquivo/usuario1/notas-arquivadas/Receita.md"


def test_versao_autoria_e_csrf(ambiente: tuple[Path, TestClient]) -> None:
    cofre, cliente = ambiente
    corpo = pedido(cliente)
    assert cliente.post(ROTA, json={**corpo, "autor": "usuario1"}).status_code == 422
    assert cliente.post(ROTA, json={**corpo, "versao": "0" * 64}).status_code == 409
    sem_origin = TestClient(cliente.app, base_url=BASE, cookies=cliente.cookies)
    assert sem_origin.post(ROTA, json=corpo).status_code == 403
    sem_sessao = novo_cliente(cliente.app)
    assert sem_sessao.post(ROTA, json=corpo).status_code == 401
    assert (cofre / CAMINHO).exists()


@pytest.mark.parametrize(
    "caminho",
    [
        "../fora.md",
        "/tmp/fora.md",
        "usuario1/../fora.md",
        "usuario1/notas/../../fora.md",
        "_sistema/nota.md",
        "_karu/membros.md",
        "fontes/nota.md",
        "inbox/nota.md",
        "arquivo/usuario1/notas-arquivadas/Receita.md",
    ],
)
def test_caminhos_protegidos(ambiente: tuple[Path, TestClient], caminho: str) -> None:
    cofre, cliente = ambiente
    r = cliente.post(ROTA, json={"caminho": caminho, "versao": "a" * 64})
    assert r.status_code in (400, 403, 404)
    assert (cofre / CAMINHO).exists()


@pytest.mark.parametrize("amb", ["usuario1", "compartilhado"])
def test_arquivos_vitais(ambiente: tuple[Path, TestClient], amb: str) -> None:
    cofre, cliente = ambiente
    caminho = f"{amb}/{nome_arquivo_tarefas(amb)}"
    assert cliente.post(ROTA, json=pedido(cliente, caminho)).status_code == 400
    assert (cofre / caminho).exists()


@pytest.mark.parametrize("onde", ["origem", "destino"])
def test_symlink_nao_escapa(ambiente: tuple[Path, TestClient], tmp_path: Path, onde: str) -> None:
    cofre, cliente = ambiente
    corpo = pedido(cliente)
    externo = tmp_path / "externo"
    externo.mkdir()
    arquivo = externo / "Receita.md"
    arquivo.write_bytes(b"fora")
    if onde == "origem":
        (cofre / CAMINHO).unlink()
        (cofre / CAMINHO).symlink_to(arquivo)
    else:
        (cofre / "arquivo").symlink_to(externo, target_is_directory=True)
    assert cliente.post(ROTA, json=corpo).status_code == 400
    assert arquivo.read_bytes() == b"fora"
    assert sorted(p.name for p in externo.iterdir()) == ["Receita.md"]


def test_falha_recibo_restaura_origem(ambiente: tuple[Path, TestClient]) -> None:
    cofre, cliente = ambiente
    antes = (cofre / CAMINHO).read_bytes()
    with patch.object(Cofre, "_registrar", side_effect=OSError("falha")):
        assert cliente.post(ROTA, json=pedido(cliente)).status_code == 500
    assert (cofre / CAMINHO).read_bytes() == antes
    assert not list((cofre / "arquivo").rglob("*.md"))


def test_ambiente_arquivado_recusado(ambiente: tuple[Path, TestClient], tmp_path: Path) -> None:
    cofre, _ = ambiente
    (cofre / "antigo/notas").mkdir(parents=True)
    (cofre / "antigo/notas/n.md").write_bytes(b"velha")
    escritor = Escritor(cofre, tmp_path / "estado")
    with pytest.raises(ValueError, match="arquivado"):
        escritor.arquivar(
            Pessoa("usuario2", "usuario2", "Usuario 2"), "antigo/notas/n.md", "a" * 64
        )


@pytest.mark.parametrize("quebra", [b"\n", b"\r\n"])
@pytest.mark.parametrize("metadados", [[], [b"status: ativo", b"arquivado_por: usuario1"]])
def test_frente_vazia_ou_com_marcas_antigas(quebra: bytes, metadados: list[bytes]) -> None:
    corpo = quebra + b"## Nas minhas palavras" + quebra + b"Texto."
    antes = quebra.join([b"---", *metadados, b"---", corpo])
    depois = marcar_arquivamento(antes, "2026-11-25T10:00", "usuario2")
    assert depois == quebra.join(
        [
            b"---",
            b"status: arquivado",
            b"arquivado_em: 2026-11-25T10:00",
            b"arquivado_por: usuario2",
            b"---",
            corpo,
        ]
    )


@pytest.mark.parametrize("publicacao", ["destino", "origem"])
def test_falha_apos_publicar_reverte_movimento(
    ambiente: tuple[Path, TestClient], publicacao: str
) -> None:
    cofre, cliente = ambiente
    origem = cofre / CAMINHO
    antes = origem.read_bytes()
    corpo = pedido(cliente)

    def falhar(fd: int, nome: str, dados: bytes | None, esperado: bytes | None) -> None:
        gravar(fd, nome, dados, esperado)
        if nome == origem.name and (
            (publicacao == "destino" and esperado is None and dados != antes)
            or (publicacao == "origem" and dados is None and esperado == antes)
        ):
            raise PublicacaoIncompleta("falha após publicação")

    with patch("karu.nucleo.cofre.gravar", side_effect=falhar):
        assert cliente.post(ROTA, json=corpo).status_code == 500
    assert origem.read_bytes() == antes
    assert not list((cofre / "arquivo").rglob("*.md"))


@pytest.mark.parametrize("pasta", ["projetos", "areas"])
def test_projeto_e_area_arquivados_vao_para_a_pasta_do_mesmo_tipo(
    ambiente: tuple[Path, TestClient], pasta: str
) -> None:
    cofre, cliente = ambiente
    caminho = f"usuario1/{pasta}/Item.md"
    (cofre / f"usuario1/{pasta}").mkdir(parents=True, exist_ok=True)
    (cofre / caminho).write_bytes(b"---\nstatus: ativo\n---\n# Item\n- [ ] Acao\n")
    r = cliente.post(ROTA, json=pedido(cliente, caminho))
    assert r.status_code == 200, r.text
    assert r.json()["caminho_arquivado"] == f"arquivo/usuario1/{pasta}/Item.md"
    assert not (cofre / caminho).exists()
    assert b"status: arquivado" in (cofre / f"arquivo/usuario1/{pasta}/Item.md").read_bytes()
    assert not (cofre / "arquivo/usuario1/notas-arquivadas").exists()


def test_arquivar_projeto_ativo_nao_exige_desativar_antes(
    ambiente: tuple[Path, TestClient],
) -> None:
    cofre, cliente = ambiente
    (cofre / "usuario1/projetos").mkdir(parents=True, exist_ok=True)
    (cofre / "usuario1/projetos/Ativo.md").write_bytes(b"---\nstatus: ativo\n---\n# Ativo\n")
    r = cliente.post(ROTA, json=pedido(cliente, "usuario1/projetos/Ativo.md"))
    assert r.status_code == 200, r.text
    assert (cofre / "arquivo/usuario1/projetos/Ativo.md").exists()


def test_nota_comum_continua_em_notas_arquivadas(ambiente: tuple[Path, TestClient]) -> None:
    _cofre, cliente = ambiente
    r = cliente.post(ROTA, json=pedido(cliente))
    assert r.json()["caminho_arquivado"] == "arquivo/usuario1/notas-arquivadas/Receita.md"
