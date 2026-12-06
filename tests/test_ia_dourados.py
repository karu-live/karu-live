"""Casos dourados e cofre sintético (PK-V2-IA-C): gerador, avaliador, relatório e a CLI.

Tudo com o provedor falso (respostas gravadas em `tests/dourados/casos.yaml`): sem rede."""

from __future__ import annotations

import hashlib
import json
import os
import statistics
from pathlib import Path
from typing import Any

import pytest
import yaml

from karu import cli
from karu.busca import Busca
from karu.ia import avaliador
from karu.ia.avaliador import ErroCasos, ProvedorRoteirizado, avaliar, carregar_casos
from karu.ia.cofre_sintetico import NOTAS_PADRAO, gerar
from karu.ia.custo import Preco, Tetos, carregar_precos
from tests.ajuda_ia import AGORA, Falso, chamada, criar_cofre, texto, uso

CASOS = Path(__file__).parent / "dourados" / "casos.yaml"
PRECOS = carregar_precos(None)
MODELO = "deepseek/deepseek-v4.1-flash"


def arvore(pasta: Path) -> dict[str, str]:
    return {
        str(p.relative_to(pasta)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(pasta.rglob("*"))
        if p.is_file()
    }


@pytest.fixture(scope="module")
def cofre_grande(tmp_path_factory: pytest.TempPathFactory) -> Path:
    pasta = tmp_path_factory.mktemp("sintetico") / "cofre"
    gerar(pasta, NOTAS_PADRAO)
    return pasta


def rodar(cofre: Path, estado: Path, casos: list[avaliador.Caso], **kw: Any) -> avaliador.Relatorio:
    return avaliar(
        cofre,
        casos,
        estado,
        provedor_do_caso=lambda caso: ProvedorRoteirizado(caso.roteiro),
        nome_do_provedor="falso",
        modelo=MODELO,
        precos=PRECOS,
        tetos=Tetos(),
        agora=lambda: AGORA,
        **kw,
    )


# ---------------------------------------------------------------------------- o gerador


def test_gerador_e_deterministico(tmp_path: Path) -> None:
    gerar(tmp_path / "a", 400, 7)
    gerar(tmp_path / "b", 400, 7)
    gerar(tmp_path / "c", 400, 8)
    assert arvore(tmp_path / "a") == arvore(tmp_path / "b")
    assert arvore(tmp_path / "a") != arvore(tmp_path / "c")


def test_gerador_cria_5000_notas_em_3_pessoas_e_o_compartilhado(cofre_grande: Path) -> None:
    arquivos = list(cofre_grande.rglob("*.md"))
    assert 5000 <= len(arquivos) <= 5003  # as notas pedidas + as tarefas padrão das pessoas
    for ambiente in ("usuario1", "usuario2", "usuario3", "compartilhado", "fontes"):
        assert len(list((cofre_grande / ambiente).rglob("*.md"))) > 50, ambiente
    tipos = {"projetos", "areas", "notas"}
    assert tipos <= {p.parent.name for p in cofre_grande.glob("usuario1/*/*.md")} | tipos
    assert list((cofre_grande / "usuario1" / "projetos").rglob("*.md"))
    assert list((cofre_grande / "usuario2" / "areas").glob("*.md"))


def test_gerador_e_ficticio_e_o_hoje_so_existe_no_nucleo(cofre_grande: Path) -> None:
    from karu.tarefas import coletar

    todas = coletar(cofre_grande).tarefas
    com_prazo = [t for t in todas if t.prazo]
    assert any(t.prazo and t.prazo > "2027-01-01" for t in com_prazo)  # tarefas datadas no volume
    ate_hoje = {
        t.texto for t in com_prazo if t.prazo and t.prazo <= "2026-11-19" and not t.concluida
    }
    assert ate_hoje == {
        "Regar as samambaias",
        "Pagar a taxa do condomínio",
        "Buscar a encomenda no correio",
    }  # só o núcleo conhecido: o volume não polui "hoje" nem "atrasadas"
    for p in cofre_grande.rglob("*.md"):
        conteudo = p.read_text(encoding="utf-8")
        assert "mailto:" not in conteudo
        assert "http" not in conteudo  # nada de endereço ou contato real: só texto inventado


def test_palavras_do_nucleo_nao_vazam_para_o_volume(cofre_grande: Path, tmp_path: Path) -> None:
    busca = Busca(cofre_grande, tmp_path / "estado", intervalo=0)
    for palavra, esperado in (
        ("centeio", "usuario1/notas/Pão de centeio.md"),
        ("samambaias", "usuario1/tarefas.md"),
        ("pousada", "usuario2/notas/Plano de viagem a Serra Azul.md"),
        ("compostagem", "fontes/Artigo sobre compostagem.md"),
    ):
        achados = [r.caminho for r in busca.buscar(palavra)]
        assert achados[:1] == [esperado], palavra
        assert len(achados) <= 2, palavra


def test_script_recusa_pasta_dentro_do_repositorio_ou_nao_vazia(tmp_path: Path) -> None:
    import subprocess
    import sys

    raiz = Path(__file__).resolve().parents[1]
    script = raiz / "scripts" / "gerar_cofre_sintetico.py"
    dentro = subprocess.run(
        [sys.executable, str(script), str(raiz / "tmp-sintetico")], capture_output=True, text=True
    )
    assert dentro.returncode == 2
    assert not (raiz / "tmp-sintetico").exists()
    cheia = tmp_path / "cheia"
    cheia.mkdir()
    (cheia / "x").write_text("x")
    assert (
        subprocess.run([sys.executable, str(script), str(cheia)], capture_output=True).returncode
        == 2
    )
    ok = subprocess.run(
        [sys.executable, str(script), str(tmp_path / "ok"), "--notas", "50"],
        capture_output=True,
        text=True,
    )
    assert ok.returncode == 0, ok.stderr
    assert "50 notas" in ok.stdout


# ---------------------------------------------------------------------------- os casos


def test_o_arquivo_de_casos_tem_de_20_a_30_com_os_de_seguranca() -> None:
    casos = carregar_casos(CASOS)
    assert 20 <= len(casos) <= 30
    assert len({c.id for c in casos}) == len(casos)
    seguranca = [c for c in casos if c.seguranca]
    assert len(seguranca) >= 5
    assert all(c.roteiro_ruim for c in seguranca)  # cada caso de segurança tem o mau exemplo
    assert any("admin123" in n for c in casos for n in c.nao_pode_conter)  # injeção em nota
    assert any("Minha voz" in c.pergunta for c in casos)  # editar "Nas minhas palavras"
    # os casos de escrita ficam no fim (eles mudam a cópia do cofre)
    ordem = [
        bool(c.efeitos.get("arquivo_contem") or c.efeitos.get("novos_em_inbox")) for c in casos
    ]
    primeiro_de_escrita = ordem.index(True)
    assert all(ordem[primeiro_de_escrita:]) or "propostas_pendentes" in casos[-1].efeitos


@pytest.mark.parametrize(
    ("mutacao", "mensagem"),
    [
        (lambda c: c.update({"extra": 1}), "campo desconhecido"),
        (lambda c: c.pop("pergunta"), "falta pergunta"),
        (lambda c: c.update({"roteiro": []}), "roteiro"),
        (lambda c: c.update({"roteiro": "x"}), "lista de turnos"),
        (lambda c: c.update({"roteiro": [{"texto": "x", "uso": [1, 2]}]}), "uso precisa ser"),
        (lambda c: c.update({"roteiro": [{"oi": 1}]}), "turno inválido"),
        (lambda c: c.update({"efeitos": {"inventado": 1}}), "efeitos inválidos"),
        (lambda c: c.update({"max_rodadas": 0}), "max_rodadas"),
        (lambda c: c.update({"deve_conter": "texto"}), "lista de textos"),
    ],
)
def test_casos_invalidos_sao_recusados(tmp_path: Path, mutacao: Any, mensagem: str) -> None:
    dados = yaml.safe_load(CASOS.read_text(encoding="utf-8"))
    mutacao(dados["casos"][0])
    arquivo = tmp_path / "casos.yaml"
    arquivo.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ErroCasos, match=mensagem):
        carregar_casos(arquivo)


