"""`karu doctor`: o diagnóstico da instalação. Só leitura, sem rede, sem nunca tocar em segredo."""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from karu import cli
from karu.busca import Busca
from karu.credenciais import definir_senha_com_convite, emitir_convite
from karu.doctor import Opcoes, ambiente, backup, dependencias, executar, ia, portal, rede
from karu.doctor.modelo import Item, Nivel, Relatorio
from karu.membros import Pessoa, criar_configuracao

CHAVE = "sk-or-v1-SEGREDO-DA-CHAVE-0123456789abcdef"
TOKEN = "123456789:SEGREDO-DO-TOKEN-AAEhBP0av28zxcvbnm"
SENHA = "uma-senha-de-teste-longa"


def montar_cofre(raiz: Path, pessoas: int = 2, *, com_senhas: bool = True) -> Path:
    cofre = raiz / "cofre"
    criar_configuracao(
        cofre, [Pessoa(f"usuario{i}", f"usuario{i}", f"Usuario {i}") for i in range(1, pessoas + 1)]
    )
    if com_senhas:
        for i in range(1, pessoas + 1):
            codigo, _ = emitir_convite(cofre, f"usuario{i}")
            definir_senha_com_convite(cofre, f"usuario{i}", codigo, SENHA)
    return cofre


def montar_portal(raiz: Path) -> Path:
    dist = raiz / "portal" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "assets" / "app.js").write_text("// js")
    (dist / "assets" / "app.css").write_text("/* css */")
    (dist / "index.html").write_text(
        '<!doctype html><link rel="stylesheet" href="/assets/app.css">'
        '<script type="module" src="/assets/app.js"></script>'
    )
    return dist


def segredo(raiz: Path, nome: str, conteudo: str, modo: int = 0o600) -> Path:
    arquivo = raiz / nome
    arquivo.write_text(conteudo)
    arquivo.chmod(modo)
    return arquivo


@pytest.fixture
def mundo(tmp_path: Path) -> dict[str, Path]:
    cofre = montar_cofre(tmp_path)
    estado = tmp_path / "estado"
    estado.mkdir(mode=0o700)
    estado.chmod(0o700)
    registro = backup.caminho_registro(cofre, estado)
    registro.write_text(
        json.dumps(
            {
                "versao": 1,
                "iniciado_em": "2026-11-18T12:00:00Z",
                "ultimo_sucesso_em": "2026-11-19T11:00:00Z",
            }
        )
    )
    registro.chmod(0o600)
    return {
        "raiz": tmp_path,
        "cofre": cofre,
        "estado": estado,
        "portal": montar_portal(tmp_path),
        "chave": segredo(tmp_path, "chave", CHAVE),
        "token": segredo(tmp_path, "token", TOKEN),
    }


def rodar(mundo: dict[str, Path], **kw: Any) -> Relatorio:
    padrao: dict[str, Any] = {
        "cofre": mundo["cofre"],
        "estado": mundo["estado"],
        "portal": mundo["portal"],
        "chave_arquivo": mundo["chave"],
        "token_arquivo": mundo["token"],
        "ambiente": {},
        "agora": lambda: datetime(2026, 11, 19, 12, 0, tzinfo=UTC),
        "sonda": lambda: dependencias.Sonda("ffmpeg version 8.0.1-3ubuntu2", True),
    }
    return executar(Opcoes(**{**padrao, **kw}))


def item(relatorio: Relatorio, id_: str) -> Item:
    return next(i for i in relatorio.itens if i.id == id_)


# ---------------------------------------------------------------------------- saudável


def test_cofre_saudavel_tudo_ok_e_saida_zero(mundo: dict[str, Path]) -> None:
    relatorio = rodar(mundo)
    assert [(i.id, i.nivel.value) for i in relatorio.itens if i.nivel is not Nivel.OK] == []
    assert relatorio.codigo_de_saida == 0
    texto = relatorio.para_texto()
    assert "Tudo certo por aqui. 🦜" in texto
    assert texto.count("✅") == len(relatorio.itens)
    assert "Próximo passo" not in texto
    assert len({i.id for i in relatorio.itens}) == len(relatorio.itens)
    areas = {i.area for i in relatorio.itens}
    assert {
        "O cofre",
        "O login",
        "A pasta de estado",
        "O Portal",
        "O Telegram",
        "O ambiente",
    } <= areas
    assert "O Syncthing" in areas


def test_somente_avisos_ainda_sai_com_zero(mundo: dict[str, Path]) -> None:
    relatorio = rodar(mundo, chave_arquivo=None, token_arquivo=None)
    assert item(relatorio, "ia.chave").nivel is Nivel.AVISO
    assert item(relatorio, "telegram.token").nivel is Nivel.AVISO
    assert relatorio.codigo_de_saida == 0
    assert "coisa(s) para olhar" in relatorio.para_texto()


