"""Códigos rápidos e conversas do Telegram, com cofre e provedor falsos."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from karu.api.codigos import criar_rotas_codigos
from karu.busca import Busca
from karu.escrita import Escritor
from karu.ia.conversa import ConfigIA, Conversas
from karu.ia.custo import Preco, Tetos
from karu.telegram import vinculos
from karu.telegram.bot import Bot
from karu.telegram.cliente import ClienteTelegram
from karu.telegram.codigos import ler_codigos
from tests.ajuda_ia import Falso as ProvedorFalso
from tests.ajuda_ia import nota, texto, uso
from tests.test_telegram import TOKEN, Falso, _cofre, _msg


def _mundo(tmp_path: Path) -> tuple[Bot, Falso, Path, Conversas]:
    cofre = _cofre(tmp_path)
    estado = tmp_path / "estado"
    provedor = ProvedorFalso(
        [
            [texto("Resposta do Karu"), uso()],
            [texto("Conversa de teste"), uso()],
            [texto("Resposta do Karu"), uso()],
            [texto("Conversa de teste"), uso()],
        ]
    )
    ia = ConfigIA(provedor, "modelo-teste", Tetos(1, 90, 10), {"modelo-teste": Preco(1, 2, 0.5)})
    conversas = Conversas(cofre, estado, ia)
    transporte = Falso()
    bot = Bot(
        cofre,
        Busca(cofre, estado, intervalo=0),
        ClienteTelegram(transporte, token=TOKEN, dormir=lambda _: None),
        escritor=Escritor(cofre, estado),
        conversas=conversas,
        hoje=lambda: date(2026, 11, 20),
    )
    for chat, pessoa in ((77, "usuario1"), (88, "usuario2")):
        codigo, _ = vinculos.gerar_codigo(cofre, pessoa)
        bot.tratar(_msg(1, chat, f"/vincular {codigo}"))
    transporte.enviadas.clear()
    return bot, transporte, cofre, conversas


def _enviar(bot: Bot, transporte: Falso, chat: int, mensagem: str) -> str:
    antes = len(transporte.enviadas)
    bot.tratar(_msg(2, chat, mensagem))
    assert len(transporte.enviadas) == antes + 1
    return str(transporte.enviadas[-1]["text"])


def test_codigos_diretos_e_tabela_api(tmp_path: Path) -> None:
    bot, transporte, cofre, _ = _mundo(tmp_path)
    assert ler_codigos()["codigos"]["#"]["acao"] == "tarefa"
    assert "Anotei" in _enviar(bot, transporte, 77, "# pagar conta dia 23/11")
    assert "pagar conta 📅 2026-11-23" in (cofre / "usuario1/tarefas.md").read_text()
    (cofre / "compartilhado/Lista de compras.md").write_text("# Compras\n")
    assert "Anotei" in _enviar(bot, transporte, 77, "$ leite")
    assert "leite" in (cofre / "compartilhado/Lista de compras.md").read_text()
    assert "não está habilitado" in _enviar(bot, transporte, 77, "% pesquisar tudo")
    (rota,) = criar_rotas_codigos().routes
    assert rota.path == "/api/v1/codigos-rapidos"
    assert rota.endpoint() == ler_codigos()


def test_anotacao_so_por_proposta_e_sem_alterar_texto_humano(tmp_path: Path) -> None:
    bot, transporte, cofre, _ = _mundo(tmp_path)
    alvo = nota(
        cofre, "usuario1/projetos/projeto.md", "# Projeto\n\n## Nas minhas palavras\n\nMeu texto.\n"
    )
    antes = alvo.read_bytes()
    assert "Aprove" in _enviar(bot, transporte, 77, "@usuario1/projetos/projeto.md Revisar plano")
    assert alvo.read_bytes() == antes
    propostas = Escritor(cofre, tmp_path / "estado").nucleo().propostas_pendentes()
    assert len(propostas) == 1
    assert propostas[0]["pediu_por"] == "usuario1"
    Escritor(cofre, tmp_path / "estado").nucleo().aprovar(propostas[0]["id"], aprovador="usuario1")
    depois = alvo.read_text()
    assert "## Nas minhas palavras\n\nMeu texto.\n" in depois
    assert "## Complemento da IA\n\n- Revisar plano" in depois


@pytest.mark.parametrize("prefixo", ["/pergunta ", "? "])
def test_conversas_somente_da_pessoa_busca_e_continua(tmp_path: Path, prefixo: str) -> None:
    bot, transporte, cofre, conversas = _mundo(tmp_path)
    uma = conversas.historico.criar("usuario1")
    outra = conversas.historico.criar("usuario2")
    conversas.historico.anexar("usuario1", uma.id, "user", "assunto fermentação")
    conversas.historico.anexar("usuario2", outra.id, "user", "assunto privado")
    assert "Suas conversas" in _enviar(bot, transporte, 77, "/conversas buscar fermentação")
    assert "Vamos continuar" in _enviar(bot, transporte, 77, "/conversas continuar 1")
    assert "Resposta do Karu" in _enviar(bot, transporte, 77, f"{prefixo}O que faço agora?")
    assert [m.papel for m in conversas.historico.mensagens("usuario1", uma.id)][-2:] == [
        "user",
        "assistant",
    ]
    assert "não achei" in _enviar(bot, transporte, 88, "/conversas buscar fermentação").lower()
    assert "não achei" in _enviar(bot, transporte, 77, "/conversas buscar privado").lower()
    assert "Saí" in _enviar(bot, transporte, 77, "/conversas sair")
    assert list((cofre / "inbox").glob("*.md")) == []


def test_texto_solto_apos_retomar_a_conversa_vira_captura(tmp_path: Path) -> None:
    bot, transporte, cofre, conversas = _mundo(tmp_path)
    assert conversas.ia is not None
    provedor = conversas.ia.provedor
    assert isinstance(provedor, ProvedorFalso)
    conversa = conversas.historico.criar("usuario1")
    _enviar(bot, transporte, 77, "/conversas")
    _enviar(bot, transporte, 77, "/conversas continuar 1")

    mensagem = "Será que chove? Anotar para depois."
    assert "Guardei" in _enviar(bot, transporte, 77, mensagem)
    assert not provedor.chamados
    assert not conversas.historico.mensagens("usuario1", conversa.id)
    (captura,) = (cofre / "inbox").glob("*.md")
    assert mensagem in captura.read_text(encoding="utf-8")

    assert "Resposta do Karu" in _enviar(bot, transporte, 77, "? O que faço agora?")
    assert conversas.historico.mensagens("usuario1", conversa.id)[0].conteudo == "O que faço agora?"


def test_pergunta_so_com_comando_ou_interrogacao_no_comeco(tmp_path: Path) -> None:
    bot, transporte, cofre, _ = _mundo(tmp_path)
    assert "Resposta do Karu" in _enviar(bot, transporte, 77, "/pergunta o que é fermentação?")
    assert "Resposta do Karu" in _enviar(bot, transporte, 77, "? e agora?")
    assert "Escreva sua pergunta" in _enviar(bot, transporte, 77, "/pergunta")
    assert "Escreva sua pergunta" in _enviar(bot, transporte, 77, "?")
    # interrogação no meio é só captura; não gasta IA
    assert "Guardei" in _enviar(bot, transporte, 77, "será que chove? anotar")
    # palavra solta com barra segue "não reconhecido"
    assert "ainda não conheço" in _enviar(bot, transporte, 77, "/deep")
    assert len(list((cofre / "inbox").glob("*.md"))) == 1


def test_open_status_portal_e_email(tmp_path: Path) -> None:
    bot, transporte, cofre, _ = _mundo(tmp_path)
    (cofre / "usuario1/notas").mkdir(parents=True, exist_ok=True)
    (cofre / "usuario1/notas/Fermentação.md").write_text(
        "---\ntipo: nota\n---\n\n# Fermentação\n\ncorpo da nota"
    )
    assert "Mande /open" in _enviar(bot, transporte, 77, "/open")
    assert "corpo da nota" in _enviar(bot, transporte, 77, "/open usuario1/notas/Fermentação.md")
    assert "não consegui abrir" in _enviar(bot, transporte, 77, "/open ../x.md").lower()
    assert "Esse número" in _enviar(bot, transporte, 77, "/open 3")
    assert "Estou por aqui" in _enviar(bot, transporte, 77, "/status")
    assert "só /status" in _enviar(bot, transporte, 77, "/status x")
    assert "ainda precisa ser configurado" in _enviar(bot, transporte, 77, "/portal")
    assert "só /portal" in _enviar(bot, transporte, 77, "/portal x")
    assert "ainda precisa ser configurada" in _enviar(bot, transporte, 77, "/email")
    assert "só /email" in _enviar(bot, transporte, 77, "/email x")


def test_numero_apos_busca_abre_a_nota_e_email_com_coleta(tmp_path: Path) -> None:
    bot, transporte, cofre, _ = _mundo(tmp_path)
    (cofre / "usuario1/notas").mkdir(parents=True, exist_ok=True)
    (cofre / "usuario1/notas/Fermentação.md").write_text(
        "---\ntipo: nota\n---\n\n# Fermentação\n\nfermentação natural com corpo"
    )
    _enviar(bot, transporte, 77, "/buscar fermentacao")
    assert "fermentação natural com corpo" in _enviar(bot, transporte, 77, "1")
    assert "Esse número" in _enviar(bot, transporte, 77, "/open 9")
    bot._coleta_email = lambda _pessoa: 2
    assert "2" in _enviar(bot, transporte, 77, "/email")
    bot._coleta_email = lambda _pessoa: 0
    assert "Nenhum e-mail novo" in _enviar(bot, transporte, 77, "/email")
    bot._portal_url = "https://portal.exemplo.test"
    assert _enviar(bot, transporte, 77, "/portal") == "https://portal.exemplo.test"
