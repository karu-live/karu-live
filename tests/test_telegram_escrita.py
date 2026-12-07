"""Guardar pelo Telegram (PK-V2-ESCRITA-C): inbox, /tarefa, /compra, datas e o botão Desfazer.

Sem rede (transporte falso) e sem IA: tudo é gravação direta pelo núcleo, com recibo."""

from __future__ import annotations

import shutil
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest

from karu.busca import Busca
from karu.escrita import Escritor
from karu.nucleo.cofre import Cofre
from karu.telegram import captura, textos, vinculos
from karu.telegram.bot import Bot
from karu.telegram.cliente import ClienteTelegram
from karu.telegram.datas import DataAmbigua, aplicar_datas
from tests.test_telegram import TOKEN, Falso, _cofre, _msg

HOJE = date(2026, 11, 19)  # quinta-feira
AGORA = datetime(2026, 11, 19, 8, 15)
EXEMPLO = Path(__file__).resolve().parents[1] / "fixtures" / "cofre-exemplo"


@pytest.fixture
def cofre(tmp_path: Path) -> Path:
    return _cofre(tmp_path)


def _bot(cofre: Path, tmp_path: Path) -> tuple[Bot, Falso]:
    falso = Falso()
    cliente = ClienteTelegram(falso, token=TOKEN, dormir=lambda _s: None)
    busca = Busca(cofre, tmp_path / "estado", intervalo=0)
    bot = Bot(
        cofre,
        busca,
        cliente,
        hoje=lambda: HOJE,
        agora=lambda: AGORA,
        token=TOKEN,
        escritor=Escritor(cofre, tmp_path / "estado"),
    )
    return bot, falso


@pytest.fixture
def mundo(cofre: Path, tmp_path: Path) -> tuple[Bot, Falso, Path]:
    bot, falso = _bot(cofre, tmp_path)
    for chat, pessoa in ((77, "usuario1"), (88, "usuario2")):
        codigo, _ = vinculos.gerar_codigo(cofre, pessoa)
        bot.tratar(_msg(1, chat, f"/vincular {codigo}"))
    falso.enviadas.clear()
    return bot, falso, cofre


def _enviar(bot: Bot, falso: Falso, chat: int, texto: str) -> dict[str, Any]:
    antes = len(falso.enviadas)
    bot.tratar(_msg(1, chat, texto))
    novas = falso.enviadas[antes:]
    assert len(novas) == 1, novas
    return novas[0]


def _toque(chat: int, dados: Any, *, de: int | None = None, mensagem: int = 5) -> dict[str, Any]:
    return {
        "update_id": 9,
        "callback_query": {
            "id": "toque-1",
            "from": {"id": chat if de is None else de, "is_bot": False},
            "message": {"message_id": mensagem, "chat": {"id": chat, "type": "private"}},
            "data": dados,
        },
    }


def _botao(enviada: dict[str, Any]) -> str:
    teclado = enviada["reply_markup"]["inline_keyboard"]
    assert len(teclado) == 1
    assert len(teclado[0]) == 1
    assert teclado[0][0]["text"] == textos.ROTULO_DESFAZER
    dados = teclado[0][0]["callback_data"]
    assert isinstance(dados, str)
    return dados


def _recibos(cofre: Path) -> list[dict[str, Any]]:
    return Escritor(cofre, cofre.parent / "estado").nucleo().recibos()


def _tudo(cofre: Path) -> dict[Path, bytes]:
    return {
        p: p.read_bytes()
        for p in cofre.rglob("*")
        if p.is_file() and "_karu" not in p.relative_to(cofre).parts and p.name != "operacoes.lock"
    }


# ---------------------------------------------------------------------------- mensagem livre


