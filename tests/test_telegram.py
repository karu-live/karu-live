"""Bot do Telegram (sem rede: transporte falso): vínculo, comandos, formatação, token e rotas."""

from __future__ import annotations

import http.client
import json
import logging
import os
import re
import stat
import threading
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from karu import cli
from karu.busca import MARCA_FIM, MARCA_INICIO, Busca, Resultado
from karu.credenciais import emitir_convite
from karu.limite import LimiteTentativas
from karu.membros import Pessoa, criar_configuracao
from karu.telegram import textos, vinculos
from karu.telegram.bot import Bot
from karu.telegram.cliente import ClienteTelegram, ErroTelegram, TransporteHttp
from karu.telegram.formato import (
    LIMITE_MENSAGEM,
    destacar,
    dividir_mensagem,
    escapar,
    formatar_busca,
)
from karu.telegram.token import ErroToken, ler_token, mascarar
from tests.ajuda import SENHA, definir_senha, montar, novo_cliente

RAIZ = Path(__file__).resolve().parents[1]
TOKEN = "123456789:AAEhBP0av28zxcvbnmASDFGHJKLqwertyuio"
HOJE = date(2026, 11, 18)
URL = "/api/v1/telegram/vinculo"


class Falso:
    """Transporte falso: entrega atualizações combinadas e registra o que o bot envia."""

    def __init__(self) -> None:
        self.fila: list[dict[str, Any]] = []
        self.enviadas: list[dict[str, Any]] = []
        self.chamadas: list[tuple[str, Mapping[str, Any]]] = []
        self.falhas: list[ErroTelegram] = []

    def chamar(self, metodo: str, parametros: Mapping[str, Any], tempo_limite: float) -> Any:
        self.chamadas.append((metodo, dict(parametros)))
        if self.falhas:
            raise self.falhas.pop(0)
        if metodo == "getUpdates":
            offset = parametros["offset"]
            return [u for u in self.fila if u["update_id"] >= offset]
        if metodo == "sendMessage":
            self.enviadas.append(dict(parametros))
        return True

    def textos(self, chat: int | None = None) -> list[str]:
        return [e["text"] for e in self.enviadas if chat is None or e["chat_id"] == chat]


def _msg(numero: int, chat: int, texto: str, *, tipo: str = "private", bot: bool = False) -> Any:
    return {
        "update_id": numero,
        "message": {
            "message_id": numero,
            "chat": {"id": chat, "type": tipo, "username": "nome_publico"},
            "from": {"id": chat, "is_bot": bot, "username": "nome_publico"},
            "text": texto,
        },
    }


def _cofre(raiz: Path, quantidade: int = 3) -> Path:
    cofre = raiz / "cofre"
    criar_configuracao(
        cofre,
        [Pessoa(f"usuario{i}", f"usuario{i}", f"Usuario {i}") for i in range(1, quantidade + 1)],
    )
    return cofre


def _nota(cofre: Path, rel: str, corpo: str) -> None:
    destino = cofre / rel
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(
        "---\ntipo: nota\nautor: ia\n---\n\n" + corpo + "\n",
        encoding="utf-8",
    )


@pytest.fixture
def cofre(tmp_path: Path) -> Path:
    return _cofre(tmp_path)


def _bot(cofre: Path, tmp_path: Path, **kw: Any) -> tuple[Bot, Falso]:
    falso = Falso()
    cliente = ClienteTelegram(falso, token=TOKEN, dormir=lambda _s: None)
    busca = Busca(cofre, tmp_path / "estado", intervalo=0)
    return Bot(cofre, busca, cliente, hoje=lambda: HOJE, token=TOKEN, **kw), falso


def _dizer(bot: Bot, falso: Falso, chat: int, texto: str, *, tipo: str = "private") -> list[str]:
    antes = len(falso.enviadas)
    bot.tratar(_msg(1, chat, texto, tipo=tipo))
    return [e["text"] for e in falso.enviadas[antes:]]


def _vincular(bot: Bot, falso: Falso, cofre: Path, chat: int, pessoa: str) -> None:
    codigo, _ = vinculos.gerar_codigo(cofre, pessoa)
    resposta = _dizer(bot, falso, chat, f"/vincular {codigo}")
    assert "esta conversa agora é sua" in resposta[0]


# ============================================================================ vínculos (núcleo)


def test_codigo_de_oito_caracteres_sem_ambiguidade_e_so_o_hash_no_disco(cofre: Path) -> None:
    codigo, expira = vinculos.gerar_codigo(cofre, "usuario1")
    letras = codigo.replace("-", "")
    assert len(letras) == 8
    assert not set(letras) & set("0O1IL")
    arquivo = cofre / "_karu" / vinculos.ARQUIVO
    assert stat.S_IMODE(arquivo.stat().st_mode) == 0o600
    texto = arquivo.read_text()
    assert codigo not in texto
    assert letras not in texto
    assert vinculos._hash(codigo) in texto
    assert timedelta(minutes=9) < expira - datetime.now(UTC) <= timedelta(minutes=10)


def test_vincular_guarda_so_o_id_numerico(cofre: Path) -> None:
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario2")
    pessoa = vinculos.vincular(cofre, 4242, codigo.lower().replace("-", " "))
    assert pessoa.id == "usuario2"
    dados = json.loads((cofre / "_karu" / vinculos.ARQUIVO).read_text())
    assert dados["vinculos"] == {"usuario2": 4242}
    assert dados["codigos"] == {}
    assert vinculos.pessoa_da_conversa(cofre, 4242) == pessoa
    assert vinculos.esta_vinculada(cofre, "usuario2")


