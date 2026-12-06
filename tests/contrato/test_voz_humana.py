import pytest

from karu.nucleo.bloco_humano import extrair_bloco_humano, inalterado
from karu.nucleo.cofre import AUTORIA_IA, Cofre, Modo
from tests.contrato.ambientes import USUARIO1


@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
@pytest.mark.parametrize("voz", ["", "Ação, café.  ", "### Detalhe\n```md\n## Falso\nvoz\n```\n"])
def test_voz_preservada_na_aprovacao_e_desfazer(nucleo: Cofre, quebra: str, voz: str) -> None:
    original = (
        ("## Nas minhas palavras\n" + voz + "\n## IA\nantigo\n").replace("\n", quebra).encode()
    )
    nota = nucleo.cofre / "nota.md"
    nota.write_bytes(original)
    novo = original.replace(b"antigo", b"novo")
    pid = nucleo.propor("nota.md", novo, pediu_por=USUARIO1)
    rid = nucleo.aprovar(pid, aprovador=USUARIO1)
    assert extrair_bloco_humano(nota.read_bytes()) == extrair_bloco_humano(original)
    nucleo.desfazer(rid)
    assert nota.read_bytes() == original


@pytest.mark.parametrize(
    ("original", "novo"),
    [
        (b"## Nas minhas palavras\r\nvoz  ", b"## Nas minhas palavras\nvoz"),
        (b"## Nas minhas palavras\n", b""),
        (b"## IA\n", b"## Nas minhas palavras\nvoz"),
        (b"## Nas minhas palavras\n```\n## Falso\nvoz\n```", b"## IA\n"),
    ],
)
def test_recusa_alteracao_de_bytes(nucleo: Cofre, original: bytes, novo: bytes) -> None:
    nota = nucleo.cofre / "nota.md"
    nota.write_bytes(original)
    with pytest.raises(ValueError, match="Nas minhas palavras"):
        nucleo.propor("nota.md", novo, pediu_por=USUARIO1)
    assert nota.read_bytes() == original


def test_secao_ausente_e_cabecalho_em_codigo() -> None:
    falso = b"```md\n## Nas minhas palavras\nfalso\n```\n"
    assert extrair_bloco_humano(falso) is None
    assert inalterado(falso, b"## IA\ntexto")


def test_revalida_protecao_ao_aplicar(nucleo: Cofre) -> None:
    # O guardião de escrita também precisa validar, mesmo após a proposta.
    nota = nucleo.cofre / "nota.md"
    nota.write_bytes(b"## Nas minhas palavras\nvoz")
    with pytest.raises(ValueError, match="Nas minhas palavras"):
        nucleo._aplicar({}, nota.read_bytes(), b"adulterado", Modo.IA)


@pytest.mark.parametrize("quebra", [b"\n", b"\r\n"])
@pytest.mark.parametrize("via", ["proposta", "aprovacao"])
def test_r1_recusa_secoes_humanas_duplicadas(nucleo: Cofre, quebra: bytes, via: str) -> None:
    original = b"## Nas minhas palavras\nprimeira\n## IA\nx\n"
    original += b"## Nas minhas palavras\nsegunda\n## IA\nfim\n"
    original = original.replace(b"\n", quebra)
    nota = nucleo.cofre / "nota.md"
    nota.write_bytes(original)
    novo = original.replace(b"segunda", b"adulterada")
    if via == "proposta":
        with pytest.raises(ValueError, match="Nas minhas palavras duplicada"):
            nucleo.propor("nota.md", novo, pediu_por=USUARIO1)
    else:
        # Evento persistido sem passar por propor: a publicação precisa revalidá-lo.
        evento = nucleo._evento(
            "proposta", "nota.md", original, novo, AUTORIA_IA, pediu_por=USUARIO1
        )
        nucleo._registrar(evento)
        with pytest.raises(ValueError, match="Nas minhas palavras duplicada"):
            nucleo.aprovar(evento["id"], aprovador=USUARIO1)
    assert nota.read_bytes() == original
    assert all(e["tipo"] == "proposta" for e in nucleo.recibos())


@pytest.mark.parametrize("quebra", [b"\n", b"\r\n"])
@pytest.mark.parametrize("cerca", [b"```md", b"~~~~"])
def test_r1_cabecalhos_humanos_dentro_de_codigo_nao_sao_duplicatas(
    nucleo: Cofre, quebra: bytes, cerca: bytes
) -> None:
    fim = b"```" if cerca.startswith(b"`") else b"~~~~"
    original = (
        cerca + b"\n## Nas minhas palavras\nfalso1\n" + fim + b"\n"
        b"## Nas minhas palavras\nvoz\n" + cerca + b"\n"
        b"## Nas minhas palavras\nfalso2\n" + fim + b"\n## IA\nantigo\n"
    ).replace(b"\n", quebra)
    nota = nucleo.cofre / "nota.md"
    nota.write_bytes(original)
    novo = original.replace(b"antigo", b"novo")
    pid = nucleo.propor("nota.md", novo, pediu_por=USUARIO1)
    nucleo.aprovar(pid, aprovador=USUARIO1)
    assert nota.read_bytes() == novo
    assert extrair_bloco_humano(novo) == extrair_bloco_humano(original)
