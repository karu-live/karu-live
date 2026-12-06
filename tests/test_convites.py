"""Convite gerado por outra pessoa, pelo Portal (recuperar senha): rota, registro e aviso."""

from __future__ import annotations

import json
import logging
import os
import stat
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from karu import convites, credenciais
from karu.autenticacao import Autenticador, EntradaRecusada, ExcessoDeTentativas
from karu.credenciais import emitir_convite, verificar_senha
from karu.membros import Pessoa, criar_configuracao, retirar_pessoa
from tests.ajuda import SENHA, definir_senha, montar, novo_cliente

URL = "/api/v1/sessao/convites"
VISTO = "/api/v1/sessao/convites/visto"
PRIMEIRO = "/api/v1/sessao/primeiro-acesso"
SESSAO = "/api/v1/sessao"
OUTRA = "outra-senha-comprida-2"


@pytest.fixture
def cofre(tmp_path: Path) -> Path:
    destino = tmp_path / "cofre"
    criar_configuracao(
        destino, [Pessoa(f"usuario{i}", f"usuario{i}", f"Usuario {i}") for i in (1, 2, 3)]
    )
    return destino


@pytest.fixture
def app(cofre: Path, tmp_path: Path):  # type: ignore[no-untyped-def]
    aplicacao, _ = montar(cofre, tmp_path / "estado")
    return aplicacao


def _logado(app: object, cofre: Path, pessoa: str) -> TestClient:
    cliente = novo_cliente(app)  # type: ignore[arg-type]
    definir_senha(cliente, cofre, pessoa)
    return cliente


@pytest.fixture
def beto(app: object, cofre: Path) -> TestClient:
    return _logado(app, cofre, "usuario2")


@pytest.fixture
def ana(app: object, cofre: Path, beto: TestClient) -> TestClient:
    """Quem gera o convite; `beto` (usuario2) já tem senha, como quem esqueceu."""
    return _logado(app, cofre, "usuario1")


def _gerar(cliente: TestClient, pessoa: str = "usuario2", senha: str = SENHA):  # type: ignore[no-untyped-def]
    return cliente.post(URL, json={"pessoa": pessoa, "senha_atual": senha})


def _registro(cofre: Path) -> Path:
    return cofre / "_karu" / convites.ARQUIVO_REGISTRO


# ---------------------------------------------------------------------------- sucesso


