"""Valida os cofres fictícios com os mesmos leitores usados pelo Portal."""

import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from shutil import copytree

import pytest
import yaml

from karu.busca import Busca
from karu.curador_inbox import listar_capturas
from karu.grafo import Grafo
from karu.membros import SUBPASTAS, ler_pessoas, nome_arquivo_tarefas
from karu.nomes import IndiceWikilinks, nome_do_titulo
from karu.nucleo.bloco_humano import extrair_bloco_humano
from karu.nucleo.frontmatter import CAMPOS, efetivos
from karu.tarefas import coletar, painel
from karu.vinculos import Vinculos

EXEMPLOS = Path(__file__).resolve().parents[1] / "docs/exemplos/personas"
HOJE = date(2026, 12, 1)
FIM_SEMANA = "2026-12-07"
ULTIMO_PRAZO = date(2027, 3, 31)
PESSOAS = {"casal-ferreira": {"marta", "renato"}, "solo-davi": {"davi"}}
MINIMOS = {"casal-ferreira": 70, "solo-davi": 40}
ORFAS = {
    "casal-ferreira": {
        "marta/notas/papel-enrugado-da-primeira-lavagem.md",
        "renato/notas/ensaio-de-metronomo-no-corredor.md",
    },
    "solo-davi": {"davi/notas/pecas-de-treino-sem-relogio.md"},
}
PONTES_DIRETAS = {
    (
        "marta/notas/habitos-de-saude-2026.md",
        "renato/notas/plano-de-treino-12-semanas.md",
    ),
    (
        "renato/notas/plano-de-treino-12-semanas.md",
        "marta/notas/habitos-de-saude-2026.md",
    ),
}
PONTES_COMPARTILHADAS = {
    (
        "compartilhado/projetos/reforma-da-cozinha.md",
        "renato/notas/cronograma-fisico-financeiro-obra.md",
    ),
    ("compartilhado/projetos/reforma-da-cozinha.md", "marta/notas/calendario-de-plantio.md"),
    ("compartilhado/projetos/viagem-de-aniversario-de-casamento.md", "marta/areas/saude.md"),
    (
        "compartilhado/projetos/viagem-de-aniversario-de-casamento.md",
        "renato/areas/saude-e-corrida.md",
    ),
    ("marta/notas/calendario-de-plantio.md", "compartilhado/notas/combinados-da-casa.md"),
    (
        "renato/notas/cronograma-fisico-financeiro-obra.md",
        "compartilhado/notas/combinados-da-casa.md",
    ),
}
PENDENCIAS = {
    "casal-ferreira": {
        ("marta/notas/plano-de-aula-fotossintese.md", "marta/areas/escola.md"),
        ("marta/notas/ideias-para-feira-de-ciencias.md", "marta/areas/escola.md"),
        ("renato/notas/checklist-concretagem.md", "renato/areas/obra-edificio-aurora.md"),
        ("renato/notas/licoes-aprendidas-fundacao.md", "renato/areas/obra-edificio-aurora.md"),
    },
    "solo-davi": {
        ("davi/notas/checklist-de-seguranca-de-servidor.md", "davi/areas/homelab.md"),
        ("davi/notas/postmortem-disco-cheio.md", "davi/areas/homelab.md"),
    },
}
PRAZOS = {
    "marta": {
        "tcc-pos-educacao": "2027-02-15",
        "horta-de-ervas": "2026-12-20",
        "pintura-na-varanda": "2027-03-15",
        "exposicao-de-aquarela": "2027-03-10",
    },
    "renato": {
        "meia-maratona-2027": "2027-03-14",
        "especializacao-gestao-de-projetos": "2027-01-30",
        "repertorio-de-violao": "2027-02-28",
    },
    "compartilhado": {
        "reforma-da-cozinha": "2027-01-31",
        "viagem-de-aniversario-de-casamento": "2027-02-20",
    },
    "davi": {
        "migrar-deploy-para-ci-cd": "2027-01-15",
        "homelab-backup-3-2-1": "2026-12-18",
        "certificacao-de-nuvem": "2027-03-20",
        "rating-1800-no-xadrez": "2027-03-31",
    },
}
NOTAS = {
    "marta": """
        plano-de-aula-fotossintese banco-de-questoes-genetica calendario-de-provas-4o-bimestre
        fichamento-didatica-ativa tecnicas-de-aquarela-botanica calendario-de-plantio
        adubo-caseiro-receitas ideias-para-feira-de-ciencias rascunho-introducao-tcc
        habitos-de-saude-2026
    """,
    "renato": """
        cronograma-fisico-financeiro-obra ata-reuniao-fornecedores checklist-concretagem
        riscos-da-obra licoes-aprendidas-fundacao plano-de-treino-12-semanas tempos-de-prova-e-ritmo
        cifras-de-bossa-nova resumo-gestao-de-escopo ideias-para-o-trabalho-final
    """,
    "compartilhado": """
        combinados-da-casa comparativo-orcamentos-marcenaria lista-de-materiais-da-cozinha
        roteiro-da-viagem cardapio-da-semana manutencao-do-apartamento
    """,
    "davi": """
        runbook-de-deploy postmortem-disco-cheio decisao-postgres-vs-sqlite
        checklist-de-seguranca-de-servidor estrutura-de-pipeline-ci notas-de-observabilidade
        rotina-de-backup-do-homelab anotacoes-redes-e-dns resumo-modulo-1-certificacao
        abertura-siciliana-resumo defesa-caro-kann finais-de-torre-basicos
        analise-da-derrota-contra-o-torneio leituras-do-mes
    """,
}
AREAS = {
    "marta": {"escola", "saude", "estudos-e-leituras"},
    "renato": {"obra-edificio-aurora", "saude-e-corrida", "carreira"},
    "davi": {"carreira", "homelab", "xadrez", "saude-e-sono"},
    "compartilhado": {"orcamento-da-casa", "rotina-da-casa"},
}
FONTES = {
    "casal-ferreira": {
        "artigo-didatica-ativa-resumo",
        "video-aula-gestao-de-escopo",
        "guia-de-reforma-de-cozinha",
    },
    "solo-davi": {
        "artigo-observabilidade-pratica",
        "video-aula-finais-de-torre",
        "livro-sre-resumo",
    },
}
GUIA = "compartilhado/notas/como-usar-este-exemplo.md"
PRIVADO = re.compile(
    r"/home/|https?://|\bwww\.|\b[\w.%+-]+@[\w.-]+\.[a-z]{2,}\b|"
    r"[0-9]{11}|\b[0-9]{3}(?:\.[0-9]{3}){2}-[0-9]{2}\b|"
    r"(?:\([0-9]{2}\)\s*)[0-9]{4,5}-[0-9]{4}\b",
    re.I,
)
FRENTE = re.compile(r"\A---\n(.+?)\n---\n", re.S)
TITULO = re.compile(r"^# (.+)$", re.M)
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\.md")
LINK = re.compile(r"\[\[([^\[\]|\n]+)\|([^\[\]|\n]+)\]\]")
TIPO_PASTA = {"areas": "area", "projetos": "projeto", "notas": "nota", "diario": "registro"}


