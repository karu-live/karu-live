"""O teto de custo de verdade: admissão com saída imposta, liquidação em erro e cancelamento,
e o saldo diário compartilhado (duas respostas, dois processos, reserva interrompida)."""

from __future__ import annotations

import json
import multiprocessing
from collections.abc import Iterator, Mapping
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from karu.ia import laco, medicao, servico, textos
from karu.ia.custo import (
    Controle,
    Preco,
    ProvedorGuardado,
    TetoEstourado,
    Tetos,
    estimar_tokens_cobranca,
)
from karu.ia.ferramentas import ESQUEMAS
from karu.ia.orcamento import ARQUIVO, Orcamento
from karu.ia.provedor import (
    Configuracao,
    ErroProvedor,
    Parcial,
    ProvedorOpenAI,
    Texto,
    Uso,
    UsoInformado,
)
from tests.ajuda_ia import AGORA, Falso, chamada, criar_cofre, texto, uso

DIA = date(2026, 11, 19)
# Saída a US$ 1 por milhão e entrada de graça: cada token de saída custa US$ 0,000001.
SO_SAIDA = Preco(entrada=0.0, saida=1.0, cache=0.0)


def livro(estado: Path, **kw: Any) -> Orcamento:
    return Orcamento(estado, lambda: DIA, **kw)


def controle(estado: Path, *, resposta: float, dia: float, preco: Preco = SO_SAIDA) -> Controle:
    return Controle(Tetos(resposta, 90.0, dia), preco, livro(estado))


class Transporte:
    """Transporte falso do adaptador real: entrega linhas e depois falha (ou não)."""

    def __init__(self, linhas: list[str], erro: Exception | None = None) -> None:
        self.linhas, self.erro = linhas, erro
        self.corpos: list[dict[str, Any]] = []

    def abrir(
        self, url: str, cabecalhos: Mapping[str, str], corpo: bytes, tempo_limite: float
    ) -> Iterator[str]:
        self.corpos.append(json.loads(corpo))
        yield from self.linhas
        if self.erro:
            raise self.erro


def sse(*pedacos: object) -> list[str]:
    return [f"data: {json.dumps(p)}" for p in pedacos]


def delta(conteudo: str) -> dict[str, Any]:
    return {"choices": [{"delta": {"content": conteudo}}]}


# ---------------------------------------------------------------------------- 1. admissão


def test_toda_chamada_recebe_max_tokens_derivado_do_saldo(tmp_path: Path) -> None:
    c = controle(tmp_path, resposta=0.001, dia=0.001)  # cabem 1.000 tokens de saída
    falso = Falso([[texto("ok"), uso(0, 10)]])
    list(ProvedorGuardado(falso, c).conversar([{"role": "user", "content": "oi"}], []))
    assert falso.chamados[0].max_tokens == 1000


def test_o_pedido_maior_que_o_saldo_e_reduzido_e_o_menor_e_mantido(tmp_path: Path) -> None:
    c = controle(tmp_path, resposta=0.001, dia=10.0)
    falso = Falso([[uso(0, 1)], [uso(0, 1)]])
    guardado = ProvedorGuardado(falso, c)
    list(guardado.conversar([], [], max_tokens=50_000))
    list(guardado.conversar([], [], max_tokens=300))
    assert [x.max_tokens for x in falso.chamados] == [1000, 300]


def test_sem_pedido_vale_o_teto_de_saida_e_o_saldo_do_dia_manda_mais_que_o_da_resposta(
    tmp_path: Path,
) -> None:
    c = controle(tmp_path, resposta=10.0, dia=0.0005)
    falso = Falso([[uso(0, 1)]])
    list(ProvedorGuardado(falso, c).conversar([], []))
    assert falso.chamados[0].max_tokens == 500  # US$ 0,0005 do dia, não os US$ 10 da resposta
    grande = controle(tmp_path / "outro", resposta=100.0, dia=100.0)
    falso2 = Falso([[uso(0, 1)]])
    list(ProvedorGuardado(falso2, grande).conversar([], []))
    assert falso2.chamados[0].max_tokens == 4096


