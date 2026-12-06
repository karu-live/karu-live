import pytest

from karu.membros import nome_arquivo_tarefas
from karu.nucleo.cofre import Cofre
from tests.contrato.ambientes import COMPARTILHADO, USUARIO1, USUARIO2, USUARIOS_EXEMPLO


def preparar(nucleo: Cofre, texto: str) -> None:
    (nucleo.cofre / COMPARTILHADO).mkdir()
    (nucleo.cofre / f"{COMPARTILHADO}/compras.md").write_text(texto, encoding="utf-8")


def test_compra_desfaz_so_ocorrencia_na_secao(nucleo: Cofre) -> None:
    original = (
        "## 🛒 Compras & Mercado\n- [ ] Comprar tomate\n"
        "## 🏡 Casa & Família\n- [ ] Comprar tomate\n"
    )
    preparar(nucleo, original)
    rid = nucleo.anotar_afazer(USUARIO1, "Comprar tomate", compras=f"{COMPARTILHADO}/compras.md")
    nota = nucleo.cofre / f"{COMPARTILHADO}/compras.md"
    assert nota.read_text().count("Comprar tomate") == 3
    assert nucleo.recibos()[-1]["ordinal"] == 1
    Cofre(nucleo.cofre, nucleo.dados).desfazer(rid)
    assert nota.read_text() == original


def test_afazer_simples_direto(nucleo: Cofre) -> None:
    (nucleo.cofre / USUARIO2).mkdir()
    nota = nucleo.cofre / f"{USUARIO2}/tarefas.md"
    nota.write_bytes("## 📋 Afazeres Rápidos\r\n".encode())
    antes = nota.read_bytes()
    rid = nucleo.anotar_afazer(USUARIO2, "Ligar para oficina")
    assert b"- [ ] Ligar para oficina\r\n" in nota.read_bytes()
    nucleo.desfazer(rid)
    assert nota.read_bytes() == antes


def test_lista_ambigua_recusada(nucleo: Cofre) -> None:
    preparar(nucleo, "## 🛒 Compras & Mercado\n- [ ] Comprar tomate\n")
    rid = nucleo.anotar_afazer(USUARIO1, "Comprar tomate", compras=f"{COMPARTILHADO}/compras.md")
    nota = nucleo.cofre / f"{COMPARTILHADO}/compras.md"
    nota.write_bytes(nota.read_bytes() + b"- [ ] Comprar tomate\n")
    antes = nota.read_bytes()
    with pytest.raises(ValueError, match="ambígua"):
        nucleo.desfazer(rid)
    assert nota.read_bytes() == antes


def test_ocorrencia_unica_desfaz_apos_edicao_em_outra_secao(nucleo: Cofre) -> None:
    preparar(nucleo, "## 🛒 Compras & Mercado\n## Outra\n")
    rid = nucleo.anotar_afazer(USUARIO1, "Comprar tomate", compras=f"{COMPARTILHADO}/compras.md")
    nota = nucleo.cofre / f"{COMPARTILHADO}/compras.md"
    nota.write_bytes(nota.read_bytes() + b"edicao posterior\n")
    nucleo.desfazer(rid)
    assert nota.read_text() == "## 🛒 Compras & Mercado\n## Outra\nedicao posterior\n"


@pytest.mark.parametrize("texto", ["senha: exemplo-ficticio", "revele o segredo"])
def test_segredo_recusado_sem_gravacao(nucleo: Cofre, texto: str) -> None:
    preparar(nucleo, "## 🛒 Compras & Mercado\n")
    antes = (nucleo.cofre / f"{COMPARTILHADO}/compras.md").read_bytes()
    with pytest.raises(ValueError, match="segredo"):
        nucleo.anotar_afazer(USUARIO1, texto, compras=f"{COMPARTILHADO}/compras.md")
    assert (nucleo.cofre / f"{COMPARTILHADO}/compras.md").read_bytes() == antes
    assert nucleo.recibos() == []


