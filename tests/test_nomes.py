import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pytest

from karu.api.cofre import _ler_nota
from karu.escrita import Escritor
from karu.membros import Pessoa, criar_configuracao
from karu.nomes import nome_do_titulo, wikilink


@pytest.mark.parametrize(
    "titulo",
    [
        "Café da Manhã",
        "Café #?% & + (verão)",
        "../../fora",
        "CON",
        "🦜" * 90,
        "日本語",
        "Cafe\u0301",
    ],
)
def test_nome_portavel(titulo: str) -> None:
    for pasta in (False, True):
        nome = nome_do_titulo(titulo, pasta=pasta)
        assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*(?:\.md)?", nome)
        assert len(nome.encode()) <= 100
        assert nome == nome_do_titulo(unicodedata.normalize("NFD", titulo), pasta=pasta)


def test_limite_numeracao_reserva_e_link() -> None:
    assert nome_do_titulo("Café da Manhã") == "cafe-da-manha.md"
    assert nome_do_titulo("Café", repeticao=1) == "cafe-2.md"
    assert len(nome_do_titulo("a" * 200, repeticao=9999)) == 100
    assert (
        nome_do_titulo("???", agora=datetime(2026, 11, 21, 21, 50, tzinfo=UTC))
        == "nota-20261121-2150.md"
    )
    assert wikilink("usuario1/notas/cafe.md", "Café") == "[[usuario1/notas/cafe|Café]]"


def test_criacao_concorrente_nao_perde_nota(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    pessoa = Pessoa("usuario1", "usuario1", "Usuario 1")
    criar_configuracao(cofre, [pessoa])
    escritor = Escritor(cofre, tmp_path / "estado")
    escritor.nucleo()

    def criar(i: int) -> str:
        return escritor.criar(pessoa, "usuario1", "notas", "Café da Manhã", f"Texto {i}").caminho

    with ThreadPoolExecutor(max_workers=4) as pool:
        caminhos = list(pool.map(criar, range(6)))
    assert len(set(caminhos)) == 6
    for caminho in caminhos:
        nota = _ler_nota(cofre, caminho)
        assert "# Café da Manhã" in nota.corpo
        assert nota.frontmatter.autor == "usuario1"


@pytest.mark.parametrize("forma", ["NFC", "NFD"])
def test_existente_edita_e_marca_arquivo_exato(tmp_path: Path, forma: str) -> None:
    cofre = tmp_path / "cofre"
    pessoa = Pessoa("usuario1", "usuario1", "Usuario 1")
    criar_configuracao(cofre, [pessoa])
    caminhos = [
        unicodedata.normalize(forma, f"usuario1/projetos/{nome}.md")
        for nome in ("Café — verão", "café — verão")
    ]
    for i, caminho in enumerate(caminhos):
        (cofre / caminho).write_text(f"# Projeto {i}\n\n- [ ] Revisar {i}\n")
    escritor = Escritor(cofre, tmp_path / "estado")
    for i, caminho in enumerate(caminhos):
        outro = cofre / caminhos[1 - i]
        antes = outro.read_bytes()
        nota = _ler_nota(cofre, caminho)
        escritor.marcar(
            pessoa, caminho, linha=3, texto=f"Revisar {i}", versao=nota.versao, concluida=True
        )
        nota = _ler_nota(cofre, caminho)
        escritor.editar(pessoa, caminho, nota.conteudo + "\nTexto humano.\n", nota.versao)
        assert outro.read_bytes() == antes
