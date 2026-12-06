"""Entrada sem eco, teste opcional e publicação atômica dos arquivos locais."""

from __future__ import annotations

import argparse
import fcntl
import getpass
import json
import os
import secrets
import stat
import sys
import warnings
from collections.abc import Callable
from contextlib import suppress
from datetime import date
from pathlib import Path

from karu.configuracao import PENDENCIA_IA, ler_ia, pasta_config, validar_ia
from karu.ia.chave import valida
from karu.ia.custo import (
    PRECO_DESCONHECIDO,
    Controle,
    ProvedorGuardado,
    TetoEstourado,
    Tetos,
    carregar_precos,
)
from karu.ia.orcamento import Orcamento
from karu.ia.provedor import (
    MODELO_PADRAO,
    URL_PADRAO,
    Configuracao,
    ErroProvedor,
    ProvedorOpenAI,
    Texto,
    TransporteHttp,
)
from karu.sessoes import estado_padrao, validar_estado
from karu.telegram import cliente
from karu.telegram.token import mascarar, valido


def argumentos(parser: argparse.ArgumentParser, *, ia: bool) -> None:
    parser.add_argument("--cofre", type=Path, help="cofre que deve ficar fora da configuração")
    parser.add_argument("--stdin", action="store_true", help="lê o segredo da entrada padrão")
    parser.add_argument("--sem-teste", action="store_true", help="pula a verificação pela rede")
    if ia:
        parser.add_argument("--url", help="URL base da API")
        parser.add_argument("--modelo", help="identificador do modelo")
        parser.add_argument("--estado", type=Path, help="estado local para contabilizar o teste")
        parser.add_argument("--precos-arquivo", type=Path, help="tabela de preços por modelo")


def _entrada(rotulo: str, stdin: bool) -> str:
    if stdin:
        linha = sys.stdin.readline(1026)
        return linha.strip() if len(linha) < 1026 else ""
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(f"{rotulo}: ").strip()