def test_a_entrada_e_os_esquemas_das_ferramentas_entram_na_conta(tmp_path: Path) -> None:
    caro = Preco(entrada=100.0, saida=1.0, cache=0.0)
    esquemas = estimar_tokens_cobranca(ESQUEMAS)
    assert esquemas > 500
    sem = controle(tmp_path / "a", resposta=0.01, dia=1.0, preco=caro)
    falso = Falso([[uso(10, 1)]])
    list(ProvedorGuardado(falso, sem).conversar([{"role": "user", "content": "oi"}], []))
    assert falso.chamados[0].max_tokens is not None  # sem ferramentas, cabe
    com = controle(tmp_path / "b", resposta=0.01, dia=1.0, preco=caro)
    recusado = Falso([[uso(10, 1)]])
    with pytest.raises(TetoEstourado) as erro:
        list(
            ProvedorGuardado(recusado, com).conversar([{"role": "user", "content": "oi"}], ESQUEMAS)
        )
    assert erro.value.motivo == "usd"
    assert recusado.chamados == []  # nada saiu


def test_sem_saldo_para_o_minimo_a_chamada_nem_sai(tmp_path: Path) -> None:
    c = controle(tmp_path, resposta=0.0001, dia=10.0)  # só 100 tokens: menos que o mínimo de 200
    falso = Falso([[uso(0, 1)]])
    with pytest.raises(TetoEstourado) as erro:
        list(ProvedorGuardado(falso, c).conversar([], []))
    assert erro.value.motivo == "usd"
    assert falso.chamados == []
    d = controle(tmp_path / "d", resposta=10.0, dia=0.0001)
    with pytest.raises(TetoEstourado) as erro_dia:
        list(ProvedorGuardado(falso, d).conversar([], []))
    assert erro_dia.value.motivo == "dia"


def test_o_adaptador_real_manda_max_tokens_e_o_custo_nao_passa_do_teto(tmp_path: Path) -> None:
    """A reprodução do portão: tetos de US$ 0,001 e um provedor que tenta gastar o dobro."""
    transporte = Transporte(
        sse(delta("x"), {"choices": [], "usage": {"prompt_tokens": 0, "completion_tokens": 1000}})
    )
    provedor = ProvedorOpenAI(Configuracao("m", "https://api.exemplo.test/v1"), transporte)
    c = controle(tmp_path, resposta=0.001, dia=0.001)
    list(ProvedorGuardado(provedor, c).conversar([], []))
    assert transporte.corpos[0]["max_tokens"] == 1000  # o provedor recebe o limite imposto
    # um provedor que desrespeita o limite é medido pelo que informou, e o saldo acaba
    assert c.custo == pytest.approx(0.001)
    with pytest.raises(TetoEstourado):
        list(ProvedorGuardado(provedor, c).conversar([], []))


def test_sintese_tambem_respeita_o_saldo(tmp_path: Path) -> None:
    cofre = criar_cofre(tmp_path)
    preco = Preco(entrada=1.0, saida=1.0, cache=0.0)
    # a rodada comum gasta 800 mil tokens de entrada (US$ 0,80 de 1,00); a síntese tem US$ 0,20
    falso = Falso([[chamada("listar", {}), uso(800_000, 0)], [texto("Resumo."), uso(10, 5)]])
    resposta, _ = servico.perguntar(
        cofre,
        tmp_path / "estado",
        "usuario1",
        "liste",
        falso,
        modelo="m",
        tetos=Tetos(1.0, 90.0, 50.0),
        precos={"m": preco},
        agora=lambda: AGORA,
    )
    assert resposta.texto == "Resumo."
    sintese = falso.chamados[1]
    assert sintese.escolha == "none"
    assert sintese.max_tokens is not None
    assert sintese.max_tokens <= 200_000  # o saldo (US$ 0,20) menos a entrada estimada


