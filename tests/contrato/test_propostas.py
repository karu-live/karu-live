import pytest

from karu.nucleo.cofre import AUTORIA_IA, Cofre
from tests.contrato.ambientes import USUARIO1


def test_proposta_aprovacao_diario_e_desfazer_exato(nucleo: Cofre) -> None:
    nota = nucleo.cofre / "nota.md"
    original = "# Ação\r\n## IA\r\nantigo  ".encode()
    nota.write_bytes(original)
    pid = nucleo.propor("nota.md", original.replace(b"antigo", b"novo"), pediu_por=USUARIO1)
    assert nota.read_bytes() == original
    # Reabrir não perde proposta nem recibo.
    outro = Cofre(nucleo.cofre, nucleo.dados)
    rid = outro.aprovar(pid, aprovador=USUARIO1)
    assert nota.read_bytes() != original
    assert outro.recibos()[-1]["referencia"] == pid
    outro.desfazer(rid)
    assert nota.read_bytes() == original
    with pytest.raises(ValueError, match="utilizado"):
        outro.desfazer(rid)
    with pytest.raises(ValueError, match="utilizado"):
        outro.aprovar(pid, aprovador=USUARIO1)


def test_proposta_velha_recusada(nucleo: Cofre) -> None:
    nota = nucleo.cofre / "nota.md"
    nota.write_bytes(b"antes")
    pid = nucleo.propor("nota.md", b"depois", pediu_por=USUARIO1)
    nota.write_bytes(b"edicao humana")
    with pytest.raises(ValueError, match="desatualizada"):
        nucleo.aprovar(pid, aprovador=USUARIO1)
    assert nota.read_bytes() == b"edicao humana"


def test_desfazer_recusa_edicao_posterior(nucleo: Cofre) -> None:
    nota = nucleo.cofre / "nota.md"
    rid = nucleo.criar_nota("nota.md", "# Texto", ambiente=USUARIO1, origem="portal")
    nota.write_bytes(b"edicao humana")
    with pytest.raises(ValueError, match="modificado"):
        nucleo.desfazer(rid)
    assert nota.read_bytes() == b"edicao humana"


def test_aprovador_obrigatorio(nucleo: Cofre) -> None:
    (nucleo.cofre / "nota.md").write_bytes(b"antes")
    pid = nucleo.propor("nota.md", b"depois", pediu_por=USUARIO1)
    with pytest.raises(ValueError, match="explícita"):
        nucleo.aprovar(pid, aprovador="")
    assert (nucleo.cofre / "nota.md").read_bytes() == b"antes"


def test_proposta_de_criacao_nao_cria_pastas_e_desfaz_removendo_nota(nucleo: Cofre) -> None:
    conteudo = nucleo._nota("# Síntese", ambiente=USUARIO1, origem="portal")
    pid = nucleo.propor(f"{USUARIO1}/notas/nova.md", conteudo, pediu_por=USUARIO1)
    assert not (nucleo.cofre / USUARIO1).exists()
    rid = nucleo.aprovar(pid, aprovador=USUARIO1)
    assert (nucleo.cofre / f"{USUARIO1}/notas/nova.md").read_bytes() == conteudo
    nucleo.desfazer(rid)
    assert not (nucleo.cofre / f"{USUARIO1}/notas/nova.md").exists()


@pytest.mark.parametrize("via", ["direta", "proposta"])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
def test_r1_cria_e_desfaz_nota_com_secao_humana_vazia(nucleo: Cofre, via: str, quebra: str) -> None:
    corpo = ("# Nota\n## Nas minhas palavras\n \t\n## Complemento da IA\nSíntese\n").replace(
        "\n", quebra
    )
    if via == "direta":
        rid = nucleo.criar_nota("nota.md", corpo, ambiente=USUARIO1, origem="portal")
    else:
        conteudo = nucleo._nota(corpo, ambiente=USUARIO1, origem="portal")
        pid = nucleo.propor("nota.md", conteudo, pediu_por=USUARIO1)
        assert not (nucleo.cofre / "nota.md").exists()
        rid = nucleo.aprovar(pid, aprovador=USUARIO1)
    nota = nucleo.cofre / "nota.md"
    assert nota.read_bytes().endswith(corpo.encode())
    Cofre(nucleo.cofre, nucleo.dados).desfazer(rid)
    assert not nota.exists()
    assert nucleo.recibos()[-1]["hash_depois"] is None


@pytest.mark.parametrize("via", ["direta", "proposta", "aprovacao"])
def test_r1_nao_inventa_conteudo_humano_na_criacao(nucleo: Cofre, via: str) -> None:
    corpo = "## Nas minhas palavras\nVoz inventada\n## Complemento da IA\nSíntese\n"
    conteudo = nucleo._nota(corpo, ambiente=USUARIO1, origem="portal")

    def executar() -> None:
        if via == "direta":
            nucleo.criar_nota("nota.md", corpo, ambiente=USUARIO1, origem="portal")
        elif via == "proposta":
            nucleo.propor("nota.md", conteudo, pediu_por=USUARIO1)
        else:
            evento = nucleo._evento(
                "proposta", "nota.md", None, conteudo, AUTORIA_IA, pediu_por=USUARIO1
            )
            nucleo._registrar(evento)
            nucleo.aprovar(evento["id"], aprovador=USUARIO1)

    with pytest.raises(ValueError, match="Nas minhas palavras"):
        executar()
    assert not (nucleo.cofre / "nota.md").exists()


def test_r1_atualizacao_nao_pode_criar_secao_humana(nucleo: Cofre) -> None:
    nota = nucleo.cofre / "nota.md"
    nota.write_bytes(b"## IA\ntexto\n")
    with pytest.raises(ValueError, match="Nas minhas palavras"):
        nucleo.propor("nota.md", b"## Nas minhas palavras\n\n## IA\ntexto\n", pediu_por=USUARIO1)
    assert nota.read_bytes() == b"## IA\ntexto\n"
