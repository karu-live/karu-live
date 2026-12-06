"""O servidor local de originais: só lê, só de dentro da pasta, só do próprio computador."""

import http.client
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
import pytest_socket

from karu.armazenamento import ErroArmazenamento, criar_servidor


@pytest.fixture
def servidor(tmp_path: Path) -> Iterator[tuple[int, Path]]:
    pasta = tmp_path / "storage"
    (pasta / "documentos").mkdir(parents=True)
    (pasta / "documentos" / "laudo.pdf").write_bytes(b"%PDF-1.4 teste")
    (pasta / "documentos" / "nota.txt").write_text("acentuação ok", encoding="utf-8")
    (pasta / "documentos" / "pagina.html").write_text("<script>1</script>")
    (pasta / ".oculto").write_text("segredo")
    (tmp_path / "fora.txt").write_text("fora da pasta")
    (pasta / "atalho.txt").symlink_to(tmp_path / "fora.txt")
    (pasta / "pasta-fora").symlink_to(tmp_path)
    (pasta / "documentos" / "copia.pdf").symlink_to("laudo.pdf")  # link para dentro: vale
    (pasta / "atalho-documentos").symlink_to("documentos")
    (pasta / "documentos" / "<i>x.txt").write_text("nome com marcação")
    # A suíte proíbe rede; aqui só o loopback, que é tudo o que este servidor usa.
    pytest_socket.enable_socket()
    pytest_socket.socket_allow_hosts(["127.0.0.1"], allow_unix_socket=True)
    srv = criar_servidor(pasta, 0)
    fio = threading.Thread(target=srv.serve_forever, daemon=True)
    fio.start()
    yield srv.server_address[1], pasta
    srv.shutdown()
    srv.server_close()
    pytest_socket.disable_socket(allow_unix_socket=True)


def pedir(porta: int, alvo: str, *, metodo: str = "GET", host: str | None = None):
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=5)
    con.putrequest(metodo, alvo, skip_host=True)
    con.putheader("Host", host or f"127.0.0.1:{porta}")
    con.endheaders()
    resposta = con.getresponse()
    corpo = resposta.read()
    con.close()
    return resposta, corpo


def test_entrega_pdf_e_texto_com_codificacao(servidor: tuple[int, Path]) -> None:
    porta, _ = servidor
    resposta, corpo = pedir(porta, "/documentos/laudo.pdf")
    assert resposta.status == 200
    assert corpo == b"%PDF-1.4 teste"
    assert resposta.getheader("Content-Type") == "application/pdf"
    assert resposta.getheader("X-Content-Type-Options") == "nosniff"
    assert resposta.getheader("Access-Control-Allow-Origin") is None
    resposta, corpo = pedir(porta, "/documentos/nota.txt")
    assert resposta.getheader("Content-Type") == "text/plain; charset=utf-8"
    assert corpo.decode() == "acentuação ok"


def test_head_nao_envia_corpo(servidor: tuple[int, Path]) -> None:
    porta, _ = servidor
    resposta, corpo = pedir(porta, "/documentos/laudo.pdf", metodo="HEAD")
    assert resposta.status == 200
    assert corpo == b""


def test_html_nunca_e_mostrado_na_pagina(servidor: tuple[int, Path]) -> None:
    porta, _ = servidor
    resposta, _ = pedir(porta, "/documentos/pagina.html")
    assert resposta.getheader("Content-Type") == "application/octet-stream"
    assert resposta.getheader("Content-Disposition").startswith("attachment")


@pytest.mark.parametrize(
    "alvo",
    [
        "/../fora.txt",
        "/documentos/../../fora.txt",
        "/%2e%2e/fora.txt",
        "/documentos%2f..%2f..%2ffora.txt",
        "/.oculto",
        "/atalho.txt",
        "/nao-existe.pdf",
        "/documentos/laudo.pdf?x=1",
        "/documentos/laudo.pdf%00.txt",
        "//etc/passwd",
        "/documentos\\laudo.pdf",
    ],
)
def test_recusa_tudo_fora_do_combinado(servidor: tuple[int, Path], alvo: str) -> None:
    porta, _ = servidor
    resposta, corpo = pedir(porta, alvo)
    assert resposta.status == 404
    assert corpo == b""


def test_recusa_host_de_outro_site(servidor: tuple[int, Path]) -> None:
    porta, _ = servidor
    resposta, _ = pedir(porta, "/documentos/laudo.pdf", host=f"atacante.example:{porta}")
    assert resposta.status == 404


def test_so_le(servidor: tuple[int, Path]) -> None:
    porta, pasta = servidor
    for metodo in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS"):
        resposta, _ = pedir(porta, "/documentos/laudo.pdf", metodo=metodo)
        assert resposta.status == 405
    assert (pasta / "documentos" / "laudo.pdf").read_bytes() == b"%PDF-1.4 teste"


def test_escuta_so_em_loopback(tmp_path: Path) -> None:
    pytest_socket.enable_socket()
    pytest_socket.socket_allow_hosts(["127.0.0.1"], allow_unix_socket=True)
    srv = criar_servidor(tmp_path, 0)
    try:
        assert srv.server_address[0] == "127.0.0.1"
    finally:
        srv.server_close()
        pytest_socket.disable_socket(allow_unix_socket=True)