def test_primeira_rodada_ferramenta_e_saldo_diario_restante(tmp_path: Path) -> None:
    cofre = criar_cofre(tmp_path)
    preco = Preco(entrada=0.0, saida=1.0, cache=0.0)
    medicao.Medidor(tmp_path / "estado").registrar(
        medicao.Medida(DIA.isoformat(), "m", 1.0, 0.1, 1, 1, 0, 0.0007, 1, 0, None)
    )
    falso = Falso([[chamada("listar", {}), uso(0, 100)], [texto("fim"), uso(0, 5)]])
    servico.perguntar(
        cofre, tmp_path / "estado", "usuario1", "liste", falso,
        modelo="m", tetos=Tetos(1.0, 90.0, 0.001), precos={"m": preco}, agora=lambda: AGORA,
    )  # fmt: skip
    # restavam US$ 0,0003 do dia (300 tokens); a 1a rodada gastou 100, sobram 200 para a 2a
    assert falso.chamados[0].max_tokens == 300
    assert falso.chamados[1].max_tokens == 200


def test_sem_margem_a_resposta_e_local_e_o_modelo_nao_e_chamado(tmp_path: Path) -> None:
    cofre = criar_cofre(tmp_path)
    falso = Falso([[texto("não deveria sair")]])
    resposta, medida = servico.perguntar(
        cofre, tmp_path / "estado", "usuario1", "oi", falso,
        modelo="m", tetos=Tetos(0.0001, 90.0, 10.0),
        precos={"m": SO_SAIDA}, agora=lambda: AGORA,
    )  # fmt: skip
    assert falso.chamados == []
    assert resposta.texto.startswith(textos.TETO_USD)
    assert medida.custo_usd == 0


# ---------------------------------------------------------------------------- 2. liquidação


def _transporte_que_falha(chars: int, *, depois: Any = None) -> Transporte:
    linhas = sse(delta("a" * chars))
    if depois:
        linhas += sse(depois)
    return Transporte(linhas, ErroProvedor("a conexão caiu"))


def test_falha_no_meio_do_texto_liquida_uma_estimativa(tmp_path: Path) -> None:
    transporte = _transporte_que_falha(8000)
    provedor = ProvedorOpenAI(Configuracao("m", "https://api.exemplo.test/v1"), transporte)
    c = controle(tmp_path, resposta=1.0, dia=1.0)
    with pytest.raises(ErroProvedor):
        list(ProvedorGuardado(provedor, c).conversar([{"role": "user", "content": "oi"}], []))
    assert c.saida >= 2600  # 8.000 caracteres a 3 por token, no mínimo
    assert c.entrada > 0
    assert livro(tmp_path).gasto_do_dia() == pytest.approx(c.custo)
    assert c.custo >= 0.0026


def test_falha_antes_do_primeiro_token_cobra_a_entrada_estimada(tmp_path: Path) -> None:
    transporte = Transporte([], ErroProvedor("sem resposta"))
    provedor = ProvedorOpenAI(Configuracao("m", "https://api.exemplo.test/v1"), transporte)
    caro = Preco(entrada=10.0, saida=1.0, cache=0.0)
    c = controle(tmp_path, resposta=1.0, dia=1.0, preco=caro)
    mensagens = [{"role": "user", "content": "x" * 3000}]
    with pytest.raises(ErroProvedor):
        list(ProvedorGuardado(provedor, c).conversar(mensagens, []))
    assert c.entrada >= 1000
    assert c.saida <= 1
    assert livro(tmp_path).gasto_do_dia() > 0


def fragmento(
    indice: int, argumentos: str, *, id_: str | None = None, nome: str = ""
) -> dict[str, Any]:
    funcao: dict[str, str] = {"arguments": argumentos}
    if nome:
        funcao["name"] = nome
    chamada_: dict[str, Any] = {"index": indice, "function": funcao}
    if id_:
        chamada_["id"] = id_
    return {"choices": [{"delta": {"tool_calls": [chamada_]}}]}


