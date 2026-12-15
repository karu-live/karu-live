"""Painel de tarefas sobre cofres sintéticos; nenhuma operação usa rede."""

from dataclasses import asdict
from datetime import date
from pathlib import Path

import pytest

from karu.membros import Pessoa, criar_configuracao
from karu.tarefas import (
    LIMITE_ARQUIVO,
    AmbienteInexistente,
    coletar,
    extrair_tarefa,
    painel,
)
from tests.ajuda import cliente_logado, montar, novo_cliente

HOJE = date(2026, 11, 18)


def cofre_novo(tmp_path: Path, pessoas: int = 1) -> Path:
    cofre = tmp_path / "cofre"
    criar_configuracao(
        cofre, [Pessoa(f"usuario{i}", f"usuario{i}", f"Usuário {i}") for i in range(1, pessoas + 1)]
    )
    return cofre


def escrever(cofre: Path, rel: str, texto: str) -> None:
    destino = cofre / rel
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(texto.encode())


@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
@pytest.mark.parametrize(
    ("linha", "concluida", "texto", "prazo", "conclusao", "horario"),
    [
        ("- [ ] Fazer pão", False, "Fazer pão", None, None, None),
        ("  - [x] Fazer pão", True, "Fazer pão", None, None, None),
        ("- [X] Fazer pão ✅ 2026-11-17", True, "Fazer pão", None, "2026-11-17", None),
        ("- [ ] Fazer pão 📅 2026-11-18", False, "Fazer pão", "2026-11-18", None, None),
        ("- [ ] Fazer pão ⏳ 2026-11-18", False, "Fazer pão", "2026-11-18", None, None),
        ("- [ ] Fazer pão ⏰ 9:30", False, "Fazer pão", None, None, "09:30"),
        ("- [ ] Fazer pão às 10:00", False, "Fazer pão", None, None, "10:00"),
        ("- [ ] Fazer pão as 11:00", False, "Fazer pão", None, None, "11:00"),
        ("- [ ] Fazer pão 📅 2026-02-30", False, "Fazer pão", None, None, None),
        ("- [ ] Fazer pão ⏰ 25:00", False, "Fazer pão ⏰ 25:00", None, None, None),
    ],
)
def test_extrair_formatos(
    linha: str,
    concluida: bool,
    texto: str,
    prazo: str | None,
    conclusao: str | None,
    horario: str | None,
    quebra: str,
) -> None:
    tarefa = extrair_tarefa(linha + quebra, 7)
    assert tarefa is not None
    assert asdict(tarefa) == {
        "concluida": concluida,
        "texto": texto,
        "prazo": prazo,
        "data_conclusao": conclusao,
        "horario": horario,
        "linha": 7,
    }


@pytest.mark.parametrize("linha", ["Texto", "# Título", "- item", "- [ ]", "- [ ] *(vazio)*"])
def test_nao_tarefas(linha: str) -> None:
    assert extrair_tarefa(linha) is None


@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
def test_ignora_codigo_frontmatter_backlog_e_preserva_linha(tmp_path: Path, quebra: str) -> None:
    cofre = cofre_novo(tmp_path)
    texto = (
        "---\ntexto: |\n  - [ ] YAML\n---\n# Lista\n"
        "```md\n# Título falso\n- [ ] Código\n```\n"
        "~~~~\n- [ ] Outro código\n~~~\n- [ ] Ainda código\n~~~~\n"
        "## Backlog\n### Mais tarde\n- [ ] Ideia\n"
        "## Próximas ações\n- [ ] Válida\n- [ ] 💡 Ideia futura\n"
    )
    escrever(cofre, "usuario1/tarefas.md", texto.replace("\n", quebra))
    coleta = coletar(cofre)
    assert [t.texto for t in coleta.tarefas] == ["Válida"]
    assert coleta.tarefas[0].linha == 19
    assert coleta.tarefas[0].titulo == "Lista"


