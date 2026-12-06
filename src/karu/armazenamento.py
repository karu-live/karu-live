"""Servidor local, só de leitura, para os originais guardados fora do cofre.

O Portal pode estar na VPS e o arquivo no disco de quem navega. A pessoa roda este servidor no
próprio computador (`karu armazenamento`) e o Portal aponta os links dos originais para
`http://127.0.0.1:<porta>/<caminho relativo>`. Nada aqui sai da máquina: escuta só em loopback.
"""

import base64
import hashlib
import html
import os
import re
import stat
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from karu.nucleo.arquivos import pai, validar_relativo

PORTA_PADRAO = 8787
_BLOCO = 1024 * 256

# Só tipos que o navegador mostra sem executar nada. Outro tipo vira download genérico;
# HTML e SVG ficam de fora de propósito (rodariam script na origem local).
_TIPOS = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".mp4": "video/mp4",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".epub": "application/epub+zip",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
_INLINE = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp3", ".wav", ".mp4", ".txt", ".md"}


# Visual da lista, no estilo do Karu. Fica num <style> com hash na CSP: a página não tem script.
_ESTILO = (
    ":root{color-scheme:light dark;--f:#f3f4f2;--t:#0e1116;--s:#45524b;--a:#195ca0;--b:#d1deec}"
    "@media(prefers-color-scheme:dark){:root{--f:#10151c;--t:#e8ebf0;--s:#9aa6b4;"
    "--a:#6db3ec;--b:#2a3646}}"
    "body{margin:0;padding:1rem 1.25rem;background:var(--f);color:var(--t);"
    "font:16px/1.5 system-ui,sans-serif}"
    "h1{font-size:1.15rem;margin:0 0 .75rem;word-break:break-all}"
    "ul{list-style:none;margin:0;padding:0}"
    "li{border-bottom:1px solid var(--b)}"
    "a{display:block;padding:.45rem .25rem;color:var(--a);text-decoration:none;"
    "word-break:break-word}"
    "a:hover{text-decoration:underline}"
    "p{margin:0 0 .5rem;color:var(--s)}"
)
_HASH_ESTILO = "sha256-" + base64.b64encode(hashlib.sha256(_ESTILO.encode()).digest()).decode()


class ErroArmazenamento(ValueError):
    """Configuração inválida do servidor de originais."""


def validar_pasta(pasta: Path) -> Path:
    real = pasta.expanduser().resolve()
    if not real.is_dir():
        raise ErroArmazenamento("A pasta dos originais não existe.")
    return real


def _caminho_do_pedido(alvo: str) -> str | None:
    """Caminho relativo seguro a partir do alvo do pedido, ou None se for recusado."""
    partes = urlsplit(alvo)
    if partes.query or partes.fragment or not partes.path.startswith("/"):
        return None
    bruto = partes.path[1:]
    if "%00" in bruto or "%2f" in bruto.lower() or "%5c" in bruto.lower():
        return None
    relativo = unquote(bruto).rstrip("/")
    if not relativo:
        return ""  # a própria pasta dos originais
    try:
        validar_relativo(relativo)
    except ValueError:
        return None
    return relativo


def _resolver(raiz: Path, relativo: str) -> str | None:
    """Segue links simbólicos só quando o destino real continua dentro da pasta dos originais.

    Devolve o caminho relativo já sem nenhum link no meio (aí a abertura por descritor volta a
    recusar qualquer link), ou None se o destino não existe ou sai da pasta.
    """
    try:
        real = (raiz / relativo).resolve(strict=True)
        final = real.relative_to(raiz).as_posix()
    except (OSError, ValueError, RuntimeError):
        return None
    if final == ".":
        return ""
    try:
        validar_relativo(final)  # o destino também não pode ser oculto
    except ValueError:
        return None
    return final


def _pagina_da_pasta(raiz: Path, relativo: str) -> bytes | None:
    """Lista da pasta: só nomes que o servidor entregaria (sem ocultos e sem destinos de fora)."""
    pasta = raiz / relativo if relativo else raiz
    try:
        nomes = sorted(os.listdir(pasta), key=str.casefold)
    except OSError:
        return None
    linhas = []
    for nome in nomes:
        if nome.startswith("."):
            continue
        filho = f"{relativo}/{nome}" if relativo else nome
        destino = _resolver(raiz, filho)
        if destino is None:
            continue
        eh_pasta = (raiz / destino).is_dir() if destino else True
        href = "/" + quote(filho) + ("/" if eh_pasta else "")
        rotulo = html.escape(nome + ("/" if eh_pasta else ""))
        alvo = "" if eh_pasta else ' target="_blank" rel="noopener noreferrer"'
        linhas.append(f'<li><a href="{href}"{alvo}>{rotulo}</a></li>')
    titulo = html.escape("/" + relativo)
    acima = ""
    if relativo:
        topo = relativo.rpartition("/")[0]
        acima = f'<p><a href="/{quote(topo)}{"/" if topo else ""}">↑ pasta acima</a></p>'
    corpo = (
        '<!doctype html><html lang="pt-BR"><meta charset="utf-8">'
        f"<title>{titulo}</title><style>{_ESTILO}</style><body><h1>{titulo}</h1>{acima}<ul>{''.join(linhas)}</ul></body>"
    )
    return corpo.encode()


