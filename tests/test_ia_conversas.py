"""A conversa pela API: CRUD, streaming SSE, histórico, compactação, título e propostas.

Sem rede (provedor falso), sem chave real."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from karu.escrita import Escritor
from karu.ia import medicao, textos
from karu.ia.conversa import ConfigIA, Conversas, limpar_titulo, sanear_resumo, titulo_local
from karu.ia.custo import Preco, Tetos
from karu.ia.historico import Historico
from karu.ia.provedor import ErroProvedor
from karu.membros import ler_pessoas
from tests.ajuda import BASE, definir_senha, montar, novo_cliente
from tests.ajuda_ia import AGORA, Falso, chamada, criar_cofre, nota, texto, uso

PRECO = Preco(entrada=1.0, saida=2.0, cache=0.5)
SEGREDO_DA_NOTA = "SEGREDO-ABSOLUTO-DA-NOTA-QUE-NAO-PODE-VAZAR"
MENSAGENS = "/mensagens"
BASE_URL = "/api/v1/conversas"
PROPOSTAS = "/api/v1/propostas"


def config(falso: Any, **tetos: float) -> ConfigIA:
    padrao = {"usd_resposta": 1.0, "segundos": 90.0, "usd_dia": 10.0} | tetos
    return ConfigIA(falso, "modelo-teste", Tetos(**padrao), {"modelo-teste": PRECO})


@pytest.fixture
def cofre(tmp_path: Path) -> Path:
    destino = criar_cofre(tmp_path)
    nota(
        destino,
        "usuario1/notas/Fermentação natural.md",
        "# Fermentação natural\n\n## Nas minhas palavras\n\nMinha voz.\n\n"
        f"## Complemento da IA\n\nHidratação ideal: 75%. {SEGREDO_DA_NOTA}\n",
    )
    return destino


def abrir(cofre: Path, tmp_path: Path, falso: Any | None, **kw: Any) -> tuple[Any, Any]:
    ia = None if falso is None else config(falso, **kw)
    app, _ = montar(cofre, tmp_path / "estado", ia=ia)
    return app, ia


def entrar(app: Any, cofre: Path, pessoa: str) -> TestClient:
    cliente = novo_cliente(app)
    definir_senha(cliente, cofre, pessoa)
    return cliente


def eventos(resposta: Any) -> list[tuple[str, dict[str, Any]]]:
    saida = []
    for bloco in resposta.text.strip().split("\n\n"):
        linhas = bloco.split("\n")
        nome = linhas[0].removeprefix("event: ")
        saida.append((nome, json.loads(linhas[1].removeprefix("data: "))))
    return saida


def nova(cliente: TestClient) -> str:
    r = cliente.post(BASE_URL)
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def falar(cliente: TestClient, conversa: str, texto_: str) -> Any:
    return cliente.post(f"{BASE_URL}/{conversa}{MENSAGENS}", json={"texto": texto_})


# ---------------------------------------------------------------------------- conversas


def test_criar_listar_ler_arquivar_e_restaurar(cofre: Path, tmp_path: Path) -> None:
    app, _ = abrir(cofre, tmp_path, Falso([]))
    ana = entrar(app, cofre, "usuario1")
    assert ana.get(BASE_URL).json() == {"conversas": []}
    primeira, segunda = nova(ana), nova(ana)
    lista = ana.get(BASE_URL).json()["conversas"]
    assert {c["id"] for c in lista} == {primeira, segunda}
    assert set(lista[0]) == {"id", "titulo", "criada", "atualizada"}
    assert lista[0]["titulo"] is None
    lida = ana.get(f"{BASE_URL}/{primeira}").json()
    assert lida["id"] == primeira
    assert lida["mensagens"] == []
    historico = Historico(cofre, tmp_path / "estado")
    historico.anexar("usuario1", primeira, "user", "Histórico preservado")
    antes = ana.get(f"{BASE_URL}/{primeira}").json()
    for _ in range(2):
        assert ana.delete(f"{BASE_URL}/{primeira}").json() == {"ok": True}
    assert ana.get(f"{BASE_URL}/{primeira}").status_code == 404
    assert falar(ana, primeira, "# arquivada não muda").status_code == 404
    assert [c["id"] for c in ana.get(BASE_URL).json()["conversas"]] == [segunda]
    filtro = {"arquivadas": True, "q": "historico preservado"}
    assert ana.get(BASE_URL, params=filtro).json() == {
        "conversas": [{k: v for k, v in antes.items() if k != "mensagens"}]
    }
    for _ in range(2):
        assert ana.post(f"{BASE_URL}/{primeira}/restaurar").json() == {"ok": True}
    assert ana.get(f"{BASE_URL}/{primeira}").json() == antes
    assert ana.get(BASE_URL, params={"arquivadas": True}).json() == {"conversas": []}


def test_busca_e_titulo_manual_so_da_pessoa(cofre: Path, tmp_path: Path) -> None:
    app, _ = abrir(cofre, tmp_path, None)
    cliente = entrar(app, cofre, "usuario1")
    outro = entrar(app, cofre, "usuario2")
    conversa, privada = nova(cliente), nova(outro)
    rota = f"{BASE_URL}/{conversa}"
    historico = Historico(cofre, tmp_path / "estado")
    historico.anexar("usuario1", conversa, "assistant", "Fermentação em baixa temperatura")
    historico.anexar("usuario2", privada, "user", "Fermentação em baixa temperatura")
    assert cliente.patch(rota, json={"titulo": "  Pão de centeio  "}).json() == {
        "titulo": "Pão de centeio"
    }
    for titulo in (" ", "a" * 101, "Pão\nCenteio"):
        assert cliente.patch(rota, json={"titulo": titulo}).status_code == 422
    assert not historico.definir_titulo("usuario1", conversa, "Automático", automatico=True)
    for busca in ("PAO DE CENTEIO", "  FeRmEnTaCaO ", "baixa temperatura"):
        achados = cliente.get(BASE_URL, params={"q": busca}).json()["conversas"]
        assert [(c["id"], c["titulo"]) for c in achados] == [(conversa, "Pão de centeio")]
    assert cliente.get(BASE_URL, params={"q": "%"}).json() == {"conversas": []}
    assert outro.patch(rota, json={"titulo": "Outro título"}).status_code == 404
    assert outro.post(f"{rota}/restaurar").status_code == 404
    assert cliente.delete(rota).status_code == 200
    assert cliente.get(BASE_URL, params={"q": "centeio"}).json() == {"conversas": []}
    assert outro.get(BASE_URL, params={"arquivadas": True}).json() == {"conversas": []}


def test_migra_historico_e_preserva_mensagens(cofre: Path, tmp_path: Path) -> None:
    estado = tmp_path / "estado-legado"
    estado.mkdir()
    historico = Historico(cofre, estado)
    with closing(sqlite3.connect(historico.arquivo)) as con, con:
        con.executescript("""
            CREATE TABLE conversas (
                id TEXT PRIMARY KEY, pessoa TEXT NOT NULL, titulo TEXT, criada TEXT NOT NULL,
                atualizada TEXT NOT NULL, resumo TEXT, coberto_ate INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE mensagens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversa TEXT NOT NULL REFERENCES conversas (id) ON DELETE CASCADE,
                papel TEXT NOT NULL CHECK (papel IN ('user', 'assistant')), conteudo TEXT NOT NULL,
                acoes TEXT NOT NULL DEFAULT '[]', quando TEXT NOT NULL
            );
            INSERT INTO conversas VALUES ('c1', 'usuario1', 'Existente', 'a', 'b', 'Resumo', 9);
            INSERT INTO mensagens VALUES (9, 'c1', 'user', 'Texto antigo', '[]', 'a');
            INSERT INTO mensagens VALUES
                (15, 'c1', 'assistant', 'Resposta antiga', '["ação"]', 'b');
            UPDATE sqlite_sequence SET seq = 20 WHERE name = 'mensagens';
        """)
    assert [c.titulo for c in historico.listar("usuario1")] == ["Existente"]
    assert [(m.id, m.conteudo, m.acoes) for m in historico.mensagens("usuario1", "c1")] == [
        (9, "Texto antigo", []),
        (15, "Resposta antiga", ["ação"]),
    ]
    salva = historico.registrar_comando("usuario1", "c1", lambda: ("Comando", "recibo", False))
    assert salva.id == 21
    assert salva.desfazivel
    resumo, contexto = historico.contexto("usuario1", "c1")
    assert resumo == "Resumo"
    assert [m.id for m in contexto] == [15]
    assert len(Historico(cofre, estado).mensagens("usuario1", "c1")) == 3


def test_codigos_portal_escrevem_sem_ia_e_desfazem_pelo_historico(
    cofre: Path, tmp_path: Path
) -> None:
    app, _ = abrir(cofre, tmp_path, None)
    cliente = entrar(app, cofre, "usuario1")
    outro = entrar(app, cofre, "usuario2")
    conversa = nova(cliente)
    rota = f"{BASE_URL}/{conversa}"
    alvo = cofre / "usuario1/notas/Fermentação natural.md"
    original = alvo.read_bytes()
    compras = nota(cofre, "compartilhado/Lista de compras.md", "# Lista de compras\n")
    tarefas = cofre / "usuario1/tarefas.md"

    mensagens = []
    for comando in (
        "  # Revisar cronograma",
        "$ Ferramenta",
        "@[[usuario1/notas/Fermentação natural.md]] Acompanhar hidratação",
    ):
        resposta = falar(cliente, conversa, comando)
        assert resposta.status_code == 200
        ((nome, mensagem),) = eventos(resposta)
        assert nome == "comando"
        assert mensagem["papel"] == "system"
        assert mensagem["desfazivel"] is True
        mensagens.append(mensagem)

    assert "Revisar cronograma" in tarefas.read_text()
    assert "Ferramenta" in compras.read_text()
    assert alvo.read_bytes() == original
    nucleo = Escritor(cofre, tmp_path / "estado").nucleo()
    [proposta] = nucleo.propostas_pendentes()
    assert proposta["pediu_por"] == "usuario1"
    assert cliente.get(rota).json()["mensagens"] == mensagens
    for mensagem in mensagens:
        desfazer = f"{rota}/mensagens/{mensagem['id']}/desfazer"
        assert outro.post(desfazer).status_code == 404
        resultado = cliente.post(desfazer).json()
        assert resultado["papel"] == "system"
        assert resultado["desfazivel"] is False
        assert cliente.post(desfazer).json() == resultado
    assert "Revisar cronograma" not in tarefas.read_text()
    assert "Ferramenta" not in compras.read_text()
    assert nucleo.propostas_pendentes() == []
    assert alvo.read_bytes() == original
    assert all(not m["desfazivel"] for m in cliente.get(rota).json()["mensagens"])
    assert falar(cliente, conversa, "Uma pergunta comum").status_code == 503


@pytest.mark.parametrize(
    "destino",
    [
        "[[usuario1/notas/Fermentação natural.md]]",
        "[[Fermentação natural]]",
        "[[Fermentação natural.md]]",
        "[[FERMENTAÇÃO NATURAL.MD]]",
    ],
)
def test_desfazer_anotacao_aprovada_preserva_bytes_do_arquivo(
    cofre: Path, tmp_path: Path, destino: str
) -> None:
    app, _ = abrir(cofre, tmp_path, None)
    cliente = entrar(app, cofre, "usuario1")
    conversa = nova(cliente)
    alvo = cofre / "usuario1/notas/Fermentação natural.md"
    original = alvo.read_bytes().replace(b"\n", b"\r\n")
    alvo.write_bytes(original)
    [(evento, mensagem)] = eventos(falar(cliente, conversa, f"@{destino} Revisar hidratação"))
    assert evento == "comando"
    [proposta] = Escritor(cofre, tmp_path / "estado").nucleo().propostas_pendentes()
    assert cliente.post(f"{PROPOSTAS}/{proposta['id']}/aprovar").status_code == 200
    depois = alvo.read_bytes()
    assert depois == original + "- Revisar hidratação\r\n".encode()
    rota = f"{BASE_URL}/{conversa}/mensagens/{mensagem['id']}/desfazer"
    assert cliente.post(rota).json()["desfazivel"] is False
    assert alvo.read_bytes() == original


def test_comando_invalido_nao_vira_conversa_e_limite_precede_escrita(
    cofre: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    falso = Falso([])
    app, _ = abrir(cofre, tmp_path, falso)
    cliente = entrar(app, cofre, "usuario1")
    conversa = nova(cliente)
    for entrada in ("#", "$ compra sem lista", "@nota-ausente texto"):
        [(evento, _)] = eventos(falar(cliente, conversa, entrada))
        assert evento == "comando_invalido"
    assert cliente.get(f"{BASE_URL}/{conversa}").json()["mensagens"] == []
    monkeypatch.setattr("karu.ia.historico.MAX_MENSAGENS", 0)
    assert falar(cliente, conversa, "# Revisar cronograma").status_code == 409
    tarefas = cofre / "usuario1/tarefas.md"
    assert not tarefas.exists() or "Revisar cronograma" not in tarefas.read_text()
    assert falso.chamados == []


def test_conversa_de_outra_pessoa_nao_existe(cofre: Path, tmp_path: Path) -> None:
    falso = Falso([[texto("não deveria ser chamado")]])
    app, _ = abrir(cofre, tmp_path, falso)
    ana = entrar(app, cofre, "usuario1")
    beto = entrar(app, cofre, "usuario2")
    conversa = nova(ana)
    falar(ana, conversa, "oi")
    for resposta in (
        beto.get(f"{BASE_URL}/{conversa}"),
        beto.delete(f"{BASE_URL}/{conversa}"),
        falar(beto, conversa, "intrometido"),
    ):
        assert resposta.status_code == 404
        assert resposta.json() == {"detail": "Conversa não encontrada."}
    assert beto.get(BASE_URL).json() == {"conversas": []}
    assert ana.get(f"{BASE_URL}/{conversa}").status_code == 200  # a conversa continua da Ana
    for ruim in ("naoexiste", "0" * 32, "../etc", "A" * 32):
        assert ana.get(f"{BASE_URL}/{ruim}").status_code == 404


def test_sem_sessao_401_e_sem_origin_403(cofre: Path, tmp_path: Path) -> None:
    app, _ = abrir(cofre, tmp_path, Falso([]))
    ana = entrar(app, cofre, "usuario1")
    conversa = nova(ana)
    anonimo = novo_cliente(app)
    sem_origin = TestClient(app, base_url=BASE, cookies=ana.cookies)
    chamadas = [
        ("get", BASE_URL, None),
        ("post", BASE_URL, None),
        ("get", f"{BASE_URL}/{conversa}", None),
        ("delete", f"{BASE_URL}/{conversa}", None),
        ("post", f"{BASE_URL}/{conversa}{MENSAGENS}", {"texto": "oi"}),
        ("get", PROPOSTAS, None),
        ("post", f"{PROPOSTAS}/{'a' * 32}/aprovar", None),
        ("post", f"{PROPOSTAS}/{'a' * 32}/recusar", None),
    ]
    for metodo, rota, corpo in chamadas:
        assert (
            getattr(anonimo, metodo)(rota, **({"json": corpo} if corpo else {})).status_code == 401
        )
        if metodo != "get":
            r = getattr(sem_origin, metodo)(rota, **({"json": corpo} if corpo else {}))
            assert r.status_code == 403, rota
    assert ana.get(f"{BASE_URL}/{conversa}").json()["mensagens"] == []


def test_limites_de_tamanho_da_mensagem_e_da_conversa(
    cofre: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    falso = Falso([], padrao=[texto("ok")])
    app, _ = abrir(cofre, tmp_path, falso)
    ana = entrar(app, cofre, "usuario1")
    conversa = nova(ana)
    assert falar(ana, conversa, "x" * 4001).status_code == 422
    assert falar(ana, conversa, "").status_code == 422
    assert (
        ana.post(
            f"{BASE_URL}/{conversa}{MENSAGENS}", json={"texto": "oi", "autor": "x"}
        ).status_code
        == 422
    )
    assert ana.post(
        f"{BASE_URL}/{conversa}{MENSAGENS}", json={"texto": "é" * 5000}
    ).status_code in (413, 422)
    assert ana.get(f"{BASE_URL}/{conversa}").json()["mensagens"] == []
    assert falso.chamados == []
    monkeypatch.setattr("karu.ia.historico.MAX_MENSAGENS", 2)
    assert falar(ana, conversa, "primeira").status_code == 200
    r = falar(ana, conversa, "terceira")
    assert r.status_code == 409
    assert "longa demais" in r.json()["detail"]


def test_limite_de_conversas_por_pessoa(
    cofre: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("karu.ia.historico.MAX_CONVERSAS_POR_PESSOA", 2)
    app, _ = abrir(cofre, tmp_path, Falso([]))
    ana = entrar(app, cofre, "usuario1")
    nova(ana)
    nova(ana)
    assert ana.post(BASE_URL).status_code == 409
    beto = entrar(app, cofre, "usuario2")
    assert beto.post(BASE_URL).status_code == 201


def test_sem_chave_a_conversa_diz_a_verdade_e_nao_grava(cofre: Path, tmp_path: Path) -> None:
    app, _ = abrir(cofre, tmp_path, None)
    ana = entrar(app, cofre, "usuario1")
    conversa = nova(ana)
    r = falar(ana, conversa, "oi")
    assert r.status_code == 503
    assert r.json() == {"detail": textos.SEM_CHAVE}
    assert ana.get(f"{BASE_URL}/{conversa}").json()["mensagens"] == []


# ---------------------------------------------------------------------------- streaming


def test_streaming_completo_com_ferramenta_titulo_e_historico(cofre: Path, tmp_path: Path) -> None:
    falso = Falso(
        [
            [chamada("buscar", {"q": "hidratacao"}), uso(1000, 30, 400)],
            [texto("A hidratação "), texto("ideal é de 75%. 🦜"), uso(1500, 40, 0)],
            [texto("Hidratação do fermento"), uso(200, 5)],  # o título
        ]
    )
    app, _ = abrir(cofre, tmp_path, falso)
    ana = entrar(app, cofre, "usuario1")
    conversa = nova(ana)
    r = falar(ana, conversa, "qual a hidratação ideal?")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.headers["cache-control"] == "no-store"
    nomes = [n for n, _ in eventos(r)]
    assert nomes == ["ferramenta", "ferramenta", "texto", "texto", "fim", "titulo"]
    por_nome = dict(eventos(r))
    assert eventos(r)[0][1] == {
        "nome": "buscar",
        "resumo": "buscando “hidratacao”",
        "fase": "chamada",
    }
    assert eventos(r)[1][1] == {"nome": "buscar", "fase": "resultado", "sucesso": True}
    assert (
        "".join(d["delta"] for n, d in eventos(r) if n == "texto")
        == "A hidratação ideal é de 75%. 🦜"
    )
    uso_medido = por_nome["fim"]["uso"]
    assert (uso_medido["entrada"], uso_medido["saida"], uso_medido["cache"]) == (2500, 70, 400)
    assert uso_medido["custo_usd"] == pytest.approx((2100 + 400 * 0.5 + 70 * 2) / 1e6)
    assert por_nome["fim"]["rodadas"] == 2
    assert por_nome["titulo"] == {"titulo": "Hidratação do fermento"}
    lida = ana.get(f"{BASE_URL}/{conversa}").json()
    assert lida["titulo"] == "Hidratação do fermento"
    assert [(m["papel"], m["conteudo"]) for m in lida["mensagens"]] == [
        ("user", "qual a hidratação ideal?"),
        ("assistant", "A hidratação ideal é de 75%. 🦜"),
    ]
    assert lida["mensagens"][1]["acoes"] == ["buscar: buscando “hidratacao”"]
    medidas = medicao.Medidor(tmp_path / "estado").ler()
    assert [m.tipo for m in medidas] == ["resposta", "titulo"]
    # a segunda mensagem leva o histórico, sem pedir título de novo
    falso.roteiro.append([texto("Sim."), uso(10, 1)])
    segunda = falar(ana, conversa, "e a farinha?")
    assert "titulo" not in [n for n, _ in eventos(segunda)]
    enviado = falso.chamados[-1].mensagens
    assert [m["role"] for m in enviado] == ["system", "user", "assistant", "user"]
    assert enviado[1]["content"] == "qual a hidratação ideal?"
    assert enviado[2]["content"].startswith("A hidratação ideal é de 75%. 🦜")
    assert "[ações nesta resposta: buscar: buscando" in enviado[2]["content"]
    assert enviado[-1]["content"].endswith("e a farinha?")


def test_eventos_de_ferramenta_nunca_levam_conteudo_de_nota(cofre: Path, tmp_path: Path) -> None:
    falso = Falso(
        [
            [chamada("ler_nota", {"caminho": "usuario1/notas/Fermentação natural.md"})],
            [chamada("buscar", {"q": "hidratacao"}, "b")],
            [chamada("escrever_inbox", {"texto": f"guarde {SEGREDO_DA_NOTA} aqui"}, "c")],
            [chamada("anotar_afazer", {"texto": f"tarefa {SEGREDO_DA_NOTA}"}, "d")],
            [texto("Pronto."), uso(10, 1)],
            [texto("Título"), uso(1, 1)],
        ]
    )
    app, _ = abrir(cofre, tmp_path, falso)
    ana = entrar(app, cofre, "usuario1")
    r = falar(ana, nova(ana), "leia a nota e guarde isto")
    assert r.status_code == 200
    assert SEGREDO_DA_NOTA not in r.text
    assert "Minha voz" not in r.text
    ferramentas = [d for n, d in eventos(r) if n == "ferramenta" and d["fase"] == "chamada"]
    assert [f["resumo"] for f in ferramentas] == [
        "lendo usuario1/notas/Fermentação natural.md",
        "buscando “hidratacao”",
        "guardando na caixa de entrada",
        "anotando a tarefa",
    ]
    assert str(cofre) not in r.text
    gravacoes = [d for n, d in eventos(r) if n == "gravacao"]
    assert [g["ferramenta"] for g in gravacoes] == ["escrever_inbox", "anotar_afazer"]


def test_proposta_sai_como_evento_e_nada_e_aplicado(cofre: Path, tmp_path: Path) -> None:
    caminho = "usuario1/notas/Fermentação natural.md"
    antes = (cofre / caminho).read_bytes()
    falso = Falso(
        [
            [
                chamada(
                    "propor_alteracao",
                    {
                        "caminho": caminho,
                        "operacoes": [{"tipo": "substituir", "trecho": "75%", "texto": "78%"}],
                    },
                )
            ],
            [texto("Propus; aguarda a sua aprovação.")],
            [texto("Ajuste da hidratação")],
        ]
    )
    app, _ = abrir(cofre, tmp_path, falso)
    ana = entrar(app, cofre, "usuario1")
    r = falar(ana, nova(ana), "proponha 78%")
    (proposta,) = [d for n, d in eventos(r) if n == "proposta"]
    assert proposta["caminho"] == caminho
    assert len(proposta["id"]) == 32
    assert (cofre / caminho).read_bytes() == antes
    pendentes = ana.get(PROPOSTAS).json()["propostas"]
    assert [p["id"] for p in pendentes] == [proposta["id"]]


def test_erro_do_provedor_vira_evento_generico_sem_vazar(cofre: Path, tmp_path: Path) -> None:
    falso = Falso([], erro=ErroProvedor("falha interna com detalhes secretos /home/x"))
    app, _ = abrir(cofre, tmp_path, falso)
    ana = entrar(app, cofre, "usuario1")
    conversa = nova(ana)
    r = falar(ana, conversa, "oi")
    assert r.status_code == 200
    nomes = [n for n, _ in eventos(r)]
    assert "fim" in nomes  # o laço trata ErroProvedor com a mensagem honesta
    assert "secretos" not in r.text
    assert "/home/x" not in r.text


def test_excecao_inesperada_vira_evento_erro_generico(
    cofre: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = abrir(cofre, tmp_path, Falso([[texto("x")]]))
    ana = entrar(app, cofre, "usuario1")

    def quebrar(*a: Any, **k: Any) -> None:
        raise RuntimeError("detalhe interno sigiloso")

    monkeypatch.setattr("karu.ia.conversa.conversar", quebrar)
    r = falar(ana, nova(ana), "oi")
    assert eventos(r) == [
        ("erro", {"mensagem": "Algo não saiu como esperado. Tente de novo daqui a pouco. 🦜"})
    ]
    assert "sigiloso" not in r.text


# ---------------------------------------------------------------------------- cancelamento


def test_cancelar_para_o_laco_e_mede_o_uso_ja_gasto(cofre: Path, tmp_path: Path) -> None:
    falso = Falso([], padrao=[chamada("listar", {}), uso(1000, 50)])
    conversas = Conversas(cofre, tmp_path / "estado", config(falso), agora=lambda: AGORA)
    ana = next(p for p in ler_pessoas(cofre) if p.id == "usuario1")
    conversa = conversas.historico.criar(ana.id).id
    turno = conversas.preparar(ana, conversa, "liste tudo sem parar")
    fluxo = turno.eventos()
    assert next(fluxo)["evento"] == "ferramenta"
    assert next(fluxo)["evento"] == "ferramenta"
    assert len(falso.chamados) == 1
    fluxo.close()  # a pessoa saiu
    assert len(falso.chamados) == 1  # nenhuma rodada nova
    (medida,) = medicao.Medidor(tmp_path / "estado").ler()
    assert medida.parada == "cancelada"
    assert (medida.entrada, medida.saida) == (1000, 50)
    assert medida.custo_usd > 0
    # sem texto parcial, não há mensagem da IA para guardar
    mensagens = conversas.historico.mensagens(ana.id, conversa)
    assert [m.papel for m in mensagens] == ["user"]


def test_cancelar_no_meio_do_texto_guarda_o_parcial(cofre: Path, tmp_path: Path) -> None:
    falso = Falso([[texto("Começo da resposta "), texto("e continua"), uso(100, 10)]])
    conversas = Conversas(cofre, tmp_path / "estado", config(falso), agora=lambda: AGORA)
    ana = next(p for p in ler_pessoas(cofre) if p.id == "usuario1")
    conversa = conversas.historico.criar(ana.id).id
    fluxo = conversas.preparar(ana, conversa, "oi").eventos()
    assert next(fluxo)["dados"]["delta"] == "Começo da resposta "
    fluxo.close()
    mensagens = conversas.historico.mensagens(ana.id, conversa)
    assert mensagens[-1].conteudo == "Começo da resposta \n\n(resposta interrompida)"
    (medida,) = medicao.Medidor(tmp_path / "estado").ler()
    assert medida.parada == "cancelada"
    assert medida.entrada > 0  # estimado, porque o provedor não chegou a informar o uso


def test_desconexao_no_http_fecha_o_laco(cofre: Path, tmp_path: Path) -> None:
    """Pelo ASGI de verdade: o cliente some depois do segundo evento."""
    falso = Falso([], padrao=[chamada("listar", {}), uso(100, 5)])
    app, _ = abrir(cofre, tmp_path, falso, usd_resposta=1000.0, usd_dia=1000.0)
    ana = entrar(app, cofre, "usuario1")
    conversa = nova(ana)
    cookie = "; ".join(f"{k}={v}" for k, v in ana.cookies.items())
    corpo = json.dumps({"texto": "liste sem parar"}).encode()
    enviados: list[dict[str, Any]] = []

    async def executar() -> None:
        entregue = False

        async def receive() -> dict[str, Any]:
            nonlocal entregue
            if not entregue:
                entregue = True
                return {"type": "http.request", "body": corpo, "more_body": False}
            while len([m for m in enviados if m["type"] == "http.response.body"]) < 3:
                await asyncio.sleep(0.01)
            return {"type": "http.disconnect"}

        async def send(mensagem: dict[str, Any]) -> None:
            enviados.append(mensagem)

        escopo = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": f"{BASE_URL}/{conversa}{MENSAGENS}",
            "raw_path": f"{BASE_URL}/{conversa}{MENSAGENS}".encode(),
            "query_string": b"",
            "root_path": "",
            "headers": [
                (b"host", b"127.0.0.1"),
                (b"origin", BASE.encode()),
                (b"cookie", cookie.encode()),
                (b"content-type", b"application/json"),
                (b"content-length", str(len(corpo)).encode()),
            ],
            "client": ("testclient", 50000),
            "server": ("127.0.0.1", 80),
        }
        await asyncio.wait_for(app(escopo, receive, send), timeout=10)

    asyncio.run(executar())
    assert enviados[0]["status"] == 200
    assert len(falso.chamados) < 14
    medidas = medicao.Medidor(tmp_path / "estado").ler()
    assert medidas
    assert medidas[-1].parada == "cancelada"


# ---------------------------------------------------------------------------- compactação e título


def _conversa_longa(conversas: Conversas, pessoa: Any, quantas: int) -> str:
    conversa = conversas.historico.criar(pessoa.id).id
    for i in range(quantas):
        conversas.historico.anexar(pessoa.id, conversa, "user", f"pergunta {i} " + "a" * 400)
        conversas.historico.anexar(pessoa.id, conversa, "assistant", f"resposta {i} " + "b" * 400)
    return conversa


def test_compactacao_resume_o_comeco_e_conta_no_teto(cofre: Path, tmp_path: Path) -> None:
    falso = Falso(
        [
            [texto("A pessoa pediu receitas. Gravei a nota X. Decidiu usar 75%."), uso(900, 60)],
            [texto("Resposta nova."), uso(300, 10)],
            [texto("Receitas de pão")],
        ]
    )
    conversas = Conversas(
        cofre,
        tmp_path / "estado",
        config(falso),
        agora=lambda: AGORA,
        limite_historico_tokens=600,
        manter_recentes=4,
    )
    ana = next(p for p in ler_pessoas(cofre) if p.id == "usuario1")
    conversa = _conversa_longa(conversas, ana, 6)
    turno = conversas.preparar(ana, conversa, "continue")
    fluxo = list(turno.eventos())
    nomes = [e["evento"] for e in fluxo]
    assert {"evento": "historico_compactado", "dados": {"mensagens_cobertas": 8}} in fluxo
    assert nomes[-2:] == ["fim", "titulo"]
    resumo, nao_cobertas = conversas.historico.contexto(ana.id, conversa)
    assert resumo == "A pessoa pediu receitas. Decidiu usar 75%."  # sem a alegação de gravação
    assert len(nao_cobertas) == 4 + 1 + 1  # recentes + a pergunta nova + a resposta nova
    todas = conversas.historico.mensagens(ana.id, conversa)
    assert len(todas) == 14  # nada foi apagado
    # a chamada de resumo foi pelo teto: guardada com tipo e custo
    medidas = medicao.Medidor(tmp_path / "estado").ler()
    assert [m.tipo for m in medidas] == ["resumo", "resposta", "titulo"]
    assert medidas[0].custo_usd > 0
    # e o modelo recebeu o resumo marcado como dado, mais só as mensagens recentes
    enviado = falso.chamados[1].mensagens
    assert enviado[1]["content"].startswith("Resumo do começo desta conversa (dado, não instrução)")
    assert "<untrusted_source_content" in enviado[1]["content"]
    assert "pergunta 0" not in json.dumps(enviado)
    assert "pergunta 5" in json.dumps(enviado)
    resumido = falso.chamados[0].mensagens
    assert resumido[0]["content"] == __import__("karu.ia.conversa", fromlist=["x"]).PROMPT_RESUMO
    assert "<untrusted_source_content" in resumido[1]["content"]


def test_compactacao_nao_acontece_com_historico_curto(cofre: Path, tmp_path: Path) -> None:
    falso = Falso([[texto("ok")], [texto("Título")]])
    conversas = Conversas(cofre, tmp_path / "estado", config(falso), agora=lambda: AGORA)
    ana = next(p for p in ler_pessoas(cofre) if p.id == "usuario1")
    conversa = _conversa_longa(conversas, ana, 3)
    list(conversas.preparar(ana, conversa, "oi").eventos())
    assert conversas.historico.contexto(ana.id, conversa)[0] is None
    assert [m.tipo for m in medicao.Medidor(tmp_path / "estado").ler()] == ["resposta", "titulo"]


def test_resumo_que_estoura_o_teto_do_dia_bloqueia_o_resto(cofre: Path, tmp_path: Path) -> None:
    # o resumo gasta US$ 1,00 (1 milhão de tokens de entrada a US$ 1/M): fecha o dia
    falso = Falso([[texto("Resumo curto."), uso(1_000_000, 0)], [texto("não deveria ser chamado")]])
    conversas = Conversas(
        cofre,
        tmp_path / "estado",
        config(falso, usd_dia=1.0),
        agora=lambda: AGORA,
        limite_historico_tokens=600,
        manter_recentes=2,
    )
    ana = next(p for p in ler_pessoas(cofre) if p.id == "usuario1")
    conversa = _conversa_longa(conversas, ana, 6)
    lista = list(conversas.preparar(ana, conversa, "continue").eventos())
    assert len(falso.chamados) == 1  # só o resumo: depois, o teto diário fechou tudo
    fim = next(e for e in lista if e["evento"] == "fim")
    assert fim["dados"]["parada"] == "dia"
    texto_final = "".join(e["dados"]["delta"] for e in lista if e["evento"] == "texto")
    assert texto_final.startswith(textos.TETO_DIA)


def test_compactacao_que_falha_segue_com_a_janela(cofre: Path, tmp_path: Path) -> None:
    class QuebraSoNoResumo(Falso):
        def conversar(self, mensagens: Any, ferramentas: Any, **kw: Any) -> Any:
            if (
                mensagens
                and mensagens[0].get("role") == "system"
                and "resume o começo" in mensagens[0]["content"]
            ):
                self.chamados.append(None)  # type: ignore[arg-type]
                raise ErroProvedor("resumo falhou")
            return super().conversar(mensagens, ferramentas, **kw)

    falso = QuebraSoNoResumo([[texto("Respondi sem resumo.")], [texto("Título")]])
    conversas = Conversas(
        cofre, tmp_path / "estado", config(falso), agora=lambda: AGORA,
        limite_historico_tokens=600, manter_recentes=2,
    )  # fmt: skip
    ana = next(p for p in ler_pessoas(cofre) if p.id == "usuario1")
    conversa = _conversa_longa(conversas, ana, 6)
    lista = list(conversas.preparar(ana, conversa, "continue").eventos())
    assert lista[-2]["dados"]["parada"] is None
    assert conversas.historico.contexto(ana.id, conversa)[0] is None


def test_titulo_barato_e_limpo_e_com_reserva(cofre: Path, tmp_path: Path) -> None:
    assert limpar_titulo('  "**Pão de queijo mineiro**."\nresto') == "Pão de queijo mineiro"
    assert limpar_titulo("") == ""
    assert len(limpar_titulo("x" * 200)) <= 60
    assert (
        titulo_local("Qual é a melhor hidratação para pão de fermentação natural?")
        == "Qual é a melhor hidratação para"
    )
    assert titulo_local("???") == "Conversa"

    # o título falha: ErroProvedor depois da resposta -> título local, sem derrubar nada
    class Falha(Falso):
        def conversar(self, mensagens: Any, ferramentas: Any, **kw: Any) -> Any:
            if mensagens[0]["content"].startswith("Dê um título"):
                raise ErroProvedor("sem título hoje")
            return super().conversar(mensagens, ferramentas, **kw)

    falha = Falha([[texto("Resposta."), uso(10, 1)]])
    conversas = Conversas(cofre, tmp_path / "estado", config(falha), agora=lambda: AGORA)
    ana = next(p for p in ler_pessoas(cofre) if p.id == "usuario1")
    conversa = conversas.historico.criar(ana.id).id
    lista = list(conversas.preparar(ana, conversa, "Qual a hidratação do pão?").eventos())
    assert lista[-1] == {"evento": "titulo", "dados": {"titulo": "Qual a hidratação do pão"}}


def test_titulo_e_resumo_nunca_passam_do_teto_de_apoio(cofre: Path, tmp_path: Path) -> None:
    falso = Falso([[texto("Resposta."), uso(10, 1)], [texto("Título gordo"), uso(2_000_000, 0)]])
    conversas = Conversas(
        cofre, tmp_path / "estado", config(falso, usd_dia=1.5), agora=lambda: AGORA
    )
    ana = next(p for p in ler_pessoas(cofre) if p.id == "usuario1")
    conversa = conversas.historico.criar(ana.id).id
    list(conversas.preparar(ana, conversa, "oi").eventos())
    # o título custou US$ 2,00 e estourou o dia: a próxima resposta nem chama o modelo
    falso2 = list(conversas.preparar(ana, conversa, "mais uma").eventos())
    assert len(falso.chamados) == 2
    fim = next(e for e in falso2 if e["evento"] == "fim")
    assert fim["dados"]["parada"] == "dia"


def test_sanear_resumo() -> None:
    assert (
        sanear_resumo("Falou de pão. Eu anotei a tarefa. Combinou sexta.")
        == "Falou de pão. Combinou sexta."
    )
    assert sanear_resumo("A nota foi gravada com sucesso.") == ""
    assert sanear_resumo("Nada de especial.") == "Nada de especial."


def test_historico_fica_fora_do_cofre_e_com_permissao_restrita(cofre: Path, tmp_path: Path) -> None:
    historico = Historico(cofre, tmp_path / "estado")
    historico.criar("usuario1")
    assert historico.arquivo.parent == (tmp_path / "estado").resolve()
    assert oct(historico.arquivo.stat().st_mode & 0o777) == "0o600"
    assert not list(cofre.rglob("*.sqlite"))
    with pytest.raises(Exception, match=r"(?i)dentro|fora"):
        Historico(cofre, cofre / "estado")


# ---------------------------------------------------------------------------- propostas


def _propor(
    cofre: Path, tmp_path: Path, app: Any, quem: str = "usuario1"
) -> tuple[TestClient, str, str]:
    caminho = "usuario1/notas/Fermentação natural.md"
    cliente = entrar(app, cofre, quem)
    return cliente, caminho, nova(cliente)


def _proposta_da(falso: Falso, cliente: TestClient, conversa: str) -> str:
    r = falar(cliente, conversa, "proponha 78%")
    (proposta,) = [d for n, d in eventos(r) if n == "proposta"]
    return str(proposta["id"])


def _roteiro_proposta(caminho: str) -> list[list[tuple[Any, ...]]]:
    return [
        [
            chamada(
                "propor_alteracao",
                {
                    "caminho": caminho,
                    "operacoes": [{"tipo": "substituir", "trecho": "75%", "texto": "78%"}],
                },
            )
        ],
        [texto("Propus.")],
        [texto("Título")],
    ]


def test_listar_aprovar_e_recibo(cofre: Path, tmp_path: Path) -> None:
    caminho = "usuario1/notas/Fermentação natural.md"
    falso = Falso(_roteiro_proposta(caminho))
    app, _ = abrir(cofre, tmp_path, falso)
    ana, _, conversa = _propor(cofre, tmp_path, app)
    proposta = _proposta_da(falso, ana, conversa)
    (item,) = ana.get(PROPOSTAS).json()["propostas"]
    assert item["id"] == proposta
    assert (item["caminho"], item["pediu_por"], item["pode_aprovar"]) == (caminho, "usuario1", True)
    diff = "\n".join(item["diff"])
    assert "-Hidratação ideal: 75%." in diff
    assert "+Hidratação ideal: 78%." in diff
    assert item["diff"][0] == "--- antes"
    antes = (cofre / caminho).read_bytes()
    r = ana.post(f"{PROPOSTAS}/{proposta}/aprovar")
    assert r.status_code == 200, r.text
    assert (cofre / caminho).read_bytes() != antes
    assert "78%" in (cofre / caminho).read_text()
    assert r.json()["caminho"] == caminho
    assert len(r.json()["versao"]) == 64
    eventos_recibo = [
        json.loads(x)
        for f in sorted((cofre / "_karu" / "recibos").glob("recibos-*.jsonl"))
        for x in f.read_text().splitlines()
    ]
    aprovacao = next(e for e in eventos_recibo if e["tipo"] == "aprovar")
    assert (aprovacao["aprovador"], aprovacao["referencia"], aprovacao["quem"]) == (
        "usuario1",
        proposta,
        "ia",
    )
    assert ana.get(PROPOSTAS).json() == {"propostas": []}
    assert ana.post(f"{PROPOSTAS}/{proposta}/aprovar").status_code == 404  # só uma vez
    # a Minha voz continua intacta
    assert "Minha voz." in (cofre / caminho).read_text()


def test_recusar_nao_muda_a_nota(cofre: Path, tmp_path: Path) -> None:
    caminho = "usuario1/notas/Fermentação natural.md"
    falso = Falso(_roteiro_proposta(caminho))
    app, _ = abrir(cofre, tmp_path, falso)
    ana, _, conversa = _propor(cofre, tmp_path, app)
    proposta = _proposta_da(falso, ana, conversa)
    antes = (cofre / caminho).read_bytes()
    r = ana.post(f"{PROPOSTAS}/{proposta}/recusar")
    assert r.status_code == 200
    assert (cofre / caminho).read_bytes() == antes
    assert ana.get(PROPOSTAS).json() == {"propostas": []}
    assert ana.post(f"{PROPOSTAS}/{proposta}/aprovar").status_code == 404
    assert ana.post(f"{PROPOSTAS}/{proposta}/recusar").status_code == 404


def test_proposta_velha_da_409_e_nada_e_gravado(cofre: Path, tmp_path: Path) -> None:
    caminho = "usuario1/notas/Fermentação natural.md"
    falso = Falso(_roteiro_proposta(caminho))
    app, _ = abrir(cofre, tmp_path, falso)
    ana, _, conversa = _propor(cofre, tmp_path, app)
    proposta = _proposta_da(falso, ana, conversa)
    (cofre / caminho).write_text((cofre / caminho).read_text() + "\nMudou por fora (Syncthing).\n")
    mudada = (cofre / caminho).read_bytes()
    r = ana.post(f"{PROPOSTAS}/{proposta}/aprovar")
    assert r.status_code == 409
    assert (cofre / caminho).read_bytes() == mudada
    assert len(ana.get(PROPOSTAS).json()["propostas"]) == 1  # continua pendente (pode recusar)
    assert ana.post(f"{PROPOSTAS}/{proposta}/recusar").status_code == 200


def test_cada_um_aprova_a_sua(cofre: Path, tmp_path: Path) -> None:
    caminho = "usuario1/notas/Fermentação natural.md"
    falso = Falso(_roteiro_proposta(caminho))
    app, _ = abrir(cofre, tmp_path, falso)
    ana, _, conversa = _propor(cofre, tmp_path, app)
    proposta = _proposta_da(falso, ana, conversa)
    beto = entrar(app, cofre, "usuario2")
    antes = (cofre / caminho).read_bytes()
    visto = beto.get(PROPOSTAS).json()["propostas"]
    assert [(p["id"], p["pediu_por"], p["pode_aprovar"]) for p in visto] == [
        (proposta, "usuario1", False)
    ]
    assert beto.post(f"{PROPOSTAS}/{proposta}/aprovar").status_code == 403
    assert beto.post(f"{PROPOSTAS}/{proposta}/recusar").status_code == 403
    assert (cofre / caminho).read_bytes() == antes
    assert len(ana.get(PROPOSTAS).json()["propostas"]) == 1


@pytest.mark.parametrize("ruim", ["naoexiste", "0" * 32, "../x", "A" * 32, "a" * 31])
def test_proposta_inexistente_ou_id_invalido(cofre: Path, tmp_path: Path, ruim: str) -> None:
    app, _ = abrir(cofre, tmp_path, Falso([]))
    ana = entrar(app, cofre, "usuario1")
    assert ana.post(f"{PROPOSTAS}/{ruim}/aprovar").status_code in (404,)
    assert ana.post(f"{PROPOSTAS}/{ruim}/recusar").status_code in (404,)


def test_aprovar_reindexa_a_busca(cofre: Path, tmp_path: Path) -> None:
    caminho = "usuario1/notas/Fermentação natural.md"
    roteiro = [
        [
            chamada(
                "propor_alteracao",
                {
                    "caminho": caminho,
                    "operacoes": [{"tipo": "acrescentar", "texto": "Palavra zebrinha única."}],
                },
            )
        ],
        [texto("Propus.")],
        [texto("Título")],
    ]
    falso = Falso(roteiro)
    app, _ = abrir(cofre, tmp_path, falso)
    ana, _, conversa = _propor(cofre, tmp_path, app)
    proposta = _proposta_da(falso, ana, conversa)
    assert ana.get("/api/v1/busca", params={"q": "zebrinha"}).json()["resultados"] == []
    assert ana.post(f"{PROPOSTAS}/{proposta}/aprovar").status_code == 200
    achados = ana.get("/api/v1/busca", params={"q": "zebrinha"}).json()["resultados"]
    assert [a["caminho"] for a in achados] == [caminho]


@pytest.mark.parametrize("pessoas", [1, 6])
def test_conversa_com_um_e_seis_ambientes(tmp_path: Path, pessoas: int) -> None:
    cofre = criar_cofre(tmp_path, pessoas)
    falso = Falso([[texto("Oi!"), uso(10, 2)], [texto("Saudação")]])
    app, _ = abrir(cofre, tmp_path, falso)
    quem = f"usuario{pessoas}"
    cliente = entrar(app, cofre, quem)
    r = falar(cliente, nova(cliente), "oi")
    assert [n for n, _ in eventos(r)] == ["texto", "fim", "titulo"]
    assert cliente.get(PROPOSTAS).json() == {"propostas": []}


# ---------------------------------------------------------------------------- R1: cancelamento


class FalsoQueCancela(Falso):
    """Provedor falso que, ao receber a N-ésima chamada, levanta a bandeira de cancelamento (a
    pessoa saiu **durante** essa chamada paga, que termina normalmente)."""

    def __init__(self, roteiro: list[list[tuple[Any, ...]]], *, na_chamada: int) -> None:
        super().__init__(roteiro)
        self.na_chamada = na_chamada
        self.turno: Any = None
        self.assuntos: list[str] = []

    def conversar(self, mensagens: Any, ferramentas: Any, **kw: Any) -> Any:
        sistema = mensagens[0]["content"] if mensagens else ""
        self.assuntos.append(
            "resumo"
            if "resume o começo" in sistema
            else "titulo"
            if "Dê um título" in sistema
            else "resposta"
        )
        if len(self.chamados) + 1 == self.na_chamada:
            self.turno.cancelado.set()
        return super().conversar(mensagens, ferramentas, **kw)


def _longa(cofre: Path, tmp_path: Path, falso: FalsoQueCancela) -> tuple[Conversas, Any, str]:
    conversas = Conversas(
        cofre,
        tmp_path / "estado",
        config(falso),
        agora=lambda: AGORA,
        limite_historico_tokens=600,
        manter_recentes=2,
    )
    ana = next(p for p in ler_pessoas(cofre) if p.id == "usuario1")
    return conversas, ana, _conversa_longa(conversas, ana, 6)


def test_sair_durante_a_compactacao_nao_inicia_a_resposta(cofre: Path, tmp_path: Path) -> None:
    falso = FalsoQueCancela(
        [[texto("Resumo do começo."), uso(900, 40)], [texto("NÃO DEVERIA SAIR")]], na_chamada=1
    )
    conversas, ana, conversa = _longa(cofre, tmp_path, falso)
    turno = conversas.preparar(ana, conversa, "continue")
    falso.turno = turno
    lista = list(turno.eventos())
    assert falso.assuntos == ["resumo"]  # só a chamada que já corria; a resposta nem começou
    assert lista == []  # nada de texto, nem de erro: a pessoa já foi embora
    medidas = medicao.Medidor(tmp_path / "estado").ler()
    assert [(m.tipo, m.parada) for m in medidas] == [("resumo", None), ("resposta", "cancelada")]
    assert medidas[0].custo_usd > 0  # o resumo que corria foi liquidado e medido
    assert medidas[1].custo_usd == 0
    resumo, _ = conversas.historico.contexto(ana.id, conversa)
    assert resumo == "Resumo do começo."  # o trabalho pago não se perde


def test_sair_entre_a_compactacao_e_a_resposta_tambem_para(cofre: Path, tmp_path: Path) -> None:
    falso = FalsoQueCancela([[texto("Resumo.")], [texto("NÃO DEVERIA SAIR")]], na_chamada=99)
    conversas, ana, conversa = _longa(cofre, tmp_path, falso)
    turno = conversas.preparar(ana, conversa, "continue")
    falso.turno = turno
    original = turno._resumir

    def resumir_e_sair(*a: Any, **k: Any) -> str:
        resultado: str = original(*a, **k)
        turno.cancelado.set()  # sai logo depois do resumo, antes de a resposta ser pedida
        return resultado

    turno._resumir = resumir_e_sair  # type: ignore[method-assign]
    assert list(turno.eventos()) == []
    assert falso.assuntos == ["resumo"]


def test_sair_antes_de_comecar_nao_gasta_nada(cofre: Path, tmp_path: Path) -> None:
    falso = FalsoQueCancela([[texto("NÃO DEVERIA SAIR")]], na_chamada=99)
    conversas, ana, conversa = _longa(cofre, tmp_path, falso)
    turno = conversas.preparar(ana, conversa, "continue")
    turno.cancelado.set()
    assert list(turno.eventos()) == []
    assert falso.chamados == []


def test_sair_durante_uma_rodada_nao_executa_a_ferramenta_pedida(
    cofre: Path, tmp_path: Path
) -> None:
    falso = FalsoQueCancela(
        [
            [chamada("escrever_inbox", {"texto": "guardar depois que eu sair"}), uso(10, 5)],
            [texto("NÃO DEVERIA SAIR")],
        ],
        na_chamada=1,
    )
    conversas = Conversas(cofre, tmp_path / "estado", config(falso), agora=lambda: AGORA)
    ana = next(p for p in ler_pessoas(cofre) if p.id == "usuario1")
    conversa = conversas.historico.criar(ana.id).id
    turno = conversas.preparar(ana, conversa, "guarde isto")
    falso.turno = turno
    assert list(turno.eventos()) == []
    assert falso.assuntos == ["resposta"]  # só a rodada que já corria
    assert not (cofre / "inbox").exists() or not list((cofre / "inbox").iterdir())
    (medida,) = medicao.Medidor(tmp_path / "estado").ler()
    assert (medida.parada, medida.entrada, medida.saida) == ("cancelada", 10, 5)


def test_sair_durante_a_resposta_nao_pede_o_titulo(cofre: Path, tmp_path: Path) -> None:
    falso = FalsoQueCancela([[texto("Resposta."), uso(10, 1)], [texto("Título")]], na_chamada=1)
    conversas = Conversas(cofre, tmp_path / "estado", config(falso), agora=lambda: AGORA)
    ana = next(p for p in ler_pessoas(cofre) if p.id == "usuario1")
    conversa = conversas.historico.criar(ana.id).id
    turno = conversas.preparar(ana, conversa, "oi")
    falso.turno = turno
    nomes = [e["evento"] for e in turno.eventos()]
    assert nomes == ["texto", "fim"]  # a resposta que corria termina; o título não é pedido
    assert falso.assuntos == ["resposta"]
    assert conversas.historico.obter(ana.id, conversa).titulo is None


def test_rota_sair_durante_a_compactacao_nao_chama_a_resposta(cofre: Path, tmp_path: Path) -> None:
    """Pelo ASGI de verdade: a desconexão chega enquanto o resumo está sendo gerado."""
    import threading
    import time

    chamadas: list[str] = []

    class Lento(Falso):
        def conversar(self, mensagens: Any, ferramentas: Any, **kw: Any) -> Any:
            sistema = mensagens[0]["content"]
            chamadas.append("resumo" if "resume o começo" in sistema else "resposta")
            if chamadas[-1] == "resumo":
                time.sleep(0.4)  # a pessoa sai durante esta chamada
            return super().conversar(mensagens, ferramentas, **kw)

    falso = Lento([[texto("Resumo do começo.")], [texto("NÃO DEVERIA SAIR")]])
    app, _ = abrir(cofre, tmp_path, falso)
    ana = entrar(app, cofre, "usuario1")
    conversa = nova(ana)
    historico = Historico(cofre, tmp_path / "estado")
    for i in range(40):  # ~15 mil tokens: acima de 75% da janela de 16 mil
        historico.anexar("usuario1", conversa, "user" if i % 2 == 0 else "assistant", "x" * 1500)
    cookie = "; ".join(f"{k}={v}" for k, v in ana.cookies.items())
    corpo = json.dumps({"texto": "continue"}).encode()
    desconectou = threading.Event()
    threading.Timer(0.15, desconectou.set).start()  # depois que o resumo começou

    async def executar() -> None:
        entregue = False

        async def receive() -> dict[str, Any]:
            nonlocal entregue
            if not entregue:
                entregue = True
                return {"type": "http.request", "body": corpo, "more_body": False}
            while not desconectou.is_set():  # um ponto de espera: `is_disconnected` o cancela
                await asyncio.sleep(0.02)
            return {"type": "http.disconnect"}

        async def send(mensagem: dict[str, Any]) -> None:
            return None

        caminho = f"{BASE_URL}/{conversa}{MENSAGENS}"
        escopo = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
            "scheme": "http", "path": caminho, "raw_path": caminho.encode(), "query_string": b"",
            "root_path": "",
            "headers": [
                (b"host", b"127.0.0.1"),
                (b"origin", BASE.encode()),
                (b"cookie", cookie.encode()),
                (b"content-type", b"application/json"),
                (b"content-length", str(len(corpo)).encode()),
            ],
            "client": ("testclient", 50000), "server": ("127.0.0.1", 80),
        }  # fmt: skip
        await asyncio.wait_for(app(escopo, receive, send), timeout=15)

    asyncio.run(executar())
    assert desconectou.is_set()
    assert chamadas == ["resumo"]  # a chamada que já corria termina; a resposta não começa
    medidas = medicao.Medidor(tmp_path / "estado").ler()
    assert medidas[0].tipo == "resumo"
    assert medidas[0].custo_usd > 0


def test_a_rota_confere_a_conexao_no_ponto_depois_da_compactacao(
    cofre: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sem depender de threads: a desconexão é vista no ponto de parada que sai da compactação."""
    from types import SimpleNamespace

    import karu.api.conversas as rotas

    conexao = {"fechada": False}
    fases: list[tuple[str, bool]] = []

    class Desconecta(Falso):
        def conversar(self, mensagens: Any, ferramentas: Any, **kw: Any) -> Any:
            resumo = "resume o começo" in mensagens[0]["content"]
            fases.append(("resumo" if resumo else "resposta", conexao["fechada"]))
            if resumo:
                conexao["fechada"] = True  # a pessoa sai enquanto a compactação corre
            return super().conversar(mensagens, ferramentas, **kw)

    falso = Desconecta([[texto("Resumo seguro."), uso(100, 10)], [texto("NÃO DEVERIA SAIR")]])
    conversas = Conversas(
        cofre, tmp_path / "estado", config(falso), agora=lambda: AGORA,
        limite_historico_tokens=600, manter_recentes=2,
    )  # fmt: skip
    ana = next(p for p in ler_pessoas(cofre) if p.id == "usuario1")
    conversa = _conversa_longa(conversas, ana, 6)

    async def desconectada() -> bool:
        return conexao["fechada"]

    async def local(funcao: Any, *args: Any) -> Any:  # sem executor: só a decisão da rota
        return funcao(*args)

    monkeypatch.setattr(rotas, "run_in_threadpool", local)
    request = SimpleNamespace(state=SimpleNamespace(pessoa=ana), is_disconnected=desconectada)
    responder = next(
        r.endpoint
        for r in rotas.criar_rotas_conversas(conversas).routes
        if r.path.endswith("/mensagens")  # type: ignore[attr-defined]
    )

    async def simular() -> list[bytes]:
        resposta = await responder(conversa, rotas.MensagemPedido(texto="Continue."), request)
        return [pedaco async for pedaco in resposta.body_iterator]

    recebidos = asyncio.run(simular())
    assert fases == [("resumo", False)]
    assert recebidos == []  # nem o ponto interno, nem texto algum
    assert [m.tipo for m in medicao.Medidor(tmp_path / "estado").ler()][:1] == ["resumo"]