def test_gera_o_convite_uma_vez_com_validade_de_7_dias(ana: TestClient) -> None:
    r = _gerar(ana)
    assert r.status_code == 200
    dados = r.json()
    assert set(dados) == {"codigo", "expira"}
    partes = dados["codigo"].split("-")
    assert len(partes) == 4
    assert all(len(p) == 4 for p in partes)
    expira = datetime.strptime(dados["expira"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    assert timedelta(days=6, hours=23) < expira - datetime.now(UTC) <= timedelta(days=7)
    assert r.headers["cache-control"] == "no-store"


def test_codigo_nunca_vai_para_disco_nem_log(
    ana: TestClient, cofre: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    codigo = _gerar(ana).json()["codigo"]
    limpo = codigo.replace("-", "")
    for arquivo in tmp_path.rglob("*"):
        if arquivo.is_file():
            texto = arquivo.read_bytes().decode("utf-8", "ignore")
            assert codigo not in texto, arquivo
            assert limpo not in texto, arquivo
    assert codigo not in caplog.text
    assert limpo not in caplog.text
    # nem o hash do código vai para o registro
    hash_ = json.loads((cofre / "_karu/credenciais.json").read_text())["pessoas"]["usuario2"][
        "convite"
    ]["hash"]
    assert hash_ not in _registro(cofre).read_text()


def test_registro_tem_quem_para_quem_e_quando_com_permissao_600(
    ana: TestClient, cofre: Path
) -> None:
    _gerar(ana)
    bruto = _registro(cofre)
    assert stat.S_IMODE(bruto.stat().st_mode) == 0o600
    (linha,) = json.loads(bruto.read_text())["convites"]
    assert linha["por"] == "usuario1"
    assert linha["para"] == "usuario2"
    assert linha["visto"] is False
    assert set(linha) == {"id", "por", "para", "em", "expira", "visto"}
    assert not [p for p in (cofre / "_karu").iterdir() if p.name.endswith(".tmp")]


# ---------------------------------------------------------------------------- recusas


def test_sem_sessao_da_401_e_nada_e_criado(app: object, cofre: Path, beto: TestClient) -> None:
    anonimo = novo_cliente(app)  # type: ignore[arg-type]
    r = anonimo.post(URL, json={"pessoa": "usuario2", "senha_atual": SENHA})
    assert r.status_code == 401
    assert "codigo" not in r.text
    assert not _registro(cofre).exists()


def test_sem_origin_da_403(app: object, cofre: Path, ana: TestClient) -> None:
    sem = TestClient(app, base_url="http://127.0.0.1")  # type: ignore[arg-type]
    sem.cookies.update(ana.cookies)
    r = sem.post(URL, json={"pessoa": "usuario2", "senha_atual": SENHA})
    assert r.status_code == 403
    assert not _registro(cofre).exists()
    assert sem.post(VISTO).status_code == 403


def test_senha_atual_errada_da_401_sem_convite_e_conta_no_limite(
    ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    for _ in range(5):
        r = _gerar(ana, senha="senha-errada-qualquer")
        assert r.status_code == 401
        assert r.json() == {"detail": "Senha incorreta."}
    # a sexta é barrada antes do hash, mesmo com a senha certa
    r = _gerar(ana)
    assert r.status_code == 429
    assert "Retry-After" in r.headers
    assert not _registro(cofre).exists()
    registros = json.loads((cofre / "_karu/credenciais.json").read_text())["pessoas"]
    assert "convite" not in registros["usuario2"]


def test_para_si_mesma_e_recusado(ana: TestClient, cofre: Path) -> None:
    r = _gerar(ana, pessoa="usuario1")
    assert r.status_code == 400
    assert not _registro(cofre).exists()


def test_pessoa_inexistente_ou_arquivada_da_404_generico(
    ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    a = _gerar(ana, pessoa="ninguem")
    retirar_pessoa(cofre, "usuario3")
    b = _gerar(ana, pessoa="usuario3")
    assert a.status_code == b.status_code == 404
    assert a.json() == b.json()
    assert not _registro(cofre).exists()


def test_pessoa_que_ainda_nao_entrou_fica_com_o_convite_do_terminal(
    ana: TestClient, cofre: Path
) -> None:
    codigo, _ = emitir_convite(cofre, "usuario3")
    r = _gerar(ana, pessoa="usuario3")
    assert r.status_code == 409
    assert codigo not in r.text
    assert json.loads(_registro(cofre).read_text())["convites"] == []  # a linha é desfeita
    # e o convite do terminal continua valendo
    c = novo_cliente(ana.app)
    assert (
        c.post(PRIMEIRO, json={"pessoa": "usuario3", "convite": codigo, "senha": SENHA}).status_code
        == 200
    )


def test_corpo_invalido_da_422_sem_eco(ana: TestClient) -> None:
    r = ana.post(URL, json={"pessoa": "usuario2", "senha_atual": SENHA, "extra": 1})
    assert r.status_code == 422
    assert SENHA not in r.text
    assert ana.post(URL, json={"pessoa": "x" * 65, "senha_atual": SENHA}).status_code == 422
    assert ana.post(URL, json={"pessoa": "usuario2"}).status_code == 422


def test_so_uma_pessoa_nao_tem_quem_gere(tmp_path: Path) -> None:
    cofre = tmp_path / "um"
    criar_configuracao(cofre, [Pessoa("usuario1", "usuario1", "Usuario 1")])
    app, _ = montar(cofre, tmp_path / "estado-um")
    c = _logado(app, cofre, "usuario1")
    assert _gerar(c, pessoa="usuario1").status_code == 400
    assert _gerar(c, pessoa="usuario2").status_code == 404


# ---------------------------------------------------------------------------- sem trancar ninguém


def test_senha_e_sessoes_antigas_valem_ate_o_uso_do_convite(
    app: object, ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    codigo = _gerar(ana).json()["codigo"]
    assert beto.get(SESSAO).status_code == 200  # sessão antiga segue de pé
    assert verificar_senha(cofre, "usuario2", SENHA) is not None  # e a senha também
    novo = novo_cliente(app)  # type: ignore[arg-type]
    entrou = novo.post("/api/v1/sessao/entrar", json={"pessoa": "usuario2", "senha": SENHA})
    assert entrou.status_code == 200

    uso = novo_cliente(app)  # type: ignore[arg-type]
    r = uso.post(PRIMEIRO, json={"pessoa": "usuario2", "convite": codigo, "senha": OUTRA})
    assert r.status_code == 200
    assert beto.get(SESSAO).status_code == 401  # o uso derruba as sessões antigas
    assert novo.get(SESSAO).status_code == 401
    assert verificar_senha(cofre, "usuario2", SENHA) is None  # senha antiga cai
    assert verificar_senha(cofre, "usuario2", OUTRA) is not None
    assert uso.get(SESSAO).status_code == 200
    # o código é de uso único
    r = novo_cliente(app).post(  # type: ignore[arg-type]
        PRIMEIRO, json={"pessoa": "usuario2", "convite": codigo, "senha": SENHA}
    )
    assert r.status_code == 401


def test_o_convite_expira_sozinho_sem_mudar_nada(
    ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    codigo = _gerar(ana).json()["codigo"]
    futuro = datetime.now(UTC) + timedelta(days=8)
    with pytest.raises(credenciais.ConviteInvalido):
        credenciais.definir_senha_com_convite(cofre, "usuario2", codigo, OUTRA, agora=futuro)
    assert beto.get(SESSAO).status_code == 200
    assert verificar_senha(cofre, "usuario2", SENHA) is not None


def test_convite_novo_substitui_o_anterior_do_portal(
    app: object, ana: TestClient, beto: TestClient
) -> None:
    primeiro = _gerar(ana).json()["codigo"]
    segundo = _gerar(ana).json()["codigo"]
    assert primeiro != segundo
    r = novo_cliente(app).post(  # type: ignore[arg-type]
        PRIMEIRO, json={"pessoa": "usuario2", "convite": primeiro, "senha": OUTRA}
    )
    assert r.status_code == 401
    r = novo_cliente(app).post(  # type: ignore[arg-type]
        PRIMEIRO, json={"pessoa": "usuario2", "convite": segundo, "senha": OUTRA}
    )
    assert r.status_code == 200


def test_o_convite_do_terminal_continua_trocando_a_senha_e_cancela_o_do_portal(
    ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    portal = _gerar(ana).json()["codigo"]
    terminal, _ = emitir_convite(cofre, "usuario2")
    assert beto.get(SESSAO).status_code == 401  # o terminal derruba tudo, como sempre
    with pytest.raises(credenciais.ConviteInvalido):
        credenciais.definir_senha_com_convite(cofre, "usuario2", portal, OUTRA)
    credenciais.definir_senha_com_convite(cofre, "usuario2", terminal, OUTRA)


def _visto(cliente: TestClient) -> dict[str, str]:
    return {"id": cliente.get(SESSAO).json()["aviso_convite"]["id"]}


# ---------------------------------------------------------------------------- registro e aviso


def test_aviso_aparece_para_a_pessoa_alvo_e_so_para_ela(
    ana: TestClient, beto: TestClient, app: object, cofre: Path
) -> None:
    assert beto.get(SESSAO).json()["aviso_convite"] is None
    _gerar(ana)
    aviso = beto.get(SESSAO).json()["aviso_convite"]
    assert aviso["por"] == "usuario1"
    assert aviso["por_nome"] == "Usuario 1"
    assert set(aviso) == {"id", "por", "por_nome", "em", "expira"}
    assert ana.get(SESSAO).json()["aviso_convite"] is None
    assert "codigo" not in beto.get(SESSAO).text
    # continua aparecendo até ser visto
    assert beto.get(SESSAO).json()["aviso_convite"] is not None


def test_aviso_some_depois_de_visto_mas_o_convite_segue(
    ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    codigo = _gerar(ana).json()["codigo"]
    assert beto.post(VISTO, json=_visto(beto)).json() == {"ok": True}
    assert beto.get(SESSAO).json()["aviso_convite"] is None
    assert json.loads(_registro(cofre).read_text())["convites"][0]["visto"] is True
    credenciais.definir_senha_com_convite(cofre, "usuario2", codigo, OUTRA)  # ainda vale


def test_visto_sem_aviso_nao_faz_nada(beto: TestClient, cofre: Path) -> None:
    assert beto.post(VISTO, json={"id": "x" * 32}).status_code == 200
    assert not _registro(cofre).exists()


def test_visto_de_um_nao_apaga_o_aviso_de_outro(
    app: object, ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    carla = _logado(app, cofre, "usuario3")
    _gerar(ana, pessoa="usuario2")
    _gerar(ana, pessoa="usuario3")
    assert carla.post(VISTO, json=_visto(carla)).status_code == 200
    assert beto.get(SESSAO).json()["aviso_convite"] is not None
    assert carla.get(SESSAO).json()["aviso_convite"] is None


def test_aviso_some_quando_o_convite_e_usado_trocado_ou_vence(
    app: object, ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    _gerar(ana)
    depois = datetime.now(UTC) + timedelta(days=8)
    assert convites.aviso_para(cofre, "usuario2") is not None
    assert convites.aviso_para(cofre, "usuario2", agora=depois) is None
    # o terminal troca tudo
    emitir_convite(cofre, "usuario2")
    assert convites.aviso_para(cofre, "usuario2") is None


def test_aviso_some_quando_o_convite_e_usado(
    app: object, ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    codigo = _gerar(ana).json()["codigo"]
    uso = novo_cliente(app)  # type: ignore[arg-type]
    uso.post(PRIMEIRO, json={"pessoa": "usuario2", "convite": codigo, "senha": OUTRA})
    assert uso.get(SESSAO).json()["aviso_convite"] is None
    assert convites.aviso_para(cofre, "usuario2") is None


def test_o_aviso_mostra_quem_gerou_por_ultimo(
    app: object, ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    carla = _logado(app, cofre, "usuario3")
    _gerar(ana)
    _gerar(carla)
    assert beto.get(SESSAO).json()["aviso_convite"]["por"] == "usuario3"
    assert len(json.loads(_registro(cofre).read_text())["convites"]) == 2  # nada é apagado


def test_registro_guarda_so_as_ultimas_linhas(ana: TestClient, cofre: Path) -> None:
    for _ in range(3):
        assert _gerar(ana).status_code == 200
    linhas = json.loads(_registro(cofre).read_text())["convites"]
    assert len(linhas) == 3 <= convites.MAXIMO_LINHAS


def test_registro_corrompido_nunca_e_sobrescrito_e_nenhum_convite_nasce(
    ana: TestClient, cofre: Path
) -> None:
    _registro(cofre).write_text("isto não é json", encoding="utf-8")
    antes = (cofre / "_karu/credenciais.json").read_bytes()
    r = _gerar(ana)
    assert r.status_code == 500
    assert r.json() == {"detail": "Não foi possível gerar o convite."}
    assert _registro(cofre).read_text() == "isto não é json"
    assert (cofre / "_karu/credenciais.json").read_bytes() == antes


def test_registro_symlink_e_recusado(ana: TestClient, cofre: Path, tmp_path: Path) -> None:
    alvo = tmp_path / "alvo.json"
    alvo.write_text("x", encoding="utf-8")
    os.symlink(alvo, _registro(cofre))
    assert _gerar(ana).status_code == 500
    assert alvo.read_text() == "x"


def test_aviso_com_registro_ilegivel_nao_derruba_quem_sou_eu(
    ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    _gerar(ana)
    _registro(cofre).write_text("lixo", encoding="utf-8")
    r = beto.get(SESSAO)
    assert r.status_code == 200
    assert r.json()["aviso_convite"] is None


def test_falha_ao_emitir_desfaz_a_linha(
    ana: TestClient, cofre: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def quebrar(*_: object, **__: object) -> None:
        raise OSError("falha em /algum/lugar")

    monkeypatch.setattr(credenciais, "emitir_convite_do_portal", quebrar)
    r = _gerar(ana)
    assert r.status_code == 500
    assert "/algum/lugar" not in r.text
    assert json.loads(_registro(cofre).read_text())["convites"] == []


def test_credenciais_aceitam_so_registro_de_texto_curto(cofre: Path) -> None:
    emitir_convite(cofre, "usuario1")
    arquivo = cofre / "_karu/credenciais.json"
    dados = json.loads(arquivo.read_text())
    dados["pessoas"]["usuario1"]["convite"]["registro"] = 123
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    with pytest.raises(credenciais.ErroCredenciais):
        verificar_senha(cofre, "usuario1", SENHA)


# ---------------------------------------------------------------------------- concorrência


def test_rajada_de_reautenticacao_admite_so_cinco_hashes(
    cofre: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    auth = Autenticador(cofre, tmp_path / "estado")
    emitir = credenciais.emitir_convite
    codigo, _ = emitir(cofre, "usuario1")
    credenciais.definir_senha_com_convite(cofre, "usuario1", codigo, SENHA)
    pessoa = auth.pessoas()[0]

    chamadas = 0
    trava = threading.Lock()
    original = credenciais.verificar_senha

    def contar(*args: object, **kw: object) -> int | None:
        nonlocal chamadas
        with trava:
            chamadas += 1
        return original(*args, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(credenciais, "verificar_senha", contar)
    largada = threading.Barrier(12)

    def tentar(_: int) -> str:
        largada.wait()
        try:
            auth.reautenticar(pessoa, "senha-errada-qualquer", ip="10.0.0.1")
        except EntradaRecusada:
            return "recusada"
        except ExcessoDeTentativas:
            return "limite"
        return "ok"

    with ThreadPoolExecutor(12) as pool:
        resultados = list(pool.map(tentar, range(12)))
    assert resultados.count("recusada") == 5
    assert resultados.count("limite") == 7
    assert chamadas == 5
    # outro IP continua livre (o limite por IP é por IP; o par é por pessoa+IP)
    auth.reautenticar(pessoa, SENHA, ip="10.0.0.2")


def test_limite_por_ip_soma_pessoas_diferentes(
    app: object, cofre: Path, ana: TestClient, beto: TestClient
) -> None:
    for _ in range(3):
        assert _gerar(ana, senha="errada-errada-1").status_code == 401
    for _ in range(2):
        assert _gerar(beto, pessoa="usuario1", senha="errada-errada-2").status_code == 401
    # cinco erros do mesmo IP: a próxima de qualquer um é barrada
    assert _gerar(ana).status_code == 429
    assert _gerar(beto, pessoa="usuario1").status_code == 429


def test_dois_pedidos_ao_mesmo_tempo_deixam_um_convite_valido(
    app: object, ana: TestClient, beto: TestClient, cofre: Path
) -> None:
    codigos: list[str] = []

    def pedir(_: int) -> None:
        r = _gerar(ana)
        if r.status_code == 200:
            codigos.append(r.json()["codigo"])

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(pedir, range(4)))
    assert len(codigos) == 4
    validos = 0
    for codigo in codigos:
        try:
            credenciais.definir_senha_com_convite(
                cofre, "usuario2", codigo, OUTRA, agora=datetime.now(UTC)
            )
        except credenciais.ConviteInvalido:
            continue
        validos += 1
        break
    assert validos == 1
    assert len(json.loads(_registro(cofre).read_text())["convites"]) == 4


# ---------------------------------------------------------------------------- nada de segredo


def test_erros_nao_trazem_codigo_senha_nem_caminho(
    ana: TestClient, cofre: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    respostas = [
        _gerar(ana, senha="senha-errada-secreta"),
        _gerar(ana, pessoa="usuario1"),
        _gerar(ana, pessoa="ninguem"),
        ana.post(URL, json={"pessoa": "usuario2", "senha_atual": SENHA, "x": 1}),
    ]
    for r in respostas:
        assert "senha-errada-secreta" not in r.text
        assert str(tmp_path) not in r.text
    assert "senha-errada-secreta" not in caplog.text
    assert SENHA not in caplog.text


# ---------------------------------------------------------------------------- R1: retenção


def _linhas(cofre: Path) -> list[dict[str, object]]:
    return json.loads(_registro(cofre).read_text())["convites"]


def test_200_geracoes_para_outra_pessoa_nao_apagam_o_registro_do_primeiro_alvo(
    ana: TestClient, beto: TestClient, app: object, cofre: Path
) -> None:
    """A sonda do portão: o convite de usuario2 segue com registro e aviso."""
    _logado(app, cofre, "usuario3")
    _gerar(ana, pessoa="usuario2")
    alvo, _ = credenciais.convite_do_portal(cofre, "usuario2")  # type: ignore[misc]
    for _ in range(convites.MAXIMO_LINHAS + 5):
        assert _gerar(ana, pessoa="usuario3").status_code == 200
    linhas = _linhas(cofre)
    assert any(x["id"] == alvo for x in linhas)
    assert len(linhas) <= convites.MAXIMO_LINHAS
    assert beto.get(SESSAO).json()["aviso_convite"]["id"] == alvo


def test_convites_substituidos_saem_e_o_ativo_fica(
    ana: TestClient, cofre: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(convites, "MAXIMO_LINHAS", 5)
    for _ in range(12):
        assert _gerar(ana).status_code == 200
    ativo, _ = credenciais.convite_do_portal(cofre, "usuario2")  # type: ignore[misc]
    linhas = _linhas(cofre)
    assert len(linhas) <= 5
    assert linhas[-1]["id"] == ativo


def test_teto_so_com_ativos_recusa_gerar_e_nao_perde_nada(
    app: object, ana: TestClient, beto: TestClient, cofre: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _logado(app, cofre, "usuario3")
    monkeypatch.setattr(convites, "MAXIMO_LINHAS", 2)
    assert _gerar(ana, pessoa="usuario2").status_code == 200
    assert _gerar(ana, pessoa="usuario3").status_code == 200
    antes = _registro(cofre).read_bytes()
    credenciais_antes = (cofre / "_karu/credenciais.json").read_bytes()
    r = _gerar(ana, pessoa="usuario3")
    assert r.status_code == 409
    assert "ativos demais" in r.json()["detail"]
    assert _registro(cofre).read_bytes() == antes
    assert (cofre / "_karu/credenciais.json").read_bytes() == credenciais_antes
    assert beto.get(SESSAO).json()["aviso_convite"] is not None


def test_usado_e_vencido_liberam_espaco(
    app: object, ana: TestClient, beto: TestClient, cofre: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _logado(app, cofre, "usuario3")
    monkeypatch.setattr(convites, "MAXIMO_LINHAS", 2)
    codigo = _gerar(ana, pessoa="usuario2").json()["codigo"]
    _gerar(ana, pessoa="usuario3")
    credenciais.definir_senha_com_convite(cofre, "usuario2", codigo, OUTRA)  # usado
    assert _gerar(ana, pessoa="usuario3").status_code == 200  # substitui o de usuario3
    assert len(_linhas(cofre)) == 2
    depois = datetime.now(UTC) + timedelta(days=8)  # vencido
    novo, _ = convites.gerar(cofre, "usuario1", "usuario2", agora=depois)
    assert novo
    assert {x["para"] for x in _linhas(cofre)} == {"usuario2"}


def test_aviso_ja_visto_deixa_de_ser_ativo_apenas_ao_usar_ou_vencer(
    ana: TestClient, beto: TestClient, cofre: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(convites, "MAXIMO_LINHAS", 2)
    _gerar(ana)
    beto.post(VISTO, json=_visto(beto))
    _gerar(ana)  # substitui; a linha vista antiga sai
    assert len(_linhas(cofre)) <= 2
    assert beto.get(SESSAO).json()["aviso_convite"] is not None


def test_visto_com_identificador_antigo_nao_marca_o_aviso_novo(
    ana: TestClient, beto: TestClient
) -> None:
    _gerar(ana)
    antigo = _visto(beto)
    _gerar(ana)
    novo = _visto(beto)
    assert antigo != novo
    assert beto.post(VISTO, json=antigo).status_code == 200
    assert beto.get(SESSAO).json()["aviso_convite"]["id"] == novo["id"]
    assert beto.post(VISTO, json=novo).status_code == 200
    assert beto.get(SESSAO).json()["aviso_convite"] is None


def test_visto_exige_o_identificador(ana: TestClient, beto: TestClient) -> None:
    _gerar(ana)
    assert beto.post(VISTO).status_code == 422
    assert beto.post(VISTO, json={"id": ""}).status_code == 422
    assert beto.get(SESSAO).json()["aviso_convite"] is not None


# ---------------------------------------------------------------------------- R2: concorrência


def test_poda_concorrente_espera_a_emissao_em_andamento(
    app: object, ana: TestClient, beto: TestClient, cofre: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A intercalação do portão: com o registro no teto, outra geração não pode podar a linha de
    um convite que ainda está sendo emitido."""
    _logado(app, cofre, "usuario3")
    monkeypatch.setattr(convites, "MAXIMO_LINHAS", 3)
    for _ in range(2):
        convites.gerar(cofre, "usuario1", "usuario3")
    gravada = threading.Event()
    liberar = threading.Event()
    original = credenciais.emitir_convite_do_portal

    def emitir(*args, **kwargs):  # type: ignore[no-untyped-def]
        if args[1] == "usuario2":
            gravada.set()
            assert liberar.wait(timeout=10)
        return original(*args, **kwargs)

    monkeypatch.setattr(credenciais, "emitir_convite_do_portal", emitir)
    resultados: dict[str, object] = {}

    def gerar(chave: str, para: str) -> None:
        resultados[chave] = convites.gerar(cofre, "usuario1", para)

    primeiro = threading.Thread(target=gerar, args=("a", "usuario2"))
    primeiro.start()
    assert gravada.wait(timeout=10)  # linha gravada, convite ainda não emitido
    segundo = threading.Thread(target=gerar, args=("b", "usuario3"))
    segundo.start()
    segundo.join(timeout=0.5)
    assert segundo.is_alive()  # espera a trava: não poda no meio da emissão
    liberar.set()
    primeiro.join(timeout=10)
    segundo.join(timeout=10)
    assert set(resultados) == {"a", "b"}
    ativo, _ = credenciais.convite_do_portal(cofre, "usuario2")  # type: ignore[misc]
    assert any(x["id"] == ativo for x in _linhas(cofre))
    assert beto.get(SESSAO).json()["aviso_convite"]["id"] == ativo


def test_emissao_que_falha_tira_a_propria_linha_e_solta_a_trava(
    ana: TestClient, cofre: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _gerar(ana)
    antes = _linhas(cofre)

    def falha(*_a: object, **_k: object) -> None:
        raise credenciais.ErroCredenciais("falha simulada")

    monkeypatch.setattr(credenciais, "emitir_convite_do_portal", falha)
    with pytest.raises(credenciais.ErroCredenciais):
        convites.gerar(cofre, "usuario1", "usuario2")
    assert _linhas(cofre) == antes
    monkeypatch.undo()
    assert _gerar(ana).status_code == 200  # a trava foi solta