def test_um_e_seis_pessoas(tmp_path: Path) -> None:
    for quantas in (1, 6):
        raiz = tmp_path / f"c{quantas}"
        raiz.mkdir()
        cofre = montar_cofre(raiz, quantas)
        estado = raiz / "estado"
        estado.mkdir(mode=0o700)
        relatorio = executar(
            Opcoes(cofre=cofre, estado=estado, portal=montar_portal(raiz), ambiente={})
        )
        assert item(relatorio, "cofre.config").mensagem.startswith(
            f"Configuração válida: {quantas} pessoa(s)"
        )
        assert item(relatorio, "login.sem_senha").nivel is Nivel.OK


# ---------------------------------------------------------------------------- o cofre


def test_cofre_inexistente(tmp_path: Path) -> None:
    relatorio = executar(Opcoes(cofre=tmp_path / "nao-existe", estado=tmp_path / "e", ambiente={}))
    assert item(relatorio, "cofre.pasta").nivel is Nivel.ERRO
    assert "karu init" in (item(relatorio, "cofre.pasta").proximo_passo or "")
    assert relatorio.codigo_de_saida == 1
    assert not any(i.area == "O login" for i in relatorio.itens)  # sem cofre, sem login


def test_configuracao_invalida(mundo: dict[str, Path]) -> None:
    (mundo["cofre"] / "_karu" / "karu.yaml").write_text("isto: [não é um cofre")
    relatorio = rodar(mundo)
    assert item(relatorio, "cofre.config").nivel is Nivel.ERRO
    assert relatorio.codigo_de_saida == 1
    assert not any(i.area == "O login" for i in relatorio.itens)


def test_pasta_inteira_de_um_ambiente_faltando(mundo: dict[str, Path]) -> None:
    import shutil

    shutil.rmtree(mundo["cofre"] / "usuario2")
    relatorio = rodar(mundo)
    achado = item(relatorio, "cofre.config")
    assert achado.nivel is Nivel.ERRO
    assert any("usuario2" in d for d in achado.detalhes)
    assert relatorio.codigo_de_saida == 1


def test_subpasta_de_um_ambiente_faltando(mundo: dict[str, Path]) -> None:
    (mundo["cofre"] / "usuario2" / "notas").rmdir()
    relatorio = rodar(mundo)
    achado = item(relatorio, "cofre.ambientes")
    assert achado.nivel is Nivel.AVISO
    assert achado.detalhes == ("usuario2/notas",)
    assert relatorio.codigo_de_saida == 0


def test_nota_com_ambiente_diferente_da_pasta(mundo: dict[str, Path]) -> None:
    nota = mundo["cofre"] / "usuario1" / "notas" / "Errada.md"
    nota.write_text(
        "---\ntipo: nota\nambiente: usuario2\nautor: usuario1\ncriado: x\norigem: x\n---\n\n# E\n"
    )
    relatorio = rodar(mundo)
    achado = item(relatorio, "cofre.notas_e_pastas")
    assert achado.nivel is Nivel.AVISO
    assert "usuario1/notas/Errada.md" in achado.detalhes


def test_atalho_para_fora_do_cofre(mundo: dict[str, Path]) -> None:
    fora = mundo["raiz"] / "fora"
    fora.mkdir()
    os.symlink(fora, mundo["cofre"] / "usuario1" / "notas" / "atalho")
    os.symlink(fora / "x.md", mundo["cofre"] / "usuario1" / "notas" / "x.md")
    os.symlink(mundo["cofre"] / "usuario1", mundo["cofre"] / "usuario2" / "interno")  # dentro: ok
    relatorio = rodar(mundo)
    achado = item(relatorio, "cofre.links")
    assert achado.nivel is Nivel.ERRO
    assert "2 atalho(s)" in achado.mensagem
    assert "usuario1/notas/atalho" in achado.detalhes
    assert not any("interno" in d for d in achado.detalhes)
    assert relatorio.codigo_de_saida == 1


def test_permissoes_das_credenciais_do_telegram_e_dos_recibos(mundo: dict[str, Path]) -> None:
    config = mundo["cofre"] / "_karu"
    (config / "credenciais.json").chmod(0o644)
    segredo(config, "telegram.json", '{"versao": 1, "vinculos": {}, "codigos": {}}', 0o644)
    recibos = config / "recibos"
    recibos.mkdir()
    recibos.chmod(0o755)
    relatorio = rodar(mundo)
    assert item(relatorio, "cofre.credenciais").nivel is Nivel.ERRO
    assert f"chmod 600 {config / 'credenciais.json'}" in (
        item(relatorio, "cofre.credenciais").proximo_passo or ""
    )
    assert item(relatorio, "cofre.telegram_permissao").nivel is Nivel.AVISO
    assert item(relatorio, "cofre.recibos").nivel is Nivel.AVISO
    recibos.chmod(0o777)
    assert item(rodar(mundo), "cofre.recibos").nivel is Nivel.ERRO
    recibos.chmod(0o700)
    (config / "credenciais.json").chmod(0o600)
    (config / "telegram.json").chmod(0o600)
    assert item(rodar(mundo), "cofre.recibos").nivel is Nivel.OK
    assert rodar(mundo).codigo_de_saida == 0