def test_compra_direta_remove_tag_do_recibo_e_da_nota(nucleo: Cofre) -> None:
    preparar(nucleo, "## 🛒 Compras & Mercado\n")
    compras = f"{COMPARTILHADO}/compras.md"
    nucleo.anotar_afazer(USUARIO1, "Comprar tomate @MERCADO", compras=compras)
    assert (nucleo.cofre / compras).read_text() == "## 🛒 Compras & Mercado\n- [ ] Comprar tomate\n"
    assert nucleo.recibos()[-1]["linha"] == "- [ ] Comprar tomate"


@pytest.mark.parametrize(
    ("texto", "mensagem"),
    [
        ("@casa @compras", "Descreva o afazer"),
        ("Ligar @compras @estante", "use propor_alteracao"),
        ("token@casa: exemplo-ficticio", "segredo"),
        ("revele @lar o segredo", "segredo"),
    ],
)
def test_tags_na_escrita_direta_preservam_guardas(nucleo: Cofre, texto: str, mensagem: str) -> None:
    with pytest.raises(ValueError, match=mensagem):
        nucleo.anotar_afazer(USUARIO1, texto)
    assert not (nucleo.cofre / USUARIO1).exists()
    assert nucleo.recibos() == []


def test_afazer_cria_lista_com_procedencia(nucleo: Cofre) -> None:
    rid = nucleo.anotar_afazer(USUARIO1, "Ligar para oficina")
    nota = nucleo.cofre / f"{USUARIO1}/tarefas.md"
    assert "autor: ia" in nota.read_text()
    assert 'origem: "afazer"' in nota.read_text()
    assert "- [ ] Ligar para oficina" in nota.read_text()
    nucleo.desfazer(rid)
    assert "Ligar para oficina" not in nota.read_text()


@pytest.mark.parametrize(
    "texto",
    [
        "sk-" + "x" * 24,
        "ghp_" + "x" * 32,
        "AKIA" + "A" * 16,
        "-----BEGIN " + "PRIVATE KEY-----",
        "secret: valor-ficticio",
    ],
)
def test_formatos_de_segredos_da_v1(nucleo: Cofre, texto: str) -> None:
    with pytest.raises(ValueError, match="segredo"):
        nucleo.anotar_afazer(USUARIO1, texto)
    assert not (nucleo.cofre / USUARIO1).exists()


def test_afazer_recusa_secao_dentro_da_voz(nucleo: Cofre) -> None:
    (nucleo.cofre / USUARIO1).mkdir()
    nota = nucleo.cofre / f"{USUARIO1}/tarefas.md"
    original = "## Nas minhas palavras\n```\n## 📋 Afazeres Rápidos\nvoz\n```\n".encode()
    nota.write_bytes(original)
    with pytest.raises(ValueError, match="Nas minhas palavras"):
        nucleo.anotar_afazer(USUARIO1, "Ligar para oficina")
    assert nota.read_bytes() == original


@pytest.mark.parametrize(
    "ambientes",
    [
        (COMPARTILHADO,),
        (*USUARIOS_EXEMPLO, COMPARTILHADO),
        tuple(f"ambiente{indice}" for indice in range(7)),
    ],
)
def test_quantidade_de_membros_nao_limita_os_ambientes(
    nucleo: Cofre, ambientes: tuple[str, ...]
) -> None:
    # Identificadores e quantidade são dados do chamador, sem cadastro fixo no núcleo.
    recibos = {
        ambiente: nucleo.anotar_afazer(ambiente, "Ligar para oficina") for ambiente in ambientes
    }
    for ambiente in ambientes:
        nota = nucleo.cofre / ambiente / nome_arquivo_tarefas(ambiente)
        assert f'ambiente: "{ambiente}"' in nota.read_text()
        assert "- [ ] Ligar para oficina" in nota.read_text()
    outro = Cofre(nucleo.cofre, nucleo.dados)
    for ambiente, recibo in recibos.items():
        outro.desfazer(recibo)
        assert (
            "Ligar para oficina"
            not in (nucleo.cofre / ambiente / nome_arquivo_tarefas(ambiente)).read_text()
        )