def adaptador(transporte: Transporte) -> ProvedorOpenAI:
    return ProvedorOpenAI(Configuracao("m", "https://api.exemplo.test/v1"), transporte)


def test_falha_depois_de_argumentos_de_ferramenta_cobra_a_magnitude(tmp_path: Path) -> None:
    """Quatro mil caracteres de argumentos a 3 por token: ~1.334 tokens de saída, não 1."""
    argumentos = json.dumps({"texto": "x" * 3980})
    assert len(argumentos) >= 3990
    transporte = Transporte(
        sse(
            fragmento(0, argumentos[:2000], id_="t", nome="escrever_inbox"),
            fragmento(0, argumentos[2000:]),
        ),
        ErroProvedor("a conexão caiu"),
    )
    c = controle(tmp_path, resposta=1.0, dia=0.0027)
    with pytest.raises(ErroProvedor):
        list(ProvedorGuardado(adaptador(transporte), c).conversar([], []))
    esperado = (len("escrever_inbox") + len(argumentos)) // 3 + 1
    assert c.saida == esperado
    assert c.saida >= 1300
    assert c.custo == pytest.approx(esperado / 1e6)
    assert livro(tmp_path).gasto_do_dia() == pytest.approx(esperado / 1e6)
    # o efeito na próxima admissão: sobram US$ 0,0013 do dia; uma segunda queda fecha o dia
    segunda = Transporte(
        sse(fragmento(0, argumentos, id_="t", nome="escrever_inbox")), ErroProvedor("x")
    )
    c2 = controle(tmp_path, resposta=1.0, dia=0.0027)
    with pytest.raises(ErroProvedor):
        list(ProvedorGuardado(adaptador(segunda), c2).conversar([], []))
    c3 = controle(tmp_path, resposta=1.0, dia=0.0027)
    with pytest.raises(TetoEstourado) as erro:
        list(ProvedorGuardado(Falso([[uso(0, 1)]]), c3).conversar([], []))
    assert erro.value.motivo == "dia"


def test_varias_chamadas_de_ferramenta_somam_todas_as_parciais(tmp_path: Path) -> None:
    transporte = Transporte(
        sse(
            fragmento(0, "a" * 900, id_="t0", nome="buscar"),
            fragmento(1, "b" * 1500, id_="t1", nome="listar"),
            fragmento(2, "c" * 600, id_="t2", nome="escrever_inbox"),
            fragmento(1, "d" * 300),
        ),
        ErroProvedor("caiu"),
    )
    c = controle(tmp_path, resposta=1.0, dia=1.0)
    with pytest.raises(ErroProvedor):
        list(ProvedorGuardado(adaptador(transporte), c).conversar([], []))
    total = 900 + 1500 + 600 + 300 + len("buscar") + len("listar") + len("escrever_inbox")
    assert c.saida == total // 3 + 1


def test_texto_e_argumentos_somam(tmp_path: Path) -> None:
    transporte = Transporte(
        sse(delta("t" * 3000), fragmento(0, "a" * 3000, id_="t0", nome="buscar")),
        ErroProvedor("caiu"),
    )
    c = controle(tmp_path, resposta=1.0, dia=1.0)
    with pytest.raises(ErroProvedor):
        list(ProvedorGuardado(adaptador(transporte), c).conversar([], []))
    assert c.saida == (3000 + 3000 + len("buscar")) // 3 + 1
    assert c.saida >= 2000