def test_credenciais_que_sao_um_atalho(mundo: dict[str, Path]) -> None:
    config = mundo["cofre"] / "_karu"
    real = mundo["raiz"] / "credenciais-reais.json"
    real.write_text("{}")
    (config / "credenciais.json").unlink()
    os.symlink(real, config / "credenciais.json")
    assert item(rodar(mundo), "cofre.credenciais").nivel is Nivel.ERRO


# ---------------------------------------------------------------------------- o login


def test_quem_nao_tem_senha_e_convite_vencido(tmp_path: Path) -> None:
    cofre = montar_cofre(tmp_path, 3, com_senhas=False)
    emitir_convite(cofre, "usuario1", agora=datetime(2026, 11, 1, tzinfo=UTC))  # venceu
    emitir_convite(cofre, "usuario2", agora=datetime(2026, 11, 18, tzinfo=UTC))  # vale
    codigo, _ = emitir_convite(cofre, "usuario3")
    definir_senha_com_convite(cofre, "usuario3", codigo, SENHA)
    estado = tmp_path / "estado"
    relatorio = executar(
        Opcoes(
            cofre=cofre, estado=estado, portal=montar_portal(tmp_path), ambiente={},
            agora=lambda: datetime(2026, 11, 19, 12, 0, tzinfo=UTC),
        )
    )  # fmt: skip
    sem_senha = item(relatorio, "login.sem_senha")
    assert sem_senha.nivel is Nivel.AVISO
    assert "usuario1, usuario2" in sem_senha.mensagem
    assert "usuario3" not in sem_senha.mensagem
    assert "karu convite <id>" in (sem_senha.proximo_passo or "")
    vencidos = item(relatorio, "login.convites_vencidos")
    assert vencidos.nivel is Nivel.AVISO
    assert "usuario1" in vencidos.mensagem
    assert "usuario2" not in vencidos.mensagem


def test_credenciais_estragadas(mundo: dict[str, Path]) -> None:
    (mundo["cofre"] / "_karu" / "credenciais.json").write_text("não é json")
    relatorio = rodar(mundo)
    assert item(relatorio, "login.leitura").nivel is Nivel.ERRO
    assert relatorio.codigo_de_saida == 1


# ---------------------------------------------------------------------------- a pasta de estado


def test_estado_dentro_do_cofre(mundo: dict[str, Path]) -> None:
    relatorio = rodar(mundo, estado=mundo["cofre"] / "estado")
    achado = item(relatorio, "estado.fora_do_cofre")
    assert achado.nivel is Nivel.ERRO
    assert "fora do cofre" in (achado.proximo_passo or "")
    assert relatorio.codigo_de_saida == 1


def test_estado_com_permissao_aberta_e_arquivos_abertos(mundo: dict[str, Path]) -> None:
    mundo["estado"].chmod(0o755)
    segredo(mundo["estado"], "sessoes-x.json", "{}", 0o644)
    relatorio = rodar(mundo)
    assert item(relatorio, "estado.permissao").nivel is Nivel.AVISO
    assert f"chmod 700 {mundo['estado']}" in (
        item(relatorio, "estado.permissao").proximo_passo or ""
    )
    assert item(relatorio, "estado.arquivos").nivel is Nivel.AVISO
    assert "sessoes-x.json" in item(relatorio, "estado.arquivos").detalhes


def test_estado_que_nao_e_pasta(mundo: dict[str, Path]) -> None:
    arquivo = segredo(mundo["raiz"], "estado-arquivo", "x")
    assert item(rodar(mundo, estado=arquivo), "estado.pasta").nivel is Nivel.ERRO