def conferir_nota(caminho: str, texto: str, donos: set[str]) -> str:
    frente = FRENTE.match(texto)
    titulo = TITULO.search(texto)
    assert frente, caminho
    assert titulo, caminho
    bruto = texto.encode()
    campos = efetivos(bruto)
    assert campos is not None, caminho
    assert all(campos.values()), caminho
    meta = yaml.safe_load(frente[1])
    tipo = meta["tipo"]
    extras = (
        {"prazo"}
        if tipo == "projeto"
        else {"fonte", "projeto", "tags"}
        if tipo == "fonte"
        else set()
    )
    if tipo == "projeto" and "status" in meta:
        assert meta["status"] == "pausado", caminho
        extras.add("status")
    assert set(meta) == set(CAMPOS) | extras, caminho
    assert len(re.findall(r"^[a-z]+:", frente[1], re.M)) == len(meta), caminho
    criado = meta["criado"]
    assert re.fullmatch(r"2026-\d{2}-\d{2}T\d{2}:\d{2}", criado), caminho
    assert date(2026, 9, 1) <= datetime.fromisoformat(criado).date() < HOJE, caminho

    arquivo = Path(caminho)
    raiz = arquivo.parts[0]
    assert meta["autor"] in donos, caminho
    assert meta["ambiente"] == (meta["autor"] if raiz in {"fontes", "inbox"} else raiz), caminho
    if raiz in donos:
        assert meta["autor"] == raiz, caminho
    assert SLUG.fullmatch(arquivo.name) or arquivo.name == "Lista de compras.md", caminho
    slug = nome_do_titulo(titulo[1])
    if raiz == "inbox":
        assert tipo == "nota", caminho
        assert meta["origem"] == "telegram", caminho
        assert arquivo.name == f"{datetime.fromisoformat(criado):%Y-%m-%d-%H%M}-{slug}", caminho
    elif raiz == "fontes":
        assert tipo == "fonte", caminho
        assert arquivo.name == slug, caminho
        assert "### Resumo e pontos-chave" in texto, caminho
    elif tipo == "registro":
        dia = date.fromisoformat(arquivo.stem)
        assert arquivo.parts[1:] == ("diario", str(dia.year), f"{dia}.md"), caminho
        assert titulo[1] == f"{dia} — Diário", caminho
    else:
        assert arquivo.name == slug or arquivo.name == "Lista de compras.md", caminho
        assert tipo == (
            TIPO_PASTA[arquivo.parts[1]] if len(arquivo.parts) > 2 else "tarefas_avulsas"
        ), caminho

    assert extrair_bloco_humano(bruto), caminho
    assert "\n## Complemento da IA\n" in texto, caminho
    if tipo == "nota" and raiz != "inbox":
        assert 80 <= len(texto[frente.end() :].split()) <= 250, caminho
    if tipo == "projeto":
        assert str(meta["prazo"]) == PRAZOS[raiz][arquivo.stem], caminho
        assert "\n## Próximas ações\n" in texto, caminho
    return titulo[1]