def test_cancelamento_durante_os_argumentos(tmp_path: Path) -> None:
    transporte = Transporte(
        sse(
            fragmento(0, "a" * 1500, id_="t0", nome="escrever_inbox"),
            fragmento(0, "b" * 1500),
            fragmento(0, "c" * 1500),
        )
    )
    c = controle(tmp_path, resposta=1.0, dia=1.0)
    fluxo = ProvedorGuardado(adaptador(transporte), c).conversar([], [])
    # o primeiro evento do guarda já é um parcial; ele é consumido e a pessoa sai
    primeiro = next(fluxo)
    assert isinstance(primeiro, Parcial)
    fluxo.close()
    assert c.saida >= (1500 + len("escrever_inbox")) // 3
    assert c.saida < 1500  # só o que chegou até ali, não o que viria
    dados = json.loads((tmp_path / ARQUIVO).read_text())
    assert dados["reservas"] == {}
    assert dados["gasto"] == pytest.approx(c.custo)


def test_a_ferramenta_incompleta_nunca_e_executada(tmp_path: Path) -> None:
    cofre = criar_cofre(tmp_path)
    transporte = Transporte(
        sse(fragmento(0, json.dumps({"texto": "guardar isto"}), id_="t0", nome="escrever_inbox")),
        ErroProvedor("caiu antes do fim"),
    )
    resposta, medida = servico.perguntar(
        cofre, tmp_path / "estado", "usuario1", "guarde isto", adaptador(transporte),
        modelo="m", tetos=Tetos(1.0, 90.0, 10.0), precos={"m": SO_SAIDA}, agora=lambda: AGORA,
    )  # fmt: skip
    assert resposta.parada == "erro"
    assert resposta.ferramentas == []
    assert not (cofre / "inbox").exists() or not list((cofre / "inbox").iterdir())
    assert medida.saida >= 8  # os argumentos que chegaram, não 1
    assert "guardar isto" not in (tmp_path / "estado" / medicao.ARQUIVO).read_text()


def test_falha_depois_do_uso_final_com_fragmentos_nao_duplica(tmp_path: Path) -> None:
    transporte = Transporte(
        sse(
            fragmento(0, "a" * 6000, id_="t0", nome="buscar"),
            {"choices": [], "usage": {"prompt_tokens": 50, "completion_tokens": 9}},
        ),
        ErroProvedor("caiu depois do uso final"),
    )
    c = controle(tmp_path, resposta=1.0, dia=1.0, preco=Preco(1.0, 1.0, 0.0))
    with pytest.raises(ErroProvedor):
        list(ProvedorGuardado(adaptador(transporte), c).conversar([], []))
    assert (c.entrada, c.saida) == (50, 9)  # só o informado: os 6.000 caracteres não entram de novo
    assert livro(tmp_path).gasto_do_dia() == pytest.approx(59e-6)


def test_fim_normal_com_fragmentos_nao_conta_duas_vezes(tmp_path: Path) -> None:
    transporte = Transporte(
        sse(fragmento(0, "a" * 3000, id_="t0", nome="buscar"))  # sem `usage`: estima
    )
    c = controle(tmp_path, resposta=1.0, dia=1.0)
    eventos = list(ProvedorGuardado(adaptador(transporte), c).conversar([], []))
    assert [type(e).__name__ for e in eventos] == ["Parcial", "ChamadaFerramenta"]
    assert c.saida == (3000 + len("buscar")) // 3 + 1  # fragmentos e chamada inteira: uma vez só


def test_provedor_falso_que_so_entrega_a_chamada_inteira_tambem_e_contado(tmp_path: Path) -> None:
    falso = Falso([[chamada("buscar", {"q": "x" * 2998})]])
    c = controle(tmp_path, resposta=1.0, dia=1.0)
    list(ProvedorGuardado(falso, c).conversar([], []))
    assert c.saida >= 1000


def test_falha_depois_do_uso_informado_nao_duplica(tmp_path: Path) -> None:
    transporte = Transporte(
        sse(delta("ok"), {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 7}}),
        ErroProvedor("caiu depois do uso"),
    )
    provedor = ProvedorOpenAI(Configuracao("m", "https://api.exemplo.test/v1"), transporte)
    c = controle(tmp_path, resposta=1.0, dia=1.0, preco=Preco(1.0, 1.0, 0.0))
    with pytest.raises(ErroProvedor):
        list(ProvedorGuardado(provedor, c).conversar([{"role": "user", "content": "x" * 9000}], []))
    assert (c.entrada, c.saida) == (100, 7)  # só o informado, sem estimativa por cima
    assert livro(tmp_path).gasto_do_dia() == pytest.approx(107e-6)


