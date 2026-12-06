"""Cadência do backup: só registro local, cofre sintético e relógio fixo, sem rede."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from karu.doctor import backup
from karu.doctor.modelo import Nivel
from tests.test_doctor import mundo as mundo
from tests.test_doctor import rodar

AGORA = datetime(2026, 11, 19, 12, tzinfo=UTC)


def gravar(mundo: dict[str, Path], inicio: datetime, ultimo: datetime | None) -> Path:
    caminho = backup.caminho_registro(mundo["cofre"], mundo["estado"])
    caminho.write_text(
        json.dumps(
            {
                "versao": 1,
                "iniciado_em": inicio.isoformat(),
                "ultimo_sucesso_em": ultimo.isoformat() if ultimo is not None else None,
            }
        )
    )
    return caminho


def conferir(mundo: dict[str, Path]):  # type: ignore[no-untyped-def]
    return backup.verificar(mundo["cofre"], mundo["estado"], AGORA)[0]


def test_sem_registro_avisa_sem_exigir_git_snapshots_ou_inventar_idade(
    mundo: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess

    backup.caminho_registro(mundo["cofre"], mundo["estado"]).unlink()
    assert not (mundo["cofre"] / ".git").exists()
    assert not (mundo["estado"] / ".git").exists()

    def proibido(*args: object, **kwargs: object) -> None:
        pytest.fail("doctor não deve executar Git ou um processo de backup")

    monkeypatch.setattr(subprocess, "run", proibido)
    relatorio = rodar(mundo)
    item = next(i for i in relatorio.itens if i.area == backup.AREA)
    assert item.id == "backup.registro"
    assert item.nivel is Nivel.AVISO
    assert "Ainda não há registro" in item.mensagem
    assert relatorio.codigo_de_saida == 0
    saida = relatorio.para_texto() + relatorio.para_json()
    assert "primeira noite" not in saida.lower()
    assert "sem_git" not in saida
    assert "snapshot" not in saida


@pytest.mark.parametrize(
    "decorrido",
    [
        timedelta(0),
        timedelta(hours=35, minutes=59),
        timedelta(hours=36),
        timedelta(hours=36, microseconds=1),
        timedelta(days=3),
    ],
)
def test_primeira_noite_so_apos_36_h(mundo: dict[str, Path], decorrido: timedelta) -> None:
    gravar(mundo, AGORA - decorrido, None)
    item = conferir(mundo)
    assert item.nivel is Nivel.AVISO
    if decorrido > timedelta(hours=36):
        assert item.id == "backup.primeira_noite"
        assert "Primeira noite sem backup" in item.mensagem
    else:
        assert item.id == "backup.pendente"
        assert "primeira noite" not in item.mensagem.lower()
    assert rodar(mundo).codigo_de_saida == 0


@pytest.mark.parametrize(
    "idade",
    [
        timedelta(0),
        timedelta(hours=36),
        timedelta(hours=36, microseconds=1),
        timedelta(days=3),
    ],
)
def test_cadencia_depende_do_ultimo_sucesso_e_nao_do_mtime(
    mundo: dict[str, Path], idade: timedelta
) -> None:
    caminho = gravar(mundo, AGORA - timedelta(days=5), AGORA - idade)
    # Uma falha posterior pode atualizar o arquivo, mas preserva o último sucesso, como na v1.
    os.utime(caminho, (AGORA.timestamp(), AGORA.timestamp()))
    item = conferir(mundo)
    assert item.id == "backup.cadencia"
    assert item.nivel is (Nivel.AVISO if idade > timedelta(hours=36) else Nivel.OK)
    assert "primeira noite" not in item.mensagem.lower()
    assert "Último sucesso:" in item.detalhes[0]


def test_fuso_convertido_e_nao_arredonda_a_idade(mundo: dict[str, Path]) -> None:
    arquivo = backup.caminho_registro(mundo["cofre"], mundo["estado"])
    arquivo.write_text(
        json.dumps(
            {
                "versao": 1,
                "iniciado_em": "2026-11-17T21:00:00-03:00",
                "ultimo_sucesso_em": "2026-11-17T21:00:00-03:00",
            }
        )
    )
    assert conferir(mundo).nivel is Nivel.OK  # exatamente 36 h em UTC


@pytest.mark.parametrize(
    "bruto",
    [
        b"",
        b"nao-json",
        b"[]",
        b"null",
        b"\xff",
        b"{}",
        b"x" * 4097,
        json.dumps(
            {"versao": True, "iniciado_em": "2026-11-18T12:00:00Z", "ultimo_sucesso_em": None}
        ).encode(),
        json.dumps(
            {"versao": 2, "iniciado_em": "2026-11-18T12:00:00Z", "ultimo_sucesso_em": None}
        ).encode(),
    ],
)
def test_registro_invalido_e_aviso_sem_mostrar_conteudo(
    mundo: dict[str, Path], bruto: bytes
) -> None:
    arquivo = backup.caminho_registro(mundo["cofre"], mundo["estado"])
    arquivo.write_bytes(bruto)
    item = conferir(mundo)
    assert item.id == "backup.registro"
    assert item.nivel is Nivel.AVISO
    assert "Não consegui validar" in item.mensagem
    assert item.detalhes == ()


@pytest.mark.parametrize(
    ("inicio", "ultimo"),
    [
        ("2026-11-18", None),  # sem fuso
        ("invalida-CONTEUDO-NAO-DEVE-SAIR", None),
        ("2026-11-20T12:00:00Z", None),  # início no futuro
        ("2026-11-18T12:00:00Z", "2026-11-20T12:00:00Z"),
        ("2026-11-18T12:00:00Z", "2026-11-17T12:00:00Z"),
        ("2026-11-18T12:00:00Z", "2026-11-19T11:00:00"),
    ],
)
def test_datas_incoerentes_nao_dao_falsa_saude(
    mundo: dict[str, Path], inicio: str, ultimo: str | None
) -> None:
    arquivo = backup.caminho_registro(mundo["cofre"], mundo["estado"])
    arquivo.write_text(
        json.dumps({"versao": 1, "iniciado_em": inicio, "ultimo_sucesso_em": ultimo})
    )
    item = conferir(mundo)
    assert item.nivel is Nivel.AVISO
    assert item.id == "backup.registro"
    assert "CONTEUDO-NAO-DEVE-SAIR" not in str(item)


@pytest.mark.parametrize("tipo", ["symlink", "pasta", "fifo"])
def test_registro_nao_regular_nunca_e_lido(
    mundo: dict[str, Path], tmp_path: Path, tipo: str
) -> None:
    arquivo = backup.caminho_registro(mundo["cofre"], mundo["estado"])
    arquivo.unlink()
    fora = tmp_path / "segredo-sintetico"
    fora.write_text("SEGREDO-SINTETICO-NAO-LER")
    if tipo == "symlink":
        arquivo.symlink_to(fora)
    elif tipo == "pasta":
        arquivo.mkdir()
    else:
        os.mkfifo(arquivo)
    item = conferir(mundo)
    assert item.nivel is Nivel.AVISO
    assert item.id == "backup.registro"
    assert "SEGREDO-SINTETICO" not in str(item)


def test_registro_de_outro_cofre_nao_serve_e_doctor_nao_cria_arquivo(
    mundo: dict[str, Path],
) -> None:
    from tests.test_doctor import montar_cofre

    outro = mundo["raiz"] / "outra-instalacao"
    outro.mkdir()
    cofre = montar_cofre(outro, com_senhas=False)
    assert backup.caminho_registro(cofre, mundo["estado"]) != backup.caminho_registro(
        mundo["cofre"], mundo["estado"]
    )
    antes = {p: p.read_bytes() for p in mundo["estado"].iterdir() if p.is_file()}
    item = backup.verificar(cofre, mundo["estado"], AGORA)[0]
    assert item.id == "backup.registro"
    assert "Ainda não há registro" in item.mensagem
    assert {p: p.read_bytes() for p in mundo["estado"].iterdir() if p.is_file()} == antes


def test_consulta_nao_altera_registro_nem_os_outros_arquivos(mundo: dict[str, Path]) -> None:
    caminho = gravar(mundo, AGORA - timedelta(hours=40), None)
    antes = caminho.read_bytes(), caminho.stat().st_mtime_ns
    primeira = conferir(mundo)
    segunda = conferir(mundo)
    assert primeira == segunda
    assert primeira.id == "backup.primeira_noite"
    assert (caminho.read_bytes(), caminho.stat().st_mtime_ns) == antes