def test_painel_grupos_contagens_e_projeto_sem_acoes(tmp_path: Path) -> None:
    cofre = cofre_novo(tmp_path)
    escrever(
        cofre,
        "usuario1/tarefas.md",
        "# Tarefas\n"
        "- [ ] Atrasada 📅 2026-11-17\n- [ ] Hoje ⏳ 2026-11-18 ⏰ 10:00\n"
        "- [ ] Avulsa\n- [x] Feita 📅 2026-11-17 ✅ 2026-11-17\n"
        "- [ ] Futura 📅 2026-11-19\n",
    )
    escrever(
        cofre,
        "usuario1/projetos/plano.md",
        "---\nprazo: 2026-11-16\n---\n# Plano\n- [ ] Ação\n- [ ] Reunião 📅 2026-11-18 ⏰ 09:00\n",
    )
    escrever(cofre, "usuario1/projetos/sem-acoes.md", "---\nprazo: 2026-11-15\n---\n# Sem ações\n")
    escrever(cofre, "usuario1/areas/casa.md", "---\nprazo: 2026-11-10\n---\n# Casa\n- [ ] Área\n")
    coleta = coletar(cofre)
    resultado = painel(coleta, HOJE)
    assert resultado.data == "2026-11-18"
    assert resultado.contagens == {
        "atrasadas": 1,
        "hoje": 2,
        "avulsas": 1,
        "compras": 0,
        "projetos": 2,
        "projetos_vencidos": 2,
    }
    assert resultado.total_pendentes == 6
    assert [t.texto for t in resultado.hoje] == ["Reunião", "Hoje"]
    assert [p.titulo for p in resultado.projetos_vencidos] == ["Sem ações", "Plano"]
    assert any(t.texto == "Futura" for t in coleta.tarefas)
    assert any(t.concluida for t in coleta.tarefas)
    assert painel(coleta, HOJE) == resultado  # função pura, sem consumir ou modificar a coleta


def test_codigo_indentado_e_subtarefas(tmp_path: Path) -> None:
    cofre = cofre_novo(tmp_path)
    escrever(
        cofre,
        "usuario1/tarefas.md",
        "# Lista\n\n    - [ ] Código\n\n"
        "- [ ] Pai\n    - [ ] Filha\n\nParágrafo\n\n\t- [ ] Código tab\n",
    )
    assert [t.texto for t in coletar(cofre).tarefas] == ["Pai", "Filha"]


@pytest.mark.parametrize("meta", ["", "---\n\n---\n", "---\ntipo: projeto\n---\n"])
def test_sem_status_conta_como_ativo(tmp_path: Path, meta: str) -> None:
    cofre = cofre_novo(tmp_path)
    escrever(cofre, "usuario1/projetos/ativo.md", meta + "- [ ] Ação\n")
    assert [t.texto for t in coletar(cofre).tarefas] == ["Ação"]


@pytest.mark.parametrize("pasta", ["projetos", "areas"])
@pytest.mark.parametrize(
    "status",
    [None, "ativo", "inativo", "Inativo", "concluido", "arquivado", "pausado", "Concluído"],
)
def test_status_de_projetos_e_areas(tmp_path: Path, pasta: str, status: str | None) -> None:
    cofre = cofre_novo(tmp_path)
    meta = f"status: {status}\n" if status is not None else ""
    escrever(
        cofre,
        f"usuario1/{pasta}/item.md",
        f"---\n{meta}prazo: 2026-11-01\n---\n# Item\n- [ ] Ação\n",
    )
    coleta = coletar(cofre)
    ativo = status in (None, "ativo")
    assert bool(coleta.tarefas) == ativo
    assert bool(painel(coleta, HOJE).projetos_vencidos) == (ativo and pasta == "projetos")