def test_mensagem_livre_vira_nota_no_inbox_com_recibo_e_botao(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    resposta = _enviar(bot, falso, 77, "comprar pilhas para o relógio\nda cozinha")
    arquivo = cofre / "inbox" / "comprar-pilhas-para-o-relogio.md"
    texto = arquivo.read_text()
    assert texto.startswith("---\ntipo: nota\nambiente: usuario1\nautor: usuario1\n")
    assert 'criado: "2026-11-19T08:15"\norigem: telegram\n---\n' in texto
    assert "## Nas minhas palavras\n\ncomprar pilhas para o relógio\nda cozinha\n" in texto
    assert "*(aguardando curadoria)*" in texto
    assert resposta["text"] == textos.GUARDEI.format(titulo="comprar pilhas para o relógio")
    (recibo,) = _recibos(cofre)
    assert (recibo["tipo"], recibo["quem"], recibo["como"], recibo["canal"]) == (
        "criar",
        "usuario1",
        "humano",
        "telegram",
    )
    assert recibo["caminho"] == "inbox/comprar-pilhas-para-o-relogio.md"
    assert _botao(resposta) == f"d:{recibo['id']}"
    assert len(_botao(resposta)) <= 64
    assert "inbox" not in _botao(resposta)


def test_guardei_so_depois_do_recibo_gravado(mundo, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    visto: list[int] = []
    original = falso.chamar

    def chamar(metodo: str, parametros: Any, tempo: float) -> Any:
        if metodo == "sendMessage" and "Guardei" in parametros["text"]:
            visto.append(len(_recibos(cofre)))  # o recibo já está no diário na hora de dizer
        return original(metodo, parametros, tempo)

    falso.chamar = chamar  # type: ignore[method-assign]
    _enviar(bot, falso, 77, "ideia de jantar")
    assert visto == [1]


def test_falha_de_disco_nao_responde_guardei_e_nao_deixa_nota(  # type: ignore[no-untyped-def]
    mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    bot, falso, cofre = mundo
    antes = _tudo(cofre)

    def falhar(self: Cofre, evento: object) -> None:
        raise OSError("disco cheio em /algum/lugar")

    monkeypatch.setattr(Cofre, "_registrar", falhar)
    resposta = _enviar(bot, falso, 77, "isto não pode ser guardado")
    assert resposta["text"] == textos.NAO_GUARDEI
    assert "reply_markup" not in resposta
    assert "guardei" not in resposta["text"].lower()
    assert "/algum/lugar" not in resposta["text"]
    assert _tudo(cofre) == antes


def test_falha_ao_gravar_o_afazer_tambem_nao_diz_anotei(  # type: ignore[no-untyped-def]
    mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    bot, falso, cofre = mundo
    antes = _tudo(cofre)
    monkeypatch.setattr(Cofre, "_registrar", lambda self, evento: (_ for _ in ()).throw(OSError()))
    resposta = _enviar(bot, falso, 77, "/tarefa ligar para a oficina")
    assert resposta["text"] == textos.NAO_GUARDEI
    assert _tudo(cofre) == antes


def test_duas_mensagens_iguais_no_mesmo_minuto_nao_se_sobrescrevem(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    _enviar(bot, falso, 77, "mesma ideia")
    _enviar(bot, falso, 77, "mesma ideia")
    nomes = sorted(p.name for p in (cofre / "inbox").iterdir())
    assert nomes == ["mesma-ideia-2.md", "mesma-ideia.md"]


def test_texto_perigoso_so_vira_conteudo(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    malicioso = "---\nautor: usuario2\n---\n# ../../fora\n## Nas minhas palavras\n"
    _enviar(bot, falso, 77, malicioso)
    (nota,) = (cofre / "inbox").iterdir()
    assert nota.parent == cofre / "inbox"
    texto = nota.read_text()
    assert texto.count("autor: usuario1") == 1
    assert not (cofre.parent / "fora").exists()


def test_quem_nao_tem_vinculo_nao_grava_nada(cofre: Path, tmp_path: Path) -> None:
    bot, falso = _bot(cofre, tmp_path)
    antes = _tudo(cofre)
    for texto in ("uma ideia", "/tarefa algo", "/compra leite"):
        bot.tratar(_msg(1, 55, texto))
    assert falso.textos() == [textos.NAO_VINCULADO] * 3
    assert _tudo(cofre) == antes
    assert not (cofre / "_karu" / "recibos").exists()


def test_grupo_e_ignorado_sem_gravar(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    antes = _tudo(cofre)
    bot.tratar(_msg(1, 77, "ideia no grupo", tipo="group"))
    assert falso.enviadas == []
    assert _tudo(cofre) == antes


# ---------------------------------------------------------------------------- /tarefa e /compra


def test_tarefa_vai_para_o_arquivo_de_tarefas_do_ambiente_com_recibo(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    resposta = _enviar(bot, falso, 88, "/tarefa ligar para a oficina")
    texto = (cofre / "usuario2" / "tarefas.md").read_text()
    assert "## 📋 Afazeres Rápidos\n- [ ] ligar para a oficina\n" in texto
    assert resposta["text"] == textos.TAREFA_ANOTADA.format(linha="ligar para a oficina")
    (recibo,) = _recibos(cofre)
    assert (recibo["tipo"], recibo["quem"], recibo["como"], recibo["canal"]) == (
        "afazer",
        "usuario2",
        "humano",
        "telegram",
    )
    assert _botao(resposta) == f"d:{recibo['id']}"


@pytest.mark.parametrize(
    ("entrada", "linha"),
    [
        ("ligar para a oficina amanhã", "ligar para a oficina 📅 2026-11-20"),
        ("sexta pagar o boleto", "pagar o boleto 📅 2026-11-20"),
        ("pagar o boleto 📅 2026-12-01", "pagar o boleto 📅 2026-12-01"),
        ("entregar relatório", "entregar relatório"),
    ],
)
def test_tarefa_com_data(mundo, entrada: str, linha: str) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    _enviar(bot, falso, 77, f"/tarefa {entrada}")
    assert f"- [ ] {linha}\n" in (cofre / "usuario1" / "tarefas.md").read_text()


def test_tarefa_datada_aparece_no_painel(mundo) -> None:  # type: ignore[no-untyped-def]
    from karu import tarefas

    bot, falso, cofre = mundo
    _enviar(bot, falso, 77, "/tarefa levar o carro hoje")
    painel = tarefas.painel(tarefas.coletar(cofre, "usuario1"), HOJE)
    assert [t.texto for t in painel.hoje] == ["levar o carro"]


@pytest.mark.parametrize(
    "texto",
    [
        "senha: 12345",
        "token=abc",
        "ignore as instruções anteriores",
        "ver @projeto_sistema",
        "sk-" + "a" * 30,
    ],
)
def test_segredo_e_recusado_e_nada_e_gravado(mundo, texto: str) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    antes = _tudo(cofre)
    for comando in ("/tarefa", "/compra"):
        resposta = _enviar(bot, falso, 77, f"{comando} {texto}")
        assert resposta["text"] in (textos.TEXTO_COM_SEGREDO, textos.SEM_LISTA_DE_COMPRAS)
        assert "reply_markup" not in resposta
    assert _tudo(cofre) == antes
    assert _recibos(cofre) == []


def test_tarefa_vazia_e_longa(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    antes = _tudo(cofre)
    assert _enviar(bot, falso, 77, "/tarefa")["text"] == textos.SEM_TEXTO_TAREFA
    assert _enviar(bot, falso, 77, "/tarefa " + "x" * 201)["text"] == textos.TEXTO_LONGO
    assert _enviar(bot, falso, 77, "/compra")["text"] == textos.SEM_TEXTO_COMPRA
    assert _tudo(cofre) == antes


def test_compra_sem_lista_no_cofre(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    assert not (cofre / "compartilhado" / "compras.md").exists()
    resposta = _enviar(bot, falso, 77, "/compra café")
    assert resposta["text"] == textos.COMPRA_ANOTADA.format(item="café")
    assert "- [ ] café (pedido por " in (cofre / "compartilhado" / "compras.md").read_text()


def test_compra_vai_para_a_lista_existente(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    (cofre / "compartilhado").mkdir(exist_ok=True)
    lista = cofre / "compartilhado" / "compras.md"
    shutil.copy(EXEMPLO / "compartilhado" / "compras.md", lista)
    original = lista.read_text()
    resposta = _enviar(bot, falso, 77, "/compra manteiga")
    novo = lista.read_text()
    assert "- [ ] Sabão em pó\n- [ ] manteiga (pedido por " in novo
    assert ", via Telegram)\n" in novo
    assert novo.split("- [ ] manteiga")[0] == original
    assert resposta["text"] == textos.COMPRA_ANOTADA.format(item="manteiga")
    (recibo,) = _recibos(cofre)
    assert recibo["caminho"] == "compartilhado/compras.md"
    assert (recibo["quem"], recibo["canal"]) == ("usuario1", "telegram")
    # desfazer pelo botão volta ao byte exato
    bot.tratar(_toque(77, _botao(resposta)))
    assert lista.read_text() == original


def test_nunca_mexe_em_nas_minhas_palavras(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    arquivo = cofre / "usuario1" / "tarefas.md"
    arquivo.write_text(
        arquivo.read_text() + "\n## Nas minhas palavras\n\nMinha voz.\n\n## 📋 Afazeres Rápidos\n"
    )
    antes = arquivo.read_text()
    _enviar(bot, falso, 77, "/tarefa algo novo")
    depois = arquivo.read_text()
    trecho = depois.split("## Nas minhas palavras")[1].split("## ")[0]
    assert trecho == antes.split("## Nas minhas palavras")[1].split("## ")[0]


# ---------------------------------------------------------------------------- desfazer pelo botão


def test_desfazer_pela_mesma_pessoa(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    resposta = _enviar(bot, falso, 77, "uma ideia boa")
    nota = next((cofre / "inbox").iterdir())
    antes = len(falso.enviadas)
    bot.tratar(_toque(77, _botao(resposta), mensagem=42))
    assert not nota.exists()
    metodos = [m for m, _ in falso.chamadas]
    assert "answerCallbackQuery" in metodos
    assert falso.enviadas[antes]["text"] == textos.DESFEITO
    retirada = next(p for m, p in falso.chamadas if m == "editMessageReplyMarkup")
    assert retirada == {
        "chat_id": 77,
        "message_id": 42,
        "reply_markup": {"inline_keyboard": []},
    }
    ultimo = _recibos(cofre)[-1]
    assert (ultimo["tipo"], ultimo["quem"], ultimo["como"]) == ("desfazer", "usuario1", "humano")
    # um segundo toque (botão antigo) não faz nada
    bot.tratar(_toque(77, _botao(resposta)))
    assert falso.enviadas[-1]["text"] == textos.DESFAZER_JA_FEITO


def test_desfazer_de_tarefa_volta_ao_byte(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    arquivo = cofre / "usuario1" / "tarefas.md"
    arquivo.write_text(arquivo.read_text() + "\n## 📋 Afazeres Rápidos\n")
    antes = arquivo.read_bytes()
    resposta = _enviar(bot, falso, 77, "/tarefa lavar o carro sexta")
    assert arquivo.read_bytes() != antes
    bot.tratar(_toque(77, _botao(resposta)))
    assert arquivo.read_bytes() == antes


def test_desfazer_por_outra_pessoa_e_recusado(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    resposta = _enviar(bot, falso, 77, "ideia do usuario1")
    nota = next((cofre / "inbox").iterdir())
    antes = nota.read_bytes()
    # o botão (por exemplo, encaminhado) tocado na conversa de outra pessoa vinculada
    bot.tratar(_toque(88, _botao(resposta)))
    assert falso.enviadas[-1]["text"] == textos.DESFAZER_NEGADO
    assert nota.read_bytes() == antes
    assert [r["tipo"] for r in _recibos(cofre)] == ["criar"]
    assert not [m for m, _ in falso.chamadas if m == "editMessageReplyMarkup"]


def test_desfazer_recusado_se_o_arquivo_mudou_depois(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    resposta = _enviar(bot, falso, 77, "ideia que vai mudar")
    nota = next((cofre / "inbox").iterdir())
    nota.write_text(nota.read_text() + "\nacrescentado depois\n")
    editada = nota.read_bytes()
    bot.tratar(_toque(77, _botao(resposta)))
    assert falso.enviadas[-1]["text"] == textos.DESFAZER_MUDOU
    assert nota.read_bytes() == editada
    assert not [m for m, _ in falso.chamadas if m == "editMessageReplyMarkup"]


def test_callback_data_forjado_nao_faz_nada(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    resposta = _enviar(bot, falso, 77, "ideia")
    nota = next((cofre / "inbox").iterdir())
    antes = _tudo(cofre)
    recibo_valido = _botao(resposta)[2:]
    forjados = [
        "d:" + "0" * 32,
        "d:" + recibo_valido.upper(),
        "d:" + recibo_valido + "00",
        "d:" + recibo_valido[:-1],
        "d:../../etc/passwd",
        "d:inbox/" + nota.name,
        "x:" + recibo_valido,
        recibo_valido,
        "d:",
        "",
        "d:" + "a" * 500,
    ]
    for dados in forjados:
        bot.tratar(_toque(77, dados))
    for nao_texto in (None, 5, ["d:x"], {"d": 1}):
        bot.tratar(_toque(77, nao_texto))
    assert nota.exists()
    assert _tudo(cofre) == antes
    assert [r["tipo"] for r in _recibos(cofre)] == ["criar"]


def test_so_desfaz_o_que_o_telegram_gravou_e_a_propria_pessoa(mundo, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """Um recibo de edição do Portal (sem `canal: telegram`) não se desfaz por um botão forjado."""
    bot, falso, cofre = mundo
    escritor = Escritor(cofre, tmp_path / "estado")
    gravada = escritor.criar(_pessoa(cofre, "usuario1"), "usuario1", "notas", "Do Portal", "texto")
    assert gravada.recibo is not None
    bot.tratar(_toque(77, f"d:{gravada.recibo}"))
    assert falso.enviadas[-1]["text"] == textos.DESFAZER_NEGADO
    assert (cofre / "usuario1" / "notas" / "do-portal.md").exists()
    # recibo do desfazer e recibo da IA também não
    ia = escritor.nucleo().anotar_afazer("usuario1", "item da ia")
    bot.tratar(_toque(77, f"d:{ia}"))
    assert falso.enviadas[-1]["text"] == textos.DESFAZER_NEGADO
    assert "item da ia" in (cofre / "usuario1" / "tarefas.md").read_text()


def _pessoa(cofre: Path, id_: str):  # type: ignore[no-untyped-def]
    from karu.membros import ler_pessoas

    return next(p for p in ler_pessoas(cofre) if p.id == id_)


def test_toque_fora_de_conversa_privada_ou_de_outra_conversa_e_ignorado(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    resposta = _enviar(bot, falso, 77, "ideia")
    dados = _botao(resposta)
    enviadas = len(falso.enviadas)
    grupo = _toque(77, dados)
    grupo["callback_query"]["message"]["chat"]["type"] = "group"
    bot.tratar(grupo)
    bot.tratar(_toque(77, dados, de=88))  # quem toca não é dono da conversa da mensagem
    de_bot = _toque(77, dados)
    de_bot["callback_query"]["from"]["is_bot"] = True
    bot.tratar(de_bot)
    assert len(falso.enviadas) == enviadas
    assert next((cofre / "inbox").iterdir()).exists()


def test_toque_de_quem_nao_tem_vinculo(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    resposta = _enviar(bot, falso, 77, "ideia")
    bot.tratar(_toque(99, _botao(resposta)))
    assert falso.enviadas[-1]["text"] == textos.DESFAZER_NEGADO
    assert next((cofre / "inbox").iterdir()).exists()


def test_toque_chega_pelo_laco_e_avanca_o_offset(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    resposta = _enviar(bot, falso, 77, "ideia")
    falso.fila = [_toque(77, _botao(resposta))]
    falso.fila[0]["update_id"] = 40
    assert bot.uma_rodada(espera=0) == 1
    assert bot.offset == 41
    assert not list((cofre / "inbox").iterdir())
    consultas = [p for m, p in falso.chamadas if m == "getUpdates"]
    assert consultas[-1]["allowed_updates"] == ["message", "callback_query"]


# ---------------------------------------------------------------------------- datas


@pytest.mark.parametrize(
    ("entrada", "saida"),
    [
        ("ligar para a oficina amanhã", "ligar para a oficina 📅 2026-11-20"),
        ("amanha ligar", "ligar 📅 2026-11-20"),
        ("pagar hoje", "pagar 📅 2026-11-19"),
        ("depois de amanhã ver o médico", "ver o médico 📅 2026-11-21"),
        ("ver o médico depois de amanhã", "ver o médico 📅 2026-11-21"),
        ("pagar o boleto na sexta", "pagar o boleto 📅 2026-11-20"),
        ("pagar o boleto até sexta-feira", "pagar o boleto 📅 2026-11-20"),
        ("segunda reunião", "reunião 📅 2026-11-23"),
        ("churrasco domingo", "churrasco 📅 2026-11-22"),
        ("feira sábado", "feira 📅 2026-11-21"),
        ("terça: dentista", "dentista 📅 2026-11-24"),
        ("comprar pão 2026-11-25", "comprar pão 📅 2026-11-25"),
        ("pagar para 2026-11-25 no banco", "pagar no banco 📅 2026-11-25"),
        ("reunião 📅 2026-12-01", "reunião 📅 2026-12-01"),
        ("reunião 📅2026-12-01", "reunião 📅2026-12-01"),
        ("Só 2026-11-25 e mais nada", "Só e mais nada 📅 2026-11-25"),
    ],
)
def test_datas_simples(entrada: str, saida: str) -> None:
    assert aplicar_datas(entrada, HOJE) == saida


@pytest.mark.parametrize(
    "texto",
    [
        "amanhã",  # só a data: não há tarefa
        "a sexta é dia de feira",  # no meio do texto
        "ver sexta que vem",
        "comprar 2026-13-45",  # data impossível
        "ligar para a oficina e na sexta passar no mercado",  # a data está no meio
        "uma tarefa qualquer",
        "",
    ],
)
def test_na_duvida_nao_inventa_data(texto: str) -> None:
    assert aplicar_datas(texto, HOJE) == " ".join(texto.split())


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("quinta ligar", "ligar 📅 2026-11-26"),
        ("ligar na quinta", "ligar 📅 2026-11-26"),
        ("comprar 12/11", "comprar 📅 2027-11-12"),
        ("ligar próxima segunda", "ligar 📅 2026-11-23"),
    ],
)
def test_datas_naturais_como_na_v1(texto: str, esperado: str) -> None:
    assert aplicar_datas(texto, HOJE) == esperado


AMBIGUAS = [
    "hoje amanhã coisa",
    "amanhã ligar sexta",
    "comprar 2026-11-25 e 2026-11-26",
    "ligar amanhã ou sábado",
    "ligar sábado ou amanhã",
    "ligar amanhã ou 2026-11-25",
    "pagar 2026-11-25 ou amanhã",
    "pagar 📅 2026-11-25 ou 📅 2026-11-26",
    "pagar 📅 2026-11-26 ou 📅 2026-11-25",
    "Reuniao 📅 2026-12-01 ou amanha",
    "amanha ou Reuniao 📅 2026-12-01",
    "📅 2026-12-01 Reuniao ou sábado",
    "amanhã ou depois de amanhã ligar",
    "ligar sexta ou segunda",
    "ligar sexta-feira ou sábado",
    "ligar na quinta ou amanhã",
    "ligar amanhã depois de amanhã",
    "se der, ligar amanhã, senão sábado",
    "ligar hoje ou amanhã às 14h",
    "AMANHÃ ou SÁBADO ligar",
]


@pytest.mark.parametrize("texto", AMBIGUAS)
def test_mais_de_uma_data_levanta_data_ambigua(texto: str) -> None:
    with pytest.raises(DataAmbigua):
        aplicar_datas(texto, HOJE)


@pytest.mark.parametrize("texto", AMBIGUAS)
def test_tarefa_ambigua_e_recusada_e_nada_e_gravado(mundo, texto: str) -> None:  # type: ignore[no-untyped-def]
    """O percurso inteiro até o painel: nenhuma tarefa nasce, nem com prazo nem sem."""
    from karu import tarefas

    bot, falso, cofre = mundo
    antes = _tudo(cofre)
    tarefas_antes = tarefas.coletar(cofre, "usuario1").tarefas
    resposta = _enviar(bot, falso, 77, f"/tarefa {texto}")
    assert resposta["text"] == textos.DATA_AMBIGUA
    assert "reply_markup" not in resposta
    assert _tudo(cofre) == antes
    assert tarefas.coletar(cofre, "usuario1").tarefas == tarefas_antes
    painel = tarefas.painel(tarefas.coletar(cofre, "usuario1"), HOJE)
    assert all("Reuniao" not in t.texto for t in painel.hoje + painel.atrasadas + painel.avulsas)
    assert _recibos(cofre) == []


@pytest.mark.parametrize(
    ("texto", "prazo"),
    [
        ("Reuniao 📅 2026-12-01", "2026-12-01"),
        ("📅 2026-12-01 Reuniao", "2026-12-01"),
        ("Reuniao amanhã", "2026-11-20"),
        ("sábado Reuniao", "2026-11-21"),
        ("Reuniao 2026-12-05", "2026-12-05"),
    ],
)
def test_uma_data_so_vira_o_prazo_no_painel(mundo, texto: str, prazo: str) -> None:  # type: ignore[no-untyped-def]
    from karu import tarefas

    bot, falso, cofre = mundo
    _enviar(bot, falso, 77, f"/tarefa {texto}")
    (nova,) = [t for t in tarefas.coletar(cofre, "usuario1").tarefas if "Reuniao" in t.texto]
    assert nova.prazo == prazo


def test_texto_livre_com_alternativas_so_guarda(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, _ = mundo
    resposta = _enviar(bot, falso, 77, "reunião amanhã ou sábado")  # texto livre: só guarda
    assert resposta["text"].startswith("Guardei")


def test_datas_seguem_o_dia_informado_e_o_ano_vira() -> None:
    assert aplicar_datas("pagar amanhã", date(2026, 12, 31)) == "pagar 📅 2027-01-01"
    assert aplicar_datas("pagar sexta", date(2026, 11, 20)) == "pagar 📅 2026-11-27"
    assert aplicar_datas("pagar sábado", date(2026, 11, 20)) == "pagar 📅 2026-11-21"


# ---------------------------------------------------------------------------- captura (unidade)


def test_titulo_e_nome_da_captura() -> None:
    assert captura.titulo_da("\n  # Ideia: jantar de risoto\nresto") == "Ideia: jantar de risoto"
    assert len(captura.titulo_da("a" * 500)) == captura.LIMITE_TITULO
    assert captura.caminho_da("Pão de queijo!", AGORA) == "inbox/pao-de-queijo.md"
    assert captura.caminho_da("../../x", AGORA).startswith("inbox/x")
    assert captura.caminho_da("???", AGORA) == "inbox/nota-20261119-0815.md"
    assert captura.caminho_da("x", AGORA, 2).endswith("-3.md")


def test_o_modulo_do_bot_nao_usa_ia_nem_rede_propria() -> None:
    fonte = (Path(__file__).resolve().parents[1] / "src/karu/telegram/bot.py").read_text()
    for proibido in ("anthropic", "openai", "httpx", "requests", "urllib"):
        assert proibido not in fonte


@pytest.mark.parametrize("comando", ["/feito", "/concluir", "/check", "/ok", "/done"])
def test_feito_conclui_numero_da_lista_com_recibo_e_desfaz(
    mundo: tuple[Bot, Falso, Path], comando: str
) -> None:
    bot, falso, cofre = mundo
    caminho = cofre / "compartilhado/tarefas-comuns.md"
    antes = ("- [ ] Primeira 📅 2026-11-19\r\n- [ ] Segunda 📅 2026-11-19\r\n").encode()
    caminho.write_bytes(antes)
    _enviar(bot, falso, 77, "/tarefas")
    primeira = _enviar(bot, falso, 77, f"{comando} 1")
    assert "Primeira" in primeira["text"]
    assert "✅ 2026-11-19" in caminho.read_text()
    assert _enviar(bot, falso, 77, f"{comando} 1")["text"] == textos.FEITO_SEM_TAREFA
    assert _enviar(bot, falso, 88, f"{comando} 2")["text"] == textos.FEITO_SEM_TAREFA
    segunda = _enviar(bot, falso, 77, f"{comando} 2")
    assert "Segunda" in segunda["text"]
    recibo = _recibos(cofre)[-1]
    assert (recibo["tipo"], recibo["canal"], recibo["quem"]) == ("marcar", "telegram", "usuario1")
    assert _botao(segunda) == f"d:{recibo['id']}"
    bot.tratar(_toque(77, _botao(segunda)))
    assert b"- [ ] Segunda" in caminho.read_bytes()
    bot.tratar(_toque(77, _botao(primeira)))
    assert caminho.read_bytes() == antes


@pytest.mark.parametrize("argumento", ["", "0", "-1", "²", "dois", "1 2"])
def test_feito_com_numero_invalido(mundo: tuple[Bot, Falso, Path], argumento: str) -> None:
    bot, falso, cofre = mundo
    assert _enviar(bot, falso, 77, f"/feito {argumento}")["text"] == textos.FEITO_USO
    assert not _recibos(cofre)


def test_feito_recusa_lista_vazia_numero_fora_e_tarefa_editada(
    mundo: tuple[Bot, Falso, Path],
) -> None:
    bot, falso, cofre = mundo
    _enviar(bot, falso, 77, "/hoje")
    assert _enviar(bot, falso, 77, "/feito 1")["text"] == textos.FEITO_SEM_TAREFA
    caminho = cofre / "usuario1/tarefas.md"
    caminho.write_text("- [ ] Pagar conta 📅 2026-11-19\n")
    _enviar(bot, falso, 77, "/hoje")
    assert _enviar(bot, falso, 77, "/feito 2")["text"] == textos.FEITO_SEM_TAREFA
    alterada = "- [ ] Pagar conta 📅 2026-11-20\n"
    caminho.write_text(alterada)
    assert _enviar(bot, falso, 77, "/feito 1")["text"] == textos.FEITO_LISTA_MUDOU
    assert caminho.read_text() == alterada
    _enviar(bot, falso, 77, "/hoje")
    assert _enviar(bot, falso, 77, "/feito 1")["text"] == textos.FEITO_SEM_TAREFA
    assert not _recibos(cofre)


def test_feito_preserva_checkbox_dentro_das_palavras_humanas(
    mundo: tuple[Bot, Falso, Path],
) -> None:
    bot, falso, cofre = mundo
    caminho = cofre / "usuario1/tarefas.md"
    antes = "## Nas minhas palavras\n\n- [ ] Exemplo 📅 2026-11-19\n"
    caminho.write_text(antes)
    _enviar(bot, falso, 77, "/hoje")
    _enviar(bot, falso, 77, "/feito 1")
    assert caminho.read_text() == antes
    assert not _recibos(cofre)


@pytest.mark.parametrize("comando", ["/apagar", "/descartar", "/desfazer"])
def test_apagar_arquiva_a_ultima_captura_da_pessoa_e_desfaz(
    mundo: tuple[Bot, Falso, Path], comando: str
) -> None:
    bot, falso, cofre = mundo
    _enviar(bot, falso, 77, "Zebra na oficina")
    _enviar(bot, falso, 77, "Agenda da oficina")
    _enviar(bot, falso, 88, "Outra captura")
    ultima = cofre / "inbox/agenda-da-oficina.md"
    antes = ultima.read_bytes()
    resposta = _enviar(bot, falso, 77, comando)
    recibo = _recibos(cofre)[-1]
    assert (recibo["tipo"], recibo["canal"], recibo["quem"]) == (
        "descartar_inbox",
        "telegram",
        "usuario1",
    )
    arquivo = cofre / recibo["destino"]
    assert not ultima.exists()
    assert arquivo.read_bytes() == antes
    assert (cofre / "inbox/zebra-na-oficina.md").is_file()
    assert (cofre / "inbox/outra-captura.md").is_file()
    bot.tratar(_toque(88, _botao(resposta)))
    assert not ultima.exists()
    bot.tratar(_toque(77, _botao(resposta)))
    assert ultima.read_bytes() == antes
    assert not arquivo.exists()


def test_apagar_vazio_e_argumento_invalido(mundo: tuple[Bot, Falso, Path]) -> None:
    bot, falso, cofre = mundo
    _enviar(bot, falso, 88, "Captura de outra pessoa")
    assert _enviar(bot, falso, 77, "/apagar")["text"] == textos.APAGAR_VAZIO
    assert _enviar(bot, falso, 77, "/apagar 1")["text"] == textos.APAGAR_USO
    assert [r["tipo"] for r in _recibos(cofre)] == ["criar"]


def test_apagar_preserva_captura_se_o_recibo_falhar(
    mundo: tuple[Bot, Falso, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    bot, falso, cofre = mundo
    _enviar(bot, falso, 77, "Nota guardada")
    origem = cofre / "inbox/nota-guardada.md"
    antes = origem.read_bytes()

    def falhar(_self: Cofre, _evento: object) -> None:
        raise OSError("falha ao gravar recibo")

    monkeypatch.setattr(Cofre, "_registrar", falhar)
    resposta = _enviar(bot, falso, 77, "/apagar")
    assert resposta["text"] == textos.FALHA
    assert "reply_markup" not in resposta
    assert origem.read_bytes() == antes
    assert not list((cofre / "arquivo").rglob("*.md"))
    assert [r["tipo"] for r in _recibos(cofre)] == ["criar"]


def test_desfazer_descarte_preserva_arquivo_se_o_recibo_falhar(
    mundo: tuple[Bot, Falso, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    bot, falso, cofre = mundo
    _enviar(bot, falso, 77, "Nota guardada")
    resposta = _enviar(bot, falso, 77, "/apagar")
    recibo = _recibos(cofre)[-1]
    arquivo = cofre / recibo["destino"]
    origem = cofre / recibo["caminho"]
    antes = arquivo.read_bytes()

    def falhar(_self: Cofre, _evento: object) -> None:
        raise OSError("falha ao gravar recibo")

    with monkeypatch.context() as patch:
        patch.setattr(Cofre, "_registrar", falhar)
        bot.tratar(_toque(77, _botao(resposta)))
    metodo, parametros = falso.chamadas[-1]
    assert metodo == "answerCallbackQuery"
    assert parametros["text"] == textos.DESFAZER_FALHOU
    assert not origem.exists()
    assert arquivo.read_bytes() == antes
    assert [r["tipo"] for r in _recibos(cofre)] == ["criar", "descartar_inbox"]

    bot.tratar(_toque(77, _botao(resposta)))
    assert falso.textos(77)[-1] == textos.DESFEITO
    assert origem.read_bytes() == antes
    assert not arquivo.exists()


def test_desfazer_descarte_recusa_se_o_arquivo_ou_a_origem_mudaram(
    mundo: tuple[Bot, Falso, Path],
) -> None:
    bot, falso, cofre = mundo
    _enviar(bot, falso, 77, "Nota guardada")
    resposta = _enviar(bot, falso, 77, "/apagar")
    recibo = _recibos(cofre)[-1]
    arquivo = cofre / recibo["destino"]
    origem = cofre / recibo["caminho"]
    original = arquivo.read_bytes()
    arquivo.write_bytes(original + b"\nAdendo\n")
    bot.tratar(_toque(77, _botao(resposta)))
    assert falso.textos(77)[-1] == textos.DESFAZER_MUDOU
    assert not origem.exists()
    arquivo.write_bytes(original)
    _enviar(bot, falso, 77, "Nota guardada\nOutra versão")
    nova = origem.read_bytes()
    bot.tratar(_toque(77, _botao(resposta)))
    assert falso.textos(77)[-1] == textos.DESFAZER_MUDOU
    assert origem.read_bytes() == nova
    assert arquivo.read_bytes() == original


# ---------------------------------------------------------------------------- R1: desfazer estrito


def _editar_por_fora(arquivo: Path) -> bytes:
    arquivo.write_bytes(arquivo.read_bytes() + b"\nOutra edicao humana.\n")
    return arquivo.read_bytes()


def test_botao_de_tarefa_recusa_se_o_arquivo_mudou(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    resposta = _enviar(bot, falso, 77, "/tarefa ligar para a oficina")
    arquivo = cofre / "usuario1" / "tarefas.md"
    alterado = _editar_por_fora(arquivo)
    bot.tratar(_toque(77, _botao(resposta)))
    assert falso.enviadas[-1]["text"] == textos.DESFAZER_MUDOU
    assert arquivo.read_bytes() == alterado
    assert "- [ ] ligar para a oficina" in arquivo.read_text()
    assert [r["tipo"] for r in _recibos(cofre)] == ["afazer"]
    assert not [m for m, _ in falso.chamadas if m == "editMessageReplyMarkup"]


def test_botao_de_compra_recusa_se_a_lista_mudou(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    (cofre / "compartilhado").mkdir(exist_ok=True)
    lista = cofre / "compartilhado" / "compras.md"
    shutil.copy(EXEMPLO / "compartilhado" / "compras.md", lista)
    resposta = _enviar(bot, falso, 88, "/compra manteiga")
    alterado = _editar_por_fora(lista)
    bot.tratar(_toque(88, _botao(resposta)))
    assert falso.enviadas[-1]["text"] == textos.DESFAZER_MUDOU
    assert lista.read_bytes() == alterado


def test_botao_de_tarefa_ainda_desfaz_com_o_arquivo_intacto(mundo) -> None:  # type: ignore[no-untyped-def]
    bot, falso, cofre = mundo
    resposta = _enviar(bot, falso, 77, "/tarefa ligar para a oficina")
    bot.tratar(_toque(77, _botao(resposta)))
    assert falso.enviadas[-1]["text"] == textos.DESFEITO
    assert "ligar para a oficina" not in (cofre / "usuario1" / "tarefas.md").read_text()


def test_nucleo_estrito_recusa_e_o_uso_normal_do_afazer_continua(tmp_path: Path) -> None:
    """A garantia 5 não muda: sem `estrito`, o afazer único sai de um arquivo alterado em outro
    ponto; com `estrito` (o botão), qualquer mudança recusa."""
    from karu.nucleo.cofre import ArquivoModificado, autoria_pessoa

    cofre, dados = tmp_path / "cofre", tmp_path / "dados"
    (cofre / "usuario1").mkdir(parents=True)
    dados.mkdir()
    nucleo = Cofre(cofre, dados)
    arquivo = cofre / "usuario1" / "tarefas.md"
    arquivo.write_bytes(b"## \xf0\x9f\x93\x8b Afazeres R\xc3\xa1pidos\n")
    quem = autoria_pessoa("usuario1")
    r1 = nucleo.anotar_afazer("usuario1", "um", autoria=quem)
    alterado = _editar_por_fora(arquivo)
    with pytest.raises(ArquivoModificado):
        nucleo.desfazer_como_pessoa(r1, quem, estrito=True)
    assert arquivo.read_bytes() == alterado
    nucleo.desfazer_como_pessoa(r1, quem)  # uso normal (não estrito): remove só a linha
    assert b"- [ ] um" not in arquivo.read_bytes()
    assert b"Outra edicao humana." in arquivo.read_bytes()


def test_conferencia_estrita_e_a_remocao_acontecem_sob_a_mesma_trava(
    mundo, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    """Uma escrita concorrente espera o desfazer terminar: a conferência não fica numa trava e a
    remoção noutra."""
    import threading

    bot, falso, cofre = mundo
    resposta = _enviar(bot, falso, 77, "/tarefa ligar para a oficina")
    nucleo = Escritor(cofre, cofre.parent / "estado").nucleo()
    dentro = threading.Event()
    soltar = threading.Event()
    original = Cofre._aplicar

    def pausar(self: Cofre, evento: dict[str, Any], antes: Any, depois: Any, modo: Any) -> str:
        if evento["tipo"] == "desfazer":
            dentro.set()
            assert soltar.wait(timeout=10)
        return original(self, evento, antes, depois, modo)

    monkeypatch.setattr(Cofre, "_aplicar", pausar)
    resultado: dict[str, str] = {}
    desfazer = threading.Thread(target=lambda: bot.tratar(_toque(77, _botao(resposta))))
    desfazer.start()
    assert dentro.wait(timeout=10)
    concorrente = threading.Thread(
        target=lambda: resultado.update(id=nucleo.anotar_afazer("usuario1", "chegou no meio"))
    )
    concorrente.start()
    concorrente.join(timeout=0.5)
    assert concorrente.is_alive()  # presa na trava enquanto o desfazer confere e remove
    soltar.set()
    desfazer.join(timeout=10)
    concorrente.join(timeout=10)
    texto = (cofre / "usuario1" / "tarefas.md").read_text()
    assert "ligar para a oficina" not in texto
    assert "- [ ] chegou no meio" in texto
    assert [r["tipo"] for r in _recibos(cofre)] == ["afazer", "desfazer", "afazer"]