def test_codigo_vencido_e_recusado(cofre: Path) -> None:
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    depois = datetime.now(UTC) + timedelta(minutes=11)
    with pytest.raises(vinculos.CodigoInvalido):
        vinculos.vincular(cofre, 1, codigo, agora=depois)
    assert vinculos.pessoa_da_conversa(cofre, 1) is None


def test_codigo_so_vale_uma_vez(cofre: Path) -> None:
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    vinculos.vincular(cofre, 1, codigo)
    with pytest.raises(vinculos.CodigoInvalido):
        vinculos.vincular(cofre, 2, codigo)
    assert vinculos.pessoa_da_conversa(cofre, 2) is None


def test_codigo_novo_substitui_o_anterior(cofre: Path) -> None:
    primeiro, _ = vinculos.gerar_codigo(cofre, "usuario1")
    segundo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    with pytest.raises(vinculos.CodigoInvalido):
        vinculos.vincular(cofre, 1, primeiro)
    vinculos.vincular(cofre, 1, segundo)


def test_uma_conversa_por_pessoa_e_uma_pessoa_por_conversa(cofre: Path) -> None:
    for pessoa, chat in (("usuario1", 10), ("usuario2", 10), ("usuario2", 11)):
        codigo, _ = vinculos.gerar_codigo(cofre, pessoa)
        vinculos.vincular(cofre, chat, codigo)
    dados = json.loads((cofre / "_karu" / vinculos.ARQUIVO).read_text())
    assert dados["vinculos"] == {"usuario2": 11}
    assert vinculos.pessoa_da_conversa(cofre, 10) is None


def test_pessoa_inexistente_nao_ganha_codigo(cofre: Path) -> None:
    with pytest.raises(vinculos.ErroVinculo):
        vinculos.gerar_codigo(cofre, "ninguem")


def test_desvincular_pelos_dois_lados(cofre: Path) -> None:
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    vinculos.vincular(cofre, 5, codigo)
    assert vinculos.desvincular_conversa(cofre, 5) is True
    assert vinculos.desvincular_conversa(cofre, 5) is False
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    vinculos.vincular(cofre, 5, codigo)
    assert vinculos.desvincular_pessoa(cofre, "usuario1") is True
    assert vinculos.pessoa_da_conversa(cofre, 5) is None


def test_arquivo_corrompido_nunca_e_sobrescrito(cofre: Path) -> None:
    arquivo = cofre / "_karu" / vinculos.ARQUIVO
    arquivo.write_text("lixo", encoding="utf-8")
    with pytest.raises(vinculos.ErroVinculo):
        vinculos.gerar_codigo(cofre, "usuario1")
    assert arquivo.read_text() == "lixo"


def test_arquivo_symlink_e_recusado(cofre: Path, tmp_path: Path) -> None:
    alvo = tmp_path / "alvo.json"
    alvo.write_text("x", encoding="utf-8")
    os.symlink(alvo, cofre / "_karu" / vinculos.ARQUIVO)
    with pytest.raises((vinculos.ErroVinculo, OSError)):
        vinculos.gerar_codigo(cofre, "usuario1")
    assert alvo.read_text() == "x"


def test_pessoa_arquivada_perde_o_acesso(cofre: Path) -> None:
    from karu.membros import retirar_pessoa

    codigo, _ = vinculos.gerar_codigo(cofre, "usuario3")
    vinculos.vincular(cofre, 9, codigo)
    retirar_pessoa(cofre, "usuario3")
    assert vinculos.pessoa_da_conversa(cofre, 9) is None


# ============================================================================ o bot: vínculo