@pytest.mark.parametrize("pessoas", [1, 5])
def test_um_e_seis_ambientes_e_filtro_exato(tmp_path: Path, pessoas: int) -> None:
    cofre = cofre_novo(tmp_path, pessoas)
    for i in range(1, pessoas + 1):
        escrever(cofre, f"usuario{i}/tarefas.md", f"- [ ] Tarefa {i}\n")
    if pessoas > 1:
        escrever(cofre, "compartilhado/tarefas-comuns.md", "- [ ] Comum\n")
        escrever(cofre, "compartilhado/tarefas.md", "- [ ] Nome incorreto\n")
    assert len(coletar(cofre).tarefas) == (1 if pessoas == 1 else 6)
    assert [t.texto for t in coletar(cofre, "usuario1").tarefas] == ["Tarefa 1"]


def test_compras_do_compartilhado_ficam_separadas_das_avulsas(tmp_path: Path) -> None:
    cofre = cofre_novo(tmp_path)
    escrever(
        cofre,
        "compartilhado/compras.md",
        "# Compras\n- [ ] Aveia\n- [ ] Café 📅 2026-11-18\n- [x] Leite\n",
    )
    escrever(cofre, "usuario1/tarefas.md", "- [ ] Revisar orçamento\n")
    escrever(cofre, "usuario1/compras.md", "- [ ] Laranjas\n")  # fora do compartilhado: ignorado
    resultado = painel(coletar(cofre), HOJE)
    assert [t.texto for t in resultado.compras] == ["Aveia", "Café"]
    assert all(t.origem == "compra" for t in resultado.compras)
    assert [t.texto for t in resultado.avulsas] == ["Revisar orçamento"]
    assert all(t.texto != "Café" for t in resultado.hoje)
    assert resultado.contagens["compras"] == 2
    assert [t.texto for t in painel(coletar(cofre, "usuario1"), HOJE).compras] == []
    assert [t.texto for t in painel(coletar(cofre, "compartilhado"), HOJE).compras] == [
        "Aveia",
        "Café",
    ]


def test_cronograma_cobre_amanha_ate_mais_catorze_dias_e_respeita_ambiente(tmp_path: Path) -> None:
    cofre = cofre_novo(tmp_path, 2)
    escrever(
        cofre,
        "usuario1/tarefas.md",
        "- [ ] Amanhã 📅 2026-11-19\n- [ ] Hoje 📅 2026-11-18\n"
        "- [ ] Limite 📅 2026-12-02\n- [ ] Fora 📅 2026-12-03\n"
        "- [x] Feita 📅 2026-11-20\n",
    )
    escrever(cofre, "usuario1/projetos/plano.md", "- [ ] Projeto 📅 2026-11-19\n")
    escrever(cofre, "usuario1/areas/casa.md", "- [ ] Área 📅 2026-11-20\n")
    escrever(cofre, "compartilhado/compras.md", "- [ ] Compra 📅 2026-11-19\n")
    resultado = painel(coletar(cofre), HOJE)
    assert list(resultado.cronograma) == ["2026-11-19", "2026-11-20", "2026-12-02"]
    assert [t.texto for t in resultado.cronograma["2026-11-19"]] == ["Compra", "Projeto", "Amanhã"]
    assert [t.origem for t in resultado.cronograma["2026-11-19"]] == ["compra", "projeto", "avulsa"]
    assert [t.texto for t in resultado.cronograma["2026-11-20"]] == ["Área"]
    assert [t.texto for t in resultado.cronograma["2026-12-02"]] == ["Limite"]
    filtrado = painel(coletar(cofre, "usuario1"), HOJE)
    assert [t.texto for t in filtrado.cronograma["2026-11-19"]] == ["Projeto", "Amanhã"]
    compras = painel(coletar(cofre, "compartilhado"), HOJE)
    assert [t.texto for t in compras.cronograma["2026-11-19"]] == ["Compra"]


@pytest.mark.parametrize(
    "ambiente", ["../usuario1", "/usuario1", "usuario1/..", "inbox", "fontes", "ausente", ""]
)
def test_filtro_recusa_traversal_e_fora_dos_ambientes(tmp_path: Path, ambiente: str) -> None:
    cofre = cofre_novo(tmp_path)
    with pytest.raises(AmbienteInexistente):
        coletar(cofre, ambiente)