def test_cancelamento_liquida_e_nao_deixa_reserva(tmp_path: Path) -> None:
    c = controle(tmp_path, resposta=1.0, dia=1.0)
    falso = Falso([[texto("a" * 3000), texto("b" * 3000), uso(10, 10)]])
    fluxo = ProvedorGuardado(falso, c).conversar([], [])
    assert isinstance(next(fluxo), Texto)
    fluxo.close()
    assert c.saida >= 1000
    dados = json.loads((tmp_path / ARQUIVO).read_text())
    assert dados["reservas"] == {}
    assert dados["gasto"] == pytest.approx(c.custo)


def test_tres_falhas_seguidas_fecham_o_dia(tmp_path: Path) -> None:
    """A reprodução do portão: antes, o custo diário ficava em zero e admitia as três."""
    cofre = criar_cofre(tmp_path)
    erro = ErroProvedor("caiu")
    gastos = []
    for _ in range(3):
        transporte = Transporte(sse(delta("a" * 8000)), erro)
        provedor = ProvedorOpenAI(Configuracao("m", "https://api.exemplo.test/v1"), transporte)
        resposta, medida = servico.perguntar(
            cofre, tmp_path / "estado", "usuario1", "oi", provedor,
            modelo="m", tetos=Tetos(1.0, 90.0, 0.005), precos={"m": SO_SAIDA}, agora=lambda: AGORA,
        )  # fmt: skip
        gastos.append((resposta.parada, medida.saida, medida.custo_usd))
    assert gastos[0][0] == "erro"
    assert gastos[0][1] > 0
    assert gastos[0][2] > 0  # a medição não zera mais
    assert gastos[-1][0] == "dia"  # a terceira já nem é chamada


def test_medicao_de_erro_nao_traz_texto(tmp_path: Path) -> None:
    cofre = criar_cofre(tmp_path)
    transporte = Transporte(sse(delta("SEGREDO-NO-MEIO-DA-RESPOSTA")), ErroProvedor("caiu"))
    provedor = ProvedorOpenAI(Configuracao("m", "https://api.exemplo.test/v1"), transporte)
    servico.perguntar(
        cofre, tmp_path / "estado", "usuario1", "pergunta secreta", provedor,
        modelo="m", tetos=Tetos(1.0, 90.0, 10.0), precos={"m": SO_SAIDA}, agora=lambda: AGORA,
    )  # fmt: skip
    for arquivo in (tmp_path / "estado").glob("ia-*"):
        bruto = arquivo.read_text()
        assert "SEGREDO" not in bruto
        assert "secreta" not in bruto


# ------------------------------------------------------------------------- 3. saldo compartilhado


def test_duas_respostas_em_andamento_dividem_o_mesmo_saldo(tmp_path: Path) -> None:
    """A reprodução do portão, sem threads: a primeira ainda não terminou quando a segunda chega."""
    teto_dia = 0.0015
    primeira = controle(tmp_path, resposta=0.001, dia=teto_dia)
    segunda = controle(tmp_path, resposta=0.001, dia=teto_dia)
    falso1 = Falso([[texto("a"), uso(0, 1000)]])
    falso2 = Falso([[texto("b"), uso(0, 1000)]])
    fluxo1 = ProvedorGuardado(falso1, primeira).conversar([], [])
    next(fluxo1)  # a primeira está no ar, com US$ 0,001 reservados
    # a segunda só pode contar com os US$ 0,0005 que sobram: 500 tokens
    fluxo2 = ProvedorGuardado(falso2, segunda).conversar([], [])
    next(fluxo2)
    assert falso2.chamados[0].max_tokens == 500
    list(fluxo1)
    list(fluxo2)
    assert livro(tmp_path).gasto_do_dia() == pytest.approx(0.002)  # o provedor passou do limite...
    terceira = controle(tmp_path, resposta=0.001, dia=teto_dia)
    with pytest.raises(TetoEstourado) as erro:  # ...mas a contabilidade fechou o dia
        list(ProvedorGuardado(Falso([[uso(0, 1)]]), terceira).conversar([], []))
    assert erro.value.motivo == "dia"


