"""Configuração pela CLI com arquivos e transportes fictícios."""

import argparse
import io
import json
import stat
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from karu import cli, configuracao, configurar
from karu.doctor import Opcoes, executar
from karu.ia import provedor
from karu.ia.chave import ErroChave, mascarar
from karu.telegram import cliente

CHAVE = "chave-ficticia-de-teste"
TOKEN = "123456:token-ficticio-de-teste"
MODELO = "exemplo/modelo"
URL = "https://api.exemplo.test/v1"


def entrada(monkeypatch: pytest.MonkeyPatch, valor: str) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(valor + "\n"))


@pytest.mark.parametrize(
    ("comando", "valor", "nome"),
    [
        ("ia", CHAVE, "ia.chave"),
        ("telegram", TOKEN, "telegram.token"),
    ],
)
def test_configurar_sem_teste(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    comando: str,
    valor: str,
    nome: str,
) -> None:
    def falhar(*args: object) -> None:
        pytest.fail("não deveria testar o serviço")

    monkeypatch.setattr(configurar, "_testar_ia", falhar)
    monkeypatch.setattr(configurar, "_testar_bot", falhar)
    entrada(monkeypatch, valor)
    argv = [
        "karu",
        comando,
        "configurar",
        "--stdin",
        "--sem-teste",
        "--cofre",
        str(tmp_path / "cofre"),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    assert cli.principal() == 0
    pasta = configuracao.pasta_config()
    assert stat.S_IMODE(pasta.stat().st_mode) == 0o700
    assert stat.S_IMODE((pasta / nome).stat().st_mode) == 0o600
    assert (pasta / nome).read_text().strip() == valor
    saida = capsys.readouterr()
    assert valor not in saida.out + saida.err + caplog.text + " ".join(sys.argv)


@pytest.mark.parametrize("comando", ["ia", "telegram"])
def test_recusa_valor_invalido(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    comando: str,
) -> None:
    entrada(monkeypatch, "chave inválida")
    assert cli.principal([comando, "configurar", "--stdin"]) == 2
    assert not configuracao.pasta_config().exists()
    assert "chave inválida" not in capsys.readouterr().err


def test_recusa_configuracao_dentro_do_cofre(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada(monkeypatch, CHAVE)
    assert cli.principal(["ia", "configurar", "--stdin", "--cofre", str(tmp_path)]) == 2
    assert not configuracao.pasta_config().exists()


def test_recusa_symlink_na_pasta(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cofre = tmp_path / "cofre"
    cofre.mkdir()
    configuracao.pasta_config().symlink_to(cofre, target_is_directory=True)
    entrada(monkeypatch, TOKEN)
    assert cli.principal(["telegram", "configurar", "--stdin", "--sem-teste"]) == 2
    assert list(cofre.iterdir()) == []


def test_recusa_sobrescrever_sem_confirmacao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args = ["ia", "configurar", "--stdin", "--sem-teste"]
    entrada(monkeypatch, CHAVE)
    assert cli.principal(args) == 0

    def sem_terminal(*args: object, **kwargs: object) -> None:
        raise OSError

    monkeypatch.setattr(configurar, "open", sem_terminal, raising=False)
    entrada(monkeypatch, "chave-diferente-ficticia")
    assert cli.principal(args) == 2
    assert (configuracao.pasta_config() / "ia.chave").read_text().strip() == CHAVE


def test_prompt_sem_eco_e_getme(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    chamadas = []
    monkeypatch.setattr(configurar.getpass, "getpass", lambda prompt: TOKEN)

    class TransporteFalso:
        def __init__(self, token: str) -> None:
            assert token == TOKEN

        def chamar(self, metodo: str, argumentos: dict[str, object], limite: int) -> object:
            chamadas.append((metodo, argumentos, limite))
            return {"username": "exemplo_bot"}

        def fechar(self) -> None:
            chamadas.append("fechado")

    monkeypatch.setattr(cliente, "TransporteHttp", TransporteFalso)
    assert cli.principal(["telegram", "configurar"]) == 0
    assert chamadas == [("getMe", {}, 10), "fechado"]
    saida = capsys.readouterr()
    assert "@exemplo_bot" in saida.out
    assert TOKEN not in saida.out + saida.err


def test_ia_com_provedor_falso_e_tetos(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    chamadas = []

    class TransporteFalso:
        def __init__(self, chave: str) -> None:
            assert chave == CHAVE

        def abrir(
            self,
            url: str,
            cabecalhos: dict[str, str],
            corpo: bytes,
            limite: float,
        ) -> Iterator[str]:
            chamadas.append((url, json.loads(corpo), limite))
            yield 'data: {"choices": [{"delta": {"content": "OK"}}]}'

    monkeypatch.setattr(configurar, "TransporteHttp", TransporteFalso)
    entrada(monkeypatch, CHAVE)
    args = [
        "ia",
        "configurar",
        "--stdin",
        "--url",
        URL,
        "--modelo",
        MODELO,
        "--estado",
        str(tmp_path / "estado"),
    ]
    assert cli.principal(args) == 0
    assert len(chamadas) == 1
    url, corpo, limite = chamadas[0]
    assert url == URL + "/chat/completions"
    assert corpo["model"] == MODELO
    assert corpo["max_tokens"] == 8
    assert limite <= 15
    conf = configuracao.pasta_config() / "ia.conf"
    assert stat.S_IMODE(conf.stat().st_mode) == 0o600
    assert json.loads(conf.read_text()) == {"url": URL, "modelo": MODELO}
    saida = capsys.readouterr()
    assert "A IA respondeu" in saida.out
    assert CHAVE not in saida.out + saida.err


def test_precedencia_e_configuracao_do_provedor(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada(monkeypatch, CHAVE)
    assert (
        cli.principal(
            ["ia", "configurar", "--stdin", "--sem-teste", "--url", URL, "--modelo", MODELO]
        )
        == 0
    )
    args = argparse.Namespace(cofre=tmp_path / "cofre", chave_arquivo=None, url=None, modelo=None)
    assert cli._carregar_ia(args) == CHAVE
    assert (args.url, args.modelo) == (URL, MODELO)
    monkeypatch.setenv("KARU_IA_CHAVE", "variavel-de-teste")
    assert cli._carregar_ia(args) == "variavel-de-teste"
    explicito = tmp_path / "explicito"
    explicito.write_text("arquivo-explicito-de-teste")
    explicito.chmod(0o600)
    args.chave_arquivo = explicito
    args.modelo = "explicito"
    assert cli._carregar_ia(args) == "arquivo-explicito-de-teste"
    assert args.modelo == "explicito"


def test_falha_de_gravacao_impede_usar_par_incompleto(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gravar = configurar._gravar

    def falhar_na_chave(fd: int, nome: str, texto: str, existente: bool) -> None:
        if nome == "ia.chave":
            raise OSError("falhou")
        gravar(fd, nome, texto, existente)

    monkeypatch.setattr(configurar, "_gravar", falhar_na_chave)
    entrada(monkeypatch, CHAVE)
    assert cli.principal(["ia", "configurar", "--stdin", "--sem-teste", "--modelo", MODELO]) == 2
    args = argparse.Namespace(cofre=tmp_path / "cofre", chave_arquivo=None, url=None, modelo=None)
    with pytest.raises(ErroChave, match="incompleta"):
        cli._carregar_ia(args)


@pytest.mark.parametrize(
    "falha",
    [
        provedor.ErroProvedor("o modelo respondeu HTTP 401."),
        provedor.ErroProvedor("o modelo respondeu HTTP 402."),
        provedor.ErroProvedor(CHAVE),
    ],
)
def test_falha_do_provedor_tem_saida_segura(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    falha: Exception,
) -> None:
    def testar(*args: object) -> None:
        raise falha

    monkeypatch.setattr(configurar, "_testar_ia", testar)
    entrada(monkeypatch, CHAVE)
    assert cli.principal(["ia", "configurar", "--stdin"]) == 0
    assert CHAVE not in capsys.readouterr().err
    assert CHAVE not in mascarar(f"erro interno {CHAVE}", CHAVE)


def test_token_padrao_chega_ao_comando_antigo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada(monkeypatch, TOKEN)
    assert cli.principal(["telegram", "configurar", "--stdin", "--sem-teste"]) == 0
    recebidos: list[Any] = []
    monkeypatch.setattr(cli, "_telegram", lambda args: recebidos.append(args) or 0)
    args = ["telegram", "--cofre", str(tmp_path / "cofre")]
    assert cli.principal(args) == 0
    assert recebidos[-1].token_arquivo == configuracao.pasta_config() / "telegram.token"
    monkeypatch.setenv("KARU_TELEGRAM_TOKEN", TOKEN)
    assert cli.principal(args) == 0
    assert recebidos[-1].token_arquivo is None
    assert cli.principal([*args, "--token-arquivo", "explicito"]) == 0
    assert recebidos[-1].token_arquivo == Path("explicito")


def test_doctor_encontra_arquivos_sem_expor_segredos(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cofre = tmp_path / "cofre"
    estado = tmp_path / "estado"
    opcoes = Opcoes(cofre=cofre, estado=estado, portal=tmp_path / "portal", ambiente={})

    def diagnostico() -> str:
        relatorio = executar(opcoes)
        return relatorio.para_texto() + relatorio.para_json()

    anterior = diagnostico()
    assert "IA: não configurada" in anterior
    assert "Telegram: não configurado" in anterior

    entrada(monkeypatch, CHAVE)
    assert cli.principal(["ia", "configurar", "--stdin", "--sem-teste", "--modelo", MODELO]) == 0
    entrada(monkeypatch, TOKEN)
    assert cli.principal(["telegram", "configurar", "--stdin", "--sem-teste"]) == 0
    atual = diagnostico()
    assert f"IA: configurada (arquivo, modelo {MODELO})" in atual
    assert "Telegram: token configurado (arquivo)" in atual
    assert CHAVE not in atual
    assert TOKEN not in atual


@pytest.mark.parametrize(
    "url", ["https://api.exemplo.test/v1?chave=valor", "http://api.exemplo.test/v1"]
)
def test_recusa_url_insegura(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    entrada(monkeypatch, CHAVE)
    assert cli.principal(["ia", "configurar", "--stdin", "--sem-teste", "--url", url]) == 2
    assert not configuracao.pasta_config().exists()


def test_servidor_sem_ia_e_com_arquivo_padrao(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cofre = tmp_path / "cofre"
    assert cli.principal(["init", str(cofre), "--pessoa", "usuario1:Um"]) == 0
    portal = tmp_path / "portal"
    portal.mkdir()
    (portal / "index.html").write_text("<title>Karu</title>")
    estado = tmp_path / "estado"
    chamadas = []
    monkeypatch.setattr(cli.uvicorn, "run", lambda *args, **kwargs: None)

    criar = cli.criar_app_servidor

    def observar(*args: Any, **kwargs: Any) -> Any:
        chamadas.append(kwargs["ia"])
        return criar(*args, **kwargs)

    monkeypatch.setattr(cli, "criar_app_servidor", observar)
    args = ["servir", "--cofre", str(cofre), "--portal", str(portal), "--estado", str(estado)]
    assert cli.principal(args) == 0
    assert chamadas[-1] is None
    entrada(monkeypatch, CHAVE)
    assert cli.principal(["ia", "configurar", "--stdin", "--sem-teste", "--modelo", MODELO]) == 0
    assert cli.principal(args) == 0
    assert chamadas[-1].modelo == MODELO
