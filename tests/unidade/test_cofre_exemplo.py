"""Contrato do cofre, validado na fixture versionada e em cofres gerados com 1 e 6 pessoas.

Os ambientes saem das pastas: não há lista nem quantidade fixa de pessoas. Só o tamanho da fixture
versionada tem limite (`test_fixture_versionada_tem_tamanho_de_amostra`), e ele não vale para os
cenários de cardinalidade livre.
"""

import re
from pathlib import Path

import pytest

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "cofre-exemplo"
CAMPOS = ("tipo", "ambiente", "autor", "criado", "origem")
PASTAS_DA_RAIZ = {"inbox", "fontes"}  # não são ambientes (nem as que começam por "_" ou ".")
COMPARTILHADO = "compartilhado"


# ---------------------------------------------------------------- geração de cofres de teste


def _escrever_nota(
    raiz: Path, caminho: str, tipo: str, ambiente: str, titulo: str, links: list[str]
) -> None:
    arq = raiz / caminho
    arq.parent.mkdir(parents=True, exist_ok=True)
    vinculos = "\n".join(f"- [[{x}]]" for x in links)
    arq.write_text(
        f"---\ntipo: {tipo}\nambiente: {ambiente}\nautor: {ambiente}\n"
        "criado: 2026-01-01T10:00\norigem: obsidian\n---\n\n"
        f"# {titulo}\n\n## Nas minhas palavras\n\ntexto\n\n## Complemento da IA\n\n"
        f"texto\n\n### Vínculos no cofre\n{vinculos}\n",
        encoding="utf-8",
    )


def gerar_cofre(raiz: Path, pessoas: int) -> Path:
    """Cofre com `pessoas` ambientes individuais + compartilhado, com links entre ambientes."""
    nomes = [f"usuario{i}" for i in range(1, pessoas + 1)]
    for i, amb in enumerate(nomes):
        vizinho = nomes[(i + 1) % pessoas]
        alvo = f"Nota de {vizinho}" if vizinho != amb else "Combinados"
        _escrever_nota(raiz, f"{amb}/notas/Nota de {amb}.md", "nota", amb, f"Nota de {amb}", [alvo])
        _escrever_nota(
            raiz,
            f"{amb}/projetos/Projeto de {amb}.md",
            "projeto",
            amb,
            f"Projeto de {amb}",
            [f"Nota de {amb}"],
        )
        _escrever_nota(
            raiz, f"{amb}/areas/Area de {amb}.md", "area", amb, f"Area de {amb}", ["Combinados"]
        )
    _escrever_nota(
        raiz,
        "compartilhado/notas/Combinados.md",
        "nota",
        "compartilhado",
        "Combinados",
        [f"Nota de {nomes[0]}"],
    )
    _escrever_nota(
        raiz,
        "compartilhado/Lista de compras.md",
        "tarefas_avulsas",
        "compartilhado",
        "Lista de compras",
        [],
    )
    (raiz / "compartilhado" / "Lista de compras.md").write_text(
        (raiz / "compartilhado" / "Lista de compras.md").read_text(encoding="utf-8")
        + "\n- [ ] Café\n",
        encoding="utf-8",
    )
    _escrever_nota(raiz, "inbox/2026-01-01-1000-captura.md", "nota", nomes[0], "Captura", [])
    _escrever_nota(raiz, "fontes/Ficha.md", "fonte", "compartilhado", "Ficha", [])
    return raiz