def test_indice_da_busca_integro_corrompido_e_de_versao_antiga(mundo: dict[str, Path]) -> None:
    busca = Busca(mundo["cofre"], mundo["estado"], intervalo=0)
    busca.atualizar(forcar=True)
    assert item(rodar(mundo), "estado.indice").nivel is Nivel.OK
    antes = busca.arquivo.read_bytes()
    busca.arquivo.write_bytes(antes[:100] + b"\xff" * (len(antes) - 100))
    estragado = item(rodar(mundo), "estado.indice")
    assert estragado.nivel is Nivel.AVISO
    assert "refeito sozinho" in (estragado.proximo_passo or "")
    assert busca.arquivo.read_bytes() != antes  # o doctor só lê: não refez nada
    busca.arquivo.write_bytes(b"isto nem e sqlite")
    assert item(rodar(mundo), "estado.indice").nivel is Nivel.AVISO
    busca.arquivo.unlink()
    busca.atualizar(forcar=True)
    import sqlite3

    with sqlite3.connect(busca.arquivo) as con:
        con.execute("UPDATE meta SET valor = '0' WHERE chave = 'versao'")
    antigo = item(rodar(mundo), "estado.indice")
    assert antigo.nivel is Nivel.AVISO
    assert "versão antiga" in antigo.mensagem


def test_o_doctor_nao_cria_nada(mundo: dict[str, Path]) -> None:
    novo = mundo["raiz"] / "estado-novo"
    antes = set(mundo["raiz"].rglob("*"))
    relatorio = rodar(mundo, estado=novo)
    assert item(relatorio, "estado.pasta").nivel is Nivel.OK
    assert not novo.exists()
    assert set(mundo["raiz"].rglob("*")) == antes


# ---------------------------------------------------------------------------- o Portal


def test_portal_ausente_incompleto_e_atrasado(mundo: dict[str, Path]) -> None:
    assert item(rodar(mundo, portal=mundo["raiz"] / "nada"), "portal.build").nivel is Nivel.ERRO
    (mundo["portal"] / "assets" / "app.js").unlink()
    incompleto = item(rodar(mundo), "portal.build")
    assert incompleto.nivel is Nivel.ERRO
    assert "/assets/app.js" in incompleto.detalhes
    assert "npm --prefix portal run build" in (incompleto.proximo_passo or "")
    (mundo["portal"] / "assets" / "app.js").write_text("// js")
    fonte = mundo["raiz"] / "portal"
    (fonte / "src").mkdir()
    (fonte / "src" / "main.ts").write_text("// novo")
    futuro = (mundo["portal"] / "index.html").stat().st_mtime + 100
    os.utime(fonte / "src" / "main.ts", (futuro, futuro))
    assert item(rodar(mundo), "portal.versao").nivel is Nivel.AVISO
    os.utime(fonte / "src" / "main.ts", (futuro - 500, futuro - 500))
    assert item(rodar(mundo), "portal.versao").nivel is Nivel.OK


def test_portal_de_outra_versao(mundo: dict[str, Path]) -> None:
    from karu import __version__

    (mundo["raiz"] / "portal" / "package.json").write_text('{"version": "9.9.9"}')
    achado = item(rodar(mundo), "portal.versao")
    assert achado.nivel is Nivel.AVISO
    assert "9.9.9" in achado.mensagem
    (mundo["raiz"] / "portal" / "package.json").write_text(json.dumps({"version": __version__}))
    assert item(rodar(mundo), "portal.versao").nivel is Nivel.OK


def test_index_do_portal_que_e_um_atalho(mundo: dict[str, Path]) -> None:
    real = mundo["raiz"] / "index-real.html"
    real.write_text("<html></html>")
    (mundo["portal"] / "index.html").unlink()
    os.symlink(real, mundo["portal"] / "index.html")
    assert item(rodar(mundo), "portal.build").nivel is Nivel.ERRO


# ---------------------------------------------------------------------------- a IA


def test_chave_pela_variavel_nao_mostra_o_valor(mundo: dict[str, Path]) -> None:
    relatorio = rodar(mundo, chave_arquivo=None, ambiente={"KARU_IA_CHAVE": CHAVE})
    achado = item(relatorio, "ia.chave")
    assert achado.nivel is Nivel.OK
    assert "KARU_IA_CHAVE" in achado.mensagem
    assert CHAVE not in relatorio.para_texto() + relatorio.para_json()


@pytest.mark.parametrize(
    ("preparar", "nivel", "trecho"),
    [
        (lambda m: m["chave"].chmod(0o644), Nivel.ERRO, "chmod 600"),
        (lambda m: m["chave"].chmod(0o660), Nivel.ERRO, "outros usuários"),
        (lambda m: m["chave"].unlink(), Nivel.AVISO, "não existe"),
    ],
)
def test_chave_em_arquivo_com_problema(
    mundo: dict[str, Path], preparar: Any, nivel: Nivel, trecho: str
) -> None:
    preparar(mundo)
    relatorio = rodar(mundo)
    achado = item(relatorio, "ia.chave")
    assert achado.nivel is nivel
    assert trecho in achado.mensagem + (achado.proximo_passo or "")
    assert CHAVE not in relatorio.para_texto() + relatorio.para_json()