def test_symlinks_arquivos_enormes_e_notas_fora_do_escopo(tmp_path: Path) -> None:
    cofre = cofre_novo(tmp_path)
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "externa.md").write_text("- [ ] Externa\n")
    (cofre / "usuario1/tarefas.md").unlink()
    (cofre / "usuario1/tarefas.md").symlink_to(fora / "externa.md")
    (cofre / "usuario1/projetos/link.md").symlink_to(fora / "externa.md")
    (cofre / "usuario1/projetos/pasta-link").symlink_to(fora, target_is_directory=True)
    (cofre / "usuario1/areas").rmdir()
    (cofre / "usuario1/areas").symlink_to(fora, target_is_directory=True)
    escrever(cofre, "usuario1/projetos/grande.md", "- [ ] Enorme\n" + "a" * LIMITE_ARQUIVO)
    escrever(cofre, "usuario1/notas/fora.md", "- [ ] Nota\n")
    escrever(cofre, "inbox/fora.md", "- [ ] Inbox\n")
    escrever(cofre, "fontes/fora.md", "- [ ] Fonte\n")
    escrever(cofre, "usuario1/projetos/sub/valido.md", "# Título\n- [ ] Válida\n")
    tarefas = coletar(cofre).tarefas
    assert [t.texto for t in tarefas] == ["Válida"]
    assert tarefas[0].caminho == "usuario1/projetos/sub/valido.md"
    assert tarefas[0].titulo == "Título"


def test_id_estavel_e_distinto_por_linha_texto_e_caminho(tmp_path: Path) -> None:
    cofre = cofre_novo(tmp_path)
    escrever(cofre, "usuario1/tarefas.md", "- [ ] Uma\n- [ ] Uma\n- [ ] Outra\n")
    escrever(cofre, "usuario1/projetos/a.md", "- [ ] Uma\n")
    primeira = coletar(cofre).tarefas
    assert len({t.id for t in primeira}) == 4
    assert primeira == coletar(cofre).tarefas
    escrever(cofre, "usuario1/tarefas.md", "- [ ] Mudou\n- [ ] Uma\n- [ ] Outra\n")
    segunda = coletar(cofre).tarefas
    assert primeira[0].id != segunda[0].id
    assert primeira[1].id == segunda[1].id


@pytest.mark.parametrize(
    "data", ["2026-02-30", "18-11-2026", "20261118", "2026-1-1", "", "2026-W47-3"]
)
def test_api_data_invalida(tmp_path: Path, data: str) -> None:
    cliente = cliente_logado(cofre_novo(tmp_path), tmp_path)
    resposta = cliente.get("/api/v1/tarefas/painel", params={"data": data})
    assert resposta.status_code == 400
    assert str(tmp_path) not in resposta.text


def test_api_contrato_erros_filtro_e_hoje_local(tmp_path: Path) -> None:
    cofre = cofre_novo(tmp_path, 2)
    escrever(cofre, "usuario1/tarefas.md", "# Tarefas\n- [ ] Uma\n")
    escrever(cofre, "usuario2/tarefas.md", "- [ ] Outra\n")
    cliente = cliente_logado(cofre, tmp_path)
    resposta = cliente.get("/api/v1/tarefas/painel", params={"data": HOJE.isoformat()})
    assert resposta.status_code == 200
    assert resposta.json()["contagens"]["avulsas"] == 2
    tarefa = resposta.json()["avulsas"][0]
    assert {"id", "texto", "prazo", "horario", "ambiente", "caminho", "titulo"} <= tarefa.keys()
    assert tarefa["caminho"] == "usuario1/tarefas.md"
    assert str(tmp_path) not in resposta.text
    filtrada = cliente.get("/api/v1/tarefas/painel", params={"ambiente": "usuario2"})
    assert filtrada.json()["data"] == date.today().isoformat()
    assert [t["texto"] for t in filtrada.json()["avulsas"]] == ["Outra"]
    for ambiente in ("ausente", "../usuario1", "inbox"):
        erro = cliente.get("/api/v1/tarefas/painel", params={"ambiente": ambiente})
        assert erro.status_code == 404
        assert str(tmp_path) not in erro.text
    app, _ = montar(cofre, tmp_path / "estado-anonimo")
    anonimo = novo_cliente(app).get("/api/v1/tarefas/painel")
    assert anonimo.status_code == 401
    assert str(tmp_path) not in anonimo.text
    assert cliente.post("/api/v1/tarefas/painel").status_code == 405