def test_pasta_inexistente(tmp_path: Path) -> None:
    with pytest.raises(ErroArmazenamento):
        criar_servidor(tmp_path / "nao-existe", 0)


def test_segue_link_simbolico_que_fica_dentro_da_pasta(servidor: tuple[int, Path]) -> None:
    porta, _ = servidor
    resposta, corpo = pedir(porta, "/documentos/copia.pdf")
    assert resposta.status == 200
    assert corpo == b"%PDF-1.4 teste"
    resposta, corpo = pedir(porta, "/atalho-documentos/laudo.pdf")
    assert resposta.status == 200
    assert corpo == b"%PDF-1.4 teste"


@pytest.mark.parametrize("alvo", ["/pasta-fora", "/pasta-fora/", "/pasta-fora/fora.txt"])
def test_link_simbolico_para_fora_continua_recusado(servidor: tuple[int, Path], alvo: str) -> None:
    porta, _ = servidor
    resposta, corpo = pedir(porta, alvo)
    assert resposta.status == 404
    assert corpo == b""


def test_lista_a_pasta_raiz_e_as_subpastas(servidor: tuple[int, Path]) -> None:
    porta, _ = servidor
    resposta, corpo = pedir(porta, "/")
    assert resposta.status == 200
    assert resposta.getheader("Content-Type") == "text/html; charset=utf-8"
    assert "default-src 'none'" in resposta.getheader("Content-Security-Policy")
    pagina = corpo.decode()
    assert 'href="/documentos/"' in pagina
    assert 'href="/atalho-documentos/"' in pagina
    assert "oculto" not in pagina  # ocultos nunca aparecem
    assert "atalho.txt" not in pagina  # destino fora da pasta
    assert "pasta-fora" not in pagina
    for alvo in ("/documentos", "/documentos/"):
        resposta, corpo = pedir(porta, alvo)
        assert resposta.status == 200
        assert 'href="/documentos/laudo.pdf"' in corpo.decode()


def test_nomes_na_lista_saem_escapados(servidor: tuple[int, Path]) -> None:
    porta, _ = servidor
    _, corpo = pedir(porta, "/documentos/")
    pagina = corpo.decode()
    assert "<i>x" not in pagina
    assert "&lt;i&gt;x.txt" in pagina
    assert "%3Ci%3Ex.txt" in pagina


def test_lista_de_pasta_tambem_responde_head_sem_corpo(servidor: tuple[int, Path]) -> None:
    porta, _ = servidor
    resposta, corpo = pedir(porta, "/documentos/", metodo="HEAD")
    assert resposta.status == 200
    assert corpo == b""


def _servir_com_portal(pasta: Path, portal: str | None):
    pytest_socket.enable_socket()
    pytest_socket.socket_allow_hosts(["127.0.0.1"], allow_unix_socket=True)
    srv = criar_servidor(pasta, 0, portal)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_sem_portal_ninguem_pode_exibir_a_lista_num_quadro(servidor: tuple[int, Path]) -> None:
    porta, _ = servidor
    resposta, corpo = pedir(porta, "/")
    csp = resposta.getheader("Content-Security-Policy")
    assert "frame-ancestors 'none'" in csp
    assert "<style>" in corpo.decode()
    assert "style-src 'sha256-" in csp
    assert "<script" not in corpo.decode()
    # O Portal testa sem ler se o servidor responde; a lista precisa deixar. Arquivos, não.
    assert resposta.getheader("Cross-Origin-Resource-Policy") == "cross-origin"
    arquivo, _ = pedir(porta, "/documentos/laudo.pdf")
    assert arquivo.getheader("Cross-Origin-Resource-Policy") == "same-origin"


def test_so_o_portal_indicado_pode_exibir_a_lista_e_os_arquivos(tmp_path: Path) -> None:
    pasta = tmp_path / "armazem"
    pasta.mkdir()
    (pasta / "a.pdf").write_bytes(b"%PDF")
    srv = _servir_com_portal(pasta, "https://karu.exemplo/")
    try:
        porta = srv.server_address[1]
        lista, _ = pedir(porta, "/")
        arquivo, _ = pedir(porta, "/a.pdf")
        for resposta in (lista, arquivo):
            assert "frame-ancestors https://karu.exemplo" in resposta.getheader(
                "Content-Security-Policy"
            )
        _, corpo = pedir(porta, "/")
        assert 'href="/a.pdf" target="_blank" rel="noopener noreferrer"' in corpo.decode()
    finally:
        srv.shutdown()
        srv.server_close()
        pytest_socket.disable_socket(allow_unix_socket=True)


@pytest.mark.parametrize(
    "portal",
    [
        "ftp://x",
        "karu.exemplo",
        "https://karu.exemplo/caminho",
        "https://u:s@karu.exemplo",
        "https://karu.exemplo/?a=1",
        "https://karu.exemplo; script-src *",
    ],
)
def test_recusa_endereco_de_portal_invalido(tmp_path: Path, portal: str) -> None:
    with pytest.raises(ErroArmazenamento):
        criar_servidor(tmp_path, 0, portal)