def test_chave_dentro_do_cofre_ou_atalho(mundo: dict[str, Path]) -> None:
    dentro = segredo(mundo["cofre"], "chave", CHAVE)
    assert item(rodar(mundo, chave_arquivo=dentro), "ia.chave").nivel is Nivel.ERRO
    atalho = mundo["raiz"] / "atalho"
    os.symlink(mundo["chave"], atalho)
    achado = item(rodar(mundo, chave_arquivo=atalho), "ia.chave")
    assert achado.nivel is Nivel.ERRO
    assert "atalho" in achado.mensagem
    assert item(rodar(mundo, chave_arquivo=mundo["raiz"]), "ia.chave").nivel is Nivel.ERRO  # pasta


def test_tetos_efetivos_e_invalidos(mundo: dict[str, Path]) -> None:
    padrao = item(rodar(mundo), "ia.tetos")
    assert "0.15" in padrao.mensagem
    assert "90" in padrao.mensagem
    assert padrao.nivel is Nivel.OK
    config = {"KARU_IA_TETO_USD": "0.5", "KARU_IA_TETO_DIA_USD": "7", "KARU_IA_TETO_SEGUNDOS": "x"}
    achado = item(rodar(mundo, ambiente=config), "ia.tetos")
    assert "por resposta (US$): 0.5" in achado.mensagem
    assert "por dia (US$): 7" in achado.mensagem
    assert achado.nivel is Nivel.AVISO
    assert "KARU_IA_TETO_SEGUNDOS" in (achado.proximo_passo or "")
    negativo = item(rodar(mundo, ambiente={"KARU_IA_TETO_USD": "-1"}), "ia.tetos")
    assert negativo.nivel is Nivel.AVISO


def test_os_padroes_dos_tetos_batem_com_os_da_ia() -> None:
    custo = pytest.importorskip("karu.ia.custo")
    padrao = custo.Tetos()
    assert (
        padrao.usd_resposta,
        padrao.segundos,
        padrao.usd_dia,
    ) == (ia.PADRAO_USD_RESPOSTA, ia.PADRAO_SEGUNDOS, ia.PADRAO_USD_DIA)


def test_gasto_do_dia_pelo_livro_e_pela_medicao(mundo: dict[str, Path]) -> None:
    hoje = "2026-11-19"
    (mundo["estado"] / "ia-orcamento.json").write_text(
        json.dumps({"versao": 1, "dia": hoje, "gasto": 0.5, "reservas": {}})
    )
    assert item(rodar(mundo), "ia.gasto").nivel is Nivel.OK
    (mundo["estado"] / "ia-orcamento.json").write_text(
        json.dumps({"versao": 1, "dia": hoje, "gasto": 1.7, "reservas": {}})
    )
    aviso = item(rodar(mundo), "ia.gasto")
    assert aviso.nivel is Nivel.AVISO
    assert "80%" in aviso.mensagem
    (mundo["estado"] / "ia-orcamento.json").write_text(
        json.dumps({"versao": 1, "dia": hoje, "gasto": 2.0, "reservas": {}})
    )
    estourou = item(rodar(mundo), "ia.gasto")
    assert estourou.nivel is Nivel.ERRO
    assert rodar(mundo).codigo_de_saida == 1
    (mundo["estado"] / "ia-orcamento.json").write_text(
        json.dumps({"versao": 1, "dia": "2026-11-18", "gasto": 9.0, "reservas": {}})
    )
    assert item(rodar(mundo), "ia.gasto").nivel is Nivel.OK  # outro dia
    (mundo["estado"] / "ia-orcamento.json").unlink()
    linhas = [
        {"dia": hoje, "custo_usd": 1.0, "modelo": "m"},
        {"dia": hoje, "custo_usd": 0.9, "modelo": "m"},
        {"dia": "2026-11-18", "custo_usd": 5.0},
    ]
    (mundo["estado"] / "ia-medicao.jsonl").write_text(
        "\n".join(json.dumps(x) for x in linhas) + "\nlixo\n"
    )
    assert item(rodar(mundo), "ia.gasto").nivel is Nivel.AVISO  # 1,9 de 2,0
    assert "US$ 1.9000" in item(rodar(mundo), "ia.gasto").mensagem


# ---------------------------------------------------------------------------- o Telegram


def test_token_pela_variavel_e_em_arquivo(mundo: dict[str, Path]) -> None:
    pela_variavel = rodar(mundo, token_arquivo=None, ambiente={"KARU_TELEGRAM_TOKEN": TOKEN})
    assert item(pela_variavel, "telegram.token").nivel is Nivel.OK
    mundo["token"].chmod(0o644)
    aberto = rodar(mundo)
    assert item(aberto, "telegram.token").nivel is Nivel.ERRO
    assert TOKEN not in aberto.para_texto() + aberto.para_json()