def conferir_links(
    textos: dict[str, str], titulos: dict[str, str], donos: set[str]
) -> set[tuple[str, str]]:
    indice = IndiceWikilinks((caminho, titulo, []) for caminho, titulo in titulos.items())
    ligacoes: set[tuple[str, str]] = set()
    for origem, texto in textos.items():
        assert not PRIVADO.search(texto), origem
        assert "🎉" not in texto, origem
        assert "🥳" not in texto, origem
        links = LINK.findall(texto)
        assert len(links) == texto.count("[[") == texto.count("]]"), origem
        assert LINK.search(texto.split("\n## Complemento da IA\n", 1)[1]), origem
        pasta = origem.split("/")[0]
        for alvo, rotulo in links:
            destino = indice.resolver(alvo)
            assert destino is not None, (origem, alvo)
            assert alvo == destino.removesuffix(".md"), (origem, alvo)
            assert rotulo == titulos[destino], (origem, alvo)
            assert destino != origem, origem
            outra = destino.split("/")[0]
            if pasta in donos and outra not in {pasta, "compartilhado"}:
                assert (origem, destino) in PONTES_DIRETAS, (origem, destino)
            if donos == {"davi"}:
                assert outra in {"davi", "compartilhado"}, (origem, destino)
            ligacoes.add((origem, destino))
    return ligacoes


