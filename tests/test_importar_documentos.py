"""Testes do importador de documentos (PK-V2-IMPORTACAO-PARIDADE).

Cobre:
- Pasta de origem intocada (mesmos arquivos, bytes e mtimes).
- Extração de `.md`, `.txt`, `.docx`, `.pdf` sintético e vídeo por contexto de pasta.
- Nomes ASCII em minúsculas com hífen (`karu.nomes`).
- Escrita via núcleo `Cofre` com recibos em `_karu/recibos/` e `## Nas minhas palavras` protegida.
- Idempotência (rodar duas vezes, com ou sem manifesto, não duplica).
- Classificação por heurística local e por provedor falso sob `ProvedorGuardado` (sem rede).
- `--dry-run`, `--limite` e colisão de nomes com conteúdo diferente.
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
import zipfile
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from karu.ia.custo import Tetos
from karu.ia.provedor import Evento, Mensagem, Texto, Uso, UsoInformado
from karu.inicio import iniciar_cofre
from karu.membros import Pessoa
from karu.nucleo.cofre import Cofre

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "importar_documentos.py"
_SPEC = importlib.util.spec_from_file_location("importar_documentos", _SCRIPT)
assert _SPEC is not None
assert _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules["importar_documentos"] = _MOD
_SPEC.loader.exec_module(_MOD)


def _criar_cofre(pasta: Path, ids: list[str]) -> None:
    pessoas = [Pessoa(id=i, ambiente=i, nome=i.title()) for i in ids]
    iniciar_cofre(pasta, pessoas)


def _criar_docx(destino: Path, paragrafos: list[str]) -> None:
    corpo = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragrafos)
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{corpo}</w:body></w:document>"
    )
    with zipfile.ZipFile(destino, "w") as zf:
        zf.writestr("word/document.xml", xml.encode("utf-8"))


def _criar_pdf_simples(destino: Path, texto: str) -> None:
    seguro = texto.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    conteudo = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /Contents 4 0 R >> endobj\n"
        b"4 0 obj << /Length 64 >>\nstream\n"
        b"BT /F1 12 Tf (" + seguro.encode("latin-1") + b") Tj ET\n"
        b"endstream\nendobj\n%%EOF\n"
    )
    destino.write_bytes(conteudo)


def _snapshot_origem(pasta: Path) -> dict[str, tuple[bytes, int]]:
    mapa: dict[str, tuple[bytes, int]] = {}
    for p in sorted(pasta.rglob("*")):
        if p.is_file():
            st = p.stat()
            mapa[str(p.relative_to(pasta))] = (p.read_bytes(), st.st_mtime_ns)
    return mapa


def _preparar_cenario(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    cofre = tmp_path / "cofre"
    _criar_cofre(cofre, ["usuario1", "usuario2"])
    origem = tmp_path / "origem"
    origem.mkdir()
    storage = tmp_path / "storage"
    estado = tmp_path / "estado"

    (origem / "Anotação de Café.md").write_text(
        "# Anotação de Café\n\nProporção 1:15 com água a 92 graus.\n",
        encoding="utf-8",
    )
    (origem / "Plano Reforma Cozinha.txt").write_text(
        "Projeto de reforma da cozinha com prazo e cronograma.\n"
        "- [ ] Pedir orçamento da marcenaria 📅 2026-12-10\n",
        encoding="utf-8",
    )
    _criar_docx(
        origem / "Rotina Semanal Operação.docx",
        [
            "Manual de rotina semanal e governança operacional.",
            "Revisão recorrente toda segunda-feira.",
        ],
    )
    _criar_pdf_simples(origem / "Relatório Anual.pdf", "Relatorio anual de leitura")
    pasta_video = origem / "xadrez" / "Curso Aberturas"
    pasta_video.mkdir(parents=True)
    (pasta_video / "01 - Abertura Italiana.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
    (origem / ".ignorar.txt").write_text("oculto", encoding="utf-8")
    return cofre, origem, storage, estado


class _ProvedorFalso:
    """Provedor determinístico sem rede para testar classificação assistida por IA."""

    def __init__(self, tipo: str = "projeto", resumo: str = "Resumo sintético da IA.") -> None:
        self.tipo = tipo
        self.resumo = resumo
        self.chamadas = 0

    def conversar(
        self,
        mensagens: Sequence[Mensagem],
        ferramentas: Sequence[Mapping[str, Any]],
        *,
        escolha: str = "auto",
        max_tokens: int | None = None,
        tempo_limite: float = 60.0,
    ) -> Iterator[Evento]:
        self.chamadas += 1
        yield Texto(f'{{"tipo": "{self.tipo}", "resumo": "{self.resumo}"}}')
        yield UsoInformado(Uso(entrada=120, saida=25, cache=0))


def test_importacao_preserva_origem_gera_fichas_recibos_e_idempotente(tmp_path: Path) -> None:
    cofre, origem, storage, estado = _preparar_cenario(tmp_path)
    antes = _snapshot_origem(origem)

    rel1 = _MOD.importar_pasta(
        origem,
        cofre,
        ambiente="usuario1",
        autor="usuario1",
        storage_dir=storage,
        estado_dir=estado,
    )
    assert rel1.total_encontrados == 5
    assert rel1.importados == 5
    assert rel1.ja_importados == 0
    assert rel1.erros == 0

    # Origem absolutamente intocada
    assert _snapshot_origem(origem) == antes

    # Todos os nomes criados em fontes/ e storage/ são ASCII minúsculos com hífen
    fichas = sorted((cofre / "fontes").glob("*.md"))
    assert len(fichas) == 5
    for ficha in fichas:
        assert re.fullmatch(r"[a-z0-9-]+\.md", ficha.name), ficha.name
        texto = ficha.read_text(encoding="utf-8")
        assert "tipo: fonte" in texto
        assert "ambiente: usuario1" in texto
        assert "autor: ia" in texto
        assert "origem: importacao" in texto
        assert "## Nas minhas palavras\n\n## Complemento da IA" in texto

    for arq in storage.iterdir():
        assert re.fullmatch(r"[a-z0-9-]+\.[a-z0-9]+", arq.name), arq.name

    # Extração de conteúdo validada para DOCX, PDF e vídeo
    ficha_docx = (cofre / "fontes" / "rotina-semanal-operacao.md").read_text(encoding="utf-8")
    assert "Manual de rotina semanal" in ficha_docx
    ficha_pdf = (cofre / "fontes" / "relatorio-anual.md").read_text(encoding="utf-8")
    assert "Relatorio anual de leitura" in ficha_pdf
    ficha_vid = (cofre / "fontes" / "01-abertura-italiana.md").read_text(encoding="utf-8")
    assert "**Domínio:** xadrez" in ficha_vid

    # Recibos gravados no núcleo do cofre
    nucleo = Cofre(cofre.resolve(), (cofre / "_karu" / "recibos").resolve())
    assert len(nucleo.recibos()) >= 10  # 5 propostas + 5 aprovações

    # Segunda execução (com manifesto): nada duplicado
    rel2 = _MOD.importar_pasta(
        origem,
        cofre,
        ambiente="usuario1",
        autor="usuario1",
        storage_dir=storage,
        estado_dir=estado,
    )
    assert rel2.importados == 0
    assert rel2.ja_importados == 5
    assert len(list((cofre / "fontes").glob("*.md"))) == 5

    # Terceira execução mesmo apagando o manifesto: SHA-256 impede duplicata
    for mf in estado.glob("importacao-manifesto-*.json"):
        mf.unlink()
    rel3 = _MOD.importar_pasta(
        origem,
        cofre,
        ambiente="usuario1",
        autor="usuario1",
        storage_dir=storage,
        estado_dir=estado,
    )
    assert rel3.importados == 0
    assert rel3.ja_importados == 5
    assert len(list((cofre / "fontes").glob("*.md"))) == 5
    assert _snapshot_origem(origem) == antes


def test_classificacao_heuristica_cria_nota_projeto_e_area_com_wikilink(tmp_path: Path) -> None:
    cofre, origem, storage, estado = _preparar_cenario(tmp_path)

    rel = _MOD.importar_pasta(
        origem,
        cofre,
        ambiente="usuario1",
        autor="usuario1",
        storage_dir=storage,
        estado_dir=estado,
        classificar=True,
    )
    assert rel.importados == 5
    assert rel.erros == 0

    por_origem = {item.relativo_origem: item for item in rel.itens}
    assert por_origem["Anotação de Café.md"].tipo_classificado == "nota"
    assert por_origem["Plano Reforma Cozinha.txt"].tipo_classificado == "projeto"
    assert por_origem["Rotina Semanal Operação.docx"].tipo_classificado == "area"

    nota_cafe = (cofre / "usuario1" / "notas" / "anotacao-de-cafe.md").read_text(encoding="utf-8")
    assert "Proporção 1:15 com água a 92 graus." in nota_cafe
    assert "[[fontes/anotacao-de-cafe|Anotação de Café]]" in nota_cafe

    projeto = (cofre / "usuario1" / "projetos" / "plano-reforma-cozinha.md").read_text(
        encoding="utf-8"
    )
    assert "tipo: projeto" in projeto
    assert "## Próximas ações" in projeto

    area = (cofre / "usuario1" / "areas" / "rotina-semanal-operacao.md").read_text(encoding="utf-8")
    assert "tipo: area" in area
    assert "Manual de rotina semanal" in area


def test_classificacao_com_provedor_falso_e_teto_de_custo(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    _criar_cofre(cofre, ["usuario1"])
    origem = tmp_path / "origem"
    origem.mkdir()
    (origem / "Ideia Teste.txt").write_text("Anotação curta de teste.\n", encoding="utf-8")

    provedor = _ProvedorFalso(tipo="area", resumo="Classificado pelo provedor falso.")
    rel = _MOD.importar_pasta(
        origem,
        cofre,
        ambiente="usuario1",
        autor="usuario1",
        storage_dir=tmp_path / "storage",
        estado_dir=tmp_path / "estado",
        classificar=True,
        provedor=provedor,
        tetos=Tetos(usd_resposta=0.10, segundos=30.0, usd_dia=1.0),
    )
    assert rel.importados == 1
    assert provedor.chamadas == 1
    assert rel.custo_ia_usd > 0
    assert rel.itens[0].tipo_classificado == "area"
    ficha = (cofre / "fontes" / "ideia-teste.md").read_text(encoding="utf-8")
    assert "Classificado pelo provedor falso." in ficha

    # Com teto zerado, o provedor não é chamado e a heurística assume sem erro
    origem2 = tmp_path / "origem2"
    origem2.mkdir()
    (origem2 / "Outra Ideia.txt").write_text("Texto simples sem prazo.\n", encoding="utf-8")
    provedor_bloqueado = _ProvedorFalso(tipo="projeto")
    rel_sem_saldo = _MOD.importar_pasta(
        origem2,
        cofre,
        ambiente="usuario1",
        autor="usuario1",
        storage_dir=tmp_path / "storage",
        estado_dir=tmp_path / "estado2",
        classificar=True,
        provedor=provedor_bloqueado,
        tetos=Tetos(usd_resposta=0.0, segundos=30.0, usd_dia=0.0),
    )
    assert rel_sem_saldo.importados == 1
    assert rel_sem_saldo.erros == 0
    assert provedor_bloqueado.chamadas == 0
    assert rel_sem_saldo.itens[0].tipo_classificado == "nota"


def test_dry_run_limite_e_colisao_com_conteudo_diferente(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    _criar_cofre(cofre, ["usuario1"])
    origem = tmp_path / "origem"
    (origem / "sub1").mkdir(parents=True)
    (origem / "sub2").mkdir(parents=True)
    (origem / "sub1" / "Resumo.txt").write_text("Versão um.\n", encoding="utf-8")
    (origem / "sub2" / "Resumo.txt").write_text("Versão dois diferente.\n", encoding="utf-8")
    storage = tmp_path / "storage"
    estado = tmp_path / "estado"

    # Dry-run não cria nada no cofre nem no storage
    sim = _MOD.importar_pasta(
        origem,
        cofre,
        ambiente="usuario1",
        storage_dir=storage,
        estado_dir=estado,
        dry_run=True,
    )
    assert sim.simulados == 2
    assert not storage.exists()
    assert list((cofre / "fontes").glob("*.md")) == []

    # Limite 1 processa só o primeiro; segunda chamada retoma e resolve colisão com -2
    p1 = _MOD.importar_pasta(
        origem,
        cofre,
        ambiente="usuario1",
        storage_dir=storage,
        estado_dir=estado,
        limite=1,
    )
    assert p1.importados == 1

    p2 = _MOD.importar_pasta(
        origem,
        cofre,
        ambiente="usuario1",
        storage_dir=storage,
        estado_dir=estado,
    )
    assert p2.importados == 1
    assert p2.ja_importados == 1
    nomes_fichas = sorted(p.name for p in (cofre / "fontes").glob("*.md"))
    assert nomes_fichas == ["resumo-2.md", "resumo.md"]


def test_recusa_symlink_na_fonte_sem_ler_ou_enviar_conteudo_externo(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    _criar_cofre(cofre, ["usuario1"])
    origem = tmp_path / "origem"
    origem.mkdir()
    externo = tmp_path / "externo.txt"
    marcador = "MARCADOR-FICTICIO-EXTERNO"
    externo.write_text(marcador)
    (origem / "documento.txt").symlink_to(externo)
    provedor = _ProvedorFalso()
    rel = _MOD.importar_pasta(
        origem,
        cofre,
        ambiente="usuario1",
        storage_dir=tmp_path / "storage",
        estado_dir=tmp_path / "estado",
        classificar=True,
        provedor=provedor,
        tetos=Tetos(10, 90, 100),
    )
    assert (rel.importados, rel.erros, provedor.chamadas) == (0, 1, 0)
    assert list((cofre / "fontes").glob("*.md")) == []
    assert not (tmp_path / "storage").exists()
    assert externo.read_text() == marcador


def test_recusa_symlink_intermediario_na_origem(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    _criar_cofre(cofre, ["usuario1"])
    externo = tmp_path / "externo"
    externo.mkdir()
    (externo / "marcador.txt").write_text("DADO-FICTICIO-EXTERNO")
    origem = tmp_path / "origem"
    origem.mkdir()
    (origem / "subpasta").symlink_to(externo, target_is_directory=True)
    with pytest.raises((ValueError, OSError)):
        _MOD.importar_pasta(
            origem,
            cofre,
            ambiente="usuario1",
            storage_dir=tmp_path / "storage",
            estado_dir=tmp_path / "estado",
        )
    assert not (tmp_path / "storage").exists()


def test_recusa_symlink_na_raiz_da_origem_e_do_cofre(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    _criar_cofre(cofre, ["usuario1"])
    origem = tmp_path / "origem"
    origem.mkdir()
    (origem / "normal.txt").write_text("Texto de teste")
    atalho_origem = tmp_path / "atalho-origem"
    atalho_origem.symlink_to(origem, target_is_directory=True)
    with pytest.raises(NotADirectoryError):
        _MOD.importar_pasta(atalho_origem, cofre, ambiente="usuario1")
    atalho_cofre = tmp_path / "atalho-cofre"
    atalho_cofre.symlink_to(cofre, target_is_directory=True)
    with pytest.raises(NotADirectoryError):
        _MOD.importar_pasta(origem, atalho_cofre, ambiente="usuario1")
    assert list((cofre / "fontes").glob("*.md")) == []


def test_recusa_symlink_pendente_no_destino_sem_escrever_fora(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    _criar_cofre(cofre, ["usuario1"])
    origem = tmp_path / "origem"
    origem.mkdir()
    (origem / "normal.txt").write_text("Conteúdo fictício")
    storage = tmp_path / "storage"
    storage.mkdir()
    fora = tmp_path / "fora.txt"
    (storage / "normal.txt").symlink_to(fora)
    rel = _MOD.importar_pasta(
        origem, cofre, ambiente="usuario1", storage_dir=storage, estado_dir=tmp_path / "estado"
    )
    assert (rel.importados, rel.erros) == (0, 1)
    assert not fora.exists()
    assert list((cofre / "fontes").glob("*.md")) == []


def test_recusa_symlink_intermediario_no_storage(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    _criar_cofre(cofre, ["usuario1"])
    origem = tmp_path / "origem"
    origem.mkdir()
    (origem / "normal.txt").write_text("Conteúdo fictício")
    fora = tmp_path / "fora"
    fora.mkdir()
    (tmp_path / "atalho").symlink_to(fora, target_is_directory=True)
    rel = _MOD.importar_pasta(
        origem,
        cofre,
        ambiente="usuario1",
        storage_dir=tmp_path / "atalho/storage",
        estado_dir=tmp_path / "estado",
    )
    assert (rel.importados, rel.erros) == (0, 1)
    assert not (fora / "storage").exists()


def test_troca_de_caminho_nao_troca_o_arquivo_aberto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cofre = tmp_path / "cofre"
    _criar_cofre(cofre, ["usuario1"])
    origem = tmp_path / "origem"
    origem.mkdir()
    fonte = origem / "normal.txt"
    fonte.write_text("CONTEUDO-ORIGINAL")
    externo = tmp_path / "externo.txt"
    externo.write_text("CONTEUDO-EXTERNO")
    original_hash = _MOD._sha256_arquivo
    trocou = False

    def trocar_depois_do_hash(fd: int) -> str:
        nonlocal trocou
        digest = original_hash(fd)
        if not trocou:
            trocou = True
            fonte.rename(origem / "antigo.txt")
            fonte.symlink_to(externo)
        return str(digest)

    monkeypatch.setattr(_MOD, "_sha256_arquivo", trocar_depois_do_hash)
    rel = _MOD.importar_pasta(
        origem,
        cofre,
        ambiente="usuario1",
        storage_dir=tmp_path / "storage",
        estado_dir=tmp_path / "estado",
        classificar=True,
    )
    assert (rel.importados, rel.erros) == (1, 0)
    assert (tmp_path / "storage/normal.txt").read_text() == "CONTEUDO-ORIGINAL"
    assert "CONTEUDO-EXTERNO" not in (cofre / "fontes/normal.md").read_text()


def test_colisao_durante_criacao_nao_sobrescreve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    origem = tmp_path / "normal.txt"
    origem.write_text("NOVO")
    storage = tmp_path / "storage"
    abrir_real = os.open
    criou = False

    def abrir_com_corrida(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        nonlocal criou
        if path == "normal.txt" and flags & os.O_EXCL and not criou:
            criou = True
            sentinela = abrir_real(path, flags, mode, dir_fd=dir_fd)
            os.write(sentinela, b"SENTINELA")
            os.close(sentinela)
        return abrir_real(path, flags, mode, dir_fd=dir_fd)

    fonte_fd = _MOD._abrir_fonte(origem)
    try:
        digest = _MOD._sha256_arquivo(fonte_fd)
        monkeypatch.setattr(os, "open", abrir_com_corrida)
        nome, _, igual = _MOD._copiar_para_storage(fonte_fd, origem, storage, "normal", digest)
    finally:
        os.close(fonte_fd)
    assert (nome, igual) == ("normal-2.txt", False)
    assert (storage / "normal.txt").read_bytes() == b"SENTINELA"
    assert (storage / "normal-2.txt").read_bytes() == b"NOVO"