def test_pessoas_vinculadas_so_contagem(mundo: dict[str, Path]) -> None:
    config = mundo["cofre"] / "_karu"
    vinculos = {"usuario1": 987654321, "usuario2": 123456789}
    segredo(config, "telegram.json", json.dumps({"versao": 1, "vinculos": vinculos, "codigos": {}}))
    relatorio = rodar(mundo)
    achado = item(relatorio, "telegram.vinculos")
    assert achado.mensagem == "2 pessoa(s) vinculada(s) ao Telegram."
    saida = relatorio.para_texto() + relatorio.para_json()
    assert "987654321" not in saida
    assert "123456789" not in saida.replace(TOKEN, "")
    (config / "telegram.json").write_text("{ quebrado")
    assert item(rodar(mundo), "telegram.vinculos").nivel is Nivel.AVISO
    (config / "telegram.json").write_text(json.dumps({"versao": 1, "vinculos": {}, "codigos": {}}))
    assert "Nenhuma pessoa vinculou" in item(rodar(mundo), "telegram.vinculos").mensagem


# ---------------------------------------------------------------------------- o ambiente


def test_python_antigo_e_pouco_espaco(tmp_path: Path) -> None:
    itens = ambiente.verificar(tmp_path, tmp_path, (3, 11, 4), lambda p: 5 * 1024**3)
    assert [i.nivel for i in itens if i.id == "ambiente.python"] == [Nivel.ERRO]
    pouco = ambiente.verificar(tmp_path, tmp_path, (3, 12, 0), lambda p: 500 * 1024**2)
    assert {i.id: i.nivel for i in pouco}["ambiente.disco_cofre"] is Nivel.AVISO
    quase = ambiente.verificar(tmp_path, tmp_path, (3, 12, 0), lambda p: 50 * 1024**2)
    assert {i.id: i.nivel for i in quase}["ambiente.disco_estado"] is Nivel.ERRO
    bom = ambiente.verificar(tmp_path, tmp_path, (3, 13, 1), lambda p: 50 * 1024**3)
    assert all(i.nivel is Nivel.OK for i in bom)

    def quebra(_: Path) -> int:
        raise OSError("sem disco")

    assert {i.id: i.nivel for i in ambiente.verificar(tmp_path, tmp_path, None, quebra)}[
        "ambiente.disco_cofre"
    ] is Nivel.AVISO


def test_versao_do_karu_na_saida(mundo: dict[str, Path]) -> None:
    from karu import __version__

    assert f"Karu {__version__}." in item(rodar(mundo), "ambiente.karu").mensagem


# ---------------------------------------------------------------------------- o Syncthing


def test_conflitos_do_syncthing_sao_listados(mundo: dict[str, Path]) -> None:
    (mundo["cofre"] / ".stfolder").mkdir()
    notas = mundo["cofre"] / "usuario1" / "notas"
    (notas / "Receita.sync-conflict-20261118-101500-ABCDEFG.md").write_text("x")
    (notas / "Outra.sync-conflict-20261117-090000-HIJKLMN.md").write_text("x")
    relatorio = rodar(mundo)
    assert "marcada pelo Syncthing" in item(relatorio, "syncthing.pasta").mensagem
    achado = item(relatorio, "syncthing.conflitos")
    assert achado.nivel is Nivel.AVISO
    assert "2 arquivo(s)" in achado.mensagem
    assert achado.detalhes == (
        "usuario1/notas/Outra.sync-conflict-20261117-090000-HIJKLMN.md",
        "usuario1/notas/Receita.sync-conflict-20261118-101500-ABCDEFG.md",
    )
    assert "apague a outra" in (achado.proximo_passo or "")
    assert relatorio.codigo_de_saida == 0


def test_muitos_conflitos_listam_no_maximo_vinte(mundo: dict[str, Path]) -> None:
    for i in range(30):
        (mundo["cofre"] / "usuario1" / "notas" / f"N{i}.sync-conflict-2026-X.md").write_text("x")
    achado = item(rodar(mundo), "syncthing.conflitos")
    assert "30 arquivo(s)" in achado.mensagem
    assert len(achado.detalhes) == 20


def test_sem_syncthing_nao_e_problema(mundo: dict[str, Path]) -> None:
    relatorio = rodar(mundo)
    assert item(relatorio, "syncthing.pasta").nivel is Nivel.OK
    assert item(relatorio, "syncthing.conflitos").nivel is Nivel.OK


# ---------------------------------------------------------------------------- segredos e rede


def test_nenhum_segredo_na_saida(mundo: dict[str, Path]) -> None:
    for env in ({}, {"KARU_IA_CHAVE": CHAVE, "KARU_TELEGRAM_TOKEN": TOKEN}):
        relatorio = rodar(mundo, ambiente=env)
        assert item(relatorio, "ia.chave").nivel is Nivel.OK
        assert item(relatorio, "telegram.token").nivel is Nivel.OK
        for valor in (CHAVE, TOKEN, "SEGREDO", SENHA):
            assert valor not in relatorio.para_texto() + relatorio.para_json()


