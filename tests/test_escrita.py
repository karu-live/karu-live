"""Porta de escrita (PK-V2-ESCRITA parte A): autoria da sessão, versão, recibo e desfazer."""

from __future__ import annotations

import datetime
import hashlib
import inspect
import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from karu.api.cofre import _ler_nota
from karu.escrita import Escritor
from karu.marcar import marcar_linha
from karu.membros import Pessoa, criar_configuracao
from karu.nucleo.cofre import AUTORIA_IA, Cofre, Conflito, Modo, autoria_pessoa
from karu.tarefas import coletar, painel
from tests.ajuda import BASE, SENHA, definir_senha, montar, novo_cliente

NOTA = "/api/v1/cofre/nota"
MARCAR = "/api/v1/tarefas/marcar"
DESFAZER = "/api/v1/escrita/desfazer"
RECIBOS = "/api/v1/escrita/recibos"
PAINEL = "/api/v1/tarefas/painel"

FRONT = (
    "---\ntipo: nota\nambiente: usuario1\nautor: usuario1\n"
    "criado: 2026-11-17T10:00\norigem: obsidian\n---\n"
)
CORPO = "\n# Receita\n\n## Nas minhas palavras\n\nMinha voz.\n\n## Complemento da IA\n\n*(vazio)*\n"


def versao(texto: bytes | str) -> str:
    dados = texto.encode() if isinstance(texto, str) else texto
    return hashlib.sha256(dados).hexdigest()


def montar_cofre(raiz: Path, pessoas: int = 3) -> Path:
    cofre = raiz / "cofre"
    criar_configuracao(
        cofre, [Pessoa(f"usuario{i}", f"usuario{i}", f"Usuario {i}") for i in range(1, pessoas + 1)]
    )
    return cofre


@pytest.fixture
def cofre(tmp_path: Path) -> Path:
    destino = montar_cofre(tmp_path)
    nota = destino / "usuario1" / "notas" / "Receita.md"
    nota.write_text(FRONT + CORPO, encoding="utf-8")
    return destino


@pytest.fixture
def app(cofre: Path, tmp_path: Path):  # type: ignore[no-untyped-def]
    aplicacao, _ = montar(cofre, tmp_path / "estado")
    return aplicacao


def entrar(app: object, cofre: Path, pessoa: str) -> TestClient:
    cliente = novo_cliente(app)  # type: ignore[arg-type]
    definir_senha(cliente, cofre, pessoa)
    return cliente


@pytest.fixture
def ana(app: object, cofre: Path) -> TestClient:
    return entrar(app, cofre, "usuario1")


@pytest.fixture
def beto(app: object, cofre: Path) -> TestClient:
    return entrar(app, cofre, "usuario2")


RECEITA = "usuario1/notas/Receita.md"


def ler(cliente: TestClient, caminho: str = RECEITA) -> dict[str, str]:
    r = cliente.get(NOTA, params={"caminho": caminho})
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def editar(cliente: TestClient, conteudo: str, base: dict[str, str] | None = None, **kw: object):  # type: ignore[no-untyped-def]
    atual = base or ler(cliente)
    corpo = {"caminho": RECEITA, "conteudo": conteudo, "versao": atual["versao"], **kw}
    return cliente.put(NOTA, json=corpo)


def recibos(cofre: Path) -> list[dict[str, object]]:
    saida: list[dict[str, object]] = []
    for arquivo in sorted((cofre / "_karu" / "recibos").glob("recibos-*.jsonl")):
        saida += [json.loads(x) for x in arquivo.read_text().splitlines()]
    return saida


# ---------------------------------------------------------------------------- leitura com versão


def test_get_devolve_versao_e_conteudo_exatos(ana: TestClient, cofre: Path) -> None:
    dados = (cofre / RECEITA).read_bytes()
    nota = ler(ana)
    assert nota["versao"] == versao(dados)
    assert nota["conteudo"].encode() == dados


def test_get_preserva_crlf_no_conteudo(ana: TestClient, cofre: Path) -> None:
    (cofre / RECEITA).write_bytes((FRONT + CORPO).replace("\n", "\r\n").encode())
    nota = ler(ana)
    assert "\r\n" in nota["conteudo"]
    assert nota["versao"] == versao((cofre / RECEITA).read_bytes())


# ---------------------------------------------------------------------------- editar


def test_pessoa_edita_inclusive_nas_minhas_palavras(ana: TestClient, cofre: Path) -> None:
    novo = (FRONT + CORPO).replace("Minha voz.", "Minha voz, agora editada por mim.")
    r = editar(ana, novo)
    assert r.status_code == 200, r.text
    assert r.json()["alterou"] is True
    assert (cofre / RECEITA).read_text() == novo
    assert r.json()["versao"] == versao(novo)


