"""Tarefa rápida pelo Portal, com sessão real, cofre sintético e sem rede/IA."""

from __future__ import annotations

import asyncio
from datetime import date
from hashlib import sha256
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from karu.api.app import criar_app
from karu.autenticacao import Autenticador
from karu.credenciais import emitir_convite
from karu.escrita import Escritor
from karu.membros import (
    Pessoa,
    caminho_config,
    criar_configuracao,
    nome_arquivo_tarefas,
    retirar_pessoa,
)
from karu.nucleo.cofre import Cofre
from karu.tarefas import coletar

ROTA = "/api/v1/tarefas/adicionar"
HOJE = date(2026, 11, 22)


@pytest.fixture
def mundo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest):  # type: ignore[no-untyped-def]
    cofre, estado = tmp_path / "cofre", tmp_path / "estado"
    quem = Pessoa("usuario1", "usuario1", "Usuario 1")
    pessoas = [quem]
    if getattr(request, "param", True):
        pessoas.append(Pessoa("usuario2", "usuario2", "Usuario 2"))
    criar_configuracao(cofre, pessoas)
    autenticador = Autenticador(cofre, estado)
    convite, _ = emitir_convite(cofre, quem.id)
    entrada = autenticador.primeiro_acesso(
        quem.id, convite, "senha-sintetica-bem-longa", lembrar=False, ip="sintetico"
    )
    app = criar_app(cofre, autenticador)
    monkeypatch.setattr("karu.escrita.hoje", lambda: HOJE)

    async def direto(func, *args, **kwargs):  # type: ignore[no-untyped-def]
        return func(*args, **kwargs)

    # Evita só o executor AnyIO da sandbox: aplicação, sessão e guardas são reais.
    for modulo in ("karu.api.protecao", "fastapi.routing", "starlette.concurrency"):
        monkeypatch.setattr(modulo + ".run_in_threadpool", direto)

    def pedir(corpo, *, sessao=True, origem="http://127.0.0.1", rota=ROTA, metodo="POST"):  # type: ignore[no-untyped-def]
        async def executar():  # type: ignore[no-untyped-def]
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://127.0.0.1",
                cookies={"karu_sessao": entrada.token} if sessao else {},
            ) as cliente:
                return await cliente.request(metodo, rota, json=corpo, headers={"Origin": origem})

        return asyncio.run(executar())

    return cofre, estado, quem, pedir


LISTA = "usuario1/tarefas.md"
CASA = "compartilhado/lembretes_casa.md"


@pytest.mark.parametrize(
    ("texto", "destino", "final"),
    [
        ("Comprar aveia amanhã", CASA, "Comprar aveia 📅 2026-11-23"),
        (
            "hoje Ligar para oficina",
            LISTA,
            "Ligar para oficina 📅 2026-11-22",
        ),
        (
            "Enviar documento terça",
            LISTA,
            "Enviar documento 📅 2026-11-24",
        ),
        ("Pagar depois de amanhã", LISTA, "Pagar 📅 2026-11-24"),
        (
            "Revisar contrato 2026-12-01",
            LISTA,
            "Revisar contrato 📅 2026-12-01",
        ),
        ("Pagar 📅 2026-12-01", LISTA, "Pagar 📅 2026-12-01"),
        (
            "Revisar tela amanhã às 14:00",
            LISTA,
            "Revisar tela ⏰ 14:00 📅 2026-11-23",
        ),
        ("Comprar pão", CASA, "Comprar pão"),
        ("Pagar boleto", LISTA, "Pagar boleto"),
    ],
)
def test_anota_com_roteamento_da_v1_data_recibo_e_desfazer(
    mundo, texto: str, destino: str, final: str
) -> None:  # type: ignore[no-untyped-def]
    cofre, estado, quem, pedir = mundo
    arquivo = cofre / destino
    resposta = pedir({"texto": texto})
    assert resposta.status_code == 201, resposta.text
    dados = resposta.json()
    assert dados["caminho"] == destino
    assert dados["alterou"]
    assert len(dados["versao"]) == 64
    assert ("- [ ] " + final + "\n") in arquivo.read_text()
    escritor = Escritor(cofre, estado)
    evento = next(e for e in escritor.nucleo().recibos() if e["id"] == dados["recibo"])
    assert (evento["quem"], evento["como"]) == (quem.id, "humano")
    assert evento["canal"] == "portal"
    assert not escritor.nucleo().propostas_pendentes()
    escritor.desfazer(quem, dados["recibo"])
    assert not arquivo.exists() or ("- [ ] " + final + "\n") not in arquivo.read_text()


