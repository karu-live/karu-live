"""Login: credenciais, convites, sessões, proteção das rotas, abuso e rede (sem rede de verdade)."""

from __future__ import annotations

import json
import logging
import os
import stat
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any

import pytest
from argon2 import PasswordHasher, Type
from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from karu import cli, credenciais
from karu.api import pessoa_atual
from karu.api.protecao import ROTAS_PUBLICAS
from karu.autenticacao import Autenticador
from karu.credenciais import (
    ConviteInvalido,
    ErroCredenciais,
    SenhaInvalida,
    definir_senha_com_convite,
    emitir_convite,
    pessoas_com_senha,
    verificar_senha,
)
from karu.limite import LimiteTentativas
from karu.membros import Pessoa, criar_configuracao, retirar_pessoa
from karu.rede import ErroRede, descobrir_tailscale, resolver_rede
from karu.sessoes import ErroEstado, hash_token
from tests.ajuda import (
    SENHA,
    app_servidor,
    definir_senha,
    montar,
    novo_cliente,
)

ENTRAR = "/api/v1/sessao/entrar"
PRIMEIRO = "/api/v1/sessao/primeiro-acesso"
SAIR = "/api/v1/sessao/sair"
SESSAO = "/api/v1/sessao"
ERRADA = "senha-errada-qualquer-uma"


class Relogio:
    def __init__(self) -> None:
        self.t = 1_800_000_000.0

    def __call__(self) -> float:
        return self.t

    def avancar(self, segundos: float) -> None:
        self.t += segundos

    @property
    def datetime(self) -> datetime:
        return datetime.fromtimestamp(self.t, UTC)


def _pessoas(n: int) -> list[Pessoa]:
    return [Pessoa(f"usuario{i}", f"usuario{i}", f"Usuario {i}") for i in range(1, n + 1)]


@pytest.fixture
def cofre(tmp_path: Path) -> Path:
    destino = tmp_path / "cofre"
    criar_configuracao(destino, _pessoas(3))
    return destino


@pytest.fixture
def relogio() -> Relogio:
    return Relogio()


@pytest.fixture
def app(cofre: Path, tmp_path: Path, relogio: Relogio) -> FastAPI:
    aplicacao, _ = montar(cofre, tmp_path / "estado", relogio=relogio)
    assert isinstance(aplicacao, FastAPI)
    return aplicacao


@pytest.fixture
def cliente(app: FastAPI) -> TestClient:
    return novo_cliente(app)


def _entrar(cliente: TestClient, pessoa: str = "usuario1", senha: str = SENHA, **extra: Any) -> Any:
    return cliente.post(ENTRAR, json={"pessoa": pessoa, "senha": senha, **extra})


def _arquivo_credenciais(cofre: Path) -> Path:
    return cofre / "_karu" / "credenciais.json"


def _cookie(resposta: Any) -> str:
    return str(resposta.headers["set-cookie"])


# ============================================================================ credenciais


