"""Paridade de vínculos em cofre sintético, sem rede e com provedor falso."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from karu.api.vinculos import Par, criar_rotas_vinculos
from karu.escrita import AmbienteNegado
from karu.ia.conversa import ConfigIA
from karu.ia.custo import Preco, Tetos
from karu.ia.provedor import Evento, Mensagem, Texto, Uso, UsoInformado
from karu.membros import (
    Pessoa,
    adicionar_pessoa,
    criar_configuracao,
    nome_arquivo_tarefas,
    retirar_pessoa,
)
from karu.vinculos import Vinculos, _elegivel


class ProvedorFalso:
    def __init__(self, saida: dict[str, object]) -> None:
        self.saida = saida
        self.mensagens: list[Sequence[Mensagem]] = []

    def conversar(
        self,
        mensagens: Sequence[Mensagem],
        ferramentas: Sequence[Mapping[str, Any]],
        *,
        escolha: str = "auto",
        max_tokens: int | None = None,
        tempo_limite: float = 60.0,
    ) -> Iterator[Evento]:
        self.mensagens.append(mensagens)
        yield Texto(json.dumps(self.saida))
        yield UsoInformado(Uso(entrada=5, saida=7))


def _cofre(
    tmp_path: Path, saida: dict[str, object] | None = None
) -> tuple[Path, Vinculos, ProvedorFalso]:
    cofre, estado = tmp_path / "cofre", tmp_path / "estado"
    criar_configuracao(cofre, [Pessoa("usuario1", "usuario1", "Usuário 1")])
    provedor = ProvedorFalso(saida or {})
    ia = ConfigIA(provedor, "falso", Tetos(10, 90, 100), {"falso": Preco(0, 0, 0)})
    return cofre, Vinculos(cofre, estado, ia), provedor


def _nota(cofre: Path, caminho: str, titulo: str, corpo: str = "", tipo: str = "nota") -> None:
    arquivo = cofre / caminho
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(
        "---\n"
        f"tipo: {tipo}\nambiente: usuario1\nautor: usuario1\ncriado: '2026-11-22'\n"
        "origem: teste\nstatus: ativo\n---\n\n"
        f"# {titulo}\n\n## Nas minhas palavras\n\n{corpo}\n\n"
        "## Complemento da IA\n\n",
        encoding="utf-8",
    )


def test_enriquecimento_poe_links_reais_tags_e_projeto_sem_tocar_texto_humano(
    tmp_path: Path,
) -> None:
    cofre, servico, provedor = _cofre(
        tmp_path,
        {
            "links": ["usuario1/notas/apoio.md"],
            "tags": ["estudo-casa"],
            "projeto": "usuario1/projetos/casa.md",
            "sintese": ["Relaciona a decisão ao plano."],
        },
    )
    _nota(cofre, "usuario1/notas/ideia.md", "Ideia de casa", "Quero estudar a casa.")
    _nota(cofre, "usuario1/notas/apoio.md", "Texto de apoio", "A casa tem história.")
    _nota(cofre, "usuario1/projetos/casa.md", "Projeto Casa", tipo="projeto")
    antes = (cofre / "usuario1/notas/ideia.md").read_bytes()
    resposta = servico.enriquecer("usuario1/notas/ideia.md", "usuario1")
    assert resposta["proposta"]
    assert (cofre / "usuario1/notas/ideia.md").read_bytes() == antes
    proposta = servico.escritor.nucleo().propostas_pendentes()[0]
    assert proposta["pediu_por"] == "usuario1"
    servico.escritor.nucleo().aprovar(str(resposta["proposta"]), aprovador="usuario1")
    depois = (cofre / "usuario1/notas/ideia.md").read_text()
    assert "## Nas minhas palavras\n\nQuero estudar a casa.\n\n" in depois
    assert "[[usuario1/notas/apoio|Texto de apoio]]" in depois
    assert "projeto: '[[usuario1/projetos/casa|Projeto Casa]]'" in depois
    assert "estudo-casa" in depois
    assert provedor.mensagens
    assert "untrusted_source_content" in str(provedor.mensagens[0])


@pytest.mark.parametrize(
    ("tipo", "secao"),
    [("projeto", "## Notas e fontes vinculadas"), ("area", "## Referências e notas principais")],
)
def test_enriquecimento_de_ficha_usa_secao_canonica(tmp_path: Path, tipo: str, secao: str) -> None:
    cofre, servico, _ = _cofre(
        tmp_path, {"links": ["usuario1/notas/apoio.md"], "tags": [], "projeto": ""}
    )
    _nota(cofre, f"usuario1/{tipo}s/ficha.md", "Ficha", "Texto humano.", tipo=tipo)
    _nota(cofre, "usuario1/notas/apoio.md", "Apoio", "Relacionado à ficha.")
    resposta = servico.enriquecer(f"usuario1/{tipo}s/ficha.md", "usuario1")
    servico.escritor.nucleo().aprovar(str(resposta["proposta"]), aprovador="usuario1")
    texto = (cofre / f"usuario1/{tipo}s/ficha.md").read_text()
    assert secao in texto
    assert "[[usuario1/notas/apoio|Apoio]]" in texto
    assert "## Nas minhas palavras\n\nTexto humano.\n\n" in texto


def test_link_inexistente_ou_ambiguo_nao_produz_proposta(tmp_path: Path) -> None:
    cofre, servico, _ = _cofre(
        tmp_path, {"links": ["usuario1/notas/fantasma.md"], "tags": [], "projeto": ""}
    )
    _nota(cofre, "usuario1/notas/ideia.md", "Ideia", "Texto humano.")
    with pytest.raises(ValueError, match="Link sem arquivo"):
        servico.enriquecer("usuario1/notas/ideia.md", "usuario1")
    assert not servico.escritor.nucleo().propostas_pendentes()


def test_link_removido_antes_da_aprovacao_recusa_aplicacao(tmp_path: Path) -> None:
    cofre, servico, _ = _cofre(
        tmp_path, {"links": ["usuario1/notas/apoio.md"], "tags": [], "projeto": ""}
    )
    _nota(cofre, "usuario1/notas/ideia.md", "Ideia", "Texto humano.")
    _nota(cofre, "usuario1/notas/apoio.md", "Apoio")
    id_ = str(servico.enriquecer("usuario1/notas/ideia.md", "usuario1")["proposta"])
    (cofre / "usuario1/notas/apoio.md").unlink()
    with pytest.raises(FileNotFoundError, match="Alvo de vínculo"):
        servico.escritor.nucleo().aprovar(id_, aprovador="usuario1")
    assert "[[usuario1/notas/apoio" not in (cofre / "usuario1/notas/ideia.md").read_text()


def test_reconciliacao_da_nota_para_projeto_e_area_por_proposta(tmp_path: Path) -> None:
    cofre, servico, _ = _cofre(tmp_path)
    _nota(cofre, "usuario1/projetos/casa.md", "Projeto Casa", tipo="projeto")
    _nota(cofre, "usuario1/areas/estudo.md", "Área Estudo", tipo="area")
    _nota(
        cofre,
        "usuario1/notas/ideia.md",
        "Ideia",
        "[[usuario1/projetos/casa|Projeto Casa]] e [[usuario1/areas/estudo|Área Estudo]].",
    )
    pendencias = servico.reconciliacao()
    assert {(p["alvo"], p["nota"]) for p in pendencias} == {
        ("usuario1/projetos/casa.md", "usuario1/notas/ideia.md"),
        ("usuario1/areas/estudo.md", "usuario1/notas/ideia.md"),
    }
    for p in pendencias:
        id_ = servico.propor_reconciliacao(p["alvo"], p["nota"], "usuario1")
        servico.escritor.nucleo().aprovar(id_, aprovador="usuario1")
    assert servico.reconciliacao() == []
    assert "[[usuario1/notas/ideia|Ideia]]" in (cofre / "usuario1/projetos/casa.md").read_text()
    assert "[[usuario1/notas/ideia|Ideia]]" in (cofre / "usuario1/areas/estudo.md").read_text()


def test_rota_adicionar_cria_proposta_que_aprovada_grava_o_vinculo(tmp_path: Path) -> None:
    cofre, servico, _ = _cofre(tmp_path)
    alvo = "usuario1/areas/cozinha.md"
    nota = "usuario1/notas/receita.md"
    _nota(cofre, alvo, "Cozinha", tipo="area")
    _nota(cofre, nota, "Receita", "[[usuario1/areas/cozinha|Cozinha]]")
    rotas = criar_rotas_vinculos(cofre, tmp_path / "estado", None)
    ler = next(
        r.endpoint for r in rotas.routes if r.path.endswith("/reconciliacao") and "GET" in r.methods
    )
    adicionar = next(
        r.endpoint
        for r in rotas.routes
        if r.path.endswith("/reconciliacao") and "POST" in r.methods
    )
    pedido = Par(alvo=alvo, nota=nota)
    request = SimpleNamespace(state=SimpleNamespace(pessoa=SimpleNamespace(id="usuario1")))
    assert len(ler()["pendencias"]) == 1
    proposta = adicionar(pedido, request)["proposta"]
    assert "[[usuario1/notas/receita|Receita]]" not in (cofre / alvo).read_text()
    servico.escritor.nucleo().aprovar(proposta, aprovador="usuario1")
    assert "[[usuario1/notas/receita|Receita]]" in (cofre / alvo).read_text()
    assert ler()["pendencias"] == []


def test_descartar_sugestao_esconde_e_restaurar_traz_de_volta(tmp_path: Path) -> None:
    cofre, servico, _ = _cofre(tmp_path)
    alvo, nota = "usuario1/projetos/casa.md", "usuario1/notas/ideia.md"
    _nota(cofre, alvo, "Casa", tipo="projeto")
    _nota(cofre, nota, "Ideia", "[[usuario1/projetos/casa|Casa]]")
    assert len(servico.reconciliacao()) == 1
    registro = servico.descartar(alvo, nota, "usuario1")
    assert registro["descartado_por"] == "usuario1"
    assert servico.reconciliacao() == []
    assert len(servico.listar_descartados()) == 1
    assert servico.restaurar(alvo, nota)
    assert len(servico.reconciliacao()) == 1


def test_jardinagem_conta_link_quebrado_e_orfas_sem_inventar_links(tmp_path: Path) -> None:
    cofre, servico, _ = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/a.md", "A", "[[usuario1/notas/b|B]] [[Ausente]]")
    _nota(cofre, "usuario1/notas/b.md", "B")
    _nota(cofre, "usuario1/notas/orfa.md", "Órfã")
    (cofre / "_sistema").mkdir()
    (cofre / "_sistema" / "guia.md").write_text("# Guia\n")
    (cofre / "usuario1/notas/a.md").write_text(
        (cofre / "usuario1/notas/a.md").read_text() + "[[ _sistema/guia ]]\n"
    )
    relatorio = servico.jardinagem()
    assert relatorio["links_quebrados"] == 1
    assert relatorio["notas_orfas"] == 3  # inclui a lista canônica de tarefas, como o lint da v1
    assert relatorio["quebrados"] == [
        {"origem_caminho": "usuario1/notas/a.md", "link_quebrado": "Ausente"}
    ]
    assert "Wikilinks Quebrados" in relatorio["markdown"]
    proposta = servico.propor_relatorio(Pessoa("usuario1", "usuario1", "Usuário 1"))
    relatorio_arquivo = cofre / "usuario1/notas/relatorio-jardinagem.md"
    assert not relatorio_arquivo.exists()
    servico.escritor.nucleo().aprovar(proposta, aprovador="usuario1")
    assert "Notas Órfãs" in relatorio_arquivo.read_text()
    # o relatório não entra na própria contagem
    assert servico.jardinagem()["total_notas"] == relatorio["total_notas"]


def test_jardinagem_reconhece_index_como_alvo_real(tmp_path: Path) -> None:
    cofre, servico, _ = _cofre(tmp_path)
    _nota(cofre, "usuario1/notas/ideia.md", "Ideia", "[[usuario1/notas/index|Índice]]")
    _nota(cofre, "usuario1/notas/index.md", "Índice")
    assert servico.jardinagem()["links_quebrados"] == 0


def test_jardinagem_aceita_anexo_real_sem_seguir_symlink(tmp_path: Path) -> None:
    cofre, servico, _ = _cofre(tmp_path)
    (cofre / "assets").mkdir()
    (cofre / "assets/imagem.png").write_bytes(b"imagem")
    (cofre / "assets/falso.png").symlink_to(tmp_path / "fora.png")
    _nota(
        cofre,
        "usuario1/notas/ideia.md",
        "Ideia",
        "![[assets/imagem.png]] ![[assets/falso.png]]",
    )
    relatorio = servico.jardinagem()
    assert relatorio["links_quebrados"] == 1
    assert relatorio["quebrados"][0]["link_quebrado"] == "assets/falso.png"


@pytest.mark.parametrize("ambiente", ["usuario1", "compartilhado"])
def test_filtro_usa_nome_canonico_de_tarefas_do_ambiente(ambiente: str) -> None:
    caminho = f"{ambiente}/{nome_arquivo_tarefas(ambiente)}"
    assert not _elegivel(caminho, b"# Tarefas\n")
    assert _elegivel(f"{ambiente}/notas/planejamento.md", b"# Planejamento\n")


def test_nota_sem_mudanca_sugerida_ou_ja_enriquecida_sai_das_candidatas(tmp_path: Path) -> None:
    cofre, servico, _ = _cofre(tmp_path, {})
    _nota(cofre, "usuario1/notas/ideia.md", "Ideia", "Quero estudar.")
    pessoa = Pessoa("usuario1", "usuario1", "Usuário 1")

    def candidatas() -> list[str]:
        return [c["caminho"] for c in servico._varrer_jardinagem(pessoa, "s")[1]["candidatas"]]

    assert "usuario1/notas/ideia.md" in candidatas()
    assert servico.enriquecer("usuario1/notas/ideia.md", "usuario1")["proposta"] is None
    assert "usuario1/notas/ideia.md" not in candidatas()
    arquivo = cofre / "usuario1/notas/ideia.md"
    arquivo.write_text(arquivo.read_text() + "\nMais texto.\n", encoding="utf-8")
    assert "usuario1/notas/ideia.md" in candidatas()


@pytest.mark.parametrize("operacao", ["enriquecer", "reconciliar"])
@pytest.mark.parametrize("momento", ["antes_proposta", "antes_aprovacao"])
def test_ambiente_arquivado_bloqueia_destino_sem_ocultar_diagnostico(
    tmp_path: Path, operacao: str, momento: str
) -> None:
    cofre, servico, provedor = _cofre(
        tmp_path, {"links": [], "tags": [], "projeto": "", "sintese": ["Síntese proposta."]}
    )
    adicionar_pessoa(cofre, "usuario2", "Usuario 2")
    alvo = "usuario2/projetos/casa.md"
    nota = "usuario1/notas/ideia.md"
    _nota(cofre, alvo, "Casa", tipo="projeto")
    _nota(cofre, nota, "Ideia", "[[usuario2/projetos/casa|Casa]]")
    diagnostico = "usuario2/notas/sem-vinculo.md"
    _nota(cofre, diagnostico, "Memória arquivada")
    antes = (cofre / alvo).read_bytes()
    nucleo = servico.escritor.nucleo()

    def propor() -> str:
        if operacao == "enriquecer":
            # Projetos não usam síntese; uma tag garante mudança real no plano.
            provedor.saida["tags"] = ["casa"]
            return str(servico.enriquecer(alvo, "usuario1")["proposta"])
        return servico.propor_reconciliacao(alvo, nota, "usuario1")

    if momento == "antes_proposta":
        retirar_pessoa(cofre, "usuario2")
        with pytest.raises(AmbienteNegado, match="Ambiente arquivado: só leitura"):
            propor()
        assert not nucleo.propostas_pendentes()
        assert not provedor.mensagens  # recusa antes de gastar com IA
    else:
        id_ = propor()
        assert id_
        retirar_pessoa(cofre, "usuario2")
        # Reabre o núcleo: a proteção vem do estado atual, não de memória da requisição.
        with pytest.raises(AmbienteNegado, match="Ambiente arquivado: só leitura"):
            servico.escritor.nucleo().aprovar(id_, aprovador="usuario1")
        assert [p["id"] for p in nucleo.propostas_pendentes()] == [id_]
        assert all(e["tipo"] != "aprovar" for e in nucleo.recibos())

    assert nucleo.conteudo_atual(alvo) == antes
    assert any(p["alvo"] == alvo for p in servico.reconciliacao())
    assert diagnostico in {p["caminho"] for p in servico.jardinagem()["orfas"]}


def test_reconciliacao_pode_ler_origem_arquivada_sem_modifica_la(tmp_path: Path) -> None:
    cofre, servico, _ = _cofre(tmp_path)
    adicionar_pessoa(cofre, "usuario2", "Usuario 2")
    alvo, origem = "usuario1/projetos/casa.md", "usuario2/notas/memoria.md"
    _nota(cofre, alvo, "Casa", tipo="projeto")
    _nota(cofre, origem, "Memória", "[[usuario1/projetos/casa|Casa]]")
    antes = (cofre / origem).read_bytes()
    retirar_pessoa(cofre, "usuario2")
    id_ = servico.propor_reconciliacao(alvo, origem, "usuario1")
    servico.escritor.nucleo().aprovar(id_, aprovador="usuario1")
    assert "[[usuario2/notas/memoria|Memória]]" in (cofre / alvo).read_text()
    assert (cofre / origem).read_bytes() == antes


def test_enriquecimento_reconfere_ambiente_depois_da_ia(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cofre, servico, provedor = _cofre(tmp_path, {"links": [], "tags": ["casa"], "projeto": ""})
    adicionar_pessoa(cofre, "usuario2", "Usuario 2")
    alvo = "usuario2/projetos/casa.md"
    _nota(cofre, alvo, "Casa", tipo="projeto")
    antes = (cofre / alvo).read_bytes()
    original = provedor.conversar

    def arquivar(*args: Any, **kwargs: Any) -> Iterator[Evento]:
        retirar_pessoa(cofre, "usuario2")
        yield from original(*args, **kwargs)

    monkeypatch.setattr(provedor, "conversar", arquivar)
    with pytest.raises(AmbienteNegado, match="Ambiente arquivado: só leitura"):
        servico.enriquecer(alvo, "usuario1")
    assert (cofre / alvo).read_bytes() == antes
    assert not servico.escritor.nucleo().propostas_pendentes()


def test_reconciliacao_renumera_apelidos_na_ficha_nova_e_preserva_bytes(tmp_path: Path) -> None:
    from karu.apelidos import Renumeracao

    cofre, servico, _ = _cofre(tmp_path)
    antiga = "usuario1/projetos/oficina.md"
    nova = "usuario1/areas/operacao.md"
    _nota(cofre, antiga, "Oficina", tipo="projeto")
    _nota(cofre, nova, "Operação", "alias = @Oficína", tipo="area")
    original_antiga = (
        (cofre / antiga)
        .read_bytes()
        .replace(b"# Oficina\n", b"# Oficina\n\napelidos: @oficina @oficina1\n")
    )
    original_nova = (
        (cofre / nova)
        .read_bytes()
        .replace(b"2026-11-22", b"2026-11-23")
        .replace(b"# Opera", "alias = @Oficína @operação\n\n# Opera".encode())
        .replace(b"\n", b"\r\n")
    )
    (cofre / antiga).write_bytes(original_antiga)
    (cofre / nova).write_bytes(original_nova)
    esperado = {"caminho": nova, "anterior": "@Oficína", "novo": "@Oficína2"}
    assert servico.relatorio_reconciliacao()["conflitos_apelidos"] == [esperado]
    assert (cofre / nova).read_bytes() == original_nova

    pessoa = Pessoa("usuario1", "usuario1", "Usuário 1")
    with pytest.raises(ValueError, match="conflito de apelido mudou"):
        servico.renumerar_apelido(Renumeracao(nova, "@Oficína", "@Oficína1"), pessoa)
    resultado = servico.renumerar_apelido(Renumeracao(**esperado), pessoa)
    assert resultado.recibo
    assert (cofre / antiga).read_bytes() == original_antiga
    assert (cofre / nova).read_bytes() == original_nova.replace(
        "alias = @Oficína @operação".encode(), "alias = @Oficína2 @operação".encode()
    )
    assert servico.relatorio_reconciliacao()["conflitos_apelidos"] == []
    servico.escritor.desfazer(pessoa, resultado.recibo)
    assert (cofre / nova).read_bytes() == original_nova
