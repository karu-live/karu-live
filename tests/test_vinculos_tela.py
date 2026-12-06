"""Reconciliação direta e em lote, sem IA, rede ou dados reais."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from karu.api.app import criar_app
from karu.autenticacao import Autenticador
from karu.credenciais import emitir_convite
from karu.escrita import AmbienteNegado
from karu.membros import Pessoa, adicionar_pessoa, retirar_pessoa
from karu.nucleo.bloco_humano import extrair_bloco_humano
from karu.nucleo.cofre import ArquivoModificado
from tests.test_vinculos import _cofre, _nota

QUEM = Pessoa("usuario1", "usuario1", "Usuario 1")


def cenario(tmp_path: Path, tipo: str = "projeto", quebra: str = "\n"):  # type: ignore[no-untyped-def]
    cofre, servico, _ = _cofre(tmp_path)
    alvo = f"usuario1/{tipo}s/casa.md"
    secao = "Notas e fontes vinculadas" if tipo == "projeto" else "Referências e notas principais"
    _nota(cofre, alvo, "Casa", "Voz humana intacta.", tipo=tipo)
    arquivo = cofre / alvo
    arquivo.write_text(
        (arquivo.read_text() + f"\n## {secao}\n\nTexto atual da seção.\n").replace("\n", quebra),
        newline="",
    )
    origens = ["usuario1/notas/ideia.md", "usuario1/notas/apoio.md"]
    for origem in origens:
        _nota(cofre, origem, Path(origem).stem, f"[[{alvo.removesuffix('.md')}|Casa]]")
    return cofre, servico, alvo, origens


@pytest.mark.parametrize("tipo", ["area", "projeto"])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
def test_lote_um_recibo_humano_idempotente_e_desfaz_exatamente(
    tmp_path: Path, tipo: str, quebra: str
) -> None:
    cofre, servico, alvo, origens = cenario(tmp_path, tipo, quebra)
    antes = (cofre / alvo).read_bytes()
    resultado = servico.adicionar_reconciliacao(alvo, QUEM)
    depois = (cofre / alvo).read_bytes()
    assert resultado["alterou"]
    assert len(resultado["adicionadas"]) == 2
    assert "Texto atual" in resultado["antes"]
    assert "Texto atual" in resultado["depois"]
    assert all(origem.removesuffix(".md") in resultado["depois"] for origem in origens)
    assert extrair_bloco_humano(antes) == extrair_bloco_humano(depois)
    eventos = servico.escritor.nucleo().recibos()
    assert len(eventos) == 1
    assert (eventos[0]["tipo"], eventos[0]["quem"], eventos[0]["como"]) == (
        "editar",
        QUEM.id,
        "humano",
    )
    assert not servico.escritor.nucleo().propostas_pendentes()
    repetido = servico.adicionar_reconciliacao(alvo, QUEM)
    assert not repetido["alterou"]
    assert repetido["recibo"] is None
    assert len(servico.escritor.nucleo().recibos()) == 1
    assert (cofre / alvo).read_bytes() == depois
    servico.escritor.desfazer(QUEM, resultado["recibo"])
    assert (cofre / alvo).read_bytes() == antes
    assert len(servico.reconciliacao()) == 2


def test_individual_nao_adiciona_as_outras_e_nao_duplica(tmp_path: Path) -> None:
    cofre, servico, alvo, origens = cenario(tmp_path)
    resultado = servico.adicionar_reconciliacao(alvo, QUEM, origens[0])
    assert len(resultado["adicionadas"]) == 1
    assert "[[usuario1/notas/apoio|" not in (cofre / alvo).read_text()
    assert not servico.adicionar_reconciliacao(alvo, QUEM, origens[0])["alterou"]
    assert [p["nota"] for p in servico.reconciliacao()] == [origens[1]]
    (cofre / alvo).write_bytes((cofre / alvo).read_bytes() + b"Edicao posterior.\n")
    with pytest.raises(ArquivoModificado):
        servico.escritor.desfazer(QUEM, resultado["recibo"])


def test_relatorio_agrupa_e_mostra_trecho_sem_escrever(tmp_path: Path) -> None:
    cofre, servico, alvo, _ = cenario(tmp_path)
    antes = (cofre / alvo).read_bytes()
    relatorio = servico.relatorio_reconciliacao()
    assert len(relatorio["alvos"]) == 1
    grupo = relatorio["alvos"][0]
    assert grupo["caminho"] == alvo
    assert grupo["titulo"] == "Casa"
    assert grupo["editavel"]
    assert len(grupo["pendencias"]) == 2
    assert "Texto atual" in grupo["antes"]
    assert all("[[" in p["linha"] for p in grupo["pendencias"])
    assert (cofre / alvo).read_bytes() == antes


def test_destino_arquivado_bloqueado_ate_quando_muda_antes_de_gravar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cofre, servico, alvo, _ = cenario(tmp_path)
    adicionar_pessoa(cofre, "usuario2", "Usuario 2")
    antes = (cofre / alvo).read_bytes()
    real = servico.escritor.editar_vinculos

    def arquivar(*args, **kwargs):  # type: ignore[no-untyped-def]
        retirar_pessoa(cofre, "usuario1")
        return real(*args, **kwargs)

    monkeypatch.setattr(servico.escritor, "editar_vinculos", arquivar)
    with pytest.raises(AmbienteNegado, match="arquivado"):
        servico.adicionar_reconciliacao(alvo, QUEM)
    assert (cofre / alvo).read_bytes() == antes
    assert not servico.escritor.nucleo().recibos()
    assert not servico.relatorio_reconciliacao()["alvos"][0]["editavel"]
    with pytest.raises(AmbienteNegado, match="arquivado"):
        servico.adicionar_reconciliacao(alvo, QUEM)


def test_fonte_removida_durante_lote_nao_grava_metade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cofre, servico, alvo, origens = cenario(tmp_path)
    antes = (cofre / alvo).read_bytes()
    real = servico.escritor.editar_vinculos

    def remover(*args, **kwargs):  # type: ignore[no-untyped-def]
        (cofre / origens[1]).unlink()
        return real(*args, **kwargs)

    monkeypatch.setattr(servico.escritor, "editar_vinculos", remover)
    with pytest.raises(FileNotFoundError):
        servico.adicionar_reconciliacao(alvo, QUEM)
    assert (cofre / alvo).read_bytes() == antes
    assert not servico.escritor.nucleo().recibos()


@pytest.mark.parametrize(
    "alvo", ["../fora.md", "/fora.md", "_karu/karu.yaml", "usuario1/notas/ideia.md"]
)
def test_destino_invalido_nao_grava(tmp_path: Path, alvo: str) -> None:
    cofre, servico, _, _ = cenario(tmp_path)
    antes = {p: p.read_bytes() for p in cofre.rglob("*.md")}
    with pytest.raises(ValueError, match=r"inválido|escrit|encontrado"):
        servico.adicionar_reconciliacao(alvo, QUEM)
    assert {p: p.read_bytes() for p in cofre.rglob("*.md")} == antes


def test_descartado_nao_e_aplicado_e_restaurar_reabilita(tmp_path: Path) -> None:
    _, servico, alvo, origens = cenario(tmp_path)
    servico.descartar(alvo, origens[0], QUEM.id)
    with pytest.raises(ValueError, match="sugestões"):
        servico.adicionar_reconciliacao(alvo, QUEM, origens[0])
    resultado = servico.adicionar_reconciliacao(alvo, QUEM)
    assert len(resultado["adicionadas"]) == 1
    servico.restaurar(alvo, origens[0])
    assert servico.adicionar_reconciliacao(alvo, QUEM, origens[0])["alterou"]


@pytest.mark.parametrize("todos", [False, True])
def test_api_sessao_origin_e_autoria_da_sessao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, todos: bool
) -> None:
    cofre, servico, alvo, origens = cenario(tmp_path)
    autenticador = Autenticador(cofre, tmp_path / "estado")
    convite, _ = emitir_convite(cofre, QUEM.id)
    entrada = autenticador.primeiro_acesso(
        QUEM.id, convite, "senha-sintetica-longa", lembrar=False, ip="teste"
    )
    antes = (cofre / alvo).read_bytes()
    app = criar_app(cofre, autenticador)

    async def direto(func, *args, **kwargs):  # type: ignore[no-untyped-def]
        return func(*args, **kwargs)

    for modulo in ("karu.api.protecao", "fastapi.routing", "starlette.concurrency"):
        monkeypatch.setattr(modulo + ".run_in_threadpool", direto)

    async def conferir():  # type: ignore[no-untyped-def]
        rota = "/api/v1/vinculos/reconciliacao/" + ("adicionar-todos" if todos else "adicionar")
        corpo = {"caminho": alvo} if todos else {"alvo": alvo, "nota": origens[0]}
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as cliente:
            cab = {"Origin": "http://127.0.0.1"}
            assert (await cliente.post(rota, json=corpo, headers=cab)).status_code == 401
            cliente.cookies.set("karu_sessao", entrada.token)
            assert (await cliente.post(rota, json=corpo)).status_code == 403
            assert (
                await cliente.post(rota, json={**corpo, "autor": "usuario2"}, headers=cab)
            ).status_code == 422
            resposta = await cliente.post(rota, json=corpo, headers=cab)
            assert resposta.status_code == 200, resposta.text
            assert resposta.json()["recibo"]
            assert (await cliente.post(rota, json=corpo, headers=cab)).json()["recibo"] is None
            assert (cofre / alvo).read_bytes() != antes
            atual = (await cliente.get("/api/v1/vinculos/reconciliacao")).json()
            assert atual["total_pendencias"] == (0 if todos else 1)
            desfeito = await cliente.post(
                "/api/v1/escrita/desfazer", json={"recibo": resposta.json()["recibo"]}, headers=cab
            )
            assert desfeito.status_code == 200
            assert (cofre / alvo).read_bytes() == antes
            par = {"alvo": alvo, "nota": origens[0]}
            assert (
                await cliente.post(
                    "/api/v1/vinculos/reconciliacao/descartar", json=par, headers=cab
                )
            ).status_code == 200
            relatorio = (await cliente.get("/api/v1/vinculos/reconciliacao")).json()
            assert relatorio["total_pendencias"] == 1
            assert relatorio["total_descartados"] == 1
            assert (
                await cliente.post(
                    "/api/v1/vinculos/reconciliacao/restaurar", json=par, headers=cab
                )
            ).status_code == 200
            relatorio = (await cliente.get("/api/v1/vinculos/reconciliacao")).json()
            assert relatorio["total_pendencias"] == 2
            assert relatorio["total_descartados"] == 0
            assert (cofre / alvo).read_bytes() == antes

    asyncio.run(conferir())
    recibo = servico.escritor.nucleo().recibos()[0]
    assert recibo["quem"] == QUEM.id
    assert recibo["como"] == "humano"


def test_symlink_no_destino_nao_altera_o_alvo_externo(tmp_path: Path) -> None:
    cofre, servico, alvo, _ = cenario(tmp_path)
    arquivo = cofre / alvo
    antes = arquivo.read_bytes()
    externo = tmp_path / "fora.md"
    externo.write_bytes(antes)
    arquivo.unlink()
    arquivo.symlink_to(externo)
    with pytest.raises((OSError, ValueError), match=r"Atalho|encontrado|Too many"):
        servico.adicionar_reconciliacao(alvo, QUEM)
    assert externo.read_bytes() == antes
    assert not servico.escritor.nucleo().recibos()


def test_edicao_concorrente_preservada_ao_repetir_tentativa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cofre, servico, alvo, _ = cenario(tmp_path)
    real = servico.escritor.editar_vinculos
    chamadas = 0

    def concorrer(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal chamadas
        chamadas += 1
        if chamadas == 1:
            arquivo = cofre / alvo
            arquivo.write_bytes(arquivo.read_bytes() + b"Referencia digitada fora.\n")
        return real(*args, **kwargs)

    monkeypatch.setattr(servico.escritor, "editar_vinculos", concorrer)
    resultado = servico.adicionar_reconciliacao(alvo, QUEM)
    assert chamadas == 2
    assert "Referencia digitada fora." in resultado["antes"]
    assert "Referencia digitada fora." in (cofre / alvo).read_text()
    assert len(servico.escritor.nucleo().recibos()) == 1


def test_origem_arquivada_pode_ser_lida_para_destino_ativo(tmp_path: Path) -> None:
    cofre, servico, alvo, _ = cenario(tmp_path)
    adicionar_pessoa(cofre, "usuario2", "Usuario 2")
    origem = "usuario2/notas/memoria.md"
    _nota(cofre, origem, "Memória", f"[[{alvo.removesuffix('.md')}|Casa]]")
    antes = (cofre / origem).read_bytes()
    retirar_pessoa(cofre, "usuario2")
    resultado = servico.adicionar_reconciliacao(alvo, QUEM, origem)
    assert resultado["alterou"]
    assert (cofre / origem).read_bytes() == antes
    assert "[[usuario2/notas/memoria|Memória]]" in (cofre / alvo).read_text()


def test_desfazer_nao_altera_nota_de_ambiente_arquivado(tmp_path: Path) -> None:
    cofre, servico, alvo, _ = cenario(tmp_path)
    adicionar_pessoa(cofre, "usuario2", "Usuario 2")
    resultado = servico.adicionar_reconciliacao(alvo, QUEM)
    depois = (cofre / alvo).read_bytes()
    retirar_pessoa(cofre, "usuario1")  # arquiva o ambiente: só leitura
    outra = Pessoa("usuario2", "usuario2", "Usuario 2")
    with pytest.raises(AmbienteNegado, match="arquivado"):
        servico.escritor.desfazer(outra, resultado["recibo"])
    assert (cofre / alvo).read_bytes() == depois