@pytest.fixture(params=["fixture-versionada", "1-pessoa", "6-pessoas"])
def cofre(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    if request.param == "fixture-versionada":
        return FIXTURE
    return gerar_cofre(tmp_path / "cofre", 1 if request.param == "1-pessoa" else 6)


# ---------------------------------------------------------------- validações (todos os cofres)


def _ambientes(cofre: Path) -> set[str]:
    """Ambientes = pastas da raiz do cofre, menos inbox e fontes. Sem lista fixa."""
    return {
        p.name
        for p in cofre.iterdir()
        if p.is_dir() and p.name not in PASTAS_DA_RAIZ and not p.name.startswith(("_", "."))
    }


def _notas(cofre: Path) -> list[Path]:
    return sorted(p for p in cofre.rglob("*.md") if p.name != "README.md")


def _frontmatter(texto: str) -> dict[str, str]:
    m = re.match(r"---\n(.*?)\n---\n", texto, re.S)
    assert m, "sem frontmatter"
    campos: dict[str, str] = {}
    for linha in m.group(1).splitlines():
        if ":" in linha:
            chave, _, valor = linha.partition(":")
            campos[chave.strip()] = valor.strip()
    return campos


def _links(p: Path) -> list[str]:
    return [a.strip() for a in re.findall(r"\[\[([^\]|#]+)", p.read_text(encoding="utf-8"))]


def test_ha_o_compartilhado_e_ao_menos_um_ambiente_de_pessoa(cofre: Path) -> None:
    ambs = _ambientes(cofre)
    assert COMPARTILHADO in ambs
    assert ambs - {COMPARTILHADO}


def test_frontmatter_e_secoes_do_contrato(cofre: Path) -> None:
    ambs = _ambientes(cofre)
    for p in _notas(cofre):
        texto = p.read_text(encoding="utf-8")
        fm = _frontmatter(texto)
        for campo in CAMPOS:
            assert fm.get(campo), f"{p.name}: falta {campo}"
        assert "espaco" not in fm, f"{p.name}: o campo antigo 'espaco' foi substituído"
        assert fm["ambiente"] in ambs, p.name
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", fm["criado"]), p.name
        assert "## Nas minhas palavras" in texto, p.name
        assert "## Complemento da IA" in texto, p.name


def test_nota_numa_pasta_de_ambiente_declara_esse_ambiente(cofre: Path) -> None:
    ambs = _ambientes(cofre)
    for p in _notas(cofre):
        primeira = p.relative_to(cofre).parts[0]
        if primeira in ambs:
            assert _frontmatter(p.read_text(encoding="utf-8"))["ambiente"] == primeira, p.name


def test_wikilinks_apontam_para_notas_que_existem(cofre: Path) -> None:
    titulos = {p.stem for p in _notas(cofre)}
    for p in _notas(cofre):
        for alvo in _links(p):
            assert alvo in titulos, f"{p.name}: [[{alvo}]] não existe"


def test_ha_wikilink_cruzando_ambientes(cofre: Path) -> None:
    ambiente_de = {
        p.stem: _frontmatter(p.read_text(encoding="utf-8"))["ambiente"] for p in _notas(cofre)
    }
    assert any(
        ambiente_de[alvo] != ambiente_de[p.stem] for p in _notas(cofre) for alvo in _links(p)
    )


def test_tem_inbox_e_lista_de_compras(cofre: Path) -> None:
    assert list((cofre / "inbox").glob("*.md"))
    compras = (cofre / COMPARTILHADO / "Lista de compras.md").read_text(encoding="utf-8")
    assert "- [ ]" in compras


@pytest.mark.parametrize("pessoas", [1, 6])
def test_gerador_cria_a_cardinalidade_pedida(tmp_path: Path, pessoas: int) -> None:
    """Guarda o próprio gerador: sem isso, os cenários poderiam testar o mesmo cofre."""
    cofre = gerar_cofre(tmp_path / "c", pessoas)
    assert _ambientes(cofre) - {COMPARTILHADO} == {f"usuario{i}" for i in range(1, pessoas + 1)}


# ---------------------------------------------------------------- só a fixture versionada


def test_fixture_versionada_tem_tamanho_de_amostra() -> None:
    """Limite do TAMANHO da amostra versionada; não é regra do contrato nem do produto."""
    assert 10 <= len(_notas(FIXTURE)) <= 25


def test_fixture_versionada_tem_nota_projeto_e_area_por_pessoa() -> None:
    for amb in _ambientes(FIXTURE) - {COMPARTILHADO}:
        for sub in ("notas", "projetos", "areas"):
            assert list((FIXTURE / amb / sub).glob("*.md")), f"{amb} sem {sub}"