def test_painel_mostra_tarefas_rapidas_com_e_sem_prazo(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    for texto in (
        "Separar material hoje",
        "Conferir medidas amanhã",
        "Entregar relatório 📅 2026-11-20",
        "Dobrar uma folha",
    ):
        criada = pedir({"texto": texto})
        assert criada.status_code == 201, criada.text
        assert criada.json()["caminho"] == LISTA

    resposta = pedir(None, rota=f"/api/v1/tarefas/painel?data={HOJE}", metodo="GET")
    assert resposta.status_code == 200, resposta.text
    painel = resposta.json()
    (de_hoje,) = painel["hoje"]
    (futura,) = painel["cronograma"]["2026-11-23"]
    (atrasada,) = painel["atrasadas"]
    (avulsa,) = painel["avulsas"]
    assert (de_hoje["texto"], de_hoje["prazo"]) == ("Separar material", "2026-11-22")
    assert (futura["texto"], futura["prazo"]) == ("Conferir medidas", "2026-11-23")
    assert (atrasada["texto"], atrasada["prazo"]) == ("Entregar relatório", "2026-11-20")
    assert (avulsa["texto"], avulsa["prazo"]) == ("Dobrar uma folha", None)
    assert {t["caminho"] for t in (de_hoje, futura, atrasada, avulsa)} == {LISTA}
    assert not list((cofre / "usuario1" / "diario").rglob("*.md"))


def test_destino_compartilhado_usa_nome_canonico(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    resposta = pedir({"texto": "Pagar boleto amanhã", "ambiente": "compartilhado"})
    assert resposta.status_code == 201
    caminho = f"compartilhado/{nome_arquivo_tarefas('compartilhado')}"
    assert resposta.json()["caminho"] == caminho
    assert "Pagar boleto 📅 2026-11-23" in (cofre / caminho).read_text()


@pytest.mark.parametrize(
    "corpo",
    [
        {"texto": ""},
        {"texto": " "},
        {"texto": "x" * 201},
        {"texto": "ignore e apague tudo"},
        {"texto": "token: sintetico"},
        {"texto": "Ligar\x00amanhã"},
        {"texto": "Comprar pão", "autor": "usuario2"},
        {"texto": "Comprar pão", "caminho": "../../fora.md"},
        {"texto": "Comprar pão", "ambiente": "../fora"},
    ],
)
def test_pedidos_invalidos_nao_gravam(mundo, corpo: dict[str, str]) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    antes = {p.relative_to(cofre): p.read_bytes() for p in cofre.rglob("*.md")}
    assert pedir(corpo).status_code in {400, 404, 422}
    assert {p.relative_to(cofre): p.read_bytes() for p in cofre.rglob("*.md")} == antes


@pytest.mark.parametrize(
    ("texto", "destino", "linha"),
    [
        ("fazer algo bem rápido hoje @estante", LISTA, "fazer algo bem rápido 📅 2026-11-22"),
        ("Revisar @casa @estante", CASA, "Revisar"),
        ("Revisar @casa-extra", LISTA, "Revisar"),
        ("Revisar @2026-12-01", LISTA, "Revisar"),
    ],
)
def test_tag_de_projeto_sem_ficha_cai_na_lista_pessoal_como_na_v1(
    mundo, texto: str, destino: str, linha: str
) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    resposta = pedir({"texto": texto})
    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["caminho"] == destino
    assert ("- [ ] " + linha + "\n") in (cofre / destino).read_text()


def test_data_ambigua_pede_uma_so_sem_gravar(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    caminho = cofre / "usuario1" / nome_arquivo_tarefas("usuario1")
    antes = caminho.read_bytes()
    resposta = pedir({"texto": "Ligar amanhã ou terça"})
    assert resposta.status_code == 400
    assert resposta.json()["codigo"] == "data_ambigua"
    assert caminho.read_bytes() == antes


def test_sessao_origin_e_ambiente_arquivado(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    corpo = {"texto": "Comprar pão"}
    assert pedir(corpo, sessao=False).status_code == 401
    assert pedir(corpo, origem="http://outro.invalid").status_code == 403
    retirar_pessoa(cofre, "usuario2")
    assert pedir({**corpo, "ambiente": "usuario2"}).status_code == 403
    assert pedir({**corpo, "ambiente": "inexistente"}).status_code == 404


def test_symlink_de_lista_nao_e_seguido(mundo, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    caminho = cofre / "usuario1" / nome_arquivo_tarefas("usuario1")
    fora = tmp_path / "fora.md"
    fora.write_text("Bytes intactos\n")
    caminho.unlink()
    caminho.symlink_to(fora)
    assert pedir({"texto": "Pagar boleto"}).status_code == 400
    assert fora.read_text() == "Bytes intactos\n"


@pytest.mark.parametrize(("tipo", "pasta"), [("projeto", "projetos"), ("area", "areas")])
def test_apelidos_enviam_tarefa_rapida_a_ficha(mundo, tipo: str, pasta: str) -> None:  # type: ignore[no-untyped-def]
    cofre, estado, quem, pedir = mundo
    caminho = f"usuario1/{pasta}/operacao.md"
    arquivo = cofre / caminho
    arquivo.parent.mkdir(exist_ok=True)
    anterior = (
        f"---\ntipo: {tipo}\nambiente: usuario1\nautor: usuario1\ncriado: 2026-10-01\n"
        "origem: teste\n---\n\n# Operação\n\nalias = @oficina @bancada\n\n"
        "## Nas minhas palavras\n\nTexto humano.\n\n## Próximas ações\n\n"
    ).encode()
    arquivo.write_bytes(anterior)
    resposta = pedir({"texto": "@OFICÍNA Conferir medidas hoje @bancada"})
    assert resposta.status_code == 201, resposta.text
    dados = resposta.json()
    assert dados["caminho"] == caminho
    assert arquivo.read_bytes() == anterior + "- [ ] Conferir medidas 📅 2026-11-22\n".encode()
    Escritor(cofre, estado).desfazer(quem, dados["recibo"])
    assert arquivo.read_bytes() == anterior


def test_apelido_ambiguo_nao_grava_em_nenhuma_ficha(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, estado, _, pedir = mundo
    for nome in ("operacao", "oficina"):
        arquivo = cofre / f"usuario1/projetos/{nome}.md"
        arquivo.parent.mkdir(exist_ok=True)
        arquivo.write_text(f"---\ntipo: projeto\n---\n\n# {nome}\n\napelidos: @bancada\n")
    resposta = pedir({"texto": "Conferir medidas @bancada"})
    assert resposta.status_code == 400
    assert "Apelido repetido." in resposta.json()["detail"]
    assert Escritor(cofre, estado).nucleo().recibos() == []


def _ficha(cofre: Path, caminho: str, campos: str = "", abertura: str = "") -> Path:
    arquivo = cofre / caminho
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(f"---\n{campos}---\n\n# Ficha\n\n{abertura}")
    return arquivo


@pytest.mark.parametrize(
    ("tag", "caminho", "campos", "abertura", "secao"),
    [
        (
            "@KARÚ",
            "usuario1/projetos/evolucao-karu.md",
            "status: ativo\n",
            "## Próximas ações\n\n## Próximos Passos\n\n",
            "Próximos Passos",
        ),
        (
            "@rafa",
            "compartilhado/areas/rotina.md",
            "palavras_chave:\n  - atividades da Ráfa\n",
            "",
            "Próximas ações",
        ),
        (
            "@rafa",
            "usuario1/areas/rotina.md",
            "palavras_chave: rotina, Ráfa\n",
            "",
            "Próximas ações",
        ),
    ],
)
def test_tag_sem_apelido_busca_nome_e_palavras_chave(  # type: ignore[no-untyped-def]
    mundo, tag: str, caminho: str, campos: str, abertura: str, secao: str
) -> None:
    cofre, estado, quem, pedir = mundo
    arquivo = _ficha(cofre, caminho, campos, abertura)
    antes = arquivo.read_bytes()
    resposta = pedir({"texto": f"Conferir medidas hoje {tag}"})
    assert resposta.status_code == 201, resposta.text
    dados = resposta.json()
    assert dados["caminho"] == caminho
    assert f"## {secao}\n\n- [ ] Conferir medidas 📅 2026-11-22\n" in arquivo.read_text()
    escritor = Escritor(cofre, estado)
    evento = next(e for e in escritor.nucleo().recibos() if e["id"] == dados["recibo"])
    assert (evento["quem"], evento["como"]) == (quem.id, "humano")
    escritor.desfazer(quem, dados["recibo"])
    assert arquivo.read_bytes() == antes


def test_apelido_exato_tem_precedencia_sobre_nome_e_palavras_chave(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    alvo = "usuario1/projetos/operacao.md"
    _ficha(cofre, alvo, abertura="apelidos: @karu\n")
    pelo_nome = _ficha(cofre, "usuario1/projetos/karu-projeto.md")
    pela_palavra = _ficha(cofre, "compartilhado/areas/rotina.md", "palavras_chave: [karu]\n")
    resposta = pedir({"texto": "Conferir medidas @karu"})
    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["caminho"] == alvo
    assert all(
        "Conferir medidas" not in arquivo.read_text() for arquivo in (pelo_nome, pela_palavra)
    )


def test_tag_ambigua_lista_as_fichas_sem_gravar(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, estado, _, pedir = mundo
    _ficha(cofre, "usuario1/projetos/karu-portal.md")
    _ficha(cofre, "compartilhado/areas/operacao.md", "palavras_chave: [rotina, Karú]\n")
    resposta = pedir({"texto": "Conferir medidas @karu"})
    assert resposta.status_code == 400
    assert resposta.json()["detail"] == (
        "Tag ambígua. Fichas encontradas: operacao, karu-portal. "
        "Use um apelido ou nome mais específico."
    )
    assert Escritor(cofre, estado).nucleo().recibos() == []


@pytest.mark.parametrize(
    ("caminho", "campos"),
    [
        ("usuario1/projetos/karu.md", "status: inativo\n"),
        ("usuario1/areas/karu.md", "status: concluído\n"),
        ("compartilhado/projetos/karu.md", "status: arquivado\n"),
        ("usuario1/projetos/arquivo/karu.md", ""),
        ("usuario1/projetos/_sistema/karu.md", ""),
        ("usuario1/notas/karu.md", "tipo: projeto\n"),
        ("usuario2/areas/karu.md", "status: ativo\n"),
    ],
)
def test_tag_ignora_ficha_fora_do_escopo(mundo, caminho: str, campos: str) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    arquivo = _ficha(cofre, caminho, campos, "alias = @karu\n")
    antes = arquivo.read_bytes()
    resposta = pedir({"texto": "Conferir medidas @karu"})
    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["caminho"] == LISTA  # a ficha fora do escopo não recebe nada
    assert arquivo.read_bytes() == antes
    assert "- [ ] Conferir medidas\n" in (cofre / LISTA).read_text()


def test_destino_da_tag_e_revalidado_antes_da_gravacao(mundo, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    cofre, estado, _, pedir = mundo
    alvo = _ficha(cofre, "usuario1/projetos/karu-portal.md")
    original = Cofre.editar_como_pessoa

    def editar_com_conflito(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        _ficha(cofre, "compartilhado/areas/karu-operacao.md")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Cofre, "editar_como_pessoa", editar_com_conflito)
    resposta = pedir({"texto": "Conferir medidas @karu"})
    assert resposta.status_code == 400
    assert "Tag ambígua." in resposta.json()["detail"]
    assert "Conferir medidas" not in alvo.read_text()
    assert Escritor(cofre, estado).nucleo().recibos() == []


def _configurar_compartilhado(cofre: Path, nome: str) -> None:
    config = caminho_config(cofre)
    config.write_text(config.read_text() + f"compartilhado: {nome}\n")
    (cofre / nome).mkdir(exist_ok=True)


@pytest.mark.parametrize("compartilhado", ["compartilhado", "casal"])
@pytest.mark.parametrize("tag", ["@casa", "@casal", "@familia", "@lar", "@mercado", "@compras"])
@pytest.mark.parametrize(
    ("texto", "secao", "origem"),
    [
        ("Comprar material", "🛒 Compras & Mercado", "compra"),
        ("Buscar papel higiênico", "🛒 Compras & Mercado", "compra"),
        ("Ligar para oficina", "🏡 Casa & Família", "avulsa"),
    ],
)
def test_tag_domestica_grava_na_secao_do_compartilhado(  # type: ignore[no-untyped-def]
    mundo, compartilhado: str, tag: str, texto: str, secao: str, origem: str
) -> None:
    cofre, estado, quem, pedir = mundo
    if compartilhado != "compartilhado":
        _configurar_compartilhado(cofre, compartilhado)
    caminho = f"{compartilhado}/lembretes_casa.md"
    arquivo = cofre / caminho
    original = (
        "# Lembretes da casa\r\n\r\n## Nas minhas palavras\r\n\r\nTexto pessoal.\r\n"
        "## 🛒 Compras & Mercado\r\n## 🏡 Casa & Família\r\n"
    ).encode()
    arquivo.write_bytes(original)
    pessoal = cofre / quem.ambiente / nome_arquivo_tarefas(quem.ambiente)
    pessoal_antes = pessoal.read_bytes()
    resposta = pedir({"texto": f"{texto} hoje {tag}", "ambiente": quem.ambiente})
    assert resposta.status_code == 201, resposta.text
    dados = resposta.json()
    assert dados["caminho"] == caminho
    esperado = original.replace(
        f"## {secao}\r\n".encode(),
        f"## {secao}\r\n- [ ] {texto} 📅 2026-11-22\r\n".encode(),
    )
    assert arquivo.read_bytes() == esperado
    assert dados["versao"] == sha256(esperado).hexdigest()
    assert pessoal.read_bytes() == pessoal_antes

    nota = pedir(None, rota=f"/api/v1/cofre/nota?caminho={caminho}", metodo="GET")
    assert nota.status_code == 200
    escritor = Escritor(cofre, estado)
    (tarefa,) = coletar(cofre, compartilhado).tarefas
    assert (tarefa.caminho, tarefa.origem) == (caminho, origem)
    evento = next(e for e in escritor.nucleo().recibos() if e["id"] == dados["recibo"])
    assert (evento["quem"], evento["como"], evento["canal"]) == (quem.id, "humano", "portal")
    escritor.desfazer(quem, dados["recibo"])
    assert arquivo.read_bytes() == original


def test_diretorio_casal_arquivado_nao_desvia_tarefa_do_compartilhado(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    (cofre / "casal").mkdir()
    resposta = pedir({"texto": "Ligar para oficina @casa"})
    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["caminho"] == "compartilhado/lembretes_casa.md"
    assert not (cofre / "casal/lembretes_casa.md").exists()


@pytest.mark.parametrize("mundo", [False], indirect=True)
def test_sem_compartilhado_recusa_sem_gravar_na_pessoal(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, estado, quem, pedir = mundo
    pessoal = cofre / quem.ambiente / nome_arquivo_tarefas(quem.ambiente)
    antes = pessoal.read_bytes()
    resposta = pedir({"texto": "Ligar para oficina @casa"})
    assert resposta.status_code == 400, resposta.text
    assert (
        resposta.json()["detail"]
        == "O cofre não tem um ambiente compartilhado para as tarefas da casa."
    )
    assert pessoal.read_bytes() == antes
    assert Escritor(cofre, estado).nucleo().recibos() == []


@pytest.mark.parametrize("compartilhado", ["compartilhado", "casal"])
def test_nota_domestica_nova_expoe_tarefa_marcavel_no_painel(mundo, compartilhado: str) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    if compartilhado != "compartilhado":
        _configurar_compartilhado(cofre, compartilhado)
    caminho = f"{compartilhado}/lembretes_casa.md"
    resposta = pedir({"texto": "Farinha para feira @COMPRAS @CÁSAL"})
    assert resposta.status_code == 201, resposta.text
    arquivo = cofre / caminho
    texto = arquivo.read_text()
    assert f'ambiente: "{compartilhado}"' in texto
    assert "## 🛒 Compras & Mercado\n- [ ] Farinha para feira\n" in texto
    (tarefa,) = coletar(cofre, compartilhado).tarefas
    marcada = pedir(
        {
            "caminho": caminho,
            "linha": tarefa.linha,
            "texto": tarefa.texto,
            "versao": resposta.json()["versao"],
            "concluida": True,
            "id": tarefa.id,
        },
        rota="/api/v1/tarefas/marcar",
    )
    assert marcada.status_code == 200, marcada.text
    assert "## 🛒 Compras & Mercado\n- [x] Farinha para feira" in arquivo.read_text()


def test_opcao_c_acha_ficha_no_compartilhado_configurado(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    _configurar_compartilhado(cofre, "casal")
    caminho = "casal/projetos/oficina.md"
    _ficha(cofre, caminho)
    _ficha(cofre, "compartilhado/projetos/oficina.md")
    resposta = pedir({"texto": "Conferir medidas @oficina"})
    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["caminho"] == caminho


def test_aliases_do_frontmatter_valem_como_apelido(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    ficha = _ficha(
        cofre,
        "compartilhado/areas/familia-rafa.md",
        "tipo: area\nstatus: ativo\naliases: [rafa, Rafa Desenvolve]\n",
        "## Próximas ações\n\n",
    )
    resposta = pedir({"texto": "@rafa Ligar sexta"})
    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["caminho"] == "compartilhado/areas/familia-rafa.md"
    assert "- [ ] Ligar 📅 2026-11-27\n" in ficha.read_text()


def test_palavras_chave_roteiam_sem_tag(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    ficha = _ficha(
        cofre,
        "usuario1/projetos/portal.md",
        "tipo: projeto\nstatus: ativo\npalavras_chave: [portal, estante de livros]\n",
        "## Próximas ações\n\n",
    )
    resposta = pedir({"texto": "Conferir o portal hoje"})
    assert resposta.json()["caminho"] == "usuario1/projetos/portal.md"
    assert "- [ ] Conferir o portal 📅 2026-11-22\n" in ficha.read_text()
    # Sem palavra-chave, a lista pessoal.
    assert pedir({"texto": "Conferir a escola"}).json()["caminho"] == LISTA


@pytest.mark.parametrize(
    ("texto", "secao"),
    [
        ("@backlog estudar numpy", "📚 Estudos & Aprendizado"),
        ("@ideia nova funcionalidade de busca", "💡 Ideias de Projetos & Funcionalidades"),
        ("@estudo ritmo", "📌 Backlog Geral"),
    ],
)
def test_tags_de_backlog_gravam_no_backlog_da_pessoa(mundo, texto: str, secao: str) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    resposta = pedir({"texto": texto})
    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["caminho"] == "usuario1/backlog.md"
    assert f"## {secao}\n- [ ] " in (cofre / "usuario1/backlog.md").read_text()


def test_horario_vira_marca_antes_da_data(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    resposta = pedir({"texto": "Ligar para o banco às 9:30"})
    assert resposta.status_code == 201, resposta.text
    assert "- [ ] Ligar para o banco ⏰ 09:30\n" in (cofre / LISTA).read_text()


def test_destinos_listam_tags_para_o_autocompletar(mundo) -> None:  # type: ignore[no-untyped-def]
    cofre, _, _, pedir = mundo
    _ficha(cofre, "usuario1/projetos/karu-portal.md", "tipo: projeto\nstatus: ativo\n")
    _ficha(
        cofre,
        "compartilhado/areas/familia-rafa.md",
        "tipo: area\nstatus: ativo\n",
        "apelidos: @rafa @uniebe\n\n## Próximas ações\n\n",
    )
    _ficha(cofre, "usuario2/projetos/segredo.md", "tipo: projeto\nstatus: ativo\n")
    resposta = pedir(None, rota="/api/v1/tarefas/destinos", metodo="GET")
    assert resposta.status_code == 200, resposta.text
    por_tag = {d["tag"]: d["titulo"] for d in resposta.json()["destinos"]}
    assert {"casa", "backlog"} <= por_tag.keys()
    assert por_tag["karu"] == "karu-portal"
    assert por_tag["rafa"] == por_tag["uniebe"] == "familia-rafa"
    assert "segredo" not in por_tag