def test_api_blocos_ativos_preservam_grupos_e_contagens(tmp_path: Path) -> None:
    cofre = cofre_novo(tmp_path, 2)
    escrever(cofre, "usuario1/tarefas.md", "- [ ] Avulsa\n")
    escrever(
        cofre,
        "usuario1/projetos/futuro.md",
        "---\nprazo: 2027-01-31\n---\n# Futuro\n- [ ] Distante 📅 2027-01-01\n",
    )
    escrever(cofre, "usuario1/projetos/vazio.md", "# Vazio\n- [x] Feita\n")
    escrever(
        cofre,
        "usuario1/areas/rotina.md",
        "# Rotina\n- [ ] Sem data\n- [ ] Amanhã 📅 2026-11-19\n"
        "- [ ] Hoje 📅 2026-11-18\n- [ ] Atrasada 📅 2026-11-17\n",
    )
    escrever(cofre, "usuario2/areas/vazia.md", "# Vazia\n")
    for pasta in ("projetos", "areas"):
        for status in ("CONCLUÍDO", "Arquivado", "PAUSADO"):
            escrever(
                cofre,
                f"usuario1/{pasta}/{status.lower()}.md",
                f"---\nstatus: {status}\nprazo: 2026-11-17\n---\n- [ ] Oculta\n",
            )

    cliente = cliente_logado(cofre, tmp_path)
    rota = "/api/v1/tarefas/painel"
    params = {"data": HOJE.isoformat()}
    resposta = cliente.get(rota, params=params)
    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["contagens"] == {
        "atrasadas": 1,
        "hoje": 1,
        "avulsas": 1,
        "projetos": 1,
        "compras": 0,
        "projetos_vencidos": 0,
    }
    assert dados["total_pendentes"] == 4
    for grupo, texto in {
        "atrasadas": "Atrasada",
        "hoje": "Hoje",
        "avulsas": "Avulsa",
        "projetos": "Sem data",
    }.items():
        assert [t["texto"] for t in dados[grupo]] == [texto]
    assert dados["compras"] == dados["projetos_vencidos"] == []
    assert {dia: [t["texto"] for t in itens] for dia, itens in dados["cronograma"].items()} == {
        "2026-11-19": ["Amanhã"],
    }

    futuro, vazio = dados["projetos_ativos"]
    assert futuro["titulo"] == "Futuro"
    assert futuro["prazo"] == "2027-01-31"
    assert futuro["abertas"] == 1
    assert [t["texto"] for t in futuro["tarefas"]] == ["Distante"]
    assert vazio["titulo"] == "Vazio"
    assert vazio["abertas"] == 0
    assert vazio["tarefas"] == []
    rotina, vazia = dados["areas_ativas"]
    assert rotina["abertas"] == 4
    assert [t["texto"] for t in rotina["tarefas"]] == ["Atrasada", "Hoje", "Amanhã", "Sem data"]
    assert vazia["abertas"] == 0
    assert vazia["tarefas"] == []
    filtrado = cliente.get(rota, params={**params, "ambiente": "usuario2"}).json()
    assert filtrado["projetos_ativos"] == []
    assert filtrado["areas_ativas"] == [vazia]
