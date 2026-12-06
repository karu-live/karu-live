"""Coleta sob demanda do marcador ak3, pela mesma porta de escrita da caixa de entrada."""

from __future__ import annotations

import hashlib
import imaplib
import os
import re
import ssl
from collections.abc import Callable
from datetime import datetime
from email import policy
from email.parser import BytesParser
from functools import partial
from html.parser import HTMLParser

from karu.escrita import Escritor
from karu.membros import ErroMembros, Pessoa
from karu.nucleo.cofre import Cofre, autoria_pessoa
from karu.telegram.captura import titulo_da

LIMITE_LOTE = 20
LIMITE_EMAIL = 512 * 1024


class ErroColeta(Exception):
    """A coleta precisa ser retomada. A mensagem nunca inclui detalhes do Gmail."""


class _TextoHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.partes: list[str] = []
        self._oculto: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"} and self._oculto is None:
            self._oculto = tag
        elif tag in {"br", "p", "div", "li", "tr", "blockquote", "h1", "h2", "h3"}:
            self.partes.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == self._oculto:
            self._oculto = None

    def handle_data(self, data: str) -> None:
        if self._oculto is None:
            self.partes.append(data)


def _montar(bruto: bytes, pessoa: Pessoa, agora: datetime) -> bytes:
    email = BytesParser(policy=policy.default).parsebytes(bruto)
    titulo = titulo_da(str(email.get("Subject") or "E-mail sem assunto"))
    parte = email.get_body(preferencelist=("plain", "html"))
    corpo = parte.get_content(errors="replace") if parte is not None else ""
    if not isinstance(corpo, str):
        corpo = ""
    if parte is not None and parte.get_content_subtype() == "html":
        leitor = _TextoHTML()
        leitor.feed(corpo)
        leitor.close()
        corpo = "".join(leitor.partes)
    corpo = corpo.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    remetente = " ".join(str(email.get("From", "")).split()).replace("\x00", "")
    # O texto de terceiros fica em uma seção própria, sem links ou cabeçalhos ativos.
    texto = f"De: {remetente}\n\n{corpo.strip()}"
    cerca = "~" * max(3, 1 + max((len(m[0]) for m in re.finditer(r"~+", texto)), default=0))
    nota = (
        f"---\ntipo: nota\nambiente: {pessoa.ambiente}\nautor: {pessoa.id}\n"
        f'criado: "{agora:%Y-%m-%dT%H:%M}"\norigem: gmail\n---\n\n'
        f"# {titulo}\n\n## E-mail importado\n\n{cerca}\n{texto}\n{cerca}\n"
    )
    return nota.encode("utf-8", errors="replace")


def _confirmar(status: str) -> None:
    if status != "OK":
        raise ErroColeta("Falha na coleta do Gmail")


def _ja_importado(nucleo: Cofre, caminho: str) -> bool:
    return any(
        evento["tipo"] == "criar"
        and evento.get("canal") == "gmail"
        and evento["caminho"] == caminho
        for evento in nucleo.recibos()
    )


def _importar(
    caixa: imaplib.IMAP4,
    uid: str,
    conta: str,
    nucleo: Cofre,
    pessoa: Pessoa,
    agora: Callable[[], datetime],
    importados: set[str],
) -> bool:
    status, dados = caixa.uid("FETCH", uid, "(X-GM-MSGID RFC822.SIZE)")
    _confirmar(status)
    meta = b" ".join(item for item in dados if isinstance(item, bytes))
    identificador = re.search(rb"\bX-GM-MSGID ([0-9]{1,20})\b", meta)
    tamanho = re.search(rb"\bRFC822\.SIZE ([0-9]{1,16})\b", meta)
    if identificador is None or tamanho is None:
        raise ErroColeta("Resposta incompleta do Gmail")
    chave = hashlib.sha256(conta.casefold().encode() + b"\x00" + identificador[1]).hexdigest()
    caminho = f"inbox/gmail-{chave[:32]}.md"
    novo = False
    if caminho not in importados:
        if int(tamanho[1]) > LIMITE_EMAIL:
            raise ErroColeta("E-mail maior que o limite de coleta")
        status, dados = caixa.uid("FETCH", uid, "(BODY.PEEK[])")
        _confirmar(status)
        bruto = next((item[1] for item in dados if isinstance(item, tuple)), None)
        if not bruto or len(bruto) > LIMITE_EMAIL:
            raise ErroColeta("E-mail indisponível ou maior que o limite de coleta")
        try:
            nucleo.criar_como_pessoa(
                caminho,
                _montar(bruto, pessoa, agora()),
                autoria_pessoa(pessoa.id),
                ambiente=pessoa.ambiente,
                canal="gmail",
            )
            novo = True
        except FileExistsError:
            if not _ja_importado(nucleo, caminho):
                raise
        importados.add(caminho)

    status, _ = caixa.uid("STORE", uid, "+X-GM-LABELS", "(ak3/processado)")
    _confirmar(status)
    status, _ = caixa.uid("STORE", uid, "-X-GM-LABELS", "(ak3)")
    _confirmar(status)
    return novo


def _coletar(
    escritor: Escritor,
    conta: str,
    senha: str,
    pessoa: Pessoa,
    *,
    agora: Callable[[], datetime] = datetime.now,
) -> int:
    try:
        with imaplib.IMAP4_SSL(
            "imap.gmail.com", ssl_context=ssl.create_default_context(), timeout=15
        ) as caixa:
            _confirmar(caixa.login(conta, senha)[0])
            _confirmar(caixa.select("ak3")[0])
            status, dados = caixa.uid("SEARCH", "ALL")
            _confirmar(status)
            if not dados or dados[0] is None:
                raise ErroColeta("Resposta incompleta do Gmail")
            ids = dados[0].split()[:LIMITE_LOTE]
            if any(re.fullmatch(rb"[1-9][0-9]{0,9}", uid) is None for uid in ids):
                raise ErroColeta("Identificador inválido do Gmail")
            if not ids:
                return 0
            nucleo = escritor.nucleo()
            importados = {
                str(evento["caminho"])
                for evento in nucleo.recibos()
                if evento["tipo"] == "criar" and evento.get("canal") == "gmail"
            }
            total = 0
            falhou = False
            for uid in ids:
                try:
                    total += _importar(
                        caixa, uid.decode("ascii"), conta, nucleo, pessoa, agora, importados
                    )
                except (ErroColeta, ValueError, LookupError):
                    falhou = True
            if falhou:
                raise ErroColeta("A coleta do Gmail ficou incompleta")
            return total
    except (imaplib.IMAP4.error, ErroMembros, OSError, ValueError, LookupError):
        raise ErroColeta("Não consegui coletar do Gmail") from None


def configurar(escritor: Escritor) -> Callable[[Pessoa], int] | None:
    conta = os.environ.get("KARU_GMAIL_USUARIO", "").strip()
    senha = os.environ.get("KARU_GMAIL_SENHA_APP", "").replace(" ", "")
    if not conta or not senha:
        return None
    return partial(_coletar, escritor, conta, senha)