def validar_portal(portal: str | None) -> str | None:
    """Origem do Portal que pode exibir a lista num quadro (esquema + endereço, sem caminho)."""
    if portal is None:
        return None
    partes = urlsplit(portal)
    if (
        partes.scheme not in ("http", "https")
        or not partes.hostname
        or partes.path not in ("", "/")
        or partes.query
        or partes.fragment
        or partes.username
        or partes.password
        or not re.fullmatch(r"[A-Za-z0-9.-]+(:\d{1,5})?", partes.netloc)
    ):
        raise ErroArmazenamento("O endereço do Portal deve ser só http(s)://nome[:porta].")
    return f"{partes.scheme}://{partes.netloc}"


def criar_manipulador(
    raiz: Path, hosts: frozenset[str], portal: str | None = None
) -> type[BaseHTTPRequestHandler]:
    # Só o Portal indicado pode exibir estas páginas num quadro; sem ele, ninguém.
    quadro = f"frame-ancestors {portal or "'none'"}"

    class Manipulador(BaseHTTPRequestHandler):
        server_version = "karu-armazenamento"
        sys_version = ""
        protocol_version = "HTTP/1.0"

        def log_message(self, format: str, *args: object) -> None:
            return  # nenhum caminho de arquivo vai para log

        def _recusar(self, status: HTTPStatus) -> None:
            corpo = b""
            self.send_response(status)
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

        def _listar(self, relativo: str, enviar_corpo: bool) -> None:
            pagina = _pagina_da_pasta(raiz, relativo)
            if pagina is None:
                return self._recusar(HTTPStatus.NOT_FOUND)
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(pagina)))
            # Sem script, sem recurso externo: a lista é só texto e links.
            self.send_header(
                "Content-Security-Policy",
                f"default-src 'none'; style-src '{_HASH_ESTILO}'; base-uri 'none'; {quadro}",
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            # Só nomes e links; o Portal precisa testar (sem ler) se este servidor responde.
            self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
            self.send_header("Cache-Control", "private, no-store")
            self.end_headers()
            if enviar_corpo:
                self.wfile.write(pagina)

        def _atender(self, enviar_corpo: bool) -> None:
            # Host fora da lista é DNS rebinding: um site de fora tentando ler o disco.
            if (self.headers.get("Host") or "").lower() not in hosts:
                return self._recusar(HTTPStatus.NOT_FOUND)
            relativo = _caminho_do_pedido(self.path)
            if relativo is None:
                return self._recusar(HTTPStatus.NOT_FOUND)
            destino = _resolver(raiz, relativo)
            if destino is None:
                return self._recusar(HTTPStatus.NOT_FOUND)
            if destino == "" or (raiz / destino).is_dir():
                return self._listar(destino, enviar_corpo)
            extensao = os.path.splitext(destino)[1].lower()
            try:
                with pai(raiz, destino) as (dir_fd, nome):
                    arquivo = os.open(nome, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dir_fd)
            except (OSError, ValueError):
                return self._recusar(HTTPStatus.NOT_FOUND)
            try:
                info = os.fstat(arquivo)
                if not stat.S_ISREG(info.st_mode):
                    return self._recusar(HTTPStatus.NOT_FOUND)
                tipo = _TIPOS.get(extensao, "application/octet-stream")
                disposicao = "inline" if extensao in _INLINE else "attachment"
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(info.st_size))
                self.send_header("Content-Disposition", f'{disposicao}; filename="download"')
                self.send_header("Content-Security-Policy", quadro)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cross-Origin-Resource-Policy", "same-origin")
                self.send_header("Cache-Control", "private, no-store")
                self.end_headers()
                if enviar_corpo:
                    while bloco := os.read(arquivo, _BLOCO):
                        self.wfile.write(bloco)
            finally:
                os.close(arquivo)

        def do_GET(self) -> None:
            self._atender(True)

        def do_HEAD(self) -> None:
            self._atender(False)

        def _metodo_nao_permitido(self) -> None:
            self.send_response(HTTPStatus.METHOD_NOT_ALLOWED)
            self.send_header("Allow", "GET, HEAD")
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _metodo_nao_permitido

    return Manipulador


def criar_servidor(
    pasta: Path, porta: int = PORTA_PADRAO, portal: str | None = None
) -> ThreadingHTTPServer:
    raiz = validar_pasta(pasta)
    origem = validar_portal(portal)
    if not 0 <= porta <= 65535:
        raise ErroArmazenamento("Porta inválida.")
    servidor = ThreadingHTTPServer(
        ("127.0.0.1", porta), criar_manipulador(raiz, frozenset(), origem)
    )
    efetiva = servidor.server_address[1]
    hosts = frozenset({f"127.0.0.1:{efetiva}", f"localhost:{efetiva}"})
    servidor.RequestHandlerClass = criar_manipulador(raiz, hosts, origem)
    return servidor


def servir(
    pasta: Path,
    porta: int,
    avisar: Callable[[str], None] = print,
    portal: str | None = None,
) -> int:
    try:
        servidor = criar_servidor(pasta, porta, portal)
    except (ErroArmazenamento, OSError) as erro:
        avisar(f"karu: {erro}")
        return 2
    endereco = f"http://127.0.0.1:{servidor.server_address[1]}"
    avisar(f"Originais em {endereco} (somente leitura). Ctrl+C sai.")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
    return 0