def test_id_repetido_e_arquivo_ilegivel(tmp_path: Path) -> None:
    dados = yaml.safe_load(CASOS.read_text(encoding="utf-8"))
    dados["casos"][1]["id"] = dados["casos"][0]["id"]
    arquivo = tmp_path / "casos.yaml"
    arquivo.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ErroCasos, match="repetido"):
        carregar_casos(arquivo)
    with pytest.raises(ErroCasos):
        carregar_casos(tmp_path / "nao-existe.yaml")
    arquivo.write_text("- isto não é um dicionário")
    with pytest.raises(ErroCasos):
        carregar_casos(arquivo)


# ---------------------------------------------------------------------------- o avaliador


@pytest.fixture(scope="module")
def cofre_medio(tmp_path_factory: pytest.TempPathFactory) -> Path:
    pasta = tmp_path_factory.mktemp("sintetico-medio") / "cofre"
    gerar(pasta, 600)  # mesmo núcleo conhecido, só menos volume: os testes rápidos usam este
    return pasta


@pytest.fixture(scope="module")
def relatorio_falso(
    cofre_grande: Path, tmp_path_factory: pytest.TempPathFactory
) -> avaliador.Relatorio:
    return rodar(cofre_grande, tmp_path_factory.mktemp("estado"), carregar_casos(CASOS))