def test_segunda_resposta_nao_cabe_enquanto_a_primeira_esta_no_ar(tmp_path: Path) -> None:
    teto_dia = 0.001
    primeira = controle(tmp_path, resposta=0.001, dia=teto_dia)
    fluxo1 = ProvedorGuardado(Falso([[texto("a"), uso(0, 10)]]), primeira).conversar([], [])
    next(fluxo1)
    segunda = controle(tmp_path, resposta=0.001, dia=teto_dia)
    falso2 = Falso([[texto("b")]])
    with pytest.raises(TetoEstourado) as erro:
        list(ProvedorGuardado(falso2, segunda).conversar([], []))
    assert erro.value.motivo == "dia"
    assert falso2.chamados == []
    list(fluxo1)  # a primeira liquida o que gastou de verdade (10 tokens): libera o resto
    terceira = controle(tmp_path, resposta=0.001, dia=teto_dia)
    falso3 = Falso([[texto("c"), uso(0, 5)]])
    list(ProvedorGuardado(falso3, terceira).conversar([], []))
    assert falso3.chamados[0].max_tokens == 990


def _processo(estado: str, fila: Any, valor: float, iniciar: Any, liberar: Any) -> None:
    orcamento = Orcamento(Path(estado), lambda: DIA)
    assert iniciar.wait(timeout=30)
    try:
        orcamento.reservar(1.0, lambda disponivel: _pedir(disponivel, valor), 60.0)
        fila.put("reservou")
    except TetoEstourado:
        fila.put("recusou")
    # O pai confere reservas vivas antes de permitir a recuperação por morte.
    assert liberar.wait(timeout=30)


def _pedir(disponivel: float, valor: float) -> float:
    if disponivel < valor:
        raise TetoEstourado("dia")
    return valor


def test_dois_processos_nao_gastam_o_mesmo_saldo(tmp_path: Path) -> None:
    contexto = multiprocessing.get_context("fork")
    fila = contexto.Queue()
    iniciar, liberar = contexto.Event(), contexto.Event()
    processos = [
        contexto.Process(target=_processo, args=(str(tmp_path), fila, 0.4, iniciar, liberar))
        for _ in range(5)
    ]
    try:
        for p in processos:
            p.start()
        iniciar.set()
        resultados = sorted(fila.get(timeout=30) for _ in processos)
        assert resultados.count("reservou") == 2  # 0,4 + 0,4 <= 1,0 < 3 x 0,4
        assert resultados.count("recusou") == 3
        dados = json.loads((tmp_path / ARQUIVO).read_text())
        assert sum(r["valor"] for r in dados["reservas"].values()) == pytest.approx(0.8)
        assert livro(tmp_path).gasto_do_dia() == pytest.approx(0.0)
        assert livro(tmp_path).disponivel(1.0) == pytest.approx(0.2)
    finally:
        iniciar.set()
        liberar.set()
        for p in processos:
            if p.pid is not None:
                p.join(timeout=30)
                if p.is_alive():
                    p.terminate()
                    p.join(timeout=5)
        fila.close()
        fila.join_thread()
    for p in processos:
        assert p.exitcode == 0
    # Agora, com todos os donos encerrados, o valor vira gasto, nunca saldo livre.
    assert livro(tmp_path).gasto_do_dia() == pytest.approx(0.8)
    assert livro(tmp_path).disponivel(1.0) == pytest.approx(0.2)
    assert json.loads((tmp_path / ARQUIVO).read_text())["reservas"] == {}