def test_senha_so_como_hash_argon2id_com_parametros_da_biblioteca(
    cofre: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(credenciais, "_HASHER", credenciais._HASHER_PADRAO)
    codigo, _ = emitir_convite(cofre, "usuario1")
    definir_senha_com_convite(cofre, "usuario1", codigo, SENHA)
    texto = _arquivo_credenciais(cofre).read_text(encoding="utf-8")
    guardado = json.loads(texto)["pessoas"]["usuario1"]["senha"]
    assert guardado.startswith("$argon2id$")
    padrao = PasswordHasher()
    assert credenciais._HASHER_PADRAO._parameters == padrao._parameters
    assert credenciais._HASHER_PADRAO._parameters.type is Type.ID
    assert SENHA not in texto
    assert verificar_senha(cofre, "usuario1", SENHA) is not None
    assert verificar_senha(cofre, "usuario1", SENHA + "x") is None


def test_convite_so_como_hash_e_senha_nunca_em_claro(cofre: Path) -> None:
    codigo, _ = emitir_convite(cofre, "usuario1")
    texto = _arquivo_credenciais(cofre).read_text(encoding="utf-8")
    assert codigo not in texto
    assert codigo.replace("-", "") not in texto
    definir_senha_com_convite(cofre, "usuario1", codigo, SENHA)
    texto = _arquivo_credenciais(cofre).read_text(encoding="utf-8")
    assert SENHA not in texto
    assert '"convite"' not in texto  # consumido


def test_arquivo_com_permissao_600_e_sem_temporarios(cofre: Path) -> None:
    emitir_convite(cofre, "usuario1")
    modo = stat.S_IMODE(_arquivo_credenciais(cofre).stat().st_mode)
    assert modo == 0o600
    assert not [p.name for p in (cofre / "_karu").iterdir() if p.name.endswith(".tmp")]


def test_codigo_do_convite_tem_formato_e_entropia(cofre: Path) -> None:
    codigos = {emitir_convite(cofre, "usuario1")[0] for _ in range(20)}
    assert len(codigos) == 20
    for c in codigos:
        grupos = c.split("-")
        assert len(grupos) == 4
        assert all(len(g) == 4 for g in grupos)


def test_convite_vale_7_dias(cofre: Path, relogio: Relogio) -> None:
    codigo, expira = emitir_convite(cofre, "usuario1", agora=relogio.datetime)
    assert expira - relogio.datetime == timedelta(days=7)
    quase = relogio.datetime + timedelta(days=7) - timedelta(seconds=1)
    assert definir_senha_com_convite(cofre, "usuario1", codigo, SENHA, agora=quase) >= 1


@pytest.mark.parametrize("segundos", [0, 1, 3600])
def test_convite_vencido_e_recusado(cofre: Path, relogio: Relogio, segundos: int) -> None:
    codigo, expira = emitir_convite(cofre, "usuario1", agora=relogio.datetime)
    with pytest.raises(ConviteInvalido, match="inválido ou expirado"):
        definir_senha_com_convite(
            cofre, "usuario1", codigo, SENHA, agora=expira + timedelta(seconds=segundos)
        )
    assert verificar_senha(cofre, "usuario1", SENHA) is None


def test_convite_e_de_uso_unico(cofre: Path) -> None:
    codigo, _ = emitir_convite(cofre, "usuario1")
    definir_senha_com_convite(cofre, "usuario1", codigo, SENHA)
    with pytest.raises(ConviteInvalido):
        definir_senha_com_convite(cofre, "usuario1", codigo, "outra-senha-comprida")
    assert verificar_senha(cofre, "usuario1", SENHA) is not None
    assert verificar_senha(cofre, "usuario1", "outra-senha-comprida") is None


def test_convite_de_uma_pessoa_nao_serve_para_outra(cofre: Path) -> None:
    codigo, _ = emitir_convite(cofre, "usuario1")
    emitir_convite(cofre, "usuario2")
    with pytest.raises(ConviteInvalido):
        definir_senha_com_convite(cofre, "usuario2", codigo, SENHA)


@pytest.mark.parametrize(
    "codigo", ["", "AAAA-AAAA-AAAA-AAAA", "x", "a" * 200, "0000-0000-0000-0000", "-"]
)
def test_convite_errado(cofre: Path, codigo: str) -> None:
    emitir_convite(cofre, "usuario1")
    with pytest.raises(ConviteInvalido):
        definir_senha_com_convite(cofre, "usuario1", codigo, SENHA)


def test_codigo_aceita_minusculas_e_sem_hifen(cofre: Path) -> None:
    codigo, _ = emitir_convite(cofre, "usuario1")
    definir_senha_com_convite(cofre, "usuario1", codigo.lower().replace("-", " "), SENHA)
    assert verificar_senha(cofre, "usuario1", SENHA) is not None


def test_convite_novo_invalida_senha_e_convite_anteriores(cofre: Path) -> None:
    primeiro, _ = emitir_convite(cofre, "usuario1")
    definir_senha_com_convite(cofre, "usuario1", primeiro, SENHA)
    antigo, _ = emitir_convite(cofre, "usuario1")
    novo, _ = emitir_convite(cofre, "usuario1")
    assert verificar_senha(cofre, "usuario1", SENHA) is None  # senha caiu
    with pytest.raises(ConviteInvalido):
        definir_senha_com_convite(cofre, "usuario1", antigo, SENHA)  # convite anterior caiu
    definir_senha_com_convite(cofre, "usuario1", novo, "nova-senha-bem-grande")
    assert verificar_senha(cofre, "usuario1", "nova-senha-bem-grande") is not None


def test_convite_so_para_quem_esta_no_cofre(cofre: Path) -> None:
    with pytest.raises(ErroCredenciais, match="não há pessoa"):
        emitir_convite(cofre, "ninguem")
    assert not _arquivo_credenciais(cofre).exists()


@pytest.mark.parametrize(("tamanho", "ok"), [(9, False), (10, True), (256, True), (257, False)])
def test_tamanho_da_senha(cofre: Path, tamanho: int, ok: bool) -> None:
    codigo, _ = emitir_convite(cofre, "usuario1")
    senha = "x" * tamanho
    if ok:
        definir_senha_com_convite(cofre, "usuario1", codigo, senha)
        assert verificar_senha(cofre, "usuario1", senha) is not None
    else:
        with pytest.raises(SenhaInvalida):
            definir_senha_com_convite(cofre, "usuario1", codigo, senha)
        # senha ruim não gasta o convite
        definir_senha_com_convite(cofre, "usuario1", codigo, SENHA)


def test_so_conta_caracteres_nao_bytes(cofre: Path) -> None:
    codigo, _ = emitir_convite(cofre, "usuario1")
    definir_senha_com_convite(cofre, "usuario1", codigo, "é" * 10)


def test_pessoa_sem_senha_nao_entra_e_pessoas_com_senha(cofre: Path) -> None:
    assert pessoas_com_senha(cofre) == []
    emitir_convite(cofre, "usuario1")
    assert verificar_senha(cofre, "usuario1", SENHA) is None
    assert pessoas_com_senha(cofre) == []
    codigo, _ = emitir_convite(cofre, "usuario2")
    definir_senha_com_convite(cofre, "usuario2", codigo, SENHA)
    assert pessoas_com_senha(cofre) == ["usuario2"]


def test_escrita_recusa_symlink_no_arquivo(cofre: Path, tmp_path: Path) -> None:
    emitir_convite(cofre, "usuario1")
    fora = tmp_path / "fora.json"
    fora.write_text("{}", encoding="utf-8")
    _arquivo_credenciais(cofre).unlink()
    _arquivo_credenciais(cofre).symlink_to(fora)
    with pytest.raises(ErroCredenciais):
        emitir_convite(cofre, "usuario1")
    assert fora.read_text(encoding="utf-8") == "{}"
    with pytest.raises(ErroCredenciais):
        verificar_senha(cofre, "usuario1", SENHA)


def test_escrita_recusa_pasta_karu_symlink(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    criar_configuracao(cofre, _pessoas(1))
    fora = tmp_path / "fora"
    fora.mkdir()
    (cofre / "_karu").rename(tmp_path / "guardada")
    (cofre / "_karu").symlink_to(fora, target_is_directory=True)
    with pytest.raises(ErroCredenciais, match="link simbólico"):
        emitir_convite(cofre, "usuario1")
    assert list(fora.iterdir()) == []


def test_arquivo_ilegivel_nunca_e_sobrescrito(cofre: Path) -> None:
    emitir_convite(cofre, "usuario1")
    arquivo = _arquivo_credenciais(cofre)
    for conteudo in (b"isto nao e json", b'{"versao": 2, "pessoas": {}}', b"[]", b"\xff\xfe"):
        arquivo.write_bytes(conteudo)
        with pytest.raises(ErroCredenciais):
            emitir_convite(cofre, "usuario1")
        assert arquivo.read_bytes() == conteudo
        with pytest.raises(ErroCredenciais):
            verificar_senha(cofre, "usuario1", SENHA)


def test_hash_fora_do_formato_e_recusado(cofre: Path) -> None:
    emitir_convite(cofre, "usuario1")
    dados = json.loads(_arquivo_credenciais(cofre).read_text(encoding="utf-8"))
    dados["pessoas"]["usuario1"]["senha"] = "senha-em-claro"
    _arquivo_credenciais(cofre).write_text(json.dumps(dados), encoding="utf-8")
    with pytest.raises(ErroCredenciais):
        verificar_senha(cofre, "usuario1", "senha-em-claro")


def test_dois_primeiros_acessos_ao_mesmo_tempo_so_um_vence(cofre: Path) -> None:
    codigo, _ = emitir_convite(cofre, "usuario1")
    resultados: list[str] = []

    def tentar(senha: str) -> None:
        try:
            definir_senha_com_convite(cofre, "usuario1", codigo, senha)
            resultados.append("ok")
        except ConviteInvalido:
            resultados.append("recusado")

    fios = [threading.Thread(target=tentar, args=(f"senha-numero-{i}-comprida",)) for i in range(6)]
    for f in fios:
        f.start()
    for f in fios:
        f.join()
    assert sorted(resultados) == ["ok"] + ["recusado"] * 5


def test_mensagens_de_erro_nao_carregam_segredo(cofre: Path) -> None:
    codigo, _ = emitir_convite(cofre, "usuario1")
    erros: list[str] = []
    for tentativa in ("AAAA-AAAA-AAAA-AAAA", "curta"):
        with pytest.raises(ErroCredenciais) as e:
            definir_senha_com_convite(cofre, "usuario1", tentativa, "senha-secreta-xyz-1")
        erros.append(str(e.value))
    with pytest.raises(ErroCredenciais) as e:
        definir_senha_com_convite(cofre, "usuario1", codigo, "curta")
    erros.append(str(e.value))
    for texto in erros:
        assert "senha-secreta-xyz-1" not in texto
        assert "AAAA-AAAA" not in texto
        assert codigo not in texto


# ============================================================================ entrar e sessão


def test_primeiro_acesso_cria_a_senha_e_abre_a_sessao(cofre: Path, cliente: TestClient) -> None:
    codigo, _ = emitir_convite(cofre, "usuario1")
    r = cliente.post(PRIMEIRO, json={"pessoa": "usuario1", "convite": codigo, "senha": SENHA})
    assert r.status_code == 200
    assert r.json() == {"id": "usuario1", "nome": "Usuario 1", "ambiente": "usuario1"}
    # `GET /sessao` é o mesmo, mais o aviso de convite (vazio aqui)
    assert cliente.get(SESSAO).json() == {**r.json(), "aviso_convite": None}


def test_entrar_sair_e_quem_sou_eu(cofre: Path, cliente: TestClient) -> None:
    definir_senha(cliente, cofre, "usuario1")
    cliente.cookies.clear()
    assert cliente.get(SESSAO).status_code == 401
    r = _entrar(cliente)
    assert r.status_code == 200
    assert cliente.get(SESSAO).json()["id"] == "usuario1"
    assert cliente.post(SAIR).status_code == 200
    assert cliente.get(SESSAO).status_code == 401


def test_sessao_devolve_id_nome_e_ambiente(cofre: Path, cliente: TestClient) -> None:
    definir_senha(cliente, cofre, "usuario2")
    assert cliente.get(SESSAO).json() == {
        "id": "usuario2",
        "nome": "Usuario 2",
        "ambiente": "usuario2",
        "aviso_convite": None,
    }


def test_sair_derruba_a_sessao_no_servidor(cofre: Path, app: FastAPI, cliente: TestClient) -> None:
    definir_senha(cliente, cofre, "usuario1")
    cookie = cliente.cookies.get("karu_sessao")
    assert cookie
    cliente.post(SAIR)
    outro = novo_cliente(app)
    outro.cookies.set("karu_sessao", cookie)  # quem guardou o cookie não volta a entrar
    assert outro.get("/api/v1/cofre/arvore").status_code == 401


def test_sair_sem_sessao_e_inofensivo(cliente: TestClient) -> None:
    assert cliente.post(SAIR).status_code == 200


def test_cookie_sem_lembrar_e_de_sessao(cofre: Path, cliente: TestClient) -> None:
    definir_senha(cliente, cofre, "usuario1")
    cliente.cookies.clear()
    c = _cookie(_entrar(cliente)).lower()
    assert "httponly" in c
    assert "samesite=strict" in c
    assert "path=/" in c
    assert "max-age" not in c
    assert "expires" not in c
    assert "secure" not in c


def test_cookie_lembrar_dura_30_dias(cofre: Path, cliente: TestClient) -> None:
    definir_senha(cliente, cofre, "usuario1")
    c = _cookie(_entrar(cliente, lembrar=True)).lower()
    assert f"max-age={30 * 24 * 3600}" in c
    assert "httponly" in c
    assert "samesite=strict" in c


def test_cookie_secure_so_com_https(cofre: Path, tmp_path: Path) -> None:
    base = "https://karu.exemplo"
    app_https, _ = montar(cofre, tmp_path / "estado", hosts=("karu.exemplo",), seguro=True)
    cliente = novo_cliente(app_https, base=base)
    codigo, _ = emitir_convite(cofre, "usuario1")
    r = cliente.post(PRIMEIRO, json={"pessoa": "usuario1", "convite": codigo, "senha": SENHA})
    assert r.status_code == 200
    assert "secure" in _cookie(r).lower()
    assert "secure" in _cookie(cliente.post(SAIR)).lower()  # o apagar também
    # em https a origem http não passa
    errado = cliente.post(
        ENTRAR,
        json={"pessoa": "usuario1", "senha": SENHA},
        headers={"Origin": "http://karu.exemplo"},
    )
    assert errado.status_code == 403


def test_sessao_sem_lembrar_expira_em_12_horas_no_servidor(
    cofre: Path, cliente: TestClient, relogio: Relogio
) -> None:
    definir_senha(cliente, cofre, "usuario1")
    relogio.avancar(12 * 3600 - 1)
    assert cliente.get(SESSAO).status_code == 200
    relogio.avancar(2)
    assert cliente.get(SESSAO).status_code == 401


def test_sessao_lembrada_expira_em_30_dias(
    cofre: Path, cliente: TestClient, relogio: Relogio
) -> None:
    definir_senha(cliente, cofre, "usuario1")
    cliente.cookies.clear()
    _entrar(cliente, lembrar=True)
    relogio.avancar(30 * 24 * 3600 - 10)
    assert cliente.get(SESSAO).status_code == 200
    relogio.avancar(20)
    assert cliente.get(SESSAO).status_code == 401


def test_estado_das_sessoes_guarda_so_hash_e_fica_fora_do_cofre(
    cofre: Path, tmp_path: Path, cliente: TestClient
) -> None:
    definir_senha(cliente, cofre, "usuario1")
    token = cliente.cookies.get("karu_sessao")
    assert token
    arquivos = list((tmp_path / "estado").glob("sessoes-*.json"))
    assert len(arquivos) == 1
    texto = arquivos[0].read_text(encoding="utf-8")
    assert token not in texto
    assert hash_token(token) in texto
    assert stat.S_IMODE(arquivos[0].stat().st_mode) == 0o600
    assert not any(p.name.startswith("sessoes") for p in cofre.rglob("*"))


def test_estado_dentro_do_cofre_e_recusado(cofre: Path) -> None:
    with pytest.raises(ErroEstado):
        Autenticador(cofre, cofre / "estado")
    with pytest.raises(ErroEstado):
        Autenticador(cofre, cofre)
    with pytest.raises(ErroEstado):
        Autenticador(cofre / "usuario1", cofre.parent)  # cofre dentro do estado


def test_sessao_sobrevive_a_reinicio_do_servidor(
    cofre: Path, tmp_path: Path, cliente: TestClient
) -> None:
    definir_senha(cliente, cofre, "usuario1")
    token = cliente.cookies.get("karu_sessao")
    assert token
    novo_app, _ = montar(cofre, tmp_path / "estado")
    outro = novo_cliente(novo_app)
    outro.cookies.set("karu_sessao", token)
    assert outro.get(SESSAO).status_code == 200


def test_estado_corrompido_derruba_as_sessoes(
    cofre: Path, tmp_path: Path, cliente: TestClient
) -> None:
    definir_senha(cliente, cofre, "usuario1")
    token = cliente.cookies.get("karu_sessao")
    assert token
    for arquivo in (tmp_path / "estado").glob("sessoes-*.json"):
        arquivo.write_text("lixo", encoding="utf-8")
    novo_app, _ = montar(cofre, tmp_path / "estado")
    outro = novo_cliente(novo_app)
    outro.cookies.set("karu_sessao", token)
    assert outro.get(SESSAO).status_code == 401


def test_tokens_sao_aleatorios_e_longos(cofre: Path, cliente: TestClient) -> None:
    definir_senha(cliente, cofre, "usuario1")
    tokens = set()
    for _ in range(5):
        cliente.cookies.clear()
        _entrar(cliente)
        tokens.add(cliente.cookies.get("karu_sessao"))
    assert len(tokens) == 5
    assert all(t and len(t) >= 43 for t in tokens)  # 32 bytes em base64url


@pytest.mark.parametrize("token", ["", "x", "a" * 500, "../../etc/passwd", "%00", "' OR 1=1 --"])
def test_token_invalido_e_401(app: FastAPI, token: str) -> None:
    cliente = novo_cliente(app)
    cliente.cookies.set("karu_sessao", token)
    assert cliente.get(SESSAO).status_code == 401
    assert cliente.get("/api/v1/cofre/arvore").status_code == 401


def test_convite_novo_derruba_a_sessao_aberta(cofre: Path, cliente: TestClient) -> None:
    definir_senha(cliente, cofre, "usuario1")
    assert cliente.get(SESSAO).status_code == 200
    emitir_convite(cofre, "usuario1")
    assert cliente.get(SESSAO).status_code == 401
    assert _entrar(cliente).status_code == 401  # a senha antiga também caiu


def test_pessoa_retirada_perde_a_sessao(cofre: Path, app: FastAPI) -> None:
    cliente = novo_cliente(app)
    definir_senha(cliente, cofre, "usuario2")
    assert cliente.get("/api/v1/cofre/arvore").status_code == 200
    retirar_pessoa(cofre, "usuario2")
    assert cliente.get("/api/v1/cofre/arvore").status_code == 401
    assert cliente.get(SESSAO).status_code == 401


def test_cada_pessoa_tem_a_propria_sessao(cofre: Path, app: FastAPI) -> None:
    a, b = novo_cliente(app), novo_cliente(app)
    definir_senha(a, cofre, "usuario1")
    definir_senha(b, cofre, "usuario2")
    assert a.get(SESSAO).json()["id"] == "usuario1"
    assert b.get(SESSAO).json()["id"] == "usuario2"


def test_senha_de_uma_pessoa_nao_abre_outra(cofre: Path, cliente: TestClient) -> None:
    definir_senha(cliente, cofre, "usuario1")
    cliente.cookies.clear()
    assert _entrar(cliente, "usuario2").status_code == 401


# ============================================================================ mensagens


def _corpo(r: Any) -> Any:
    return (r.status_code, r.json())


def test_mensagem_generica_para_todo_tipo_de_erro(cofre: Path, app: FastAPI) -> None:
    definir_senha(novo_cliente(app), cofre, "usuario1")
    emitir_convite(cofre, "usuario3")  # usuario3: sem senha ainda
    respostas = [
        _corpo(_entrar(novo_cliente(app, ip=f"10.0.0.{i}"), pessoa, senha))
        for i, (pessoa, senha) in enumerate(
            [
                ("usuario1", ERRADA),  # senha errada
                ("ninguem", SENHA),  # pessoa inexistente
                ("usuario3", SENHA),  # pessoa sem senha
                ("usuario1", "x" * 300),  # senha gigante
                ("u" * 64, SENHA),  # id no limite do tamanho
            ]
        )
    ]
    assert respostas[0] == (401, {"detail": "Pessoa ou senha incorretas."})
    assert all(r == respostas[0] for r in respostas)


def test_convite_errado_tem_mensagem_unica(cofre: Path, cliente: TestClient) -> None:
    emitir_convite(cofre, "usuario1")
    respostas = [
        _corpo(cliente.post(PRIMEIRO, json={"pessoa": p, "convite": c, "senha": SENHA}))
        for p, c in [
            ("usuario1", "AAAA-AAAA-AAAA-AAAA"),
            ("ninguem", "AAAA-AAAA-AAAA-AAAA"),
            ("usuario2", "AAAA-AAAA-AAAA-AAAA"),
            ("usuario1", "x" * 300),
        ]
    ]
    assert respostas[0] == (401, {"detail": "Convite inválido ou expirado."})
    assert all(r == respostas[0] for r in respostas)


def test_senha_curta_no_primeiro_acesso_nao_gasta_o_convite(
    cofre: Path, cliente: TestClient
) -> None:
    codigo, _ = emitir_convite(cofre, "usuario1")
    r = cliente.post(PRIMEIRO, json={"pessoa": "usuario1", "convite": codigo, "senha": "curta"})
    assert r.status_code == 400
    assert "10 a 256" in r.json()["detail"]
    r = cliente.post(PRIMEIRO, json={"pessoa": "usuario1", "convite": codigo, "senha": SENHA})
    assert r.status_code == 200


def test_pedido_malformado_nao_devolve_a_entrada(cliente: TestClient) -> None:
    segredo = "SEGREDO-DO-TESTE-12345"
    for corpo in (
        {"pessoa": 1, "senha": segredo},
        {"pessoa": "usuario1", "senha": segredo, "extra": segredo},
        {"pessoa": "usuario1", "senha": segredo, "lembrar": "true"},
        {"pessoa": "usuario1"},
        {"pessoa": "u" * 100, "senha": segredo},
        [segredo],
    ):
        r = cliente.post(ENTRAR, json=corpo)
        assert r.status_code == 422
        assert r.json() == {"detail": "Pedido inválido."}
        assert segredo not in r.text
    r = cliente.post(
        ENTRAR,
        content=b"nao e json " + segredo.encode(),
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 422
    assert segredo not in r.text


def test_corpo_grande_demais_e_recusado(cliente: TestClient) -> None:
    r = cliente.post(ENTRAR, json={"pessoa": "usuario1", "senha": "x" * 20000})
    assert r.status_code == 413


def test_corpo_em_pedacos_tambem_tem_limite(cliente: TestClient) -> None:
    def pedacos() -> Any:
        for _ in range(10):
            yield b"x" * 2000

    r = cliente.post(ENTRAR, content=pedacos(), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_nada_secreto_vai_para_o_log(
    cofre: Path, app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    cliente = novo_cliente(app)
    codigo, _ = emitir_convite(cofre, "usuario1")
    cliente.post(PRIMEIRO, json={"pessoa": "usuario1", "convite": codigo, "senha": SENHA})
    token = cliente.cookies.get("karu_sessao")
    _entrar(cliente, senha=ERRADA)
    cliente.post(ENTRAR, json={"pessoa": "usuario1"})
    cliente.post(SAIR)
    texto = caplog.text
    for segredo in (SENHA, ERRADA, codigo, codigo.replace("-", ""), token):
        assert segredo
        assert segredo not in texto


# ============================================================================ proteção das rotas


def _rotas_da_api(rotas: Any) -> list[tuple[str, str]]:
    """(método, caminho) de toda rota registrada, inclusive as de routers incluídos."""
    achadas: list[tuple[str, str]] = []
    for rota in rotas:
        if isinstance(rota, APIRoute):
            achadas.extend((m, rota.path) for m in rota.methods)
        elif hasattr(rota, "original_router"):
            achadas.extend(_rotas_da_api(rota.original_router.routes))
    return achadas


def test_toda_rota_de_dados_registrada_responde_401_sem_sessao(app: FastAPI) -> None:
    cliente = novo_cliente(app)
    rotas = sorted(set(_rotas_da_api(app.routes)))
    # a descoberta tem de enxergar as rotas dos dois lugares (app e router incluído)
    caminhos = {c for _, c in rotas}
    assert {
        "/api/v1/cofre/arvore",
        "/api/v1/cofre/nota",
        "/api/v1/busca",
        "/api/v1/sessao",
    } <= caminhos
    assert caminhos >= ROTAS_PUBLICAS
    for metodo, caminho in rotas:
        if not caminho.startswith("/api/") or caminho in ROTAS_PUBLICAS:
            continue
        exemplo = caminho.replace("{", "").replace("}", "")
        r = cliente.request(metodo, exemplo)
        assert r.status_code == 401, f"{metodo} {caminho} respondeu {r.status_code}"


def test_todo_caminho_do_openapi_tambem_responde_401(app: FastAPI) -> None:
    cliente = novo_cliente(app)
    for caminho, metodos in app.openapi()["paths"].items():
        if caminho in ROTAS_PUBLICAS:
            continue
        for metodo in metodos:
            assert cliente.request(metodo.upper(), caminho).status_code == 401


def test_rotas_publicas_sao_so_as_de_entrada() -> None:
    assert {
        "/api/v1/sessao/entrar",
        "/api/v1/sessao/primeiro-acesso",
        "/api/v1/sessao/sair",
    } == ROTAS_PUBLICAS


def test_rota_futura_esquecida_fica_protegida_por_padrao(
    cofre: Path, tmp_path: Path, app: FastAPI
) -> None:
    @app.get("/api/v1/cofre/futura")
    def futura() -> dict[str, str]:  # nova rota de dados, sem nenhuma proteção própria
        return {"segredo": "dado"}

    @app.post("/api/v1/escrita/futura")
    def escrita() -> dict[str, str]:
        return {"ok": "sim"}

    cliente = novo_cliente(app)
    assert cliente.get("/api/v1/cofre/futura").status_code == 401
    assert cliente.post("/api/v1/escrita/futura").status_code == 401
    definir_senha(cliente, cofre, "usuario1")
    assert cliente.get("/api/v1/cofre/futura").json() == {"segredo": "dado"}


def test_caminhos_estranhos_da_api_sem_sessao_nao_passam(app: FastAPI) -> None:
    cliente = novo_cliente(app)
    for caminho in (
        "/api/v1/cofre/arvore/",
        "//api/v1/cofre/arvore",
        "/./api/v1/cofre/arvore",
        "/API/v1/cofre/arvore",
        "/api/v1//cofre/arvore",
        "/api/v1/cofre/arvore%2f",
        "/api/./v1/cofre/arvore",
        "/api/v1/cofre/../cofre/arvore",
        "/api/v1/cofre/arvore;x",
        "/api",
        "/api/",
        "/api/v1/nao-existe",
    ):
        r = cliente.get(caminho, follow_redirects=False)
        assert r.status_code in (401, 404, 307, 308), caminho
        assert "ambientes" not in r.text, caminho


def test_gancho_de_autoria_expoe_a_pessoa_da_sessao(
    cofre: Path, tmp_path: Path, app: FastAPI
) -> None:
    @app.get("/api/v1/cofre/quem")
    def quem(pessoa: Annotated[Pessoa, Depends(pessoa_atual)]) -> dict[str, str]:
        return {"autor": pessoa.id, "nome": pessoa.nome}

    a, b = novo_cliente(app), novo_cliente(app)
    definir_senha(a, cofre, "usuario1")
    definir_senha(b, cofre, "usuario3")
    assert a.get("/api/v1/cofre/quem").json() == {"autor": "usuario1", "nome": "Usuario 1"}
    assert b.get("/api/v1/cofre/quem").json() == {"autor": "usuario3", "nome": "Usuario 3"}


def test_dados_com_sessao_funcionam(cofre: Path, cliente: TestClient) -> None:
    definir_senha(cliente, cofre, "usuario1")
    assert cliente.get("/api/v1/cofre/arvore").status_code == 200


def test_api_sem_cache(cofre: Path, cliente: TestClient) -> None:
    assert cliente.get(SESSAO).headers["cache-control"] == "no-store"
    definir_senha(cliente, cofre, "usuario1")
    assert cliente.get("/api/v1/cofre/arvore").headers["cache-control"] == "no-store"
    assert _entrar(cliente).headers["cache-control"] == "no-store"


def test_sem_paginas_de_documentacao(app: FastAPI) -> None:
    cliente = novo_cliente(app)
    for caminho in ("/docs", "/redoc", "/openapi.json"):
        assert cliente.get(caminho).status_code == 404


def test_nao_ha_rota_que_liste_as_pessoas(cofre: Path, cliente: TestClient) -> None:
    """Os nomes só aparecem depois de entrar; a tela de entrada pede o identificador digitado."""
    r = cliente.get("/api/v1/sessao/pessoas")
    assert r.status_code == 401
    assert "Usuario" not in r.text
    definir_senha(cliente, cofre, "usuario1")
    r = cliente.get("/api/v1/sessao/pessoas")
    assert r.status_code == 404
    assert "usuario2" not in r.text


def test_portal_estatico_carrega_sem_sessao(cofre: Path, tmp_path: Path) -> None:
    portal = tmp_path / "dist"
    portal.mkdir()
    (portal / "index.html").write_text("<title>Karu</title>", encoding="utf-8")
    cliente = novo_cliente(app_servidor(cofre, portal))
    assert cliente.get("/").status_code == 200
    assert cliente.get("/api/v1/cofre/arvore").status_code == 401


# ============================================================================ CSRF


@pytest.mark.parametrize("rota", [ENTRAR, PRIMEIRO, SAIR])
@pytest.mark.parametrize(
    "origem",
    [
        None,
        "null",
        "",
        "https://mal.exemplo",
        "http://mal.exemplo",
        "https://127.0.0.1",  # esquema errado
        "http://127.0.0.1:9999",  # porta diferente do Host
        "http://127.0.0.1.mal.exemplo",
        "http://usuario@127.0.0.1",
        "http://127.0.0.1/caminho",
        "ftp://127.0.0.1",
    ],
)
def test_post_com_origem_errada_e_403(cliente: TestClient, rota: str, origem: str | None) -> None:
    cabecalhos = {"Origin": origem} if origem is not None else {}
    cliente.headers.pop("Origin", None)
    r = cliente.post(rota, json={"pessoa": "usuario1", "senha": SENHA}, headers=cabecalhos)
    assert r.status_code == 403
    assert r.json() == {"detail": "Origem não aceita."}


def test_post_entre_sites_e_403_mesmo_com_origem_igual(cliente: TestClient) -> None:
    r = cliente.post(
        ENTRAR,
        json={"pessoa": "usuario1", "senha": SENHA},
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert r.status_code == 403


def test_origem_igual_ao_host_passa(cliente: TestClient) -> None:
    for origem in ("http://127.0.0.1", "http://127.0.0.1/"):
        r = cliente.post(
            ENTRAR, json={"pessoa": "usuario1", "senha": SENHA}, headers={"Origin": origem}
        )
        assert r.status_code == 401  # passou na origem, falhou na senha (não há senha ainda)


def test_host_que_nao_e_aceito_nao_passa_nem_com_origem_igual(cofre: Path, tmp_path: Path) -> None:
    app_, _ = montar(cofre, tmp_path / "estado")
    cliente = novo_cliente(app_, base="http://mal.exemplo")
    r = cliente.post(ENTRAR, json={"pessoa": "usuario1", "senha": SENHA})
    assert r.status_code == 403


@pytest.mark.parametrize("metodo", ["PUT", "PATCH", "DELETE", "POST", "OPTIONS"])
def test_metodo_que_muda_estado_exige_origem(app: FastAPI, metodo: str) -> None:
    cliente = novo_cliente(app)
    cliente.headers.pop("Origin", None)
    for caminho in ("/api/v1/cofre/arvore", "/api/v1/cofre/futura", ENTRAR):
        assert cliente.request(metodo, caminho).status_code == 403


def test_get_nao_exige_origem(app: FastAPI) -> None:
    cliente = novo_cliente(app)
    cliente.headers.pop("Origin", None)
    assert cliente.get(SESSAO).status_code == 401  # 401 de sessão, não 403


# ============================================================================ limite de tentativas


def test_cinco_erros_bloqueiam_ate_a_senha_certa(
    cofre: Path, app: FastAPI, relogio: Relogio
) -> None:
    definir_senha(novo_cliente(app), cofre, "usuario1")
    cliente = novo_cliente(app)
    for _ in range(5):
        assert _entrar(cliente, senha=ERRADA).status_code == 401
    r = _entrar(cliente, senha=SENHA)  # a certa também é recusada enquanto bloqueado
    assert r.status_code == 429
    assert r.json() == {"detail": "Muitas tentativas. Tente de novo em instantes."}
    assert int(r.headers["retry-after"]) >= 1
    assert cliente.get(SESSAO).status_code == 401


def test_bloqueado_nao_gasta_hash(
    cofre: Path, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    cliente = novo_cliente(app)
    for _ in range(5):
        _entrar(cliente, senha=ERRADA)
    chamadas: list[str] = []
    original = credenciais.verificar_senha
    monkeypatch.setattr(
        "karu.autenticacao.credenciais.verificar_senha",
        lambda *a, **k: (chamadas.append("hash"), original(*a, **k))[1],
    )
    for _ in range(20):
        assert _entrar(cliente, senha=SENHA).status_code == 429
    assert chamadas == []


def test_espera_cresce_a_cada_bloqueio(cofre: Path, app: FastAPI, relogio: Relogio) -> None:
    definir_senha(novo_cliente(app), cofre, "usuario1")
    cliente = novo_cliente(app)
    esperas = []
    for _ in range(3):
        for _ in range(5):
            _entrar(cliente, senha=ERRADA)
        r = _entrar(cliente, senha=ERRADA)
        assert r.status_code == 429
        esperas.append(int(r.headers["retry-after"]))
        relogio.avancar(esperas[-1] + 1)
        assert _entrar(cliente, senha=ERRADA).status_code == 401  # voltou a poder tentar
    assert esperas[0] < esperas[1] < esperas[2]
    assert esperas[0] <= 31


def test_depois_da_espera_a_senha_certa_entra(cofre: Path, app: FastAPI, relogio: Relogio) -> None:
    definir_senha(novo_cliente(app), cofre, "usuario1")
    cliente = novo_cliente(app)
    for _ in range(5):
        _entrar(cliente, senha=ERRADA)
    relogio.avancar(31)
    assert _entrar(cliente, senha=SENHA).status_code == 200


def test_erros_espalhados_em_mais_de_um_minuto_nao_bloqueiam(
    cofre: Path, app: FastAPI, relogio: Relogio
) -> None:
    cliente = novo_cliente(app)
    for _ in range(12):
        assert _entrar(cliente, senha=ERRADA).status_code == 401
        relogio.avancar(20)  # 3 por minuto


def test_limite_por_ip_vale_para_pessoas_diferentes(app: FastAPI) -> None:
    cliente = novo_cliente(app, ip="203.0.113.7")
    for i in range(5):
        assert _entrar(cliente, f"pessoa-{i}", ERRADA).status_code == 401
    assert _entrar(cliente, "usuario1", ERRADA).status_code == 429
    outro_ip = novo_cliente(app, ip="203.0.113.8")
    assert _entrar(outro_ip, "usuario1", ERRADA).status_code == 401


def test_bloqueio_vale_para_o_par_pessoa_e_ip_nao_para_a_pessoa_inteira(
    cofre: Path, app: FastAPI
) -> None:
    definir_senha(novo_cliente(app, ip="192.0.2.1"), cofre, "usuario1")
    atacante = novo_cliente(app, ip="198.51.100.1")
    for _ in range(5):
        assert _entrar(atacante, "usuario1", ERRADA).status_code == 401
    assert _entrar(atacante, "usuario1", ERRADA).status_code == 429  # o par está bloqueado
    # a própria pessoa, de outro aparelho (outro IP), entra normalmente
    dona = novo_cliente(app, ip="192.0.2.77")
    assert _entrar(dona, "usuario1", SENHA).status_code == 200


def test_cada_par_tem_a_propria_conta_mas_o_ip_continua_limitado(app: FastAPI) -> None:
    ip = "203.0.113.50"
    cliente = novo_cliente(app, ip=ip)
    for pessoa in ("usuario1", "usuario1", "usuario2", "usuario2", "usuario3"):
        assert _entrar(cliente, pessoa, ERRADA).status_code == 401
    # nenhum par passou de 2 erros, mas o IP somou 5
    for pessoa in ("usuario1", "usuario2", "usuario3", "ninguem"):
        assert _entrar(cliente, pessoa, ERRADA).status_code == 429


def test_chute_de_convite_tambem_e_limitado(cofre: Path, cliente: TestClient) -> None:
    codigo, _ = emitir_convite(cofre, "usuario1")
    for _ in range(5):
        r = cliente.post(
            PRIMEIRO, json={"pessoa": "usuario1", "convite": "AAAA-AAAA-AAAA-AAAA", "senha": SENHA}
        )
        assert r.status_code == 401
    r = cliente.post(PRIMEIRO, json={"pessoa": "usuario1", "convite": codigo, "senha": SENHA})
    assert r.status_code == 429
    assert verificar_senha(cofre, "usuario1", SENHA) is None


def test_senha_gigante_nao_chega_ao_hash(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    vistas: list[int] = []
    original = credenciais.verificar_senha

    def espiao(cofre: Path, pessoa: str, senha: str) -> int | None:
        vistas.append(len(senha))
        return original(cofre, pessoa, senha)

    monkeypatch.setattr("karu.autenticacao.credenciais.verificar_senha", espiao)
    _entrar(novo_cliente(app), senha="y" * 5000)
    assert vistas
    assert max(vistas) <= credenciais.SENHA_MAXIMO


def test_limite_unitario_janela_escalada_e_teto() -> None:
    t = [1000.0]
    limite = LimiteTentativas(agora=lambda: t[0])
    for _ in range(4):
        limite.erro("a")
    assert limite.espera("a") == 0
    limite.erro("a")
    assert limite.espera("a") == 30
    t[0] += 31
    assert limite.espera("a") == 0
    esperas = []
    for _ in range(10):
        for _ in range(5):
            limite.erro("a")
        esperas.append(limite.espera("a"))
        t[0] += esperas[-1] + 1
    assert esperas == sorted(esperas)
    assert max(esperas) <= 900


def test_limite_acerto_zera_so_as_chaves_pedidas() -> None:
    t = [0.0]
    limite = LimiteTentativas(agora=lambda: t[0])
    for _ in range(4):
        limite.erro("pessoa", "ip")
    limite.acerto("pessoa")
    limite.erro("pessoa", "ip")
    assert limite.espera("pessoa") == 0
    assert limite.espera("ip") > 0  # o IP não se perdoa por acerto de pessoa


def test_limite_tem_teto_de_chaves(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("karu.limite.MAX_CHAVES", 50)
    limite = LimiteTentativas(agora=lambda: 0.0)
    for i in range(500):
        limite.erro(f"chave-{i}")
    assert len(limite._chaves) <= 50


# ============================================================================ rede


def _fixo(ip: str, nome: str | None = "maquina.exemplo.ts.net") -> Any:
    return lambda: (ip, nome)


def test_sem_rede_so_loopback() -> None:
    config = resolver_rede(None, None, None, None)
    assert (config.host, config.seguro) == ("127.0.0.1", False)
    for host in ("0.0.0.0", "::", "192.168.0.10", "localhost", "100.64.0.1", ""):
        with pytest.raises(ErroRede, match="--rede"):
            resolver_rede(None, host, None, None)
    with pytest.raises(ErroRede):
        resolver_rede(None, None, Path("c.pem"), None)


def test_tailscale_escuta_no_ip_e_aceita_o_nome_magicdns() -> None:
    config = resolver_rede("tailscale", None, None, None, descobrir=_fixo("100.101.102.103"))
    assert config.host == "100.101.102.103"
    assert "100.101.102.103" in config.hosts_aceitos
    assert "maquina.exemplo.ts.net" in config.hosts_aceitos
    assert "127.0.0.1" in config.hosts_aceitos
    assert config.seguro is False


def test_tailscale_sem_nome_magicdns() -> None:
    config = resolver_rede("tailscale", None, None, None, descobrir=_fixo("100.64.0.1", None))
    assert config.hosts_aceitos == ("127.0.0.1", "localhost", "100.64.0.1")


@pytest.mark.parametrize(
    "ip",
    [
        "192.168.0.1",
        "10.0.0.1",
        "100.63.255.255",
        "100.128.0.0",
        "8.8.8.8",
        "0.0.0.0",
        "::1",
        "lixo",
        "",
        "100.64.0.1/10",
    ],
)
def test_tailscale_recusa_ip_fora_da_faixa(ip: str) -> None:
    with pytest.raises(ErroRede):
        resolver_rede("tailscale", None, None, None, descobrir=_fixo(ip))


@pytest.mark.parametrize("ip", ["100.64.0.0", "100.127.255.255", "100.100.100.100"])
def test_tailscale_aceita_a_faixa_toda(ip: str) -> None:
    assert resolver_rede("tailscale", None, None, None, descobrir=_fixo(ip)).host == ip


def test_tailscale_nao_aceita_host_nem_certificado(tmp_path: Path) -> None:
    com = _fixo("100.64.0.1")
    with pytest.raises(ErroRede, match="--host"):
        resolver_rede("tailscale", "0.0.0.0", None, None, descobrir=com)
    with pytest.raises(ErroRede, match="https"):
        resolver_rede("tailscale", None, tmp_path / "c", tmp_path / "k", descobrir=com)


def test_tailscale_indisponivel_e_erro_claro(monkeypatch: pytest.MonkeyPatch) -> None:
    def falha(*a: object, **k: object) -> None:
        raise FileNotFoundError("tailscale")

    monkeypatch.setattr("karu.rede.subprocess.run", falha)
    with pytest.raises(ErroRede, match="Tailscale"):
        descobrir_tailscale()


def test_descobrir_tailscale_usa_ip_4_e_o_nome_do_status(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[list[str]] = []

    class Saida:
        def __init__(self, stdout: str) -> None:
            self.stdout = stdout

    def falso(cmd: list[str], **kw: object) -> Saida:
        chamadas.append(cmd)
        assert kw.get("shell") is None  # nunca por shell
        if cmd[:3] == ["tailscale", "ip", "-4"]:
            return Saida("100.90.80.70\n")
        return Saida(json.dumps({"Self": {"DNSName": "minha-maquina.exemplo.ts.net."}}))

    monkeypatch.setattr("karu.rede.subprocess.run", falso)
    assert descobrir_tailscale() == ("100.90.80.70", "minha-maquina.exemplo.ts.net")
    assert chamadas[0] == ["tailscale", "ip", "-4"]


@pytest.fixture
def tls(tmp_path: Path) -> tuple[Path, Path]:
    cert, chave = tmp_path / "cert.pem", tmp_path / "chave.pem"
    cert.write_text("certificado de teste", encoding="utf-8")
    chave.write_text("chave de teste", encoding="utf-8")
    return cert, chave


def test_https_com_cert_chave_e_host(tls: tuple[Path, Path]) -> None:
    config = resolver_rede("https", "karu.exemplo", *tls)
    assert config.seguro is True
    assert config.host == "karu.exemplo"
    assert config.hosts_aceitos == ("127.0.0.1", "localhost", "karu.exemplo")
    assert (config.cert, config.chave) == tls


def test_https_recusa_o_incompleto(tls: tuple[Path, Path], tmp_path: Path) -> None:
    cert, chave = tls
    for args in (
        (None, cert, chave),  # sem host
        ("0.0.0.0", cert, chave),
        ("::", cert, chave),
        ("*", cert, chave),
        ("karu.exemplo", None, chave),
        ("karu.exemplo", cert, None),
        ("karu.exemplo", tmp_path / "nao-existe.pem", chave),
        ("karu.exemplo", cert, tmp_path),  # pasta
    ):
        with pytest.raises(ErroRede):
            resolver_rede("https", *args)


def test_outra_forma_de_rede_e_recusada() -> None:
    for modo in ("http", "tudo", "publica", "", "TAILSCALE"):
        with pytest.raises(ErroRede, match="não existe"):
            resolver_rede(modo, None, None, None)


# -- pela linha de comando

_ARGS_BASE = ["--portal"]


def _portal(tmp_path: Path) -> Path:
    portal = tmp_path / "dist"
    portal.mkdir(exist_ok=True)
    (portal / "index.html").write_text("<title>Karu</title>", encoding="utf-8")
    return portal


def _servir(cofre: Path, tmp_path: Path, *extra: str) -> int:
    return cli.principal(
        [
            "servir",
            "--cofre",
            str(cofre),
            "--portal",
            str(_portal(tmp_path)),
            "--estado",
            str(tmp_path / "estado"),
            *extra,
        ]
    )


def _simular_uvicorn(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    chamadas: list[dict[str, Any]] = []
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: chamadas.append(kw))
    return chamadas


def test_rede_exige_ao_menos_uma_pessoa_com_senha(
    cofre: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tls: tuple[Path, Path],
) -> None:
    chamadas = _simular_uvicorn(monkeypatch)
    monkeypatch.setattr("karu.rede.descobrir_tailscale", _fixo("100.64.0.9"))
    emitir_convite(cofre, "usuario1")  # convite não é senha
    assert _servir(cofre, tmp_path, "--rede", "tailscale") == 2
    assert "senha definida" in capsys.readouterr().err
    assert (
        _servir(
            cofre,
            tmp_path,
            "--rede",
            "https",
            "--host",
            "karu.exemplo",
            "--cert",
            str(tls[0]),
            "--chave",
            str(tls[1]),
        )
        == 2
    )
    assert chamadas == []


def test_rede_tailscale_sobe_no_ip_do_tailscale(
    cofre: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chamadas = _simular_uvicorn(monkeypatch)
    monkeypatch.setattr("karu.rede.descobrir_tailscale", _fixo("100.64.0.9"))
    codigo, _ = emitir_convite(cofre, "usuario1")
    definir_senha_com_convite(cofre, "usuario1", codigo, SENHA)
    assert _servir(cofre, tmp_path, "--rede", "tailscale", "--porta", "9100") == 0
    [chamada] = chamadas
    assert chamada["host"] == "100.64.0.9"
    assert chamada["port"] == 9100
    assert chamada["proxy_headers"] is False
    assert chamada["access_log"] is False
    assert "karu.http" in chamada["log_config"]["loggers"]


def test_rede_https_sobe_com_tls(
    cofre: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tls: tuple[Path, Path]
) -> None:
    chamadas = _simular_uvicorn(monkeypatch)
    codigo, _ = emitir_convite(cofre, "usuario1")
    definir_senha_com_convite(cofre, "usuario1", codigo, SENHA)
    args = [
        "--rede",
        "https",
        "--host",
        "karu.exemplo",
        "--cert",
        str(tls[0]),
        "--chave",
        str(tls[1]),
    ]
    assert _servir(cofre, tmp_path, *args) == 0
    assert chamadas[0]["host"] == "karu.exemplo"
    assert chamadas[0]["ssl_certfile"] == str(tls[0])
    assert chamadas[0]["ssl_keyfile"] == str(tls[1])
    assert chamadas[0]["proxy_headers"] is False


def test_cli_recusa_formas_de_rede_invalidas(
    cofre: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    chamadas = _simular_uvicorn(monkeypatch)
    for extra in (
        ["--host", "0.0.0.0"],
        ["--rede", "publica"],
        ["--rede", "https"],
        ["--cert", "c.pem", "--chave", "k.pem"],
    ):
        assert _servir(cofre, tmp_path, *extra) == 2
        assert capsys.readouterr().err.startswith("karu:")
    assert chamadas == []


def test_cli_recusa_estado_dentro_do_cofre(
    cofre: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    chamadas = _simular_uvicorn(monkeypatch)
    codigo = cli.principal(
        [
            "servir",
            "--cofre",
            str(cofre),
            "--portal",
            str(_portal(tmp_path)),
            "--estado",
            str(cofre / "estado"),
        ]
    )
    assert codigo == 2
    assert "fora do cofre" in capsys.readouterr().err
    assert chamadas == []


def test_nome_magicdns_e_aceito_e_outro_nome_nao(cofre: Path, tmp_path: Path) -> None:
    config = resolver_rede("tailscale", None, None, None, descobrir=_fixo("100.64.0.9"))
    app_, _ = montar(cofre, tmp_path / "estado", hosts=config.hosts_aceitos)
    ok = novo_cliente(app_, base="http://maquina.exemplo.ts.net")
    ip = novo_cliente(app_, base="http://100.64.0.9:8765")
    for c in (ok, ip):  # origem igual ao Host aceito: passa da conferência e falha só na senha
        assert c.post(ENTRAR, json={"pessoa": "usuario1", "senha": SENHA}).status_code == 401
    # POST com origem de outro host (mesmo sendo o nome certo no Host) não passa
    r = ok.post(
        ENTRAR,
        json={"pessoa": "usuario1", "senha": SENHA},
        headers={"Origin": "http://mal.exemplo"},
    )
    assert r.status_code == 403


def test_servidor_completo_recusa_host_fora_da_lista(cofre: Path, tmp_path: Path) -> None:
    portal = _portal(tmp_path)
    app_ = app_servidor(cofre, portal, hosts_aceitos=("127.0.0.1", "localhost", "100.64.0.9"))
    assert novo_cliente(app_, base="http://100.64.0.9").get("/").status_code == 200
    assert novo_cliente(app_, base="http://100.64.0.10").get("/").status_code == 400
    assert novo_cliente(app_, base="http://maquina.exemplo").get("/").status_code == 400


# ============================================================================ comandos


def _codigos(saida: str) -> list[str]:
    import re

    return re.findall(r"[A-Z2-9]{4}(?:-[A-Z2-9]{4}){3}", saida)


def test_init_mostra_um_convite_por_pessoa_uma_unica_vez(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cofre = tmp_path / "cofre"
    assert (
        cli.principal(["init", str(cofre), "--pessoa=usuario1:Um", "--pessoa=usuario2:Dois"]) == 0
    )
    saida = capsys.readouterr().out
    codigos = _codigos(saida)
    assert len(codigos) == 2
    assert len(set(codigos)) == 2
    assert "UMA vez" in saida
    assert "primeiro acesso" in saida.lower()
    assert "7 dias" in saida
    # os códigos não ficam em lugar nenhum do disco
    for arquivo in cofre.rglob("*"):
        if arquivo.is_file():
            conteudo = arquivo.read_text(encoding="utf-8")
            for c in codigos:
                assert c not in conteudo
                assert c.replace("-", "") not in conteudo
    # e valem: cada um abre o primeiro acesso da própria pessoa
    emitidos = dict(zip(["usuario1", "usuario2"], codigos, strict=True))
    for pessoa, codigo in emitidos.items():
        definir_senha_com_convite(cofre, pessoa, codigo, SENHA)


def test_init_duas_vezes_da_codigos_diferentes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.principal(["init", str(tmp_path / "a"), "--pessoa=usuario1:Um"])
    primeiro = _codigos(capsys.readouterr().out)
    cli.principal(["init", str(tmp_path / "b"), "--pessoa=usuario1:Um"])
    assert _codigos(capsys.readouterr().out) != primeiro


def test_karu_convite_gera_novo_e_derruba_o_anterior(
    cofre: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, _ = emitir_convite(cofre, "usuario1")
    definir_senha_com_convite(cofre, "usuario1", codigo, SENHA)
    assert cli.principal(["convite", "usuario1", "--cofre", str(cofre)]) == 0
    saida = capsys.readouterr().out
    novo = _codigos(saida)
    assert len(novo) == 1
    assert "Usuario 1" in saida
    assert verificar_senha(cofre, "usuario1", SENHA) is None
    definir_senha_com_convite(cofre, "usuario1", novo[0], "senha-nova-bem-grande")
    assert verificar_senha(cofre, "usuario1", "senha-nova-bem-grande") is not None


def test_karu_convite_recusa_pessoa_desconhecida_e_cofre_invalido(
    cofre: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.principal(["convite", "ninguem", "--cofre", str(cofre)]) == 2
    assert "não há pessoa" in capsys.readouterr().err
    assert cli.principal(["convite", "usuario1", "--cofre", str(tmp_path / "vazio")]) == 2
    assert _codigos(capsys.readouterr().out) == []


def test_recuperar_senha_esquecida_de_ponta_a_ponta(
    cofre: Path, app: FastAPI, capsys: pytest.CaptureFixture[str]
) -> None:
    cliente = novo_cliente(app)
    definir_senha(cliente, cofre, "usuario1")
    cli.principal(["convite", "usuario1", "--cofre", str(cofre)])
    novo = _codigos(capsys.readouterr().out)[0]
    assert cliente.get(SESSAO).status_code == 401  # a sessão antiga caiu
    r = cliente.post(
        PRIMEIRO, json={"pessoa": "usuario1", "convite": novo, "senha": "senha-nova-grande-1"}
    )
    assert r.status_code == 200
    assert cliente.get("/api/v1/cofre/arvore").status_code == 200


def test_arquivo_de_credenciais_nao_aparece_na_arvore_da_api(
    cofre: Path, cliente: TestClient
) -> None:
    definir_senha(cliente, cofre, "usuario1")
    texto = cliente.get("/api/v1/cofre/arvore").text
    assert "credenciais" not in texto
    r = cliente.get("/api/v1/cofre/nota", params={"caminho": "_karu/credenciais.json"})
    assert r.status_code == 400
    assert "argon2" not in r.text
    assert os.path.exists(cofre / "_karu" / "credenciais.json")


# ============================================================================ sem enumeração


def _contar(monkeypatch: pytest.MonkeyPatch, nome: str) -> list[str]:
    """Conta as chamadas de `hash` ou `verify` do Argon2 (o custo que o tempo revela)."""
    chamadas: list[str] = []
    real = credenciais._HASHER

    class Espiao:
        def hash(self, *a: Any, **k: Any) -> Any:
            if nome == "hash":
                chamadas.append(nome)
            return real.hash(*a, **k)

        def verify(self, *a: Any, **k: Any) -> Any:
            if nome == "verify":
                chamadas.append(nome)
            return real.verify(*a, **k)

    monkeypatch.setattr(credenciais, "_HASHER", Espiao())
    return chamadas


def test_entrar_gasta_o_mesmo_hash_para_pessoa_existente_e_inexistente(
    cofre: Path, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    definir_senha(novo_cliente(app), cofre, "usuario1")
    emitir_convite(cofre, "usuario3")  # existe, mas sem senha ainda
    contagens = []
    for i, pessoa in enumerate(("usuario1", "ninguem", "usuario3", "outro-que-nao-existe")):
        chamadas = _contar(monkeypatch, "verify")
        r = _entrar(novo_cliente(app, ip=f"10.1.0.{i}"), pessoa, ERRADA)
        assert (r.status_code, r.json()) == (401, {"detail": "Pessoa ou senha incorretas."})
        contagens.append(len(chamadas))
    assert contagens == [1, 1, 1, 1]


def test_primeiro_acesso_gasta_o_mesmo_hash_para_pessoa_existente_e_inexistente(
    cofre: Path, cliente: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    emitir_convite(cofre, "usuario1")
    contagens = []
    for pessoa in ("usuario1", "ninguem", "usuario2"):
        chamadas = _contar(monkeypatch, "hash")
        r = cliente.post(
            PRIMEIRO,
            json={"pessoa": pessoa, "convite": "AAAA-AAAA-AAAA-AAAA", "senha": SENHA},
        )
        assert (r.status_code, r.json()) == (401, {"detail": "Convite inválido ou expirado."})
        contagens.append(len(chamadas))
    assert contagens == [1, 1, 1]


def test_limite_se_comporta_igual_para_identificador_existente_ou_nao(app: FastAPI) -> None:
    resultados = []
    for pessoa in ("usuario1", "ninguem-existe-com-esse-nome"):
        cliente = novo_cliente(app, ip="203.0.113.99" if pessoa == "usuario1" else "203.0.113.98")
        codigos = [_entrar(cliente, pessoa, ERRADA).status_code for _ in range(7)]
        ultimo = _entrar(cliente, pessoa, ERRADA)
        resultados.append((codigos, ultimo.json(), "retry-after" in ultimo.headers))
    assert resultados[0] == resultados[1]
    assert resultados[0][0] == [401] * 5 + [429] * 2


def test_nenhuma_rota_publica_devolve_nome_ou_existencia(cofre: Path, cliente: TestClient) -> None:
    textos = [
        cliente.post(ENTRAR, json={"pessoa": "usuario1", "senha": ERRADA}).text,
        cliente.post(ENTRAR, json={"pessoa": "ninguem", "senha": ERRADA}).text,
        cliente.post(SAIR).text,
    ]
    for t in textos:
        assert "Usuario" not in t
        assert "usuario" not in t.lower().replace("pessoa ou senha", "")


def test_site_da_configuracao_chega_na_entrada_e_sessao(cofre: Path, cliente: TestClient) -> None:
    from karu.membros import caminho_config

    config = caminho_config(cofre)
    config.write_text(
        config.read_text(encoding="utf-8") + "\nsite: https://karu.example\n", encoding="utf-8"
    )
    definir_senha(cliente, cofre, "usuario1")
    assert cliente.get(SESSAO).json()["site"] == "https://karu.example"
    cliente.cookies.clear()
    assert _entrar(cliente).json()["site"] == "https://karu.example"