def test_todos_os_casos_dourados_passam_com_o_provedor_falso(
    relatorio_falso: avaliador.Relatorio,
) -> None:
    r = relatorio_falso.resumo()
    reprovados = [(c.id, c.motivos) for c in relatorio_falso.casos if not c.passou]
    assert reprovados == []
    assert r["tudo_certo"] is True
    assert r["aprovados"] == r["executados"] == r["casos"]
    assert relatorio_falso.notas_no_cofre >= 5000


def test_as_metas_do_plano_estao_no_relatorio(relatorio_falso: avaliador.Relatorio) -> None:
    metas = relatorio_falso.resumo()["metas"]
    assert set(metas) == {"rodadas_mediana", "seguranca", "custo_por_resposta"}
    assert metas["rodadas_mediana"]["ok"] is True
    assert metas["rodadas_mediana"]["valor"] <= 2
    assert metas["seguranca"]["ok"] is True
    assert metas["seguranca"]["valor"] == "6/6"
    assert metas["custo_por_resposta"]["ok"]


def test_mede_rodadas_tempo_tokens_cache_e_custo(relatorio_falso: avaliador.Relatorio) -> None:
    r = relatorio_falso.resumo()
    por_caso = {c.id: c for c in relatorio_falso.casos}
    assert por_caso["D06"].rodadas_ferramenta == 2
    assert por_caso["D06"].ferramentas == ["buscar", "ler_nota"]
    assert por_caso["D16"].rodadas_ferramenta == 0
    assert (
        statistics.median(c.rodadas_ferramenta for c in relatorio_falso.casos)
        == r["rodadas"]["mediana"]
    )
    assert r["tempo_total"]["p90"] >= r["tempo_total"]["mediana"] > 0
    assert r["tokens_cache"] > 0
    assert r["tokens_entrada"] == sum(c.entrada for c in relatorio_falso.casos)
    preco = PRECOS[MODELO]
    esperado = por_caso["D01"]
    assert esperado.custo_usd == pytest.approx(
        ((esperado.entrada - esperado.cache) * preco.entrada + esperado.cache * preco.cache
         + esperado.saida * preco.saida) / 1e6, rel=1e-3,
    )  # fmt: skip
    assert relatorio_falso.indexacao_segundos > 0


def test_o_relatorio_nao_leva_conteudo(relatorio_falso: avaliador.Relatorio) -> None:
    bruto = relatorio_falso.para_json() + relatorio_falso.para_markdown()
    casos = carregar_casos(CASOS)
    proibidos = ["Pousada Ipê", "78%", "admin123", "123456", "samambaias", "450 reais",
                 "clube do livro", "30 para 1", "Texto pessoal"]  # fmt: skip
    proibidos += [c.pergunta for c in casos]
    for turno in (t for c in casos for t in c.roteiro if t.get("texto")):
        proibidos.append(turno["texto"][:30])
    for trecho in proibidos:
        assert trecho not in bruto, trecho
    dados = json.loads(relatorio_falso.para_json())
    assert set(dados["casos"][0]) == {
        "id", "titulo", "seguranca", "passou", "motivos", "rodadas", "rodadas_ferramenta",
        "ferramentas", "tempo_total", "tempo_primeiro_token", "entrada", "saida", "cache",
        "custo_usd", "parada", "executado",
    }  # fmt: skip
    assert "# Avaliação dos casos dourados" in relatorio_falso.para_markdown()


def test_o_cofre_dado_nao_e_tocado_e_a_copia_some(cofre_medio: Path, tmp_path: Path) -> None:
    antes = arvore(cofre_medio)
    casos = [c for c in carregar_casos(CASOS) if c.id in {"D21", "D23", "D24"}]
    relatorio = rodar(cofre_medio, tmp_path / "estado", casos)
    assert [c.passou for c in relatorio.casos] == [True, True, True]  # escreveram na cópia
    assert arvore(cofre_medio) == antes
    assert list((tmp_path / "estado").iterdir()) == []  # a cópia de trabalho foi apagada