def test_reserva_interrompida_e_recuperada_como_gasto(tmp_path: Path) -> None:
    morto = livro(tmp_path, pid=lambda: 424242, vivo=lambda pid: False)
    reserva = morto.reservar(1.0, lambda _d: 0.3, 60.0)
    assert reserva.valor == 0.3
    outro = livro(tmp_path, vivo=lambda pid: pid != 424242)  # o dono morreu sem liquidar
    assert outro.disponivel(1.0) == pytest.approx(0.7)  # 0,3 viraram gasto: o lado seguro
    assert json.loads((tmp_path / ARQUIVO).read_text())["reservas"] == {}
    outro.liquidar(reserva, 0.1)  # o dono ressuscitado não duplica nada
    assert outro.gasto_do_dia() == pytest.approx(0.3)


def test_reserva_vencida_tambem_e_recuperada(tmp_path: Path) -> None:
    relogio = [1000.0]
    a = livro(tmp_path, agora=lambda: relogio[0])
    a.reservar(1.0, lambda _d: 0.25, 30.0)
    assert a.disponivel(1.0) == pytest.approx(0.75)  # ainda no prazo
    relogio[0] += 31.0
    assert a.disponivel(1.0) == pytest.approx(0.75)
    assert json.loads((tmp_path / ARQUIVO).read_text())["reservas"] == {}
    assert a.gasto_do_dia() == pytest.approx(0.25)


def test_livro_novo_nasce_do_gasto_medido_e_o_estragado_tambem(tmp_path: Path) -> None:
    medicao.Medidor(tmp_path).registrar(
        medicao.Medida(DIA.isoformat(), "m", 1.0, 0.1, 1, 1, 0, 0.4, 1, 0, None)
    )
    assert livro(tmp_path).gasto_do_dia() == pytest.approx(0.4)
    livro(tmp_path).registrar_gasto(0.1)
    assert livro(tmp_path).gasto_do_dia() == pytest.approx(0.5)
    (tmp_path / ARQUIVO).write_text("{ estragado")
    assert livro(tmp_path).gasto_do_dia() == pytest.approx(0.4)  # o lado seguro, nunca zero
    (tmp_path / ARQUIVO).write_text(
        json.dumps({"versao": 1, "dia": "x", "gasto": "a", "reservas": {}})
    )
    assert livro(tmp_path).gasto_do_dia() == pytest.approx(0.4)


def test_virar_o_dia_zera_o_gasto(tmp_path: Path) -> None:
    dia = [DIA]
    o = Orcamento(tmp_path, lambda: dia[0])
    o.registrar_gasto(0.9)
    dia[0] = date(2026, 11, 20)
    assert o.disponivel(1.0) == pytest.approx(1.0)


def test_o_teto_diario_e_separado_do_orcamento_da_resposta(tmp_path: Path) -> None:
    c = controle(tmp_path, resposta=100.0, dia=0.002)
    livro(tmp_path).registrar_gasto(0.0015)
    falso = Falso([[uso(0, 1)]])
    list(ProvedorGuardado(falso, c).conversar([], []))
    assert falso.chamados[0].max_tokens == 500  # manda o dia, mesmo com a resposta folgada


def test_liquidar_sem_reserva_e_inofensivo(tmp_path: Path) -> None:
    o = livro(tmp_path)
    reserva = o.reservar(1.0, lambda _d: 0.2, 60.0)
    o.liquidar(reserva, 0.05)
    o.liquidar(reserva, 0.05)  # a segunda vez não faz nada
    assert o.gasto_do_dia() == pytest.approx(0.05)


def test_usouinformado_e_laco_sem_provedor_real() -> None:
    assert laco.MAX_TOKENS_SINTESE == 8192
    assert Uso(1, 2, 3) == UsoInformado(Uso(1, 2, 3)).uso