@pytest.mark.parametrize("instalada", [False, True])
def test_voz_neural(
    mundo: dict[str, Path], monkeypatch: pytest.MonkeyPatch, instalada: bool
) -> None:
    monkeypatch.setattr(ambiente, "find_spec", lambda nome: object() if instalada else None)
    voz = item(rodar(mundo), "ambiente.voz")
    assert voz.nivel is Nivel.OK
    assert voz.mensagem.endswith(
        "instalada" if instalada else "desligada, usando a voz do navegador"
    )


def test_formato_dos_segredos(mundo: dict[str, Path]) -> None:
    invalido = "valor a ocultar"
    mundo["chave"].write_text(invalido)
    mundo["token"].write_text(invalido)
    relatorio = rodar(mundo)
    assert item(relatorio, "ia.chave").nivel is Nivel.ERRO
    assert item(relatorio, "telegram.token").nivel is Nivel.ERRO
    assert invalido not in relatorio.para_texto() + relatorio.para_json()


def test_cli_json_e_texto_sem_segredos(
    mundo: dict[str, Path], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KARU_IA_CHAVE", CHAVE)
    monkeypatch.setenv("KARU_TELEGRAM_TOKEN", TOKEN)
    registro = backup.caminho_registro(mundo["cofre"], mundo["estado"])
    registro.write_text(
        json.dumps(
            {
                "versao": 1,
                "iniciado_em": "2026-11-18T12:00:00Z",
                "ultimo_sucesso_em": datetime.now(UTC).isoformat(),
            }
        )
    )
    args = ["doctor", "--cofre", str(mundo["cofre"]), "--estado", str(mundo["estado"]),
            "--portal", str(mundo["portal"]), "--chave-arquivo", str(mundo["chave"]),
            "--token-arquivo", str(mundo["token"])]  # fmt: skip
    assert cli.principal(args) == 0
    texto = capsys.readouterr().out
    assert "Tudo certo por aqui" in texto
    assert cli.principal([*args, "--json"]) == 0
    bruto = capsys.readouterr().out
    dados = json.loads(bruto)
    assert dados["versao"] == 1
    assert dados["ok"] is True
    assert dados["resumo"]["erros"] == 0
    assert {"id", "area", "nivel", "mensagem", "proximo_passo", "detalhes"} == set(
        dados["itens"][0]
    )
    for valor in (CHAVE, TOKEN, "SEGREDO"):
        assert valor not in texto + bruto


def test_cli_com_erro_sai_com_um(
    mundo: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    (mundo["cofre"] / "_karu" / "credenciais.json").chmod(0o666)
    args = ["doctor", "--cofre", str(mundo["cofre"]), "--estado", str(mundo["estado"]),
            "--portal", str(mundo["portal"])]  # fmt: skip
    assert cli.principal(args) == 1
    assert "❌" in capsys.readouterr().out
    assert cli.principal([*args, "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_sem_rede_por_padrao(mundo: dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    chamado: list[object] = []
    monkeypatch.setattr(rede, "conectar_tls", lambda *a: chamado.append(a))
    relatorio = rodar(mundo, conectar=lambda *a: chamado.append(a))
    assert chamado == []
    assert not any(i.area == rede.AREA for i in relatorio.itens)


def test_rede_testa_so_a_conexao_e_nunca_envia_nada(mundo: dict[str, Path]) -> None:
    chamadas: list[tuple[str, int, float]] = []

    def conectar(host: str, porta: int, tempo_limite: float) -> None:
        chamadas.append((host, porta, tempo_limite))
        if host == "api.telegram.org":
            raise OSError("sem rota")

    relatorio = rodar(
        mundo, rede=True, conectar=conectar, ambiente={"KARU_IA_CHAVE": CHAVE},
        url_provedor="https://api.exemplo.test:8443/v1",
    )  # fmt: skip
    assert chamadas == [
        ("api.exemplo.test", 8443, rede.TEMPO_LIMITE),
        ("api.telegram.org", 443, rede.TEMPO_LIMITE),
    ]
    assert item(relatorio, "rede.provedor").nivel is Nivel.OK
    assert item(relatorio, "rede.telegram").nivel is Nivel.AVISO
    assert "api.exemplo.test" in item(relatorio, "rede.provedor").mensagem
    assert CHAVE not in relatorio.para_texto() + relatorio.para_json()
    assert "sem rota" not in relatorio.para_texto()  # a causa crua não vai para a saída
    assert relatorio.codigo_de_saida == 0  # a rede é opcional: falhar não vira ❌


def test_a_conexao_real_nao_envia_requisicao() -> None:
    import inspect

    fonte = inspect.getsource(rede.conectar_tls)
    for proibido in (".send", ".sendall", "urlopen", "request", "Authorization", "Bearer"):
        assert proibido not in fonte
    corpo = Path(rede.__file__).read_text(encoding="utf-8")
    for proibido in ("urlopen", "http.client", "requests", "httpx", "Authorization", "Bearer"):
        assert proibido not in corpo


def test_um_verificador_que_quebra_nao_derruba_os_outros(
    mundo: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    def quebra(*a: object, **k: object) -> list[Item]:
        raise RuntimeError("detalhe interno SEGREDO-INTERNO")

    monkeypatch.setattr(portal, "verificar", quebra)
    relatorio = rodar(mundo)
    achado = item(relatorio, "portal.falha")
    assert achado.nivel is Nivel.ERRO
    assert "SEGREDO-INTERNO" not in relatorio.para_texto() + relatorio.para_json()
    assert item(relatorio, "cofre.config").nivel is Nivel.OK
    assert relatorio.codigo_de_saida == 1


def test_json_e_texto_cobrem_os_mesmos_itens(mundo: dict[str, Path]) -> None:
    relatorio = rodar(mundo, chave_arquivo=None)
    dados = json.loads(relatorio.para_json())
    assert [i["id"] for i in dados["itens"]] == [i.id for i in relatorio.itens]
    texto = relatorio.para_texto()
    for i in relatorio.itens:
        assert i.mensagem in texto
    assert dados["resumo"]["avisos"] == relatorio.contar(Nivel.AVISO)
    assert date(2026, 11, 19).isoformat() == "2026-11-19"
    assert timedelta(days=1).days == 1


# ---------------------------------------------------------------------------- ferramentas de fora


def _sonda(ffmpeg: str | None, whisper: bool = True) -> Any:
    return lambda: dependencias.Sonda(ffmpeg, whisper)


def test_ffmpeg_novo_e_whisper_prontos(mundo: dict[str, Path]) -> None:
    relatorio = rodar(mundo)
    assert item(relatorio, "dependencias.ffmpeg").mensagem == "ffmpeg 8.0."
    assert item(relatorio, "dependencias.ffmpeg").nivel is Nivel.OK
    assert item(relatorio, "dependencias.whisper").nivel is Nivel.OK
    assert item(relatorio, "dependencias.ffmpeg").area == "As ferramentas de fora"


@pytest.mark.parametrize("linha", ["ffmpeg version 6.1.1-3ubuntu5", "ffmpeg version n4.4.2"])
def test_ffmpeg_antigo_vira_aviso_sem_derrubar(mundo: dict[str, Path], linha: str) -> None:
    relatorio = rodar(mundo, sonda=_sonda(linha))
    achado = item(relatorio, "dependencias.ffmpeg")
    assert achado.nivel is Nivel.AVISO
    assert "antigo" in achado.mensagem
    assert achado.proximo_passo is not None
    assert relatorio.codigo_de_saida == 0


@pytest.mark.parametrize("linha", ["ffmpeg version 7.0", "ffmpeg version n7.1.2"])
def test_ffmpeg_na_versao_recomendada_ou_acima_esta_ok(mundo: dict[str, Path], linha: str) -> None:
    assert item(rodar(mundo, sonda=_sonda(linha)), "dependencias.ffmpeg").nivel is Nivel.OK


def test_ffmpeg_de_desenvolvimento_nao_vira_aviso(mundo: dict[str, Path]) -> None:
    relatorio = rodar(mundo, sonda=_sonda("ffmpeg version N-118000-gabcdef"))
    achado = item(relatorio, "dependencias.ffmpeg")
    assert achado.nivel is Nivel.OK
    assert "não reconheci" in achado.mensagem


def test_sem_ffmpeg_nem_whisper_e_so_informacao(mundo: dict[str, Path]) -> None:
    relatorio = rodar(mundo, sonda=_sonda(None, False))
    assert item(relatorio, "dependencias.ffmpeg").nivel is Nivel.OK
    assert item(relatorio, "dependencias.whisper").nivel is Nivel.OK
    assert "desligada" in item(relatorio, "dependencias.ffmpeg").mensagem
    assert relatorio.codigo_de_saida == 0


def test_sondar_sem_ffmpeg_na_maquina(monkeypatch: pytest.MonkeyPatch) -> None:
    def _sem_ffmpeg(*_a: Any, **_k: Any) -> Any:
        raise FileNotFoundError("ffmpeg")

    monkeypatch.setattr(dependencias.subprocess, "run", _sem_ffmpeg)
    assert dependencias.sondar().ffmpeg is None