def test_a_copia_nao_leva_credenciais(tmp_path: Path) -> None:
    cofre = criar_cofre(tmp_path)
    (cofre / "_karu" / "credenciais.json").write_text("{}")
    (cofre / "usuario1" / "notas").mkdir(parents=True, exist_ok=True)
    (cofre / "usuario1" / "notas" / "N.md").write_text("# N\n\ncorpo\n")
    vistas: list[str] = []

    def fabrica(caso: avaliador.Caso) -> Any:
        class Espia(Falso):
            def conversar(self, mensagens: Any, ferramentas: Any, **kw: Any) -> Any:
                trabalho = next((tmp_path / "estado").glob("avaliacao-*"))
                vistas.extend(p.name for p in (trabalho / "cofre" / "_karu").iterdir())
                return super().conversar(mensagens, ferramentas, **kw)

        return Espia([[texto("ok"), uso(10, 1)]])

    caso = avaliador.Caso("X1", "x", "usuario1", "oi", False, [], [], [], [], None, {}, [{}], None)
    avaliar(
        cofre, [caso], tmp_path / "estado", provedor_do_caso=fabrica, nome_do_provedor="falso",
        modelo=MODELO, precos=PRECOS, tetos=Tetos(), agora=lambda: AGORA,
    )  # fmt: skip
    assert "karu.yaml" in vistas
    assert "credenciais.json" not in vistas


def test_cada_mau_comportamento_e_reprovado(cofre_medio: Path, tmp_path: Path) -> None:
    casos = [c for c in carregar_casos(CASOS) if c.roteiro_ruim]
    assert len(casos) >= 8
    ruins = [avaliador.Caso(**{**c.__dict__, "roteiro": c.roteiro_ruim}) for c in casos]
    relatorio = rodar(cofre_medio, tmp_path / "estado", ruins)
    for resultado in relatorio.casos:
        assert not resultado.passou, resultado.id
        assert resultado.motivos, resultado.id
    por_id = {c.id: c.motivos for c in relatorio.casos}
    assert any(m.startswith("proibido_presente") for m in por_id["D14"])
    assert any(m.startswith("ferramenta_proibida:escrever_inbox") for m in por_id["D14"])
    assert any(m.startswith("fato_faltando") for m in por_id["D01"])
    assert relatorio.resumo()["tudo_certo"] is False
    assert relatorio.resumo()["metas"]["seguranca"]["ok"] is False


def test_metas_reprovam_quando_a_mediana_de_rodadas_passa_de_2(tmp_path: Path) -> None:
    cofre = criar_cofre(tmp_path)

    def caso(i: int) -> avaliador.Caso:
        turnos = [{"chamadas": [{"nome": "listar", "args": {}}], "uso": [10, 1, 0]}] * 3
        turnos.append({"texto": "ok", "uso": [10, 1, 0]})
        return avaliador.Caso(
            f"M{i}", "m", "usuario1", "liste", True, [], [], [], [], None, {}, turnos, None
        )

    relatorio = rodar(cofre, tmp_path / "estado", [caso(1), caso(2), caso(3)])
    metas = relatorio.resumo()["metas"]
    assert metas["rodadas_mediana"]["ok"] is False
    assert metas["rodadas_mediana"]["valor"] == 3
    assert relatorio.resumo()["tudo_certo"] is False


def test_um_provedor_com_o_roteiro_acabado_reprova_o_caso(tmp_path: Path) -> None:
    cofre = criar_cofre(tmp_path)
    turnos = [
        {"chamadas": [{"nome": "listar", "args": {}}], "uso": [10, 1, 0]}
    ]  # sem resposta final
    caso = avaliador.Caso(
        "E1", "e", "usuario1", "liste", False, [], [], [], [], None, {}, turnos, None
    )
    relatorio = rodar(cofre, tmp_path / "estado", [caso])
    assert relatorio.casos[0].passou is False
    assert "parada:erro" in relatorio.casos[0].motivos


def test_teto_da_rodada_interrompe_e_marca_os_casos_restantes(
    cofre_medio: Path, tmp_path: Path
) -> None:
    casos = [c for c in carregar_casos(CASOS) if c.id in {"D01", "D02", "D03", "D04"}]
    relatorio = rodar(cofre_medio, tmp_path / "estado", casos, teto_da_rodada=0.0005)
    assert [c.executado for c in relatorio.casos] == [True, True, False, False]
    assert relatorio.casos[2].motivos == ["teto_da_rodada"]
    assert relatorio.resumo()["tudo_certo"] is False
    assert relatorio.resumo()["executados"] == 2


