import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from karu.nucleo import arquivos
from karu.nucleo.cofre import Cofre
from tests.contrato.ambientes import USUARIO1


def test_publicacao_so_expoe_bytes_completos(
    nucleo: Cofre, monkeypatch: pytest.MonkeyPatch
) -> None:
    nota = nucleo.cofre / "nota.md"
    nota.write_bytes(b"antigo")
    real = os.replace
    observados = []

    def observar(src, dst, **kwargs):
        if dst == "nota.md":
            observados.append(nota.read_bytes())
            # O temporário já está inteiro antes de publicar.
            assert arquivos.ler(kwargs["src_dir_fd"], src) == b"novo" * 100000
        return real(src, dst, **kwargs)

    monkeypatch.setattr(arquivos.os, "replace", observar)
    pid = nucleo.propor("nota.md", b"novo" * 100000, pediu_por=USUARIO1)
    nucleo.aprovar(pid, aprovador=USUARIO1)
    assert observados == [b"antigo"]
    assert nota.read_bytes() == b"novo" * 100000
    assert not list(nucleo.cofre.glob(".karu-*"))


def test_duas_escritas_nao_perdem_afazeres(nucleo: Cofre, monkeypatch: pytest.MonkeyPatch) -> None:
    (nucleo.cofre / USUARIO1).mkdir()
    nota = nucleo.cofre / f"{USUARIO1}/tarefas.md"
    nota.write_text("## 📋 Afazeres Rápidos\n", encoding="utf-8")
    real = Cofre._ler_nota
    barreira = threading.Barrier(2)

    def ler_devagar(self, rel):
        resultado = real(self, rel)
        time.sleep(0.02)
        return resultado

    monkeypatch.setattr(Cofre, "_ler_nota", ler_devagar)

    def escrever(nome: str) -> None:
        outra = Cofre(nucleo.cofre, nucleo.dados)
        barreira.wait(timeout=5)
        for i in range(5):
            outra.anotar_afazer(USUARIO1, f"{nome} {i}")

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(escrever, ["primeira", "segunda"]))
    assert nota.read_text().count("- [ ]") == 10
    assert len(nucleo.recibos()) == 10


def test_falha_na_publicacao_remove_temporario(
    nucleo: Cofre, monkeypatch: pytest.MonkeyPatch
) -> None:
    nota = nucleo.cofre / "nota.md"
    nota.write_bytes(b"original")
    pid = nucleo.propor("nota.md", b"novo", pediu_por=USUARIO1)

    def falhar(*args, **kwargs):
        raise OSError("falha sintética")

    monkeypatch.setattr(arquivos.os, "replace", falhar)
    with pytest.raises(OSError, match="sintética"):
        nucleo.aprovar(pid, aprovador=USUARIO1)
    assert nota.read_bytes() == b"original"
    assert not list(nucleo.cofre.glob(".karu-*"))


@pytest.mark.parametrize("alvo", ["nota", "diario"])
@pytest.mark.parametrize("operacao", ["criar", "aprovar", "desfazer"])
def test_r1_fsync_apos_publicar_restaura_nota_e_diario(
    nucleo: Cofre, monkeypatch: pytest.MonkeyPatch, alvo: str, operacao: str
) -> None:
    import stat

    from karu.nucleo.cofre import hash_bytes

    nota = nucleo.cofre / "nota.md"
    if operacao == "aprovar":
        nucleo.criar_nota("nota.md", "# Antes", ambiente=USUARIO1, origem="portal")
        proposta = nucleo.propor("nota.md", nota.read_bytes() + b"\nDepois\n", pediu_por=USUARIO1)

        def executar() -> str:
            return nucleo.aprovar(proposta, aprovador=USUARIO1)
    elif operacao == "desfazer":
        recibo = nucleo.criar_nota("nota.md", "# Antes", ambiente=USUARIO1, origem="portal")

        def executar() -> str:
            return nucleo.desfazer(recibo)
    else:

        def executar() -> str:
            return nucleo.criar_nota("nota.md", "# Nova", ambiente=USUARIO1, origem="portal")

    diario = nucleo.dados / "recibos.jsonl"
    nota_antes = nota.read_bytes() if nota.exists() else None
    diario_antes = diario.read_bytes() if diario.exists() else None
    eventos_antes = nucleo.recibos()
    real = os.fsync
    inode = (nucleo.cofre if alvo == "nota" else nucleo.dados).stat().st_ino
    falhas = []

    def falhar_uma_vez(fd: int) -> None:
        estado = os.fstat(fd)
        if stat.S_ISDIR(estado.st_mode) and estado.st_ino == inode and not falhas:
            falhas.append(True)
            # Prova que a injeção ocorre com a alteração já visível.
            if alvo == "nota":
                assert (nota.read_bytes() if nota.exists() else None) != nota_antes
            else:
                assert diario.read_bytes() != diario_antes
            raise OSError("fsync sintético após publicar")
        real(fd)

    monkeypatch.setattr(arquivos.os, "fsync", falhar_uma_vez)
    with pytest.raises(OSError, match="fsync sintético"):
        executar()
    assert falhas == [True]
    assert (nota.read_bytes() if nota.exists() else None) == nota_antes
    assert (diario.read_bytes() if diario.exists() else None) == diario_antes
    reaberto = Cofre(nucleo.cofre, nucleo.dados)
    assert reaberto.recibos() == eventos_antes
    aplicados = [e for e in reaberto.recibos() if e["tipo"] != "proposta"]
    if aplicados:
        assert aplicados[-1]["hash_depois"] == hash_bytes(nota_antes)
    # A falha não consome aprovação/recibo; uma nova tentativa completa tem hash correto.
    identificador = executar()
    evento = Cofre(nucleo.cofre, nucleo.dados).recibos()[-1]
    assert evento["id"] == identificador
    assert evento["hash_antes"] == hash_bytes(nota_antes)
    assert evento["hash_depois"] == hash_bytes(nota.read_bytes() if nota.exists() else None)


def test_r1_fsync_do_diario_na_proposta_nao_deixa_evento(
    nucleo: Cofre, monkeypatch: pytest.MonkeyPatch
) -> None:
    import stat

    nota = nucleo.cofre / "nota.md"
    nota.write_bytes(b"original")
    real = os.fsync
    falhas = []
    inode = nucleo.dados.stat().st_ino

    def falhar(fd: int) -> None:
        estado = os.fstat(fd)
        if stat.S_ISDIR(estado.st_mode) and estado.st_ino == inode and not falhas:
            falhas.append(True)
            raise OSError("fsync sintético após publicar proposta")
        real(fd)

    monkeypatch.setattr(arquivos.os, "fsync", falhar)
    with pytest.raises(OSError, match="fsync sintético"):
        nucleo.propor("nota.md", b"novo", pediu_por=USUARIO1)
    assert falhas == [True]
    assert nota.read_bytes() == b"original"
    assert Cofre(nucleo.cofre, nucleo.dados).recibos() == []
