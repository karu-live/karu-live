"""Testes de horário natural e múltiplas tarefas numa mesma fala (PK-V2-P10)."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest

from karu.busca import Busca
from karu.escrita import Escritor
from karu.fala_tarefas import extrair_horario, separar_tarefas_da_fala
from karu.membros import Pessoa
from karu.telegram import textos, vinculos
from karu.telegram.bot import Bot
from karu.telegram.cliente import ClienteTelegram
from tests.test_telegram import TOKEN, Falso, _cofre, _msg

HOJE = date(2026, 11, 19)  # quinta-feira
AGORA = datetime(2026, 11, 19, 9, 0)
PESSOA = Pessoa(id="usuario1", ambiente="usuario1", nome="Usuário 1")


@pytest.mark.parametrize(
    ("entrada", "limpo_esperado", "hora_esperada"),
    [
        ("Consulta médica às 14:30", "Consulta médica", "14:30"),
        ("Ligar para oficina as 9:05", "Ligar para oficina", "09:05"),
        ("Reunião 14h", "Reunião", "14:00"),
        ("Reunião às 14h", "Reunião", "14:00"),
        ("Dentista 14h30 amanhã", "Dentista amanhã", "14:30"),
        ("Treino 07:15 amanhã", "Treino amanhã", "07:15"),
        ("Buscar pacote ⏰ 18:00", "Buscar pacote", "18:00"),
        (
            "Ver vídeo https://exemplo.com/a:14:30 amanhã",
            "Ver vídeo https://exemplo.com/a:14:30 amanhã",
            None,
        ),
        ("Horário inválido 25:00", "Horário inválido 25:00", None),
        ("Horário inválido 14:75", "Horário inválido 14:75", None),
        ("Horário inválido 24h", "Horário inválido 24h", None),
        ("Horário inválido 14h99", "Horário inválido 14h99", None),
    ],
)
def test_extrair_horario_validos_e_invalidos(
    entrada: str, limpo_esperado: str, hora_esperada: str | None
) -> None:
    limpo, hora = extrair_horario(entrada)
    assert limpo == limpo_esperado
    assert hora == hora_esperada


def test_separar_tarefas_multiplas_fala_compras_e_linhas() -> None:
    assert separar_tarefas_da_fala("comprar leite, ligar para o médico e pagar a conta amanhã") == [
        "Comprar leite",
        "Ligar para o médico",
        "Pagar a conta amanhã",
    ]
    assert separar_tarefas_da_fala("Comprar leite, pão e ovos") == [
        "Comprar leite",
        "Comprar pão",
        "Comprar ovos",
    ]
    assert separar_tarefas_da_fala("- Lavar o carro\n- Trocar lâmpada da sala") == [
        "Lavar o carro",
        "Trocar lâmpada da sala",
    ]


@pytest.mark.parametrize(
    "ambiguo",
    [
        "Reunião com João, Maria e Pedro sobre o orçamento",
        "Comprar presente para a mãe e o pai",
        "Conversar sobre café, chá e livros",
        "Revisar plano @projeto e @casa",
    ],
)
def test_separar_tarefas_caso_ambiguo_nao_separa_e_nao_perde_texto(ambiguo: str) -> None:
    assert separar_tarefas_da_fala(ambiguo) == [ambiguo]


def test_escritor_anotar_tarefas_horario_e_desfazer(tmp_path: Path) -> None:
    cofre = _cofre(tmp_path)
    estado = tmp_path / "estado"
    escritor = Escritor(cofre, estado)

    gravadas = escritor.anotar_tarefas(
        PESSOA,
        "comprar leite, ligar para o médico 14h e pagar a conta 16:30 amanhã",
        data_ref=HOJE,
    )
    assert len(gravadas) == 3
    assert gravadas[0].caminho == "compartilhado/lembretes_casa.md"
    assert gravadas[0].texto == "Comprar leite"
    assert gravadas[1].caminho == "usuario1/tarefas.md"
    assert gravadas[1].texto == "Ligar para o médico ⏰ 14:00"
    assert gravadas[2].caminho == "usuario1/tarefas.md"
    assert gravadas[2].texto == "Pagar a conta ⏰ 16:30 📅 2026-11-20"
    assert all(g.recibo is not None for g in gravadas)

    # Cada gravação tem seu próprio recibo e pode ser desfeita individualmente
    recibo_medico = gravadas[1].recibo
    assert recibo_medico is not None
    escritor.desfazer(PESSOA, recibo_medico)
    assert "Ligar para o médico" not in (cofre / "usuario1/tarefas.md").read_text(encoding="utf-8")
    assert "Comprar leite" in (cofre / "compartilhado/lembretes_casa.md").read_text(
        encoding="utf-8"
    )


def test_telegram_tarefa_multipla_horario_e_desfazer(tmp_path: Path) -> None:
    cofre = _cofre(tmp_path)
    estado = tmp_path / "estado"
    falso = Falso()
    cliente = ClienteTelegram(falso, token=TOKEN, dormir=lambda _s: None)
    busca = Busca(cofre, estado, intervalo=0)
    bot = Bot(
        cofre,
        busca,
        cliente,
        hoje=lambda: HOJE,
        agora=lambda: AGORA,
        token=TOKEN,
        escritor=Escritor(cofre, estado),
        estado=estado,
    )
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    bot.tratar(_msg(1, 77, f"/vincular {codigo}"))
    falso.enviadas.clear()

    bot.tratar(_msg(2, 77, "/tarefa comprar leite, ligar para o médico 14h e pagar a conta amanhã"))
    assert len(falso.enviadas) == 1
    enviada = falso.enviadas[0]
    assert "Anotei 3 tarefas:" in enviada["text"]
    assert "Comprar leite" in enviada["text"]
    assert "Ligar para o médico ⏰ 14:00" in enviada["text"]
    assert "Pagar a conta 📅 2026-11-20" in enviada["text"]
    teclado = enviada["reply_markup"]["inline_keyboard"]
    assert len(teclado) == 3

    # Desfazer a primeira tarefa (em lembretes_casa.md) e a última (em usuario1/tarefas.md)
    for idx in (0, 2):
        cb = teclado[idx][0]["callback_data"]
        bot.tratar(
            {
                "update_id": 3 + idx,
                "callback_query": {
                    "id": f"cb-{idx}",
                    "from": {"id": 77, "is_bot": False},
                    "message": {"message_id": 10, "chat": {"id": 77, "type": "private"}},
                    "data": cb,
                },
            }
        )
        assert falso.enviadas[-1]["text"] == textos.DESFEITO
    assert "Comprar leite" not in (cofre / "compartilhado/lembretes_casa.md").read_text(
        encoding="utf-8"
    )
    assert "Pagar a conta 📅 2026-11-20" not in (cofre / "usuario1/tarefas.md").read_text(
        encoding="utf-8"
    )
    assert "Ligar para o médico ⏰ 14:00" in (cofre / "usuario1/tarefas.md").read_text(
        encoding="utf-8"
    )