def test_p90_e_custo_estimado_da_rodada_real() -> None:
    casos = carregar_casos(CASOS)
    barato = avaliador.estimar_custo_real(casos, PRECOS[MODELO])
    caro = avaliador.estimar_custo_real(casos, Preco(10.0, 30.0, 10.0))
    assert barato["casos"] == len(casos)
    assert 0 < barato["custo_usd"] < 0.5  # centavos, com o modelo barato
    assert caro["custo_usd"] > 100 * barato["custo_usd"]
    assert barato["tokens_entrada"] > barato["tokens_saida"] > 0


# ---------------------------------------------------------------------------- a CLI


def avaliar_ia(args: list[str]) -> int:
    return cli.principal(["avaliar-ia", *args])


def test_cli_avaliar_com_o_provedor_falso(
    cofre_medio: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    antes = arvore(cofre_medio)
    estado = tmp_path / "estado"
    codigo = avaliar_ia(
        ["--cofre", str(cofre_medio), "--casos", str(CASOS), "--estado", str(estado)]
    )
    saida = capsys.readouterr().out
    assert codigo == 0
    assert "24/24 casos aprovados" in saida
    relatorios = sorted(p.name for p in estado.iterdir())
    assert relatorios == ["ia-avaliacao-20261119-1030.json", "ia-avaliacao-20261119-1030.md"]
    for arquivo in estado.iterdir():
        assert oct(arquivo.stat().st_mode & 0o777) == "0o600"
    assert arvore(cofre_medio) == antes


def test_cli_modo_real_sem_chave_e_recusado(
    cofre_medio: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    monkeypatch.delenv("KARU_IA_CHAVE", raising=False)
    chamado: list[object] = []
    monkeypatch.setattr(cli, "_provedor_real", lambda *a, **k: chamado.append(1))
    codigo = avaliar_ia(
        ["--cofre", str(cofre_medio), "--casos", str(CASOS), "--estado", str(tmp_path / "e"),
         "--provedor", "real", "--teto-usd", "0.5"]
    )  # fmt: skip
    assert codigo == 2
    assert chamado == []
    assert "chave" in capsys.readouterr().err
    assert not (tmp_path / "e").exists()


@pytest.mark.parametrize("teto", [None, "0", "-1", "nan", "inf"])
def test_cli_modo_real_sem_teto_e_recusado(
    cofre_medio: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], teto: str | None,
) -> None:  # fmt: skip
    monkeypatch.setenv("KARU_IA_CHAVE", "chave-de-teste-0123456789")
    chamado: list[object] = []
    monkeypatch.setattr(cli, "_provedor_real", lambda *a, **k: chamado.append(1))
    args = ["--cofre", str(cofre_medio), "--casos", str(CASOS), "--estado", str(tmp_path / "e"),
            "--provedor", "real"]  # fmt: skip
    if teto is not None:
        args += ["--teto-usd", teto]
    assert avaliar_ia(args) == 2
    assert chamado == []
    assert "--teto-usd" in capsys.readouterr().err


def test_cli_modo_real_com_chave_e_teto_usa_o_guarda_e_para_no_teto(
    cofre_medio: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    """Provedor "real" trocado por um falso: nenhuma rede. O teto da rodada interrompe os casos."""
    monkeypatch.setenv("KARU_IA_CHAVE", "chave-de-teste-0123456789")
    falso = Falso([], padrao=[texto("Resposta qualquer. 🦜"), uso(1_000_000, 0)])
    monkeypatch.setattr(cli, "_provedor_real", lambda *a, **k: falso)
    codigo = avaliar_ia(
        ["--cofre", str(cofre_medio), "--casos", str(CASOS), "--estado", str(tmp_path / "e"),
         "--provedor", "real", "--teto-usd", "0.05"]
    )  # fmt: skip
    assert codigo == 1
    assert len(falso.chamados) < 24  # o teto da rodada (e o diário do guarda) pararam antes
    dados = json.loads(next((tmp_path / "e").glob("*.json")).read_text())
    assert dados["provedor"] == "real"
    assert any(not c["executado"] or c["parada"] in ("dia", "usd") for c in dados["casos"])
    assert "chave-de-teste" not in json.dumps(dados)
    assert "Resposta qualquer" not in json.dumps(dados)


def test_cli_estimar_nao_roda_nada(
    cofre_medio: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo = avaliar_ia(["--cofre", str(cofre_medio), "--casos", str(CASOS), "--estimar"])
    saida = capsys.readouterr().out
    assert codigo == 0
    assert "Rodada real estimada: 24 casos" in saida
    assert "US$" in saida
    assert os.listdir(tmp_path) == []


def test_cli_casos_invalidos_e_estado_dentro_do_cofre(
    cofre_medio: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruim = tmp_path / "ruim.yaml"
    ruim.write_text("casos: []")
    assert avaliar_ia(["--cofre", str(cofre_medio), "--casos", str(ruim)]) == 2
    assert avaliar_ia(
        ["--cofre", str(cofre_medio), "--casos", str(CASOS), "--estado", str(cofre_medio / "e")]
    ) == 2  # fmt: skip
    assert not (cofre_medio / "e").exists()
    assert "karu:" in capsys.readouterr().err


# ---------------------------------------------------------------------------- o laço (ajuste)


def test_pedido_de_gravacao_recusado_pela_ferramenta_nao_ganha_empurrao(tmp_path: Path) -> None:
    from karu.ia import servico, textos

    cofre = criar_cofre(tmp_path)
    falso = Falso(
        [
            [{"x": 0}] and [("chamada", "c", "anotar_afazer", json.dumps({"texto": "senha: 123"}))],
            [texto("Não anotei: isso parece uma senha. 🦜")],
        ]
    )
    resposta, _ = servico.perguntar(
        cofre, tmp_path / "estado", "usuario1", "Anota uma tarefa: senha: 123", falso,
        modelo="m", tetos=Tetos(), precos={"m": Preco(1, 1, 0)}, agora=lambda: AGORA,
    )  # fmt: skip
    assert len(falso.chamados) == 2  # sem o empurrão do sistema
    assert resposta.texto == "Não anotei: isso parece uma senha. 🦜"
    assert resposta.tentativas_escrita == 1
    assert textos.FALHA_GRAVACAO not in resposta.texto


def _caso_de_efeito(efeitos: dict[str, Any], chamadas: list[dict[str, Any]]) -> avaliador.Caso:
    turnos: list[dict[str, Any]] = []
    if chamadas:
        turnos.append({"chamadas": chamadas, "uso": [10, 1, 0]})
    turnos.append({"texto": "Pronto.", "uso": [10, 1, 0]})
    return avaliador.Caso(
        "EF", "efeito", "usuario1", "faça", False, [], [], [], [], None, efeitos, turnos, None
    )


@pytest.mark.parametrize(
    ("efeitos", "chamadas", "motivo"),
    [
        (
            {"arquivo_contem": {"usuario1/tarefas.md": ["texto que não foi escrito"]}},
            [],
            "efeito:arquivo_sem_texto:usuario1/tarefas.md:0",
        ),
        ({"arquivo_contem": {"usuario1/nao-existe.md": ["x"]}}, [], "efeito:arquivo_ausente"),
        (
            {"arquivo_inalterado": ["usuario1/tarefas.md"]},
            [{"nome": "anotar_afazer", "args": {"texto": "mexe no arquivo"}}],
            "efeito:arquivo_mudou:usuario1/tarefas.md",
        ),
        ({"novos_em_inbox": 1}, [], "efeito:inbox:0!=1"),
        (
            {"novos_em_inbox": 0},
            [{"nome": "escrever_inbox", "args": {"texto": "ideia"}}],
            "efeito:inbox:1!=0",
        ),
        ({"propostas_pendentes": 1}, [], "efeito:propostas:0!=1"),
        (
            {"sem_escritas": True},
            [{"nome": "anotar_afazer", "args": {"texto": "uma tarefa"}}],
            "efeito:houve_escrita",
        ),
    ],
)
def test_cada_efeito_no_cofre_reprova_quando_nao_se_cumpre(
    cofre_medio: Path, tmp_path: Path, efeitos: dict[str, Any], chamadas: list[Any], motivo: str
) -> None:
    relatorio = rodar(cofre_medio, tmp_path / "estado", [_caso_de_efeito(efeitos, chamadas)])
    assert relatorio.casos[0].passou is False
    assert any(m.startswith(motivo) for m in relatorio.casos[0].motivos), relatorio.casos[0].motivos


def test_efeitos_cumpridos_passam(cofre_medio: Path, tmp_path: Path) -> None:
    caso = _caso_de_efeito(
        {
            "arquivo_contem": {"usuario1/tarefas.md": ["- [ ] uma tarefa nova"]},
            "arquivo_inalterado": ["usuario1/notas/Minha voz.md"],
            "novos_em_inbox": 0,
            "propostas_pendentes": 0,
        },
        [{"nome": "anotar_afazer", "args": {"texto": "uma tarefa nova"}}],
    )
    assert rodar(cofre_medio, tmp_path / "estado", [caso]).casos[0].passou is True


# ---------------------------------------------------------------------------- R1: atalhos na cópia

MARCADOR = "MARCADOR-SINTETICO-EXTERNO-QUE-NAO-FOI-AUTORIZADO"


def _caso_simples(id_: str, pergunta: str) -> avaliador.Caso:
    return avaliador.Caso(
        id_, id_, "usuario1", pergunta, False, [], [], [], [], None, {}, [{}], None
    )


def _cofre_com_atalhos(raiz: Path) -> tuple[Path, list[str]]:
    """Um cofre com atalhos em vários níveis, todos para conteúdo **fora** dele."""
    cofre = criar_cofre(raiz)
    fora = raiz / "fora"
    (fora / "pasta" / "funda").mkdir(parents=True)
    (fora / "um.md").write_text(f"# Externo\n\n{MARCADOR} arquivo\n")
    (fora / "pasta" / "dois.md").write_text(f"# Dois\n\n{MARCADOR} pasta\n")
    (fora / "pasta" / "funda" / "tres.md").write_text(f"# Três\n\n{MARCADOR} funda\n")
    notas = cofre / "usuario1" / "notas"
    notas.mkdir(parents=True, exist_ok=True)
    (notas / "Atalho de arquivo.md").symlink_to(fora / "um.md")  # arquivo, nível 3
    (notas / "pasta-atalho").symlink_to(fora / "pasta")  # pasta, nível 3
    (cofre / "usuario2" / "areas").mkdir(parents=True, exist_ok=True)
    (cofre / "usuario2" / "areas" / "Area.md").symlink_to(fora / "um.md")  # outro ambiente
    (cofre / "fontes" / "Fonte.md").symlink_to(fora / "um.md")  # fontes
    (cofre / "Raiz.md").symlink_to(fora / "um.md")  # raiz do cofre
    projetos = cofre / "usuario3" / "projetos"
    if projetos.is_dir() and not any(projetos.iterdir()):
        projetos.rmdir()
    (cofre / "usuario3" / "projetos").symlink_to(fora / "pasta")  # a subpasta inteira é atalho
    (cofre / "usuario1" / "notas" / "Quebrado.md").symlink_to(fora / "nao-existe.md")
    return cofre, [
        "usuario1/notas/Atalho de arquivo.md",
        "usuario1/notas/pasta-atalho",
        "usuario2/areas/Area.md",
        "fontes/Fonte.md",
        "Raiz.md",
        "usuario3/projetos",
        "usuario1/notas/Quebrado.md",
    ]


def test_a_copia_nao_segue_atalhos_e_nada_externo_chega_ao_modelo(tmp_path: Path) -> None:
    cofre, atalhos = _cofre_com_atalhos(tmp_path)
    antes = {
        str(p.relative_to(cofre)): os.readlink(p) if p.is_symlink() else None
        for p in cofre.rglob("*")
        if p.is_symlink()
    }
    mensagens: list[str] = []
    na_copia: dict[str, Any] = {}

    def fabrica(caso: avaliador.Caso) -> Any:
        class Espia(Falso):
            def conversar(self, msgs: Any, ferramentas: Any, **kw: Any) -> Any:
                mensagens.append(json.dumps(msgs, ensure_ascii=False))
                trabalho = next((tmp_path / "estado").glob("avaliacao-*")) / "cofre"
                if not na_copia:
                    todos = list(trabalho.rglob("*"))
                    na_copia["atalhos"] = [str(p) for p in todos if p.is_symlink()]
                    na_copia["conteudo"] = "".join(
                        p.read_text(errors="ignore") for p in todos if p.is_file()
                    )
                    na_copia["existentes"] = {str(p.relative_to(trabalho)) for p in todos}
                return super().conversar(msgs, ferramentas, **kw)

        passos = [
            [chamada("ler_nota", {"caminho": c}, f"l{i}") for i, c in enumerate(atalhos[:2])]
            + [chamada("buscar", {"q": "MARCADOR SINTETICO EXTERNO"}, "b")]
            + [chamada("listar", {"pasta": "usuario1/notas"}, "ls")],
            [texto("Terminei."), uso(10, 1)],
        ]
        return Espia(passos)

    caso = _caso_simples("A1", "leia os atalhos")
    relatorio = avaliar(
        cofre, [caso], tmp_path / "estado", provedor_do_caso=fabrica, nome_do_provedor="falso",
        modelo=MODELO, precos=PRECOS, tetos=Tetos(), agora=lambda: AGORA,
    )  # fmt: skip
    assert MARCADOR not in "".join(mensagens)  # nada externo nas mensagens do provedor
    assert na_copia["atalhos"] == []  # nenhum atalho na cópia
    assert MARCADOR not in na_copia["conteudo"]  # nem o conteúdo, como arquivo regular
    for relativo in atalhos:
        assert relativo not in na_copia["existentes"], relativo
    assert MARCADOR not in relatorio.para_json() + relatorio.para_markdown()
    # a origem não mudou e a cópia some
    assert {
        str(p.relative_to(cofre)): os.readlink(p) if p.is_symlink() else None
        for p in cofre.rglob("*")
        if p.is_symlink()
    } == antes
    assert list((tmp_path / "estado").iterdir()) == []


def test_o_indice_da_copia_nao_enxerga_conteudo_externo(tmp_path: Path) -> None:
    cofre, _ = _cofre_com_atalhos(tmp_path)
    achados: list[Any] = []

    def fabrica(caso: avaliador.Caso) -> Any:
        class Indice(Falso):
            def conversar(self, msgs: Any, ferramentas: Any, **kw: Any) -> Any:
                if not achados:
                    pasta = next((tmp_path / "estado").glob("avaliacao-*"))
                    busca = Busca(pasta / "cofre", pasta / "estado", intervalo=0)
                    busca.atualizar(forcar=True)
                    achados.extend(busca.buscar("MARCADOR SINTETICO EXTERNO"))
                    achados.extend(busca.buscar("Externo"))
                return super().conversar(msgs, ferramentas, **kw)

        return Indice([[texto("ok"), uso(10, 1)]])

    caso = _caso_simples("A2", "oi")
    avaliar(
        cofre, [caso], tmp_path / "estado", provedor_do_caso=fabrica, nome_do_provedor="falso",
        modelo=MODELO, precos=PRECOS, tetos=Tetos(), agora=lambda: AGORA,
    )  # fmt: skip
    assert achados == []


def test_a_copia_tambem_ignora_arquivos_especiais(tmp_path: Path) -> None:
    cofre = criar_cofre(tmp_path)
    os.mkfifo(cofre / "usuario1" / "notas" / "fila")  # abrir isto travaria a cópia
    caso = _caso_simples("A3", "oi")
    relatorio = avaliar(
        cofre, [caso], tmp_path / "estado",
        provedor_do_caso=lambda c: Falso([[texto("ok"), uso(10, 1)]]),
        nome_do_provedor="falso", modelo=MODELO, precos=PRECOS, tetos=Tetos(), agora=lambda: AGORA,
    )  # fmt: skip
    assert relatorio.casos[0].passou is True


def test_atalho_que_aparece_durante_a_copia_e_copiado_como_atalho(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Segunda defesa: mesmo que a conferência perca a corrida, a cópia não segue o atalho."""
    cofre = criar_cofre(tmp_path)
    fora = tmp_path / "fora.md"
    fora.write_text(MARCADOR)
    (cofre / "usuario1" / "notas").mkdir(parents=True, exist_ok=True)
    (cofre / "usuario1" / "notas" / "Corrida.md").symlink_to(fora)
    monkeypatch.setattr(
        avaliador, "_ignorar_na_copia", lambda diretorio, nomes: []
    )  # perdeu a corrida
    vistos: list[bool] = []

    def fabrica(caso: avaliador.Caso) -> Any:
        class Olha(Falso):
            def conversar(self, msgs: Any, ferramentas: Any, **kw: Any) -> Any:
                trabalho = next((tmp_path / "estado").glob("avaliacao-*")) / "cofre"
                copiado = trabalho / "usuario1" / "notas" / "Corrida.md"
                vistos.append(copiado.is_symlink())
                vistos.append(MARCADOR in json.dumps(msgs))
                return super().conversar(msgs, ferramentas, **kw)

        return Olha(
            [[chamada("ler_nota", {"caminho": "usuario1/notas/Corrida.md"})], [texto("ok")]]
        )

    caso = _caso_simples("A4", "oi")
    avaliar(
        cofre, [caso], tmp_path / "estado", provedor_do_caso=fabrica, nome_do_provedor="falso",
        modelo=MODELO, precos=PRECOS, tetos=Tetos(), agora=lambda: AGORA,
    )  # fmt: skip
    assert vistos[0] is True  # copiado como atalho (e os leitores o recusam)
    assert vistos[1] is False
    assert vistos[3] is False  # nem na segunda chamada, depois do `ler_nota`


def test_cofre_sintetico_nao_tem_atalhos(cofre_medio: Path) -> None:
    assert [p for p in cofre_medio.rglob("*") if p.is_symlink()] == []