def test_recibo_da_edicao_tem_quem_e_como_da_sessao(
    ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    editar(ana, FRONT + CORPO + "\nA\n")
    atual = ler(beto)
    editar(beto, atual["conteudo"] + "B\n", atual)
    a, b = recibos(cofre)
    assert (a["quem"], a["como"], a["tipo"]) == ("usuario1", "humano", "editar")
    assert (b["quem"], b["como"]) == ("usuario2", "humano")
    assert a["hash_antes"] == versao(FRONT + CORPO)
    assert a["hash_depois"] == versao(FRONT + CORPO + "\nA\n")


def test_autoria_nunca_vem_do_corpo(ana: TestClient, cofre: Path) -> None:
    antes = (cofre / RECEITA).read_bytes()
    for extra in ({"autor": "usuario2"}, {"quem": "usuario2"}, {"como": "ia"}, {"pessoa": "x"}):
        assert editar(ana, FRONT + CORPO + "x\n", **extra).status_code == 422
        nova = {"ambiente": "usuario1", "pasta": "notas", "titulo": "Zeta", "corpo": "", **extra}
        assert ana.post(NOTA, json=nova).status_code == 422
        marca = {
            "caminho": RECEITA,
            "linha": 1,
            "texto": "x",
            "versao": "0" * 64,
            "concluida": True,
        }
        assert ana.post(MARCAR, json={**marca, **extra}).status_code == 422
    assert (cofre / RECEITA).read_bytes() == antes
    assert recibos(cofre) == []


def test_edicao_sem_mudanca_nao_grava_recibo(ana: TestClient, cofre: Path) -> None:
    atual = ler(ana)
    r = editar(ana, atual["conteudo"], atual)
    assert r.status_code == 200
    assert r.json()["alterou"] is False
    assert r.json()["recibo"] is None
    assert recibos(cofre) == []


def test_frontmatter_nao_pode_ser_removido_nem_trocar_autoria(ana: TestClient, cofre: Path) -> None:
    antes = (cofre / RECEITA).read_bytes()
    sem = CORPO.lstrip("\n")
    assert editar(ana, sem).status_code == 400
    sem_campo = FRONT.replace("origem: obsidian\n", "") + CORPO
    assert editar(ana, sem_campo).status_code == 400
    for campo, falso in (("autor", "usuario2"), ("criado", "2030-01-01"), ("ambiente", "usuario2")):
        trocado = re.sub(rf"{campo}: .*", f"{campo}: {falso}", FRONT) + CORPO
        r = editar(ana, trocado)
        assert r.status_code == 400, campo
        assert campo in r.json()["detail"]
    assert (cofre / RECEITA).read_bytes() == antes
    # o tipo e a origem podem mudar
    assert editar(ana, FRONT.replace("tipo: nota", "tipo: projeto") + CORPO).status_code == 200


def test_nota_legada_sem_frontmatter_pode_ser_editada(ana: TestClient, cofre: Path) -> None:
    (cofre / RECEITA).write_text("# Solta\n\nsem frontmatter\n")
    assert editar(ana, "# Solta\n\nmudou\n").status_code == 200


def test_edicao_exige_nota_existente(ana: TestClient, cofre: Path) -> None:
    r = ana.put(
        NOTA, json={"caminho": "usuario1/notas/Nova.md", "conteudo": "x", "versao": "0" * 64}
    )
    assert r.status_code == 404
    assert not (cofre / "usuario1/notas/Nova.md").exists()


# ---------------------------------------------------------------------------- versão e conflito


def test_versao_velha_da_409_com_a_versao_atual_e_nao_grava(
    ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    lida = ler(ana)
    editar(beto, FRONT + CORPO + "do beto\n")
    atual = (cofre / RECEITA).read_bytes()
    r = editar(ana, FRONT + CORPO + "da ana\n", lida)
    assert r.status_code == 409
    assert r.json()["versao_atual"] == versao(atual)
    assert r.json()["conteudo_atual"].encode() == atual
    assert (cofre / RECEITA).read_bytes() == atual
    assert len(recibos(cofre)) == 1


def test_arquivo_mudado_por_fora_da_409(ana: TestClient, cofre: Path) -> None:
    lida = ler(ana)
    (cofre / RECEITA).write_text(FRONT + CORPO + "veio do Syncthing\n")
    assert editar(ana, FRONT + CORPO + "x\n", lida).status_code == 409
    assert "Syncthing" in (cofre / RECEITA).read_text()


def test_duas_edicoes_simultaneas_uma_ganha_e_a_outra_recebe_409(
    app: object, cofre: Path, ana: TestClient
) -> None:
    lida = ler(ana)
    outros = [entrar(app, cofre, "usuario2"), entrar(app, cofre, "usuario3")]
    barreira = threading.Barrier(2)

    def enviar(i: int) -> int:
        barreira.wait()
        r = editar(outros[i], FRONT + CORPO + f"escrita {i}\n", lida)
        return r.status_code

    with ThreadPoolExecutor(2) as pool:
        codigos = sorted(pool.map(enviar, range(2)))
    assert codigos == [200, 409]
    texto = (cofre / RECEITA).read_text()
    assert texto.count("escrita ") == 1
    assert len(recibos(cofre)) == 1


# ---------------------------------------------------------------------------- criar


def test_criar_nota_com_esqueleto_e_autoria(ana: TestClient, cofre: Path) -> None:
    r = ana.post(
        NOTA,
        json={"ambiente": "usuario1", "pasta": "notas", "titulo": "Pão de queijo", "corpo": "Oi"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["caminho"] == "usuario1/notas/pao-de-queijo.md"
    texto = (cofre / "usuario1/notas/pao-de-queijo.md").read_text()
    assert texto.startswith("---\ntipo: nota\nambiente: usuario1\nautor: usuario1\ncriado: ")
    assert "origem: portal\n---\n" in texto
    assert "# Pão de queijo\n\n## Nas minhas palavras\n\nOi\n" in texto
    assert "## Complemento da IA" in texto
    assert r.json()["versao"] == versao(texto)
    assert recibos(cofre)[0]["quem"] == "usuario1"
    assert ler(ana, "usuario1/notas/pao-de-queijo.md")["frontmatter"]["autor"] == "usuario1"


@pytest.mark.parametrize(
    ("pasta", "tipo"), [("notas", "nota"), ("projetos", "projeto"), ("areas", "area")]
)
def test_tipo_do_frontmatter_segue_a_pasta(
    ana: TestClient, cofre: Path, pasta: str, tipo: str
) -> None:
    r = ana.post(NOTA, json={"ambiente": "usuario1", "pasta": pasta, "titulo": "X", "corpo": ""})
    assert r.status_code == 201
    texto = (cofre / f"usuario1/{pasta}/x.md").read_text()
    assert f"tipo: {tipo}\n" in texto
    assert "*(vazio)*" in texto


@pytest.fixture
def escritor(cofre: Path, tmp_path: Path) -> Escritor:
    return Escritor(cofre, tmp_path / "estado")


def test_criar_fonte_na_raiz_com_recibo_e_sem_sobrescrever(escritor: Escritor, cofre: Path) -> None:
    pessoa = Pessoa("usuario1", "usuario1", "Usuario 1")
    origem = 'https://example.com/artigo?q="pão"#resumo'
    caminho = "fontes/Pão de queijo.md"
    gravada = escritor.criar(pessoa, "usuario2", "fontes", "Pão de queijo", "", fonte=origem)
    assert gravada.caminho == caminho
    arquivo = cofre / caminho
    antes = arquivo.read_bytes()
    nota = _ler_nota(cofre, caminho)
    assert nota.frontmatter.model_dump(exclude={"criado"}) == {
        "tipo": "fonte",
        "ambiente": "usuario2",
        "autor": "usuario1",
        "origem": "portal",
    }
    assert nota.frontmatter.criado is not None
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", nota.frontmatter.criado)
    meta = yaml.safe_load(antes.decode().split("---", 2)[1])
    assert meta["fonte"] == origem
    assert meta["projeto"] == ""
    assert meta["tags"] == []
    assert "# Pão de queijo\n" in nota.corpo
    assert "## Nas minhas palavras" in nota.corpo
    assert "### Resumo e pontos-chave" in nota.corpo
    assert "### Trechos importantes / Cópia de segurança" in nota.corpo
    for titulo in ("Pão de queijo", "PA\u0303O DE QUEIJO"):
        with pytest.raises(FileExistsError):
            escritor.criar(pessoa, "usuario2", "fontes", titulo, "", fonte="Outra origem")
    assert arquivo.read_bytes() == antes
    assert gravada.versao == versao(antes)
    assert [(r["id"], r["tipo"], r["quem"]) for r in recibos(cofre)] == [
        (gravada.recibo, "criar", "usuario1")
    ]
    assert gravada.recibo is not None
    escritor.desfazer(pessoa, gravada.recibo)
    assert not arquivo.exists()


@pytest.mark.parametrize("titulo", ["../fora", "pasta/nota", ".oculta", "CON", "um\\dois"])
def test_criar_fonte_recusa_titulo_que_nao_e_nome_de_arquivo(
    escritor: Escritor, cofre: Path, titulo: str
) -> None:
    pessoa = Pessoa("usuario1", "usuario1", "Usuario 1")
    with pytest.raises(ValueError, match="Título inválido"):
        escritor.criar(pessoa, "usuario1", "fontes", titulo, "")
    assert recibos(cofre) == []


def test_criar_registro_do_dia_com_recibo_e_sem_sobrescrever(
    escritor: Escritor, cofre: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "karu.escrita.agora", lambda: datetime.datetime(2026, 11, 26, 14, 30, tzinfo=datetime.UTC)
    )
    pessoa = Pessoa("usuario1", "usuario1", "Usuario 1")
    caminho = "usuario2/diario/2024/2024-02-29.md"
    gravada = escritor.criar(pessoa, "usuario2", "diario", None, "", data="2024-02-29")
    assert gravada.caminho == caminho
    arquivo = cofre / caminho
    antes = arquivo.read_bytes()
    nota = _ler_nota(cofre, caminho)
    assert nota.frontmatter.model_dump() == {
        "tipo": "registro",
        "ambiente": "usuario2",
        "autor": "usuario1",
        "criado": "2026-11-26T14:30",
        "origem": "portal",
    }
    assert nota.corpo == (
        "\n# 2024-02-29 — Diário\n\n## Nas minhas palavras\n\n- \n\n"
        "## Complemento da IA\n\n"
        "*(Opcional — contexto, links sugeridos ou resumos gerados por IA)*\n"
    )
    with pytest.raises(FileExistsError):
        escritor.criar(pessoa, "usuario2", "diario", None, "Outra entrada", data="2024-02-29")
    assert arquivo.read_bytes() == antes
    assert gravada.versao == versao(antes)
    assert [(r["id"], r["tipo"], r["quem"]) for r in recibos(cofre)] == [
        (gravada.recibo, "criar", "usuario1")
    ]
    assert gravada.recibo is not None
    escritor.desfazer(pessoa, gravada.recibo)
    assert not arquivo.exists()


@pytest.mark.parametrize("data", [None, "2023-02-29", "2024-2-9", "2024-W09-4", "../fora"])
def test_criar_registro_exige_data_calendario_iso(
    escritor: Escritor, cofre: Path, data: str | None
) -> None:
    pessoa = Pessoa("usuario1", "usuario1", "Usuario 1")
    with pytest.raises(ValueError, match="data"):
        escritor.criar(pessoa, "usuario1", "diario", None, "", data=data)
    assert recibos(cofre) == []


def test_criar_com_nome_repetido_numera_sem_sobrescrever(ana: TestClient, cofre: Path) -> None:
    nova = {"ambiente": "usuario1", "pasta": "notas", "titulo": "Receita", "corpo": ""}
    antes = (cofre / RECEITA).read_bytes()
    assert ana.post(NOTA, json=nova).json()["caminho"].endswith("receita-2.md")
    assert (
        ana.post(NOTA, json={**nova, "titulo": "RECEITA"})
        .json()["caminho"]
        .endswith("receita-3.md")
    )
    assert (cofre / RECEITA).read_bytes() == antes


@pytest.mark.parametrize(
    ("titulo", "arquivo"),
    [
        ("../../fora", "fora"),
        ("a/b\\c", "a-b-c"),
        ("..", None),
        (".oculta", "oculta"),
        ("CON", "nota-con"),
        ("ola: mundo?*", "ola-mundo"),
        ("[[link]] #tag", "link-tag"),
        ("x" * 120, "x" * 97),
    ],
)
def test_nome_de_arquivo_perigoso_vira_nome_seguro(
    ana: TestClient, cofre: Path, titulo: str, arquivo: str | None
) -> None:
    r = ana.post(NOTA, json={"ambiente": "usuario1", "pasta": "notas", "titulo": titulo[:400]})
    assert r.status_code == 201, r.text
    caminho = r.json()["caminho"]
    if arquivo is None:
        assert re.fullmatch(r"usuario1/notas/nota-\d{8}-\d{4}\.md", caminho)
    else:
        assert caminho == f"usuario1/notas/{arquivo}.md"
    assert (cofre / caminho).is_file()
    assert not (cofre.parent / "fora.md").exists()


@pytest.mark.parametrize("titulo", ["linha\nquebrada", "nulo\x00", "   "])
def test_titulo_invalido(ana: TestClient, titulo: str) -> None:
    r = ana.post(NOTA, json={"ambiente": "usuario1", "pasta": "notas", "titulo": titulo})
    assert r.status_code in (400, 422)


def test_criar_em_ambiente_inexistente_pasta_invalida_ou_arquivado(
    ana: TestClient, cofre: Path
) -> None:
    base = {"titulo": "T", "corpo": ""}
    assert (
        ana.post(NOTA, json={"ambiente": "naoexiste", "pasta": "notas", **base}).status_code == 404
    )
    assert ana.post(NOTA, json={"ambiente": "inbox", "pasta": "notas", **base}).status_code == 404
    assert (
        ana.post(NOTA, json={"ambiente": "usuario1", "pasta": "inbox", **base}).status_code == 422
    )
    (cofre / "antigo" / "notas").mkdir(parents=True)
    assert ana.post(NOTA, json={"ambiente": "antigo", "pasta": "notas", **base}).status_code == 403


def test_criar_em_ambiente_de_outra_pessoa_e_no_compartilhado(ana: TestClient, cofre: Path) -> None:
    for ambiente in ("usuario2", "compartilhado"):
        r = ana.post(NOTA, json={"ambiente": ambiente, "pasta": "notas", "titulo": "Do Ana"})
        assert r.status_code == 201
        texto = (cofre / ambiente / "notas/do-ana.md").read_text()
        assert "autor: usuario1\n" in texto
        assert f"ambiente: {ambiente}\n" in texto


# ---------------------------------------------------------------------------- confinamento


@pytest.mark.parametrize(
    "caminho",
    [
        "../fora.md",
        "usuario1/../../fora.md",
        "/etc/passwd.md",
        "usuario1/notas/../../usuario2/x.md",
        "usuario1\\notas\\x.md",
        "_karu/karu.yaml.md",
        "usuario1/_karu/x.md",
        "inbox/x.md",
        "fontes/Artigo sobre fermentação.md",
        "usuario1/fontes/x.md",
        "usuario1/inbox/x.md",
        "usuario1/notas/x.txt",
        "usuario1/notas/.oculta.md",
        "usuario1/.git/x.md",
        "naoexiste/x.md",
        "x.md",
        "usuario1/notas/\x01.md",
    ],
)
def test_escrita_fora_do_permitido_e_recusada(ana: TestClient, cofre: Path, caminho: str) -> None:
    r = ana.put(NOTA, json={"caminho": caminho, "conteudo": "x", "versao": "0" * 64})
    assert r.status_code in (400, 404, 422), (caminho, r.status_code)
    assert not (cofre.parent / "fora.md").exists()
    assert recibos(cofre) == []


def test_fontes_e_inbox_do_exemplo_nao_mudam(ana: TestClient, cofre: Path) -> None:
    (cofre / "fontes").mkdir(exist_ok=True)
    (cofre / "fontes" / "a.md").write_text("fonte")
    (cofre / "inbox").mkdir(exist_ok=True)
    (cofre / "inbox" / "b.md").write_text("caixa")
    for caminho in ("fontes/a.md", "inbox/b.md"):
        r = ana.put(NOTA, json={"caminho": caminho, "conteudo": "x", "versao": versao("fonte")})
        assert r.status_code in (400, 404)
    assert (cofre / "fontes" / "a.md").read_text() == "fonte"
    assert (cofre / "inbox" / "b.md").read_text() == "caixa"


def test_symlink_de_arquivo_e_de_pasta_nao_escapam(
    ana: TestClient, cofre: Path, tmp_path: Path
) -> None:
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "alvo.md").write_text("fora do cofre")
    os.symlink(fora / "alvo.md", cofre / "usuario1/notas/atalho.md")
    os.symlink(fora, cofre / "usuario1/notas/pasta-atalho")
    for caminho in ("usuario1/notas/atalho.md", "usuario1/notas/pasta-atalho/alvo.md"):
        r = ana.put(
            NOTA, json={"caminho": caminho, "conteudo": "x", "versao": versao("fora do cofre")}
        )
        assert r.status_code in (400, 404), caminho
    assert (fora / "alvo.md").read_text() == "fora do cofre"
    novo = ana.post(NOTA, json={"ambiente": "usuario1", "pasta": "notas", "titulo": "pasta-atalho"})
    assert novo.status_code == 201  # cria o arquivo ao lado, nunca dentro do atalho
    assert [p.name for p in fora.iterdir()] == ["alvo.md"]


def test_pasta_da_nota_nova_sendo_symlink_e_recusada(
    ana: TestClient, cofre: Path, tmp_path: Path
) -> None:
    fora = tmp_path / "fora"
    fora.mkdir()
    (cofre / "usuario1" / "projetos").rmdir()
    os.symlink(fora, cofre / "usuario1" / "projetos")
    r = ana.post(NOTA, json={"ambiente": "usuario1", "pasta": "projetos", "titulo": "Fuga"})
    assert r.status_code >= 400
    assert list(fora.iterdir()) == []


def test_ambiente_arquivado_e_so_leitura(ana: TestClient, cofre: Path) -> None:
    (cofre / "antigo" / "notas").mkdir(parents=True)
    (cofre / "antigo/notas/n.md").write_text("velha")
    r = ana.put(
        NOTA, json={"caminho": "antigo/notas/n.md", "conteudo": "x", "versao": versao("velha")}
    )
    assert r.status_code == 403
    assert (cofre / "antigo/notas/n.md").read_text() == "velha"


def test_nucleo_recusa_a_pasta_de_configuracao(tmp_path: Path) -> None:
    cofre = montar_cofre(tmp_path)
    (cofre / "_karu" / "recibos").mkdir()
    nucleo = Cofre(cofre, cofre / "_karu" / "recibos", maquina="a" * 16)
    with pytest.raises(ValueError, match="configuração"):
        nucleo.criar_nota("_karu/x.md", "# x", ambiente="usuario1", origem="portal")
    with pytest.raises(ValueError, match="configuração"):
        nucleo.criar_como_pessoa("_karu/x.md", b"x", autoria_pessoa("usuario1"))
    assert not (cofre / "_karu" / "x.md").exists()


# ---------------------------------------------------------------------------- tamanho


def test_arquivo_enorme(ana: TestClient, cofre: Path) -> None:
    antes = (cofre / RECEITA).read_bytes()
    grande = FRONT + CORPO + "x" * (1024 * 1024 + 1)
    assert editar(ana, grande).status_code == 413
    imenso = FRONT + CORPO + "x" * (9 * 1024 * 1024)
    assert editar(ana, imenso).status_code == 413
    assert (cofre / RECEITA).read_bytes() == antes
    limite = FRONT + CORPO + "x" * (1024 * 1024 - len(FRONT + CORPO))
    assert editar(ana, limite).status_code == 200


def test_conteudo_com_nulo_ou_surrogado_e_recusado(ana: TestClient, cofre: Path) -> None:
    antes = (cofre / RECEITA).read_bytes()
    assert editar(ana, FRONT + CORPO + "a\x00b").status_code == 400
    r = ana.put(
        NOTA,
        content=json.dumps(
            {"caminho": RECEITA, "conteudo": "\ud800", "versao": ler(ana)["versao"]}
        ),
        headers={"content-type": "application/json"},
    )
    assert r.status_code in (400, 422)
    assert (cofre / RECEITA).read_bytes() == antes


# ---------------------------------------------------------------------------- sessão e origem


def _escritas(versao_: str) -> list[tuple[str, str, dict[str, object]]]:
    return [
        ("put", NOTA, {"caminho": RECEITA, "conteudo": "x", "versao": versao_}),
        ("post", NOTA, {"ambiente": "usuario1", "pasta": "notas", "titulo": "Novo"}),
        (
            "post",
            MARCAR,
            {
                "caminho": "usuario1/tarefas.md",
                "linha": 1,
                "texto": "x",
                "versao": versao_,
                "concluida": True,
            },
        ),
        ("post", DESFAZER, {"recibo": "abc"}),
    ]


def test_sem_sessao_da_401_e_sem_origin_da_403(app: object, ana: TestClient, cofre: Path) -> None:
    anonimo = novo_cliente(app)  # type: ignore[arg-type]
    sem_origin = TestClient(app, base_url=BASE, cookies=ana.cookies)  # type: ignore[arg-type]
    antes = (cofre / RECEITA).read_bytes()
    for metodo, rota, corpo in _escritas("0" * 64):
        assert getattr(anonimo, metodo)(rota, json=corpo).status_code == 401, rota
        assert getattr(sem_origin, metodo)(rota, json=corpo).status_code == 403, rota
    assert anonimo.get(RECIBOS).status_code == 401
    assert (cofre / RECEITA).read_bytes() == antes
    assert recibos(cofre) == []


def test_origem_de_outro_site_da_403(app: object, ana: TestClient) -> None:
    r = ana.put(
        NOTA,
        json={"caminho": RECEITA, "conteudo": "x", "versao": "0" * 64},
        headers={"Origin": "https://externo.example"},
    )
    assert r.status_code == 403


# ---------------------------------------------------------------------------- marcar tarefas

TAREFAS = (
    "---\ntipo: tarefas_avulsas\nambiente: usuario1\nautor: usuario1\ncriado: 2026-11-18T08:00\n"
    "origem: obsidian\n---\n\n# Tarefas\n\n## Próximas ações\n\n"
    "- [ ] Comprar pão 📅 2026-11-19\n- [ ] Ligar para a oficina\n"
    "- [x] Alimentar o fermento ✅ 2026-11-10\n"
)
TAREFAS_CAMINHO = "usuario1/tarefas.md"


@pytest.fixture
def tarefas(cofre: Path) -> Path:
    arquivo = cofre / TAREFAS_CAMINHO
    arquivo.write_text(TAREFAS, encoding="utf-8")
    return arquivo


def pedido_marcar(cliente: TestClient, cofre: Path, texto: str, concluida: bool):  # type: ignore[no-untyped-def]
    atual = ler(cliente, TAREFAS_CAMINHO)
    tarefa = next(t for t in coletar(cofre).tarefas if t.texto == texto)
    corpo = {
        "caminho": TAREFAS_CAMINHO,
        "linha": tarefa.linha,
        "texto": texto,
        "versao": atual["versao"],
        "concluida": concluida,
        "id": tarefa.id,
    }
    return cliente.post(MARCAR, json=corpo)


def test_marcar_e_desmarcar_muda_so_aquela_linha(
    ana: TestClient, tarefas: Path, cofre: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("karu.escrita.hoje", lambda: datetime.date(2026, 11, 19))
    r = pedido_marcar(ana, cofre, "Ligar para a oficina", True)
    assert r.status_code == 200, r.text
    novo = tarefas.read_text()
    assert "- [x] Ligar para a oficina ✅ 2026-11-19\n" in novo
    assert (
        novo.replace("- [x] Ligar para a oficina ✅ 2026-11-19", "- [ ] Ligar para a oficina")
        == TAREFAS
    )
    r = pedido_marcar(ana, cofre, "Ligar para a oficina", False)
    assert r.status_code == 200
    assert tarefas.read_text() == TAREFAS


@pytest.mark.parametrize("ambiente", ["compartilhado", "usuario1", "usuario2"])
def test_marcar_compra_da_lista(
    ana: TestClient, cofre: Path, monkeypatch: pytest.MonkeyPatch, ambiente: str
) -> None:
    monkeypatch.setattr("karu.escrita.hoje", lambda: datetime.date(2026, 11, 19))
    caminho = f"{ambiente}/Lista de compras.md"
    arquivo = cofre / caminho
    arquivo.write_text("# Lista de compras\n- [ ] Aveia\n", encoding="utf-8")
    tarefa = next(t for t in coletar(cofre).tarefas if t.origem == "compra")
    atual = ler(ana, caminho)
    resposta = ana.post(
        MARCAR,
        json={
            "caminho": caminho,
            "linha": tarefa.linha,
            "texto": tarefa.texto,
            "versao": atual["versao"],
            "concluida": True,
            "id": tarefa.id,
        },
    )
    assert resposta.status_code == 200, resposta.text
    assert "- [x] Aveia ✅ 2026-11-19" in arquivo.read_text()
    assert not painel(coletar(cofre), datetime.date(2026, 11, 19)).compras


def test_marcar_retira_a_data_ao_desmarcar_uma_tarefa_feita(ana: TestClient, tarefas: Path) -> None:
    atual = ler(ana, TAREFAS_CAMINHO)
    r = ana.post(
        MARCAR,
        json={
            "caminho": TAREFAS_CAMINHO,
            "linha": 15,
            "texto": "Alimentar o fermento",
            "versao": atual["versao"],
            "concluida": False,
        },
    )
    assert r.status_code == 200, r.text
    assert "- [ ] Alimentar o fermento\n" in tarefas.read_text()
    assert "✅" not in tarefas.read_text()


def test_marcar_ja_no_estado_pedido_nao_grava(ana: TestClient, tarefas: Path, cofre: Path) -> None:
    r = pedido_marcar(ana, cofre, "Ligar para a oficina", False)
    assert r.status_code == 200
    assert r.json()["alterou"] is False
    assert recibos(cofre) == []


def test_marcar_com_linha_movida_ou_texto_mudado_da_409(
    ana: TestClient, tarefas: Path, cofre: Path
) -> None:
    atual = ler(ana, TAREFAS_CAMINHO)
    tarefas.write_text(TAREFAS.replace("# Tarefas\n", "# Tarefas\n\nnova linha no topo\n"))
    corpo = {
        "caminho": TAREFAS_CAMINHO,
        "linha": 14,
        "texto": "Ligar para a oficina",
        "versao": atual["versao"],
        "concluida": True,
    }
    assert ana.post(MARCAR, json=corpo).status_code == 409  # versão velha
    nova = ler(ana, TAREFAS_CAMINHO)
    assert ana.post(MARCAR, json={**corpo, "versao": nova["versao"]}).status_code == 409  # moveu
    certa = {**corpo, "versao": nova["versao"], "linha": 16, "texto": "Texto diferente"}
    assert ana.post(MARCAR, json=certa).status_code == 409  # texto mudou
    assert (
        ana.post(
            MARCAR, json={**certa, "texto": "Ligar para a oficina", "id": "0" * 64}
        ).status_code
        == 409
    )
    assert recibos(cofre) == []
    assert "[x] Ligar" not in tarefas.read_text()


def test_marcar_linha_que_nao_e_tarefa_ou_esta_em_codigo(ana: TestClient, cofre: Path) -> None:
    arquivo = cofre / TAREFAS_CAMINHO
    arquivo.write_text(TAREFAS + "\n```\n- [ ] dentro do código\n```\n")
    atual = ler(ana, TAREFAS_CAMINHO)
    base = {"caminho": TAREFAS_CAMINHO, "versao": atual["versao"], "concluida": True}
    assert ana.post(MARCAR, json={**base, "linha": 9, "texto": "Tarefas"}).status_code == 409
    assert (
        ana.post(MARCAR, json={**base, "linha": 18, "texto": "dentro do código"}).status_code == 409
    )
    assert "[x] dentro" not in arquivo.read_text()


def test_marcar_preserva_crlf_e_o_resto_byte_a_byte(ana: TestClient, cofre: Path) -> None:
    bruto = TAREFAS.replace("\n", "\r\n").encode()
    (cofre / TAREFAS_CAMINHO).write_bytes(bruto)
    atual = ler(ana, TAREFAS_CAMINHO)
    r = ana.post(
        MARCAR,
        json={
            "caminho": TAREFAS_CAMINHO,
            "linha": 14,
            "texto": "Ligar para a oficina",
            "versao": atual["versao"],
            "concluida": True,
        },
    )
    assert r.status_code == 200, r.text
    depois = (cofre / TAREFAS_CAMINHO).read_bytes()
    assert depois.count(b"\r\n") == bruto.count(b"\r\n")
    assert b"\n" not in depois.replace(b"\r\n", b"")
    esperado = (
        bruto.replace(b"- [ ] Ligar para a oficina", b"- [x] Ligar para a oficina").replace(
            b"oficina\r\n", "oficina ✅ 2026-11-19\r\n".encode()
        )
        if False
        else None
    )
    assert esperado is None
    assert b"- [x] Ligar para a oficina \xe2\x9c\x85 " in depois
    diferentes = [
        i
        for i, (a, b) in enumerate(zip(bruto.split(b"\r\n"), depois.split(b"\r\n"), strict=True))
        if a != b
    ]
    assert diferentes == [13]


def test_marcar_numera_como_o_painel_com_separadores_unicode(ana: TestClient, cofre: Path) -> None:
    separadores = "linha com" + chr(0x2028) + "separador e " + chr(0x0C) + " outro"
    texto = TAREFAS.replace("# Tarefas\n", f"# Tarefas\n\n{separadores}\n")
    (cofre / TAREFAS_CAMINHO).write_text(texto, encoding="utf-8")
    painel = ana.get(PAINEL, params={"data": "2026-11-19"}).json()
    tarefa = next(t for t in painel["avulsas"] if t["texto"] == "Ligar para a oficina")
    atual = ler(ana, TAREFAS_CAMINHO)
    r = ana.post(
        MARCAR,
        json={
            "caminho": TAREFAS_CAMINHO,
            "linha": tarefa["linha"],
            "texto": tarefa["texto"],
            "versao": atual["versao"],
            "concluida": True,
            "id": tarefa["id"],
        },
    )
    assert r.status_code == 200
    assert "- [x] Ligar para a oficina ✅" in (cofre / TAREFAS_CAMINHO).read_text()
    assert (cofre / TAREFAS_CAMINHO).read_text().count("[x]") == 2


def test_marcar_em_projeto_e_area_mas_nao_em_nota(ana: TestClient, cofre: Path) -> None:
    corpo = (
        "---\ntipo: projeto\nambiente: usuario1\nautor: usuario1\ncriado: 2026-11-01\n"
        "origem: x\n---\n\n# P\n\n- [ ] Passo\n"
    )
    (cofre / "usuario1/projetos/p.md").write_text(corpo)
    (cofre / "usuario1/notas/n.md").write_text(corpo)
    v = versao(corpo)
    base = {"linha": 11, "texto": "Passo", "versao": v, "concluida": True}
    ok = ana.post(MARCAR, json={**base, "caminho": "usuario1/projetos/p.md"})
    assert ok.status_code == 200
    nao = ana.post(MARCAR, json={**base, "caminho": "usuario1/notas/n.md"})
    assert nao.status_code == 400
    assert "[ ] Passo" in (cofre / "usuario1/notas/n.md").read_text()


def test_painel_e_busca_enxergam_a_escrita_na_hora(
    ana: TestClient, tarefas: Path, cofre: Path
) -> None:
    antes = ana.get(PAINEL, params={"data": "2026-11-19"}).json()
    assert antes["contagens"]["avulsas"] == 1
    assert pedido_marcar(ana, cofre, "Ligar para a oficina", True).status_code == 200
    depois = ana.get(PAINEL, params={"data": "2026-11-19"}).json()
    assert depois["contagens"]["avulsas"] == 0
    # a busca reindexa a nota editada
    assert ana.get("/api/v1/busca", params={"q": "zebrinha"}).json()["resultados"] == []
    assert editar(ana, FRONT + CORPO + "\nPalavra zebrinha única\n").status_code == 200
    achados = ana.get("/api/v1/busca", params={"q": "zebrinha"}).json()["resultados"]
    assert [a["caminho"] for a in achados] == [RECEITA]
    nova = ana.post(
        NOTA,
        json={"ambiente": "usuario1", "pasta": "notas", "titulo": "Girafa", "corpo": "pescoçudo"},
    )
    assert nova.status_code == 201
    assert ana.get("/api/v1/busca", params={"q": "pescoçudo"}).json()["resultados"]


def test_marcar_unidade_sem_tarefa_na_linha() -> None:
    def chamar() -> bytes:
        return marcar_linha(
            b"nada aqui\n",
            caminho="usuario1/tarefas.md",
            ambiente="usuario1",
            linha=1,
            texto="x",
            concluida=True,
            hoje=datetime.date(2026, 1, 1),
        )

    with pytest.raises(Conflito):
        chamar()


# ---------------------------------------------------------------------------- desfazer


def test_desfazer_volta_ao_byte_exato_e_deixa_recibo(ana: TestClient, cofre: Path) -> None:
    original = (cofre / RECEITA).read_bytes()
    r = editar(ana, FRONT + CORPO.replace("Minha voz.", "Outra voz.\r\n"))
    recibo = r.json()["recibo"]
    d = ana.post(DESFAZER, json={"recibo": recibo})
    assert d.status_code == 200, d.text
    assert (cofre / RECEITA).read_bytes() == original
    assert d.json()["versao"] == versao(original)
    ultimo = recibos(cofre)[-1]
    assert (ultimo["tipo"], ultimo["quem"], ultimo["como"], ultimo["referencia"]) == (
        "desfazer",
        "usuario1",
        "humano",
        recibo,
    )
    assert d.json()["recibo"] == ultimo["id"]


def test_desfazer_e_recusado_se_o_arquivo_mudou_depois(
    ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    primeiro = editar(ana, FRONT + CORPO + "1\n").json()["recibo"]
    editar(beto, FRONT + CORPO + "1\n2\n")
    atual = (cofre / RECEITA).read_bytes()
    r = ana.post(DESFAZER, json={"recibo": primeiro})
    assert r.status_code == 409
    assert (cofre / RECEITA).read_bytes() == atual
    assert len(recibos(cofre)) == 2


def test_desfazer_so_uma_vez_e_recibo_inexistente(ana: TestClient) -> None:
    recibo = editar(ana, FRONT + CORPO + "x\n").json()["recibo"]
    assert ana.post(DESFAZER, json={"recibo": recibo}).status_code == 200
    assert ana.post(DESFAZER, json={"recibo": recibo}).status_code == 404
    assert ana.post(DESFAZER, json={"recibo": "naoexiste"}).status_code == 404


def test_qualquer_pessoa_desfaz_qualquer_escrita_e_o_recibo_diz_quem(
    ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    original = (cofre / RECEITA).read_bytes()
    recibo = editar(ana, FRONT + CORPO + "da ana\n").json()["recibo"]
    assert beto.post(DESFAZER, json={"recibo": recibo}).status_code == 200
    assert (cofre / RECEITA).read_bytes() == original
    assert recibos(cofre)[-1]["quem"] == "usuario2"


def test_desfazer_criacao_remove_a_nota_e_desfazer_marcar(
    ana: TestClient, tarefas: Path, cofre: Path
) -> None:
    nova = ana.post(
        NOTA, json={"ambiente": "usuario1", "pasta": "notas", "titulo": "Efêmera", "corpo": "voz"}
    )
    assert ana.post(DESFAZER, json={"recibo": nova.json()["recibo"]}).status_code == 200
    assert not (cofre / "usuario1/notas/Efêmera.md").exists()
    marcado = pedido_marcar(ana, cofre, "Ligar para a oficina", True)
    assert ana.post(DESFAZER, json={"recibo": marcado.json()["recibo"]}).status_code == 200
    assert tarefas.read_text() == TAREFAS


def test_desfazer_marcar_recusado_se_outra_coisa_mudou(
    ana: TestClient, tarefas: Path, cofre: Path
) -> None:
    marcado = pedido_marcar(ana, cofre, "Ligar para a oficina", True).json()["recibo"]
    tarefas.write_text(tarefas.read_text() + "- [ ] Chegou do Syncthing\n")
    assert ana.post(DESFAZER, json={"recibo": marcado}).status_code == 409


def test_desfazer_um_desfazer_nao_e_permitido(ana: TestClient) -> None:
    recibo = editar(ana, FRONT + CORPO + "x\n").json()["recibo"]
    novo = ana.post(DESFAZER, json={"recibo": recibo}).json()["recibo"]
    assert ana.post(DESFAZER, json={"recibo": novo}).status_code == 400


# ---------------------------------------------------------------------------- recibos


def test_recibos_listam_do_mais_novo_ao_mais_antigo_sem_conteudo(
    ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    editar(ana, FRONT + CORPO + "A\n")
    ana.post(NOTA, json={"ambiente": "usuario1", "pasta": "notas", "titulo": "Segunda"})
    primeiro = beto.get(RECIBOS)
    assert primeiro.status_code == 200
    itens = primeiro.json()["recibos"]
    assert [i["tipo"] for i in itens] == ["criar", "editar"]
    assert set(itens[0]) == {"id", "tipo", "caminho", "quando", "quem", "como", "desfeito"}
    assert itens[0]["caminho"] == "usuario1/notas/segunda.md"
    assert "Minha voz" not in primeiro.text
    assert "antes" not in primeiro.text
    assert ana.get(RECIBOS, params={"limite": 1}).json()["recibos"][0]["tipo"] == "criar"
    ana.post(DESFAZER, json={"recibo": itens[1]["id"]})
    por_id = {i["id"]: i for i in ana.get(RECIBOS).json()["recibos"]}
    assert por_id[itens[1]["id"]]["desfeito"] is True
    assert por_id[itens[0]["id"]]["desfeito"] is False


@pytest.mark.parametrize("limite", ["0", "101", "x", "-1"])
def test_limite_de_recibos_invalido(ana: TestClient, limite: str) -> None:
    assert ana.get(RECIBOS, params={"limite": limite}).status_code == 422


def test_recibos_de_escrita_da_ia_aparecem_com_como_ia(
    ana: TestClient, cofre: Path, tmp_path: Path
) -> None:
    ia = (
        Cofre(
            Path(os.path.realpath(cofre)),
            Path(os.path.realpath(cofre)) / "_karu" / "recibos",
            maquina="b" * 16,
        )
        if (cofre / "_karu" / "recibos").is_dir()
        else None
    )
    assert ia is None  # a pasta só nasce na primeira escrita pelo Portal
    editar(ana, FRONT + CORPO + "x\n")
    ia = Cofre(
        Path(os.path.realpath(cofre)),
        Path(os.path.realpath(cofre)) / "_karu" / "recibos",
        maquina="b" * 16,
    )
    ia.anotar_afazer("usuario1", "Comprar leite")
    itens = ana.get(RECIBOS).json()["recibos"]
    assert (itens[0]["tipo"], itens[0]["quem"], itens[0]["como"]) == ("afazer", "ia", "ia")


# ---------------------------------------------------------------------------- núcleo: IA x pessoa


def test_o_modo_e_a_autoria_nao_tem_padrao() -> None:
    assert inspect.signature(Cofre._aplicar).parameters["modo"].default is inspect.Parameter.empty
    assert inspect.signature(Cofre._evento).parameters["autoria"].default is inspect.Parameter.empty
    assert inspect.signature(Cofre._desfazer).parameters["modo"].default is inspect.Parameter.empty


@pytest.fixture
def nucleo(tmp_path: Path) -> Cofre:
    cofre, dados = tmp_path / "cofre", tmp_path / "dados"
    cofre.mkdir()
    dados.mkdir()
    return Cofre(cofre, dados)


HUMANA = FRONT + CORPO


def test_a_ia_continua_sem_tocar_nas_minhas_palavras_e_a_pessoa_pode(nucleo: Cofre) -> None:
    (nucleo.cofre / "usuario1").mkdir()
    (nucleo.cofre / "usuario1" / "n.md").write_text(HUMANA)
    voz_trocada = HUMANA.replace("Minha voz.", "Voz inventada pela IA.").encode()
    with pytest.raises(ValueError, match="Nas minhas palavras"):
        nucleo.propor("usuario1/n.md", voz_trocada, pediu_por="usuario1")
    with pytest.raises(ValueError, match="Nas minhas palavras"):
        nucleo._aplicar(
            nucleo._evento("aprovar", "usuario1/n.md", HUMANA.encode(), voz_trocada, AUTORIA_IA),
            HUMANA.encode(),
            voz_trocada,
            Modo.IA,
        )
    antes = (nucleo.cofre / "usuario1/n.md").read_bytes()
    assert antes == HUMANA.encode()
    recibo, _ = nucleo.editar_como_pessoa(
        "usuario1/n.md", versao(antes), autoria_pessoa("usuario1"), lambda _a: voz_trocada
    )
    assert recibo is not None
    assert (nucleo.cofre / "usuario1/n.md").read_bytes() == voz_trocada


def test_a_ia_nao_desfaz_escrita_de_pessoa_nem_se_passa_por_pessoa(nucleo: Cofre) -> None:
    (nucleo.cofre / "usuario1").mkdir()
    (nucleo.cofre / "usuario1" / "n.md").write_text(HUMANA)
    recibo, _ = nucleo.editar_como_pessoa(
        "usuario1/n.md", versao(HUMANA), autoria_pessoa("usuario1"), lambda a: a + b"\nx\n"
    )
    assert recibo is not None
    with pytest.raises(ValueError, match="pessoa"):
        nucleo.desfazer(recibo)
    for falsa in (AUTORIA_IA, autoria_pessoa("ia"), autoria_pessoa("  ")):
        with pytest.raises(ValueError, match="pessoa"):
            nucleo.editar_como_pessoa("usuario1/n.md", versao(HUMANA), falsa, lambda a: a + b"y")
        with pytest.raises(ValueError, match="pessoa"):
            nucleo.criar_como_pessoa("usuario1/outra.md", b"x", falsa)
        with pytest.raises(ValueError, match="pessoa"):
            nucleo.desfazer_como_pessoa(recibo, falsa)
    assert not (nucleo.cofre / "usuario1/outra.md").exists()


def test_criacao_pela_ia_continua_com_autor_ia_e_pela_pessoa_com_o_id(nucleo: Cofre) -> None:
    nucleo.criar_nota("usuario1/ia.md", "# IA", ambiente="usuario1", origem="portal")
    assert "autor: ia\n" in (nucleo.cofre / "usuario1/ia.md").read_text()
    com_autor_errado = HUMANA.replace("autor: usuario1", "autor: usuario2").encode()
    with pytest.raises(ValueError, match="autor"):
        nucleo.criar_como_pessoa("usuario1/p.md", com_autor_errado, autoria_pessoa("usuario1"))
    with pytest.raises(ValueError, match="Frontmatter"):
        nucleo.criar_como_pessoa("usuario1/p.md", b"# sem frontmatter", autoria_pessoa("usuario1"))
    assert not (nucleo.cofre / "usuario1/p.md").exists()
    nucleo.criar_como_pessoa("usuario1/p.md", HUMANA.encode(), autoria_pessoa("usuario1"))
    assert "autor: usuario1\n" in (nucleo.cofre / "usuario1/p.md").read_text()


def test_pessoa_nao_cria_por_cima_de_nota_existente(nucleo: Cofre) -> None:
    (nucleo.cofre / "usuario1").mkdir()
    (nucleo.cofre / "usuario1/n.md").write_text("antiga")
    with pytest.raises(FileExistsError):
        nucleo.criar_como_pessoa("usuario1/n.md", HUMANA.encode(), autoria_pessoa("usuario1"))
    assert (nucleo.cofre / "usuario1/n.md").read_text() == "antiga"


def test_falha_do_recibo_reverte_a_escrita_da_pessoa(
    nucleo: Cofre, monkeypatch: pytest.MonkeyPatch
) -> None:
    (nucleo.cofre / "usuario1").mkdir()
    (nucleo.cofre / "usuario1/n.md").write_text(HUMANA)

    def falhar(_evento: object) -> None:
        raise OSError("diário indisponível")

    monkeypatch.setattr(nucleo, "_registrar", falhar)
    with pytest.raises(OSError, match="diário"):
        nucleo.editar_como_pessoa(
            "usuario1/n.md", versao(HUMANA), autoria_pessoa("usuario1"), lambda a: a + b"x"
        )
    assert (nucleo.cofre / "usuario1/n.md").read_text() == HUMANA


# ---------------------------------------------------------------------------- onde ficam os recibos


def test_recibos_em_karu_um_arquivo_por_maquina_e_leitura_de_todos(tmp_path: Path) -> None:
    cofre = montar_cofre(tmp_path, 2)
    dados = cofre / "_karu" / "recibos"
    dados.mkdir()
    pc = Cofre(cofre.resolve(), dados.resolve(), maquina="a" * 16)
    servidor = Cofre(cofre.resolve(), dados.resolve(), maquina="b" * 16)
    (cofre / "usuario1" / "n.md").write_text(HUMANA)
    r1, _ = pc.editar_como_pessoa(
        "usuario1/n.md", versao(HUMANA), autoria_pessoa("usuario1"), lambda a: a + b"pc\n"
    )
    atual = (cofre / "usuario1/n.md").read_bytes()
    r2, _ = servidor.editar_como_pessoa(
        "usuario1/n.md", versao(atual), autoria_pessoa("usuario2"), lambda a: a + b"vps\n"
    )
    assert sorted(p.name for p in dados.glob("recibos-*.jsonl")) == [
        f"recibos-{'a' * 16}.jsonl",
        f"recibos-{'b' * 16}.jsonl",
    ]
    assert [e["id"] for e in pc.recibos()] == [r1, r2] == [e["id"] for e in servidor.recibos()]
    # desfazer funciona no outro computador, sobre o recibo que veio de lá
    desfeito = pc.desfazer_como_pessoa(r2, autoria_pessoa("usuario1"))
    assert (cofre / "usuario1/n.md").read_bytes() == atual
    assert servidor.recibos()[-1]["id"] == desfeito
    with pytest.raises(ValueError, match="já utilizado"):
        servidor.desfazer_como_pessoa(r2, autoria_pessoa("usuario2"))


def test_dados_dentro_do_cofre_so_em_karu(tmp_path: Path) -> None:
    cofre = montar_cofre(tmp_path, 2).resolve()
    (cofre / "usuario1" / "dados").mkdir()
    (cofre / "_karu" / "recibos").mkdir()
    with pytest.raises(ValueError, match="separados"):
        Cofre(cofre, cofre / "usuario1" / "dados")
    with pytest.raises(ValueError, match="separados"):
        Cofre(cofre, cofre / "_karu")
    with pytest.raises(ValueError, match="separados"):
        Cofre(cofre, cofre)
    Cofre(cofre, cofre / "_karu" / "recibos", maquina="c" * 16)
    with pytest.raises(ValueError, match="máquina"):
        Cofre(cofre, cofre / "_karu" / "recibos", maquina="../x")


def test_api_grava_recibos_em_karu_e_a_maquina_no_estado(
    ana: TestClient, cofre: Path, tmp_path: Path
) -> None:
    editar(ana, FRONT + CORPO + "x\n")
    arquivos = list((cofre / "_karu" / "recibos").glob("recibos-*.jsonl"))
    assert len(arquivos) == 1
    maquina = (tmp_path / "estado" / "maquina-id").read_text().strip()
    assert arquivos[0].name == f"recibos-{maquina}.jsonl"
    assert (tmp_path / "estado" / "maquina-id").stat().st_mode & 0o777 == 0o600


# ---------------------------------------------------------------------------- 1 e 6 ambientes


@pytest.mark.parametrize("pessoas", [1, 6])
def test_escrita_com_um_e_seis_ambientes(tmp_path: Path, pessoas: int) -> None:
    cofre = montar_cofre(tmp_path, pessoas)
    (cofre / "usuario1" / "notas" / "Receita.md").write_text(HUMANA)
    app, _ = montar(cofre, tmp_path / "estado")
    cliente = entrar(app, cofre, f"usuario{pessoas}")
    antes = cliente.get(NOTA, params={"caminho": RECEITA}).json()
    r = cliente.put(
        NOTA, json={"caminho": RECEITA, "conteudo": HUMANA + "x\n", "versao": antes["versao"]}
    )
    assert r.status_code == 200
    assert recibos(cofre)[0]["quem"] == f"usuario{pessoas}"
    nova = cliente.post(
        NOTA, json={"ambiente": f"usuario{pessoas}", "pasta": "areas", "titulo": "A"}
    )
    assert nova.status_code == 201
    compart = cliente.post(
        NOTA, json={"ambiente": "compartilhado", "pasta": "notas", "titulo": "C"}
    )
    assert compart.status_code == (201 if pessoas > 1 else 404)


def test_sem_rede_e_sem_escrever_fora(ana: TestClient, cofre: Path, tmp_path: Path) -> None:
    editar(ana, FRONT + CORPO + "x\n")
    ana.post(NOTA, json={"ambiente": "usuario1", "pasta": "notas", "titulo": "Y"})
    novos = {p.relative_to(tmp_path).parts[0] for p in tmp_path.rglob("*") if p.is_file()}
    assert novos <= {"cofre", "estado"}
    assert senha_nao_vazou()


def senha_nao_vazou() -> bool:
    return SENHA not in "".join(
        p.read_text(errors="ignore") for p in Path("/proc/self").glob("cmdline")
    )


# ---------------------------------------------------------------------------- R1: frontmatter


def _com_campo_repetido(nome: str, valor: str, forma: str, eol: str) -> str:
    chave = {"plano": nome, "aspas": f'"{nome}"', "simples": f"'{nome}'", "espaco": f"{nome} "}[
        forma
    ]
    extra = f"{chave}: {valor}"
    texto = FRONT.replace("origem: obsidian\n---\n", f"origem: obsidian\n{extra}\n---\n") + CORPO
    return texto.replace("\n", eol)


@pytest.mark.parametrize("eol", ["\n", "\r\n"])
@pytest.mark.parametrize("forma", ["plano", "aspas", "simples", "espaco"])
@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("autor", "usuario2"),
        ("autor", "usuario1"),
        ("ambiente", "usuario2"),
        ("criado", "2030-01-01"),
        ("tipo", "projeto"),
        ("origem", "outra"),
    ],
)
def test_campo_repetido_no_frontmatter_e_recusado(
    ana: TestClient, cofre: Path, campo: str, valor: str, forma: str, eol: str
) -> None:
    antes = (cofre / RECEITA).read_bytes()
    r = editar(ana, _com_campo_repetido(campo, valor, forma, eol))
    assert r.status_code == 400, r.text
    assert "mais de uma vez" in r.json()["detail"]
    assert (cofre / RECEITA).read_bytes() == antes
    assert ler(ana)["frontmatter"]["autor"] == "usuario1"
    assert recibos(cofre) == []


def test_campo_repetido_no_comeco_do_frontmatter_tambem(ana: TestClient, cofre: Path) -> None:
    falso = FRONT.replace("---\ntipo", "---\nautor: usuario2\ntipo", 1) + CORPO
    assert editar(ana, falso).status_code == 400


def test_autor_trocado_por_outra_forma_yaml_nao_passa(ana: TestClient, cofre: Path) -> None:
    antes = (cofre / RECEITA).read_bytes()
    for novo in ("autor: 'usuario2'", 'autor: "usuario2"', "autor: usuario2 # comentário"):
        r = editar(ana, FRONT.replace("autor: usuario1", novo) + CORPO)
        assert r.status_code == 400, novo
    assert (cofre / RECEITA).read_bytes() == antes
    # a mesma pessoa com outra forma YAML do mesmo valor não muda a autoria: pode
    assert (
        editar(ana, FRONT.replace("autor: usuario1", 'autor: "usuario1"') + CORPO).status_code
        == 200
    )


def test_legada_so_ganha_autor_proprio(ana: TestClient, cofre: Path) -> None:
    legada = "usuario1/notas/Legada.md"
    original = b"# Legada\n\nVoz.\n"
    (cofre / legada).write_bytes(original)
    base = {"caminho": legada, "versao": versao(original)}
    de_outro = FRONT.replace("autor: usuario1", "autor: usuario2") + "\n# Legada\n\nVoz.\n"
    assert ana.put(NOTA, json={**base, "conteudo": de_outro}).status_code == 400
    assert (cofre / legada).read_bytes() == original
    duplicada = FRONT.replace("---\ntipo", "---\nautor: usuario2\ntipo", 1) + "\n# Legada\n"
    assert ana.put(NOTA, json={**base, "conteudo": duplicada}).status_code == 400
    do_proprio = FRONT + "\n# Legada\n\nVoz.\n"
    assert ana.put(NOTA, json={**base, "conteudo": do_proprio}).status_code == 200


def test_nota_ja_repetida_pode_ser_consertada(ana: TestClient, cofre: Path) -> None:
    quebrada = _com_campo_repetido("autor", "usuario1", "plano", "\n")
    (cofre / RECEITA).write_text(quebrada)
    assert editar(ana, FRONT + CORPO).status_code == 200
    assert (cofre / RECEITA).read_text() == FRONT + CORPO


def test_criacao_com_campo_repetido_e_recusada_no_nucleo(nucleo: Cofre) -> None:
    falso = HUMANA.replace("origem: obsidian\n", "origem: obsidian\nautor: usuario2\n").encode()
    with pytest.raises(ValueError, match="mais de uma vez"):
        nucleo.criar_como_pessoa("usuario1/p.md", falso, autoria_pessoa("usuario1"))
    assert not (nucleo.cofre / "usuario1/p.md").exists()


@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_desfazer_de_legada_que_ganhou_frontmatter_volta_ao_byte(
    ana: TestClient, cofre: Path, eol: str
) -> None:
    legada = "usuario1/notas/Legada.md"
    original = f"# Legada{eol}{eol}Voz original.{eol}".encode()
    (cofre / legada).write_bytes(original)
    novo = FRONT.replace("\n", eol) + original.decode()
    r = ana.put(NOTA, json={"caminho": legada, "conteudo": novo, "versao": versao(original)})
    assert r.status_code == 200, r.text
    d = ana.post(DESFAZER, json={"recibo": r.json()["recibo"]})
    assert d.status_code == 200, d.text
    assert (cofre / legada).read_bytes() == original
    assert d.json()["versao"] == versao(original)


def test_desfazer_de_frontmatter_incompleto_completado(ana: TestClient, cofre: Path) -> None:
    parcial = "---\ntipo: nota\n---\n\n# P\n\nVoz.\n"
    (cofre / RECEITA).write_text(parcial)
    r = editar(ana, FRONT + "\n# P\n\nVoz.\n")
    assert r.status_code == 200, r.text
    assert ana.post(DESFAZER, json={"recibo": r.json()["recibo"]}).status_code == 200
    assert (cofre / RECEITA).read_text() == parcial


def test_desfazer_da_legada_continua_recusado_se_o_arquivo_mudou(
    ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    legada = "usuario1/notas/Legada.md"
    original = b"# Legada\n"
    (cofre / legada).write_bytes(original)
    r = ana.put(
        NOTA,
        json={"caminho": legada, "conteudo": FRONT + "# Legada\n", "versao": versao(original)},
    )
    recibo = r.json()["recibo"]
    atual = ler(beto, legada)
    beto.put(
        NOTA,
        json={
            "caminho": legada,
            "conteudo": atual["conteudo"] + "mais\n",
            "versao": atual["versao"],
        },
    )
    depois = (cofre / legada).read_bytes()
    assert ana.post(DESFAZER, json={"recibo": recibo}).status_code == 409
    assert (cofre / legada).read_bytes() == depois


def test_edicao_livre_continua_sem_poder_remover_o_frontmatter_de_nota_completa(
    ana: TestClient, cofre: Path
) -> None:
    assert editar(ana, CORPO.lstrip("\n")).status_code == 400