@pytest.mark.parametrize("exemplo", PESSOAS)
def test_cofre_piloto_funciona_no_karu(exemplo: str, tmp_path: Path) -> None:
    cofre = copytree(EXEMPLOS / exemplo, tmp_path / exemplo)
    donos = PESSOAS[exemplo]
    pessoas = ler_pessoas(cofre)
    assert {p.id for p in pessoas} == donos
    assert all(p.id == p.ambiente for p in pessoas)
    for ambiente in donos | {"compartilhado"}:
        assert all((cofre / ambiente / pasta).is_dir() for pasta in SUBPASTAS)
        assert (cofre / ambiente / nome_arquivo_tarefas(ambiente)).is_file()
    assert not PRIVADO.search((cofre / "_karu/karu.yaml").read_text())
    arquivos = [f for f in cofre.rglob("*") if f.is_file()]
    assert all(f.suffix == ".md" or f.name in {".gitkeep", "karu.yaml"} for f in arquivos)
    textos = {f.relative_to(cofre).as_posix(): f.read_text() for f in arquivos if f.suffix == ".md"}
    assert len(textos) >= MINIMOS[exemplo]
    assert {Path(c).stem for c in textos if c.startswith("fontes/")} == FONTES[exemplo]
    assert sum(c.startswith("inbox/") for c in textos) == 3
    assert len(re.findall(r"^\d+\. ", textos[GUIA], re.M)) == 7
    assert textos[GUIA].strip().endswith("Todo o conteúdo deste cofre é fictício.")
    assert "compartilhado/Lista de compras.md" in textos
    ambientes = donos if exemplo == "solo-davi" else donos | {"compartilhado"}
    for ambiente in ambientes:
        assert {f"{ambiente}/notas/{n}.md" for n in NOTAS[ambiente].split()} <= textos.keys()
        for pasta, nomes in (("areas", AREAS[ambiente]), ("projetos", PRAZOS[ambiente])):
            assert {Path(c).stem for c in textos if c.startswith(f"{ambiente}/{pasta}/")} == set(
                nomes
            )
    if exemplo == "solo-davi":
        assert sum(c.startswith("davi/diario/") for c in textos) == 2
        assert "compartilhado/notas/combinados.md" in textos

    titulos = {c: conferir_nota(c, t, donos) for c, t in textos.items()}
    assert {item["titulo"] for item in listar_capturas(cofre)} == {
        titulo for c, titulo in titulos.items() if c.startswith("inbox/")
    }
    ligacoes = conferir_links(textos, titulos, donos)
    if exemplo == "casal-ferreira":
        assert ligacoes >= PONTES_DIRETAS | PONTES_COMPARTILHADAS
    estado = tmp_path / "estado"
    grafo = Grafo(cofre, estado).obter()
    graus = Counter(c for e in grafo.arestas for c in (e.origem, e.destino))
    assert not grafo.truncado
    assert grafo.total_nos == len(grafo.nos)
    assert {no.caminho for no in grafo.nos if not graus[no.caminho]} == ORFAS[exemplo]
    assert {no.caminho for no in grafo.nos} - {b for _, b in ligacoes} == ORFAS[exemplo]
    terreno = {(p["nota"], p["alvo"]) for p in Vinculos(cofre, estado).reconciliacao()}
    assert terreno == PENDENCIAS[exemplo]
    for pessoa in donos:
        assert any(no.ambiente == pessoa and graus[no.caminho] >= 6 for no in grafo.nos)
        assert sum(c.split("/")[0] == pessoa for c, _ in terreno) >= 2
    assert all(Path(c).stem in textos[GUIA] for c in ORFAS[exemplo])
    assert all(titulos[c] in textos[GUIA] for c, _ in terreno)

    coleta = coletar(cofre)
    assert any(t.caminho == "compartilhado/Lista de compras.md" for t in coleta.tarefas)
    quadro = painel(coleta, HOJE)
    assert len(quadro.atrasadas) >= 3
    assert sum(len(itens) for dia, itens in quadro.cronograma.items() if dia <= FIM_SEMANA) >= 5
    prazos = [date.fromisoformat(t.prazo) for t in coleta.tarefas if t.prazo]
    assert all(date(2026, 11, 27) <= p <= ULTIMO_PRAZO and p != HOJE for p in prazos)
    tags = {
        "marta": {"escola", "casa", "estudo"},
        "renato": {"obra", "treino", "estudo"},
        "davi": {"trabalho", "homelab", "xadrez", "estudo"},
    }
    for pessoa in donos:
        avulsas = [t for t in coleta.tarefas if t.caminho == f"{pessoa}/tarefas.md"]
        if pessoa == "davi":
            assert len(avulsas) == 10
        else:
            assert 8 <= len(avulsas) <= 10
        assert all(t.prazo for t in avulsas)
        assert set(re.findall(r"@(\w+)", textos[f"{pessoa}/tarefas.md"])) == tags[pessoa]
    if exemplo == "casal-ferreira":
        assert (
            4 <= sum(t.caminho == "marta/projetos/tcc-pos-educacao.md" for t in coleta.tarefas) <= 6
        )
        achados = Busca(cofre, estado).buscar("cronograma", tipo="area")
        assert {"marta/areas/escola.md", "renato/areas/obra-edificio-aurora.md"} <= {
            r.caminho for r in achados
        }


@pytest.mark.parametrize(
    "exemplo", ["casal-ferreira", "solo-davi", "casal-norte", "familia-serra", "equipe-oficina"]
)
def test_afazer_nos_cofres_ficticios(exemplo: str, tmp_path: Path) -> None:
    cofre = copytree(EXEMPLOS / exemplo, tmp_path / exemplo)
    coleta = coletar(cofre)
    quadro = painel(coleta, HOJE)
    pausados = {
        arquivo.relative_to(cofre).as_posix()
        for arquivo in cofre.glob("*/projetos/*.md")
        if "\nstatus: pausado\n" in arquivo.read_text()
    }
    assert pausados
    assert any(not bloco.tarefas for bloco in quadro.projetos_ativos)
    assert any(not bloco.tarefas for bloco in quadro.areas_ativas)
    assert not pausados.intersection(bloco.caminho for bloco in quadro.projetos_ativos)
    for bloco in quadro.projetos_ativos + quadro.areas_ativas:
        assert bloco.abertas == len(bloco.tarefas)
        assert set(bloco.tarefas) == {
            t for t in coleta.tarefas if t.caminho == bloco.caminho and not t.concluida
        }
    if exemplo == "casal-ferreira":
        assert Counter(bloco.ambiente for bloco in quadro.projetos_ativos) == {
            "compartilhado": 2,
            "marta": 3,
            "renato": 3,
        }
        assert len(quadro.areas_ativas) == 8
        assert {b.titulo for b in quadro.projetos_ativos if not b.tarefas} == {"Horta de ervas"}
        assert any(t.prazo and t.prazo > FIM_SEMANA for b in quadro.areas_ativas for t in b.tarefas)