def _existe_seguro(fd: int, nome: str) -> bool:
    try:
        info = os.stat(nome, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
        raise ValueError
    return True


def _gravar(fd: int, nome: str, texto: str, existente: bool) -> None:
    temporario = ".config-" + secrets.token_hex(16)
    descritor = os.open(temporario, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd)
    try:
        with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
            os.fchmod(arquivo.fileno(), 0o600)
            arquivo.write(texto + "\n")
            arquivo.flush()
            os.fsync(arquivo.fileno())
        if existente:
            os.replace(temporario, nome, src_dir_fd=fd, dst_dir_fd=fd)
        else:
            os.link(temporario, nome, src_dir_fd=fd, dst_dir_fd=fd)
        os.fsync(fd)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(temporario, dir_fd=fd)


def _salvar(
    args: argparse.Namespace,
    arquivos: dict[str, str],
    previa: dict[str, str] | None,
) -> bool:
    pasta = pasta_config()
    if args.cofre is not None and pasta.resolve().is_relative_to(args.cofre.resolve()):
        print("A configuração precisa ficar fora do cofre.", file=sys.stderr)
        return False
    pasta.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(pasta, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            print("A pasta ~/.config/karu precisa ser sua e ter permissão 700.", file=sys.stderr)
            return False
        fcntl.flock(fd, fcntl.LOCK_EX)
        if previa is not None and previa != ler_ia(args.cofre):
            print(
                "O provedor mudou durante a configuração. Rode o comando novamente.",
                file=sys.stderr,
            )
            return False
        existentes = {nome: _existe_seguro(fd, nome) for nome in arquivos}
        if any(existentes.values()):
            try:
                with open("/dev/tty", encoding="utf-8") as terminal:
                    print("Já existe configuração. Substituir? [s/N] ", end="", file=sys.stderr)
                    confirmado = terminal.readline().strip().lower() == "s"
            except OSError:
                confirmado = False
            if not confirmado:
                print("A configuração existente foi preservada.", file=sys.stderr)
                return False
        # Uma interrupção entre chave e provedor bloqueia a leitura do par até nova configuração.
        transacao = previa is not None
        if transacao and not _existe_seguro(fd, PENDENCIA_IA):
            _gravar(fd, PENDENCIA_IA, "", False)
        for nome, texto in arquivos.items():
            _gravar(fd, nome, texto, existentes[nome])
        if transacao:
            os.unlink(PENDENCIA_IA, dir_fd=fd)
            os.fsync(fd)
        return True
    finally:
        os.close(fd)


def _testar_ia(args: argparse.Namespace, chave: str, url: str, modelo: str) -> None:
    estado = args.estado or estado_padrao()
    if args.cofre is not None:
        estado = validar_estado(estado, args.cofre)
    tabela = carregar_precos(args.precos_arquivo)
    controle = Controle(
        Tetos.do_ambiente(), tabela.get(modelo, PRECO_DESCONHECIDO), Orcamento(estado, date.today)
    )
    provedor = ProvedorOpenAI(Configuracao(modelo, url), TransporteHttp(chave), chave=chave)
    eventos = ProvedorGuardado(provedor, controle).conversar(
        [{"role": "user", "content": "Responda apenas OK."}],
        [],
        max_tokens=8,
        tempo_limite=15,
    )
    recebeu_texto = False
    for evento in eventos:
        recebeu_texto |= isinstance(evento, Texto)
    if not recebeu_texto:
        raise ErroProvedor("resposta vazia")


def _testar_bot(token: str) -> None:
    transporte = cliente.TransporteHttp(token)
    try:
        dados = transporte.chamar("getMe", {}, 10)
    finally:
        transporte.fechar()
    usuario = dados.get("username") if isinstance(dados, dict) else None
    if (
        not isinstance(usuario, str)
        or not usuario.isascii()
        or not usuario.replace("_", "").isalnum()
    ):
        raise cliente.ErroTelegram("resposta sem nome do bot")
    print(f"Telegram conectado ao bot @{mascarar(usuario, token)}.")


def executar(args: argparse.Namespace, *, ia: bool) -> int:
    validar: Callable[[str], bool] = valida if ia else valido
    nome = "ia.chave" if ia else "telegram.token"
    if not ia:
        print(
            "Abra @BotFather no Telegram.\n"
            "Envie /newbot e escolha o nome e o usuário do bot.\n"
            "Tenha o token enviado pelo BotFather à mão.\n"
            "Veja o passo a passo em docs/telegram.md.",
            file=sys.stderr,
        )
    try:
        segredo = _entrada("Chave da IA" if ia else "Token do Telegram", args.stdin)
        if not validar(segredo):
            print("O segredo está fora do formato esperado.", file=sys.stderr)
            return 2
        arquivos: dict[str, str] = {}
        previa = None
        url, modelo = URL_PADRAO, MODELO_PADRAO
        if ia:
            previa = ler_ia(args.cofre)
            url = args.url if args.url is not None else previa.get("url", URL_PADRAO)
            modelo = args.modelo if args.modelo is not None else previa.get("modelo", MODELO_PADRAO)
            validar_ia(url, modelo)
            if segredo in url or segredo in modelo:
                raise ValueError
            if args.url or args.modelo:
                arquivos["ia.conf"] = json.dumps({"url": url, "modelo": modelo})
        arquivos[nome] = segredo
        if not _salvar(args, arquivos, previa):
            return 2
    except (ValueError, OSError, EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        print(
            "Não consegui guardar a configuração. Confira a entrada e as permissões.",
            file=sys.stderr,
        )
        return 2

    if not args.sem_teste:
        try:
            if ia:
                _testar_ia(args, segredo, url, modelo)
                print("A IA respondeu ao teste.")
            else:
                _testar_bot(segredo)
        except ErroProvedor as erro:
            mensagem = {
                "o modelo respondeu HTTP 401.": "O provedor recusou a chave (401).",
                "o modelo respondeu HTTP 402.": "O provedor informou saldo insuficiente (402).",
                "sem resposta do modelo.": "Sem conexão com o provedor.",
            }.get(str(erro), "O provedor não devolveu uma resposta válida.")
            print(mensagem, file=sys.stderr)
        except TetoEstourado:
            print("O teste não cabe nos tetos de custo ou tempo da IA.", file=sys.stderr)
        except cliente.ErroTelegram as erro:
            mensagem = (
                "O Telegram recusou o token (401)."
                if "HTTP 401" in str(erro)
                else "Token guardado. Não consegui confirmar o bot com getMe."
            )
            print(mensagem, file=sys.stderr)
        except (OSError, ValueError):
            print("Configuração guardada. Não consegui concluir o teste.", file=sys.stderr)
    if ia:
        print("O karu servir já encontra a chave sozinho.\nReinicie o Karu para aplicar a mudança.")
    else:
        print("Inicie ou reinicie o bot. No Portal, menu da pessoa → Telegram → Gerar código.")
    return 0