def test_vincular_pelo_bot_e_responder_a_comandos(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    assert "/hoje" in _dizer(bot, falso, 77, "/ajuda")[0]


def test_codigo_errado_conta_no_limite_e_a_sexta_e_barrada(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    for _ in range(5):
        assert _dizer(bot, falso, 5, "/vincular AAAA-BBBB") == [textos.CODIGO_RECUSADO]
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    resposta = _dizer(bot, falso, 5, f"/vincular {codigo}")
    assert resposta[0].startswith("Calma")
    assert vinculos.pessoa_da_conversa(cofre, 5) is None  # nem o código certo vale bloqueado
    # outra conversa continua livre
    assert "agora é sua" in _dizer(bot, falso, 6, f"/vincular {codigo}")[0]


def test_rajada_de_tentativas_admite_so_cinco(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    chamadas = 0
    trava = threading.Lock()
    original = vinculos.vincular

    def contar(*a: Any, **k: Any) -> Any:
        nonlocal chamadas
        with trava:
            chamadas += 1
        return original(*a, **k)

    import karu.telegram.bot as modulo

    modulo.vinculos.vincular = contar  # type: ignore[assignment]
    try:
        largada = threading.Barrier(12)

        def tentar(i: int) -> None:
            largada.wait()
            bot.tratar(_msg(i, 9, "/vincular ZZZZ-ZZZZ"))

        with ThreadPoolExecutor(12) as pool:
            list(pool.map(tentar, range(12)))
    finally:
        modulo.vinculos.vincular = original  # type: ignore[assignment]
    assert chamadas == 5
    assert sum(t.startswith("Calma") for t in falso.textos()) == 7


def test_vincular_sem_codigo(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    assert _dizer(bot, falso, 5, "/vincular") == [textos.SEM_CODIGO]
    assert _dizer(bot, falso, 5, "/vincular   ") == [textos.SEM_CODIGO]


def test_codigo_vencido_pelo_bot(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    codigo, _ = vinculos.gerar_codigo(
        cofre, "usuario1", agora=datetime.now(UTC) - timedelta(hours=1)
    )
    assert _dizer(bot, falso, 5, f"/vincular {codigo}") == [textos.CODIGO_RECUSADO]


def test_codigo_reusado_pelo_bot(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    assert "agora é sua" in _dizer(bot, falso, 5, f"/vincular {codigo}")[0]
    assert _dizer(bot, falso, 6, f"/vincular {codigo}") == [textos.CODIGO_RECUSADO]


@pytest.mark.parametrize("tipo", ["group", "supergroup", "channel"])
def test_grupo_e_canal_sao_ignorados_ate_o_vincular(cofre: Path, tmp_path: Path, tipo: str) -> None:
    bot, falso = _bot(cofre, tmp_path)
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    for texto in (f"/vincular {codigo}", "/hoje", "oi", "/ajuda"):
        assert _dizer(bot, falso, -100123, texto, tipo=tipo) == []
    assert falso.enviadas == []
    assert vinculos.pessoa_da_conversa(cofre, -100123) is None
    # o código não foi gasto
    assert "agora é sua" in _dizer(bot, falso, 5, f"/vincular {codigo}")[0]


def test_mensagem_de_bot_e_o_que_nao_e_texto_sao_ignorados(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    bot.tratar(_msg(1, 5, "/ajuda", bot=True))
    bot.tratar(
        {"update_id": 2, "message": {"chat": {"id": 5, "type": "private"}, "from": {"id": 5}}}
    )
    bot.tratar({"update_id": 3, "edited_message": {"text": "x"}})
    bot.tratar({"update_id": 4})
    bot.tratar({"update_id": 5, "message": "lixo"})
    bot.tratar(
        {
            "update_id": 6,
            "message": {"chat": {"id": "5", "type": "private"}, "from": {}, "text": "x"},
        }
    )
    assert falso.enviadas == []


def test_desvincular_pelo_bot(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    assert _dizer(bot, falso, 77, "/desvincular") == [textos.VINCULO_DESFEITO]
    assert _dizer(bot, falso, 77, "/hoje") == [textos.NAO_VINCULADO]
    assert _dizer(bot, falso, 77, "/desvincular") == [textos.SEM_VINCULO_PARA_DESFAZER]


def test_desvincular_pelo_portal_corta_o_bot(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    vinculos.desvincular_pessoa(cofre, "usuario1")
    assert _dizer(bot, falso, 77, "/hoje") == [textos.NAO_VINCULADO]


def test_karu_convite_no_terminal_desfaz_o_vinculo(
    cofre: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    _vincular(bot, falso, cofre, 78, "usuario2")
    assert cli.principal(["convite", "usuario1", "--cofre", str(cofre)]) == 0
    assert "Telegram foi desfeito" in capsys.readouterr().out
    assert _dizer(bot, falso, 77, "/hoje") == [textos.NAO_VINCULADO]
    assert "ajuda" in _dizer(bot, falso, 78, "/ajuda")[0].lower()  # a outra pessoa segue


def test_karu_convite_apaga_tambem_o_codigo_pendente(cofre: Path) -> None:
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    assert cli.principal(["convite", "usuario1", "--cofre", str(cofre)]) == 0
    with pytest.raises(vinculos.CodigoInvalido):
        vinculos.vincular(cofre, 1, codigo)


def test_trocar_a_senha_pelo_convite_nao_desfaz_o_vinculo(cofre: Path, tmp_path: Path) -> None:
    from karu import credenciais

    bot, falso = _bot(cofre, tmp_path)
    codigo, _ = emitir_convite(cofre, "usuario1")
    credenciais.definir_senha_com_convite(cofre, "usuario1", codigo, SENHA)
    _vincular(bot, falso, cofre, 77, "usuario1")
    # entrar e refazer a senha pelo primeiro acesso não mexem no vínculo (só o terminal mexe)
    app, _ = montar(cofre, tmp_path / "estado")
    c = novo_cliente(app)
    c.post("/api/v1/sessao/entrar", json={"pessoa": "usuario1", "senha": SENHA}).raise_for_status()
    assert vinculos.pessoa_da_conversa(cofre, 77) is not None


# ============================================================================ não vinculado


def test_nao_vinculado_so_recebe_a_explicacao_sem_vazar_nada(cofre: Path, tmp_path: Path) -> None:
    _nota(cofre, "usuario1/notas/segredo.md", "# Segredo\n\nsenha-do-cofre-xyz fermentação")
    bot, falso = _bot(cofre, tmp_path)
    for texto in ("/hoje", "/buscar segredo", "/ajuda", "/start", "oi", "/comando", "segredo"):
        assert _dizer(bot, falso, 321, texto) == [textos.NAO_VINCULADO]
    tudo = " ".join(falso.textos())
    for proibido in ("segredo", "senha-do-cofre", "usuario1", "Usuario", "fermentação"):
        assert proibido not in tudo
    assert "/vincular" in textos.NAO_VINCULADO
    assert vinculos.pessoa_da_conversa(cofre, 321) is None


def test_mensagem_livre_sem_escritor_nao_grava_nem_diz_guardei(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    antes = {p: p.read_bytes() for p in cofre.rglob("*") if p.is_file()}
    resposta = _dizer(bot, falso, 77, "comprar pão amanhã")
    assert resposta == [textos.FALHA]
    depois = {p: p.read_bytes() for p in cofre.rglob("*") if p.is_file()}
    assert antes == depois


def test_comando_desconhecido_e_mencao_ao_bot(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    assert _dizer(bot, falso, 77, "/xyz") == [textos.COMANDO_DESCONHECIDO]
    assert _dizer(bot, falso, 77, "/AJUDA@meu_bot") == [textos.AJUDA]


# ============================================================================ /hoje


def test_hoje_traz_so_o_dia_do_ambiente_e_do_compartilhado(cofre: Path, tmp_path: Path) -> None:
    (cofre / "usuario1/tarefas.md").write_text(
        "# Tarefas\n\n- [ ] Pagar a conta 📅 2026-11-10\n- [ ] Ligar para a escola 📅 2026-11-18\n"
        "- [ ] Algo futuro 📅 2027-01-01\n- [ ] Tarefa [com] (marcação) _x_ *y* 📅 2026-11-18\n",
        encoding="utf-8",
    )
    (cofre / "usuario2/tarefas.md").write_text("# T\n\n- [ ] Da outra pessoa 📅 2026-11-10\n")
    (cofre / "compartilhado/tarefas-comuns.md").write_text(
        "# T\n\n- [ ] Comprar pilhas 📅 2026-11-18\n", encoding="utf-8"
    )
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    (resposta,) = _dizer(bot, falso, 77, "/hoje")
    assert "Pagar a conta" not in resposta
    assert r"2\. Ligar para a escola" in resposta
    assert "/hoje 7" in resposta
    assert "Comprar pilhas" in resposta
    assert "Algo futuro" not in resposta
    assert "Da outra pessoa" not in resposta  # só o ambiente dela e o compartilhado
    assert "18/11/2026" in resposta
    assert falso.enviadas[-1]["parse_mode"] == "MarkdownV2"
    # marcação das tarefas escapada
    assert "Tarefa \\[com\\] \\(marcação\\) \\_x\\_ \\*y\\*" in resposta


def test_hoje_vazio_mostra_dica_so_sem_argumento(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    (resposta,) = _dizer(bot, falso, 77, "/hoje")
    assert resposta == f"{escapar(textos.HOJE_VAZIO)}\n\n{escapar(textos.HOJE_DICA)}"
    assert _dizer(bot, falso, 77, "/hoje 5") == [escapar(textos.HOJE_PERIODO_VAZIO)]


@pytest.mark.parametrize("apelido", ["/hoje", "/tarefas", "/afazeres", "/todo"])
def test_hoje_com_numero_inclui_hoje_ate_o_ultimo_dia_do_periodo(
    cofre: Path, tmp_path: Path, apelido: str
) -> None:
    (cofre / "usuario1/tarefas.md").write_text(
        "- [ ] No primeiro dia 📅 2026-11-18\n"
        "- [ ] No quinto dia 📅 2026-11-22\n"
        "- [ ] Fora do período 📅 2026-11-23\n"
        "- [ ] Período acima de duas semanas 📅 2026-12-07\n"
        "- [x] Já concluída 📅 2026-11-18\n"
        "- [ ] Sem prazo\n",
        encoding="utf-8",
    )
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    (resposta,) = _dizer(bot, falso, 77, f"{apelido} 5")
    assert r"1\. No primeiro dia" in resposta
    assert r"2\. No quinto dia" in resposta
    for ausente in ("Fora do período", "Já concluída", "Sem prazo", "/hoje 7"):
        assert ausente not in resposta
    (longo,) = _dizer(bot, falso, 77, f"{apelido} 20")
    assert "Período acima de duas semanas" in longo
    (puro,) = _dizer(bot, falso, 77, apelido)
    assert "/hoje 7" in puro


@pytest.mark.parametrize("numero", ["0", "-2", "1.5", "abc", "²", "5 dias", "9" * 100])
def test_hoje_recusa_numero_invalido(cofre: Path, tmp_path: Path, numero: str) -> None:
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    assert _dizer(bot, falso, 77, f"/hoje {numero}") == [textos.HOJE_USO]


def test_hoje_com_o_cofre_de_exemplo(tmp_path: Path) -> None:
    import shutil

    cofre = tmp_path / "exemplo"
    shutil.copytree(RAIZ / "fixtures" / "cofre-exemplo", cofre)
    bot, falso = _bot(cofre, tmp_path)
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    _dizer(bot, falso, 1, f"/vincular {codigo}")
    resposta = _dizer(bot, falso, 1, "/hoje")
    assert len(resposta) == 1  # sem erro: lista ou "dia leve"


@pytest.mark.parametrize("quantidade", [1, 6])
def test_um_e_seis_ambientes(tmp_path: Path, quantidade: int) -> None:
    cofre = _cofre(tmp_path / f"c{quantidade}", quantidade)
    for i in range(1, quantidade + 1):
        _nota(cofre, f"usuario{i}/notas/n.md", f"# Café {i}\n\ncafé forte número {i}")
    bot, falso = _bot(cofre, tmp_path / f"c{quantidade}")
    _vincular(bot, falso, cofre, 77, "usuario1")
    assert len(_dizer(bot, falso, 77, "/hoje")) == 1
    (resposta,) = _dizer(bot, falso, 77, "/buscar cafe")
    assert resposta.count("Café") >= quantidade or resposta.count("caf") >= quantidade


# ============================================================================ /buscar


def test_buscar_ate_cinco_com_titulo_ambiente_e_trecho(cofre: Path, tmp_path: Path) -> None:
    for i in range(8):
        _nota(cofre, f"usuario1/notas/n{i}.md", f"# Nota {i}\n\nfermentação natural número {i}")
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    (resposta,) = _dizer(bot, falso, 77, "/buscar fermentacao")
    assert resposta.count("·") == 5
    assert "_usuario1_" in resposta
    assert "*fermentação*" in resposta
    assert falso.enviadas[-1]["parse_mode"] == "MarkdownV2"


def test_buscar_sem_termo_e_sem_resultado(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    assert _dizer(bot, falso, 77, "/buscar") == [textos.BUSCA_SEM_TERMO]
    assert _dizer(bot, falso, 77, "/buscar nadaexiste") == [textos.BUSCA_VAZIA]
    assert _dizer(bot, falso, 77, "/buscar " + "a" * 300) == [textos.BUSCA_LONGA]
    assert _dizer(bot, falso, 77, '/buscar NEAR( "*) -x') == [textos.BUSCA_VAZIA]


def test_buscar_com_o_cofre_de_exemplo(tmp_path: Path) -> None:
    import shutil

    cofre = tmp_path / "exemplo"
    shutil.copytree(RAIZ / "fixtures" / "cofre-exemplo", cofre)
    bot, falso = _bot(cofre, tmp_path)
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    _dizer(bot, falso, 1, f"/vincular {codigo}")
    (resposta,) = _dizer(bot, falso, 1, "/buscar fermentacao")
    assert "Fermentação natural" in resposta


def test_trecho_da_nota_nao_quebra_a_formatacao_nem_injeta_link(
    cofre: Path, tmp_path: Path
) -> None:
    _nota(
        cofre,
        "usuario1/notas/x.md",
        "# Título [clique](http://mal.example) *negrito* _it_\n\n"
        "texto farinha [link](https://mal.example/x) `código` ~riscado~ |spoiler| >cita #tag "
        "\\ barra {chaves} = + - . !",
    )
    bot, falso = _bot(cofre, tmp_path)
    _vincular(bot, falso, cofre, 77, "usuario1")
    (resposta,) = _dizer(bot, falso, 77, "/buscar farinha")
    # nenhum caractere especial aparece sem barra, exceto as marcas do próprio bot
    sem_marcas = resposta
    for esperado in (
        "\\[link\\]",
        "\\(https://mal\\.example/x\\)",
        "\\`código\\`",
        "\\~riscado\\~",
    ):
        assert esperado in sem_marcas
    assert "[link](" not in resposta
    assert "](http" not in resposta


# ============================================================================ formatação


@pytest.mark.parametrize("c", list("_*[]()~`>#+-=|{}.!\\"))
def test_cada_caractere_especial_e_escapado(c: str) -> None:
    assert escapar(f"a{c}b") == f"a\\{c}b"


def test_escapar_tira_quebras_e_controles() -> None:
    assert escapar("a\nb\r\nc\x00d\x07") == "a b  c d "


def test_destaque_usa_negrito_so_nos_termos_e_escapa_o_resto() -> None:
    trecho = f"uma {MARCA_INICIO}nota_x{MARCA_FIM} com [link](u) e {MARCA_INICIO}b{MARCA_FIM}."
    assert destacar(trecho) == "uma *nota\\_x* com \\[link\\]\\(u\\) e *b*\\."


def test_destaque_nao_gera_negrito_vazio_nem_com_espaco_nas_pontas() -> None:
    assert destacar(f"a {MARCA_INICIO}{MARCA_FIM} b") == "a  b"
    assert destacar(f"a{MARCA_INICIO} x {MARCA_FIM}b") == "a x b"
    # dois destaques colados viram um só (`**` seria ambíguo para o Telegram)
    assert destacar(f"{MARCA_INICIO}*{MARCA_FIM}{MARCA_INICIO}*{MARCA_FIM}") == "*\\*\\**"
    assert destacar(f"{MARCA_INICIO}aberto sem fim") == "*aberto sem fim*"


def test_destaque_corta_trecho_grande() -> None:
    assert len(destacar("palavra " * 200)) < 300


def test_resultado_com_titulo_vazio_usa_o_caminho() -> None:
    r = Resultado("u/notas/a_b.md", "", "u", "nota", "x", 1.0)
    assert "u/notas/a\\_b\\.md" in formatar_busca([r])


def test_divisao_respeita_o_limite_e_nao_perde_nada() -> None:
    texto = "\n".join(f"linha {i} " + "x" * 90 for i in range(200))
    partes = dividir_mensagem(texto)
    assert all(len(p) <= LIMITE_MENSAGEM for p in partes)
    assert len(partes) > 1
    assert "\n".join(partes) == texto


def test_divisao_de_linha_gigante_e_curta_e_vazia() -> None:
    assert dividir_mensagem("") == []
    assert dividir_mensagem("oi") == ["oi"]
    gigante = "a" * 9000
    partes = dividir_mensagem(gigante)
    assert [len(p) for p in partes] == [4000, 4000, 1000]
    assert "".join(partes) == gigante


def test_divisao_nunca_deixa_barra_de_escape_sozinha_no_fim() -> None:
    texto = ("a" * 3999) + "\\." + ("b" * 10)
    partes = dividir_mensagem(texto)
    assert not partes[0].endswith("\\")
    assert "".join(partes) == texto


def test_cliente_divide_o_envio_em_varias_mensagens(cofre: Path) -> None:
    falso = Falso()
    cliente = ClienteTelegram(falso, dormir=lambda _s: None)
    cliente.enviar(5, "\n".join("y" * 100 for _ in range(100)))
    assert len(falso.enviadas) >= 3
    assert all(len(e["text"]) <= LIMITE_MENSAGEM for e in falso.enviadas)


# ============================================================================ cliente e token


def test_cliente_tenta_de_novo_com_espera_crescente() -> None:
    falso = Falso()
    falso.falhas = [ErroTelegram("sem resposta"), ErroTelegram("sem resposta")]
    esperas: list[float] = []
    cliente = ClienteTelegram(falso, dormir=esperas.append)
    cliente.enviar(1, "oi")
    assert esperas == [1.0, 2.0]
    assert len(falso.enviadas) == 1


def test_cliente_desiste_depois_das_tentativas_e_nao_repete_erro_definitivo() -> None:
    falso = Falso()
    falso.falhas = [ErroTelegram("x")] * 10
    esperas: list[float] = []
    with pytest.raises(ErroTelegram):
        ClienteTelegram(falso, dormir=esperas.append).enviar(1, "oi")
    assert len(falso.chamadas) == 4
    falso2 = Falso()
    falso2.falhas = [ErroTelegram("proibido", definitivo=True)]
    with pytest.raises(ErroTelegram):
        ClienteTelegram(falso2, dormir=esperas.append).enviar(1, "oi")
    assert len(falso2.chamadas) == 1


def test_token_mascarado_em_erro_de_transporte_e_em_log(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    falso = Falso()
    falso.falhas = [ErroTelegram(f"falha em https://api.telegram.org/bot{TOKEN}/sendMessage")] * 5
    with pytest.raises(ErroTelegram) as erro:
        ClienteTelegram(falso, token=TOKEN, dormir=lambda _s: None).enviar(1, "oi")
    assert TOKEN not in str(erro.value)
    assert TOKEN.split(":")[1] not in str(erro.value)
    assert TOKEN not in caplog.text
    assert erro.value.__cause__ is None


class ConexaoFalsa:
    def __init__(self, *_a: Any, **_k: Any) -> None:
        self.sock = self
        self.limites: list[float] = []
        self.pedidos: list[tuple[Any, Any]] = []
        self.status = 200
        self.corpo = b'{"ok": true, "result": []}'
        self.falha: Exception | None = None
        self.fechada = False
        self.consumida = True

    def settimeout(self, limite: float) -> None:
        self.limites.append(limite)

    def request(self, metodo: str, caminho: str, **kwargs: Any) -> None:
        assert self.consumida
        if self.falha:
            raise self.falha
        self.pedidos.append((metodo, json.loads(kwargs["body"])))
        self.consumida = False

    def getresponse(self) -> Any:
        return self

    def read(self) -> bytes:
        self.consumida = True
        return self.corpo

    def close(self) -> None:
        self.fechada = True


def test_transporte_reusa_conexao_e_troca_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    conexoes: list[ConexaoFalsa] = []

    def abrir(*a: Any, **k: Any) -> ConexaoFalsa:
        conexao = ConexaoFalsa(*a, **k)
        conexoes.append(conexao)
        return conexao

    monkeypatch.setattr("http.client.HTTPSConnection", abrir)
    transporte = TransporteHttp(TOKEN)
    cliente = ClienteTelegram(transporte)
    cliente.buscar_atualizacoes(0)
    cliente.enviar(1, "oi")
    cliente.buscar_atualizacoes(1)
    assert len(conexoes) == 1
    assert conexoes[0].limites == [45, 15, 45]
    assert conexoes[0].pedidos[0][1]["timeout"] == 30
    transporte.fechar()
    transporte.fechar()
    assert conexoes[0].fechada


@pytest.mark.parametrize(("codigo", "definitivo"), [(502, False), (401, True), (429, False)])
def test_transporte_http_nao_vaza_o_token_nem_a_url(
    monkeypatch: pytest.MonkeyPatch, codigo: int, definitivo: bool
) -> None:
    conexao = ConexaoFalsa()
    conexao.status = codigo
    monkeypatch.setattr("http.client.HTTPSConnection", lambda *a, **k: conexao)
    with pytest.raises(ErroTelegram) as erro:
        TransporteHttp(TOKEN).chamar("getUpdates", {}, 5)
    assert TOKEN not in str(erro.value)
    assert "api.telegram" not in str(erro.value)
    assert erro.value.__cause__ is None
    assert erro.value.__suppress_context__ is True
    assert erro.value.definitivo is definitivo
    assert conexao.consumida


@pytest.mark.parametrize(
    "falha",
    [OSError(f"falha {TOKEN}"), TimeoutError(TOKEN), http.client.RemoteDisconnected(TOKEN)],
)
def test_transporte_reconecta_apos_falha_sem_vazar(
    monkeypatch: pytest.MonkeyPatch, falha: Exception
) -> None:
    primeira, segunda = ConexaoFalsa(), ConexaoFalsa()
    primeira.falha = falha
    conexoes = iter([primeira, segunda])
    monkeypatch.setattr("http.client.HTTPSConnection", lambda *a, **k: next(conexoes))
    transporte = TransporteHttp(TOKEN)
    with pytest.raises(ErroTelegram) as erro:
        transporte.chamar("sendMessage", {}, 15)
    assert TOKEN not in str(erro.value)
    assert primeira.fechada
    assert transporte.chamar("getUpdates", {}, 45) == []


@pytest.mark.parametrize("corpo", [b"invalido", b"[]", b'{"ok":false}'])
def test_transporte_recusa_resposta_invalida(monkeypatch: pytest.MonkeyPatch, corpo: bytes) -> None:
    conexao = ConexaoFalsa()
    conexao.corpo = corpo
    monkeypatch.setattr("http.client.HTTPSConnection", lambda *a, **k: conexao)
    with pytest.raises(ErroTelegram):
        TransporteHttp(TOKEN).chamar("sendMessage", {}, 15)


def test_tempos_e_uma_resposta_por_comando_sem_dados_no_log(
    cofre: Path,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="karu.telegram")
    bot, falso = _bot(cofre, tmp_path)
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    falso.fila = [_msg(1, 77, f"/vincular {codigo}"), _msg(2, 77, "/desvincular")]
    assert bot.uma_rodada() == 2
    assert [c[0] for c in falso.chamadas] == ["getUpdates", "sendMessage", "sendMessage"]
    assert caplog.text.count("processamento duracao_ms=") == 2
    assert caplog.text.count("chamada metodo=sendMessage") == 2
    assert "chamada metodo=getUpdates" in caplog.text
    for segredo in [TOKEN, codigo, "/vincular", "usuario1"]:
        assert segredo not in caplog.text


def test_mascarar_apaga_o_token_e_urls_do_bot() -> None:
    assert TOKEN not in mascarar(f"x {TOKEN} y", TOKEN)
    assert "AAEhBP0av28" not in mascarar(f"GET /bot{TOKEN}/getMe falhou")
    assert mascarar("nada a esconder") == "nada a esconder"


def test_o_laco_nao_vaza_o_token_quando_o_http_falha(
    cofre: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    bot, falso = _bot(cofre, tmp_path)
    falso.falhas = [ErroTelegram(f"bot{TOKEN}/getUpdates caiu")] * 4
    esperas: list[float] = []
    execucoes = iter([False, True])
    bot.rodar(lambda: next(execucoes), dormir=esperas.append, espera=0)
    assert esperas == [5.0]
    assert TOKEN not in caplog.text


def test_laco_para_em_erro_definitivo(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    falso.falhas = [ErroTelegram("não autorizado", definitivo=True)]
    with pytest.raises(ErroTelegram):
        bot.rodar(lambda: False, dormir=lambda _s: None, espera=0)


def test_token_da_variavel_do_arquivo_e_erros(tmp_path: Path, cofre: Path) -> None:
    assert ler_token(None, cofre, {"KARU_TELEGRAM_TOKEN": f" {TOKEN}\n"}) == TOKEN
    with pytest.raises(ErroToken, match="falta o token"):
        ler_token(None, cofre, {})
    with pytest.raises(ErroToken, match="formato"):
        ler_token(None, cofre, {"KARU_TELEGRAM_TOKEN": "isso-nao-e-token"})
    arq = tmp_path / "token.txt"
    arq.write_text(TOKEN + "\n", encoding="utf-8")
    os.chmod(arq, 0o600)
    assert ler_token(arq, cofre, {}) == TOKEN
    os.chmod(arq, 0o644)
    with pytest.raises(ErroToken, match="600"):
        ler_token(arq, cofre, {})
    interno = cofre / "_karu" / "token.txt"
    interno.write_text(TOKEN, encoding="utf-8")
    os.chmod(interno, 0o600)
    with pytest.raises(ErroToken, match="fora do cofre"):
        ler_token(interno, cofre, {})
    elo = tmp_path / "elo.txt"
    os.symlink(arq, elo)
    os.chmod(arq, 0o600)
    with pytest.raises(ErroToken):
        ler_token(elo, cofre, {})
    with pytest.raises(ErroToken):
        ler_token(tmp_path / "nao-existe", cofre, {})


def test_erros_de_token_nao_trazem_o_token(tmp_path: Path, cofre: Path) -> None:
    arq = tmp_path / "token.txt"
    arq.write_text(TOKEN, encoding="utf-8")
    os.chmod(arq, 0o644)
    with pytest.raises(ErroToken) as erro:
        ler_token(arq, cofre, {})
    assert TOKEN not in str(erro.value)
    with pytest.raises(ErroToken) as erro:
        ler_token(None, cofre, {"KARU_TELEGRAM_TOKEN": "123456:curto"})
    assert "curto" not in str(erro.value)


def test_cli_telegram_sem_token_ou_com_estado_interno(
    cofre: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("KARU_TELEGRAM_TOKEN", raising=False)
    assert (
        cli.principal(["telegram", "--cofre", str(cofre), "--estado", str(cofre.parent / "e")]) == 2
    )
    assert "KARU_TELEGRAM_TOKEN" in capsys.readouterr().err
    monkeypatch.setenv("KARU_TELEGRAM_TOKEN", TOKEN)
    assert (
        cli.principal(["telegram", "--cofre", str(cofre), "--estado", str(cofre / "_karu/e")]) == 2
    )
    err = capsys.readouterr().err
    assert "fora do cofre" in err
    assert TOKEN not in err
    assert (
        cli.principal(["telegram", "--cofre", str(cofre.parent / "nao"), "--estado", "/tmp/x"]) == 2
    )


# ============================================================================ offset


def test_offset_avanca_e_nao_reprocessa(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    falso.fila = [_msg(10, 5, "/ajuda"), _msg(11, 5, "oi")]
    assert bot.uma_rodada(espera=0) == 2
    assert bot.offset == 12
    assert len(falso.enviadas) == 2
    assert bot.uma_rodada(espera=0) == 0
    chamadas = [c for c in falso.chamadas if c[0] == "getUpdates"]
    assert [c[1]["offset"] for c in chamadas] == [0, 12]
    assert len(falso.enviadas) == 2
    assert chamadas[0][1]["allowed_updates"] == ["message", "callback_query"]


def test_offset_persiste_depois_de_reiniciar(cofre: Path, tmp_path: Path) -> None:
    arquivo = tmp_path / "estado" / "offset.json"
    arquivo.parent.mkdir()
    bot, falso = _bot(cofre, tmp_path, arquivo_offset=arquivo)
    falso.fila = [_msg(50, 5, "/ajuda")]
    bot.uma_rodada(espera=0)
    assert stat.S_IMODE(arquivo.stat().st_mode) == 0o600
    outro, falso2 = _bot(cofre, tmp_path, arquivo_offset=arquivo)
    falso2.fila = [_msg(50, 5, "/ajuda"), _msg(51, 5, "/ajuda")]
    assert outro.offset == 51
    assert outro.uma_rodada(espera=0) == 1
    assert len(falso2.enviadas) == 1


def test_offset_ilegivel_recomeca_do_zero(cofre: Path, tmp_path: Path) -> None:
    arquivo = tmp_path / "offset.json"
    arquivo.write_text("lixo")
    bot, _ = _bot(cofre, tmp_path, arquivo_offset=arquivo)
    assert bot.offset == 0


def test_defeito_numa_mensagem_nao_para_o_bot_e_o_offset_avanca(
    cofre: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bot, falso = _bot(cofre, tmp_path)
    falso.fila = [_msg(1, 5, "/ajuda"), _msg(2, 5, "/ajuda")]
    chamadas = 0

    def quebrar(*_a: Any, **_k: Any) -> Any:
        nonlocal chamadas
        chamadas += 1
        if chamadas == 1:
            raise RuntimeError("bug")
        return None

    monkeypatch.setattr(vinculos, "pessoa_da_conversa", quebrar)
    assert bot.uma_rodada(espera=0) == 2
    assert bot.offset == 3
    assert len(falso.enviadas) == 1  # a segunda foi atendida


def test_texto_das_mensagens_nunca_vai_para_o_log(
    cofre: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    bot, falso = _bot(cofre, tmp_path)
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    falso.fila = [_msg(1, 5, f"/vincular {codigo}"), _msg(2, 5, "/vincular ERRO-ERRO")]
    bot.uma_rodada(espera=0)
    assert codigo not in caplog.text
    assert "ERRO-ERRO" not in caplog.text
    assert codigo not in " ".join(falso.textos())


def test_limite_de_tentativas_usa_o_limitador_do_login(cofre: Path, tmp_path: Path) -> None:
    limite = LimiteTentativas(maximo=2)
    bot, falso = _bot(cofre, tmp_path, limite=limite)
    _dizer(bot, falso, 5, "/vincular AAAA-AAAA")
    _dizer(bot, falso, 5, "/vincular AAAA-AAAA")
    assert _dizer(bot, falso, 5, "/vincular AAAA-AAAA")[0].startswith("Calma")


# ============================================================================ rotas


@pytest.fixture
def app(cofre: Path, tmp_path: Path) -> Any:
    aplicacao, _ = montar(cofre, tmp_path / "estado")
    return aplicacao


def test_rotas_sem_sessao_dao_401_e_sem_origin_403(app: Any, cofre: Path) -> None:
    anonimo = novo_cliente(app)
    assert anonimo.get(URL).status_code == 401
    assert anonimo.post(URL).status_code == 401
    assert anonimo.delete(URL).status_code == 401
    logado = novo_cliente(app)
    definir_senha(logado, cofre, "usuario1")
    sem_origin = TestClient(app, base_url="http://127.0.0.1")
    sem_origin.cookies.update(logado.cookies)
    assert sem_origin.post(URL).status_code == 403
    assert sem_origin.delete(URL).status_code == 403
    assert not (cofre / "_karu" / vinculos.ARQUIVO).exists()


def test_gerar_ver_e_desfazer_pelo_portal(app: Any, cofre: Path, tmp_path: Path) -> None:
    c = novo_cliente(app)
    definir_senha(c, cofre, "usuario1")
    assert c.get(URL).json() == {"vinculado": False}
    r = c.post(URL)
    assert r.status_code == 200
    dados = r.json()
    assert set(dados) == {"codigo", "expira"}
    assert r.headers["cache-control"] == "no-store"
    bot, falso = _bot(cofre, tmp_path)
    assert "agora é sua" in _dizer(bot, falso, 99, f"/vincular {dados['codigo']}")[0]
    ver = c.get(URL)
    assert ver.json() == {"vinculado": True}
    assert "99" not in ver.text  # o chat_id nunca é exposto
    assert c.delete(URL).json() == {"ok": True}
    assert c.get(URL).json() == {"vinculado": False}
    assert _dizer(bot, falso, 99, "/hoje") == [textos.NAO_VINCULADO]


def test_cada_pessoa_so_ve_e_desfaz_o_proprio_vinculo(
    app: Any, cofre: Path, tmp_path: Path
) -> None:
    ana, beto = novo_cliente(app), novo_cliente(app)
    definir_senha(ana, cofre, "usuario1")
    definir_senha(beto, cofre, "usuario2")
    bot, falso = _bot(cofre, tmp_path)
    _dizer(bot, falso, 1, f"/vincular {ana.post(URL).json()['codigo']}")
    assert ana.get(URL).json() == {"vinculado": True}
    assert beto.get(URL).json() == {"vinculado": False}
    beto.delete(URL)
    assert ana.get(URL).json() == {"vinculado": True}


def test_codigo_da_rota_nao_vai_para_disco_nem_log(
    app: Any, cofre: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    c = novo_cliente(app)
    definir_senha(c, cofre, "usuario1")
    codigo = c.post(URL).json()["codigo"]
    for arquivo in tmp_path.rglob("*"):
        if arquivo.is_file():
            texto = arquivo.read_bytes().decode("utf-8", "ignore")
            assert codigo not in texto
            assert codigo.replace("-", "") not in texto
    assert codigo not in caplog.text


def test_falha_no_arquivo_da_500_generico(app: Any, cofre: Path) -> None:
    c = novo_cliente(app)
    definir_senha(c, cofre, "usuario1")
    (cofre / "_karu" / vinculos.ARQUIVO).write_text("lixo", encoding="utf-8")
    for r in (c.post(URL), c.get(URL), c.delete(URL)):
        assert r.status_code == 500
        assert r.json() == {"detail": "Vínculo indisponível."}
    assert (cofre / "_karu" / vinculos.ARQUIVO).read_text() == "lixo"


def test_a_estrutura_das_rotas_continua_separada() -> None:
    texto = (RAIZ / "src/karu/api/app.py").read_text()
    assert "include_router" in texto
    assert re.search(r"/api/v1/telegram", (RAIZ / "src/karu/api/telegram.py").read_text())


def test_medicao_por_tentativa_inclui_falhas(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="karu.telegram")
    tempos = iter([0.0, 0.25, 1.25, 1.30])
    monkeypatch.setattr("karu.telegram.cliente.time.perf_counter", lambda: next(tempos))
    falso = Falso()
    falso.falhas = [ErroTelegram("sem resposta")]
    ClienteTelegram(falso, dormir=lambda _: None).enviar(1, "texto secreto")
    assert "tentativa=1 duracao_ms=250.000" in caplog.text
    assert "tentativa=2 duracao_ms=50.000" in caplog.text
    assert "texto secreto" not in caplog.text
