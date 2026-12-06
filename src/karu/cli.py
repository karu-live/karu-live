"""Linha de comando do Karu: `karu init`, `karu convite` e `karu servir`."""

from __future__ import annotations

import argparse
import hashlib
import os
import shlex
import sys
import time
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn

from karu.autenticacao import Autenticador
from karu.credenciais import ErroCredenciais, emitir_convite, pessoas_com_senha
from karu.inicio import (
    Convite,
    ErroInicio,
    iniciar_cofre,
    perguntar_pessoas,
    pessoa_de_texto,
    validar_destino,
)
from karu.limite import PEDIDOS_POR_MINUTO
from karu.membros import ErroMembros, Pessoa, ler_pessoas
from karu.rede import ConfigRede, ErroRede, resolver_rede
from karu.servidor import ErroServidor, configuracao_logs, criar_app_servidor, validar_portal
from karu.sessoes import ErroEstado, estado_padrao, validar_estado
from karu.telegram.vinculos import ErroVinculo, desvincular_pessoa


def _url_portal(valor: str) -> str:
    try:
        url = urlsplit(valor)
        _ = url.port
        if (
            url.scheme in {"http", "https"}
            and url.hostname
            and url.username is None
            and not url.query
            and not url.fragment
            and not {"?", "#", "\\"}.intersection(valor)
            and not any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in valor)
        ):
            return valor
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Informe a URL HTTP ou HTTPS do Portal.")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="karu", description="Karu, segundo cérebro.")
    sub = parser.add_subparsers(dest="comando", required=True)
    iniciar = sub.add_parser("init", help="cria um cofre novo e um convite por pessoa")
    iniciar.add_argument("pasta", type=Path, help="pasta do cofre (nova ou vazia)")
    iniciar.add_argument(
        "--pessoa",
        action="append",
        default=[],
        metavar="ID:NOME",
        help="uma pessoa, como id:Nome de exibição (repetível); sem nenhuma, o comando pergunta",
    )
    convite = sub.add_parser(
        "convite",
        help="gera um convite novo (invalida a senha e os convites anteriores da pessoa)",
    )
    convite.add_argument("pessoa", help="identificador da pessoa")
    convite.add_argument("--cofre", type=Path, required=True, help="pasta do cofre")
    armazenamento = sub.add_parser(
        "armazenamento",
        help="serve, só para leitura e só neste computador, os originais guardados fora do cofre",
    )
    armazenamento.add_argument("pasta", type=Path, help="pasta dos originais, fora do cofre")
    armazenamento.add_argument(
        "--porta", type=int, default=8787, help="porta em 127.0.0.1 (padrão 8787)"
    )
    armazenamento.add_argument(
        "--portal",
        help="endereço do Portal que pode exibir a lista de pastas (ex.: https://karu.exemplo)",
    )
    perguntar = sub.add_parser(
        "perguntar", help="conversa com o Karu pelo terminal (usa o modelo só se houver chave)"
    )
    perguntar.add_argument("pergunta", help="o que perguntar ou pedir")
    perguntar.add_argument("--cofre", type=Path, required=True, help="pasta do cofre")
    perguntar.add_argument("--pessoa", required=True, help="identificador de quem pergunta")
    perguntar.add_argument("--estado", type=Path, help="pasta de estado local (fora do cofre)")
    perguntar.add_argument(
        "--chave-arquivo", type=Path, help="arquivo (600, fora do cofre) com a chave"
    )
    perguntar.add_argument("--modelo", help="modelo (padrão: o do Karu, via OpenRouter)")
    perguntar.add_argument("--url", help="URL base de uma API compatível com a da OpenAI")
    perguntar.add_argument("--precos-arquivo", type=Path, help="tabela de preços por modelo (JSON)")
    avaliar = sub.add_parser(
        "avaliar-ia", help="roda os casos dourados da conversa (provedor falso por padrão)"
    )
    avaliar.add_argument("--cofre", type=Path, required=True, help="pasta do cofre (só leitura)")
    avaliar.add_argument("--casos", type=Path, required=True, help="arquivo YAML dos casos")
    avaliar.add_argument("--estado", type=Path, help="pasta de estado (o relatório vai para lá)")
    avaliar.add_argument("--provedor", choices=("falso", "real"), default="falso")
    avaliar.add_argument("--teto-usd", type=float, help="teto da rodada toda (obrigatório no real)")
    avaliar.add_argument("--estimar", action="store_true", help="só estima o custo da rodada real")
    avaliar.add_argument("--chave-arquivo", type=Path, help="arquivo (600) com a chave do modelo")
    avaliar.add_argument("--modelo", help="modelo (padrão: o do Karu)")
    avaliar.add_argument("--url", help="URL base de uma API compatível com a da OpenAI")
    avaliar.add_argument("--precos-arquivo", type=Path, help="tabela de preços por modelo (JSON)")
    medir = sub.add_parser("medir-ia", help="mostra tempos e custo das respostas do Karu")
    medir.add_argument("--estado", type=Path, help="pasta de estado local")
    doutor = sub.add_parser(
        "doctor", help="diagnostica a instalação (só leitura; sem rede, a não ser com --rede)"
    )
    doutor.add_argument("--cofre", type=Path, required=True, help="pasta do cofre")
    doutor.add_argument("--estado", type=Path, help="pasta de estado (padrão: a do Karu)")
    doutor.add_argument("--portal", type=Path, default=Path("portal/dist"), help="build do Portal")
    doutor.add_argument("--chave-arquivo", type=Path, help="arquivo (600) com a chave do modelo")
    doutor.add_argument("--token-arquivo", type=Path, help="arquivo (600) com o token do Telegram")
    doutor.add_argument("--json", action="store_true", help="saída em JSON, para scripts")
    doutor.add_argument("--rede", action="store_true", help="testa a conexão (não envia segredos)")
    servir = sub.add_parser(
        "servir",
        help="sobe o Portal e a API (entrada por senha)",
        epilog=(
            "O login usa o IP da conexão. Atrás de um proxy reverso, todas as pessoas "
            "compartilham o limite de login por IP. Cabeçalhos de proxy são ignorados."
        ),
    )
    servir.add_argument("--cofre", type=Path, required=True, help="pasta do cofre")
    servir.add_argument("--chave-arquivo", type=Path, help="arquivo (600) com a chave do modelo")
    servir.add_argument(
        "--token-arquivo",
        type=Path,
        help="token do Telegram para avisos do curador, se KARU_CURADOR=1",
    )
    servir.add_argument("--modelo", help="modelo da conversa (padrão: o do Karu)")
    servir.add_argument("--url", help="URL base de uma API compatível com a da OpenAI")
    servir.add_argument("--precos-arquivo", type=Path, help="tabela de preços por modelo (JSON)")
    servir.add_argument(
        "--pedidos-por-minuto",
        type=int,
        default=PEDIDOS_POR_MINUTO,
        help="limite de operações protegidas por minuto, por pessoa (padrão: %(default)s)",
    )
    servir.add_argument("--porta", type=int, default=8765, help="porta (padrão 8765)")
    servir.add_argument(
        "--portal",
        type=Path,
        default=Path("portal/dist"),
        help="pasta do build do Portal (padrão portal/dist)",
    )
    servir.add_argument(
        "--rede",
        metavar="MODO",
        help="tailscale ou https. Sem --rede, só escuta em 127.0.0.1",
    )
    servir.add_argument("--cert", type=Path, help="certificado TLS (com --rede https)")
    servir.add_argument("--chave", type=Path, help="chave TLS (com --rede https)")
    servir.add_argument("--host", help="nome ou IP de acesso (só com --rede https)")
    servir.add_argument(
        "--estado",
        type=Path,
        help="pasta local das sessões, fora do cofre (padrão ~/.local/state/karu)",
    )
    from karu.configurar import argumentos

    ia = sub.add_parser("ia", help="configura a conversa com o Karu")
    ia_sub = ia.add_subparsers(required=True)
    argumentos(ia_sub.add_parser("configurar"), ia=True)
    telegram = sub.add_parser(
        "telegram", help="liga o bot do Telegram (long polling; roda ao lado do karu servir)"
    )
    telegram.add_argument("--cofre", type=Path, help="pasta do cofre")
    telegram.add_argument(
        "--estado",
        type=Path,
        help="pasta local de estado, fora do cofre (índice de busca; padrão ~/.local/state/karu)",
    )
    telegram.add_argument(
        "--token-arquivo",
        type=Path,
        help="arquivo com o token do bot (fora do cofre, permissão 600); "
        "sem ele, vale KARU_TELEGRAM_TOKEN ou o arquivo padrão",
    )
    telegram.add_argument(
        "--chave-arquivo", type=Path, help="chave do modelo para continuar conversas"
    )
    telegram.add_argument(
        "--portal-url",
        type=_url_portal,
        default=os.environ.get("KARU_PORTAL_URL"),
        help="URL do Portal acessível pelo celular (alternativa: KARU_PORTAL_URL)",
    )
    telegram.add_argument("--modelo", help="modelo das conversas (padrão: o do Karu)")
    telegram.add_argument("--url", help="URL base de uma API compatível com a da OpenAI")
    telegram.add_argument("--precos-arquivo", type=Path, help="tabela de preços por modelo")
    telegram_sub = telegram.add_subparsers(dest="telegram_acao")
    argumentos(telegram_sub.add_parser("configurar"), ia=False)
    return parser


# ---------------------------------------------------------------------------- convites


def _mostrar_convites(convites: Sequence[Convite]) -> None:
    print("\nConvites de primeiro acesso. Cada código aparece UMA vez, agora: anote e entregue.")
    for c in convites:
        print(f"  {c.pessoa.nome} ({c.pessoa.id}): {c.codigo}   (vale até {_data(c.expira)})")
    print(
        "\nPrimeiro acesso: a pessoa abre o Karu, digita o próprio identificador (o que fica entre "
        "parênteses) e o código, e cria a própria senha.\n"
        "O código serve uma única vez e vence em 7 dias; para gerar outro: "
        "karu convite <id> --cofre <pasta>."
    )


def _data(momento: datetime) -> str:
    return momento.strftime("%d/%m/%Y")


def _init(pasta: Path, textos: list[str]) -> int:
    try:
        validar_destino(pasta)  # antes de perguntar qualquer coisa
        pessoas: list[Pessoa] = (
            [pessoa_de_texto(t) for t in textos] if textos else perguntar_pessoas()
        )
        resultado = iniciar_cofre(pasta, pessoas)
    except ErroInicio as erro:
        print(f"karu: {erro}", file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        print("karu: entrada interrompida; nada foi criado.", file=sys.stderr)
        return 2
    print(f"Cofre criado em {pasta}:")
    for item in resultado.criados:
        print(f"  {item}")
    _mostrar_convites(resultado.convites)
    executavel = shlex.quote(str(Path(sys.executable).with_name("karu")))
    destino = shlex.quote(str(pasta.resolve()))
    print(f"\nPróximo passo: {executavel} servir --cofre {destino}")
    print(f"Para gerar outro convite: {executavel} convite ID_DA_PESSOA --cofre {destino}")
    return 0


def _convite(pessoa: str, cofre: Path) -> int:
    try:
        ler_pessoas(cofre)
        codigo, expira = emitir_convite(cofre, pessoa)
        nome = next(p.nome for p in ler_pessoas(cofre) if p.id == pessoa)
    except (ErroMembros, ErroCredenciais, OSError) as erro:
        print(f"karu: {erro}", file=sys.stderr)
        return 2
    print(f"Convite de {nome} ({pessoa}): {codigo}   (vale até {_data(expira)}, uso único)")
    print("A senha e os convites anteriores dessa pessoa deixaram de valer; as sessões caíram.")
    print("O código aparece só agora: anote e entregue.")
    try:  # recuperação raiz: o vínculo com o Telegram também cai
        if desvincular_pessoa(cofre, pessoa):
            print(
                "O vínculo dessa pessoa com o Telegram foi desfeito; ela vincula de novo no Portal."
            )
    except (ErroVinculo, ErroMembros, OSError) as erro:
        print(f"karu: não consegui desfazer o vínculo com o Telegram: {erro}", file=sys.stderr)
        return 1
    return 0


# ---------------------------------------------------------------------------- servir


def _validar_servir(
    porta: int, cofre: Path, portal: Path, config: ConfigRede, *, em_rede: bool
) -> None:
    if not 1 <= porta <= 65535:
        raise ErroServidor(f"porta inválida: {porta}.")
    try:
        ler_pessoas(cofre)
    except (ErroMembros, OSError) as erro:
        raise ErroServidor(
            f"cofre inválido em {str(cofre)!r}: precisa de _karu/karu.yaml válido ({erro})."
        ) from erro
    validar_portal(portal)
    if em_rede:
        try:
            com_senha = pessoas_com_senha(cofre)
        except (ErroMembros, ErroCredenciais, OSError) as erro:
            raise ErroServidor(f"credenciais ilegíveis: {erro}") from erro
        if not com_senha:
            raise ErroServidor(
                "nenhuma pessoa tem senha definida ainda. Faça o primeiro acesso antes: suba sem "
                "--rede (karu servir --cofre ...), abra http://127.0.0.1 e use o convite."
            )


def _config_ia(args: argparse.Namespace):  # type: ignore[no-untyped-def]
    """A conversa com o Karu: só liga com chave. Sem chave, o servidor sobe e a conversa avisa."""
    from karu.ia.chave import SemChave
    from karu.ia.conversa import ConfigIA
    from karu.ia.custo import Tetos, carregar_precos
    from karu.ia.provedor import MODELO_PADRAO

    try:
        chave = _carregar_ia(args)
    except SemChave:
        return None
    return ConfigIA(
        _provedor_real(args, chave),
        args.modelo or MODELO_PADRAO,
        Tetos.do_ambiente(),
        carregar_precos(args.precos_arquivo),
    )


def _servir(args: argparse.Namespace) -> int:
    from karu.ia.chave import ErroChave
    from karu.ia.custo import ErroPrecos
    from karu.telegram.cliente import ClienteTelegram, TransporteHttp
    from karu.telegram.token import ErroToken, ler_token
    from karu.telegram.vinculos import conversa_da_pessoa

    curador_ativo = os.environ.get("KARU_CURADOR") == "1"
    token: str | None = None
    try:
        if args.pedidos_por_minuto < 1:
            raise ErroServidor("--pedidos-por-minuto precisa ser positivo.")
        config = resolver_rede(args.rede, args.host, args.cert, args.chave)
        _validar_servir(args.porta, args.cofre, args.portal, config, em_rede=args.rede is not None)
        autenticador = Autenticador(args.cofre, args.estado or estado_padrao())
        ia = _config_ia(args)
        if curador_ativo:
            if ia is None:
                raise ErroServidor("o curador precisa da chave do modelo.")
            token = ler_token(args.token_arquivo, args.cofre)
    except (ErroServidor, ErroRede, ErroEstado, ErroChave, ErroPrecos, ErroToken) as erro:
        print(f"karu: {erro}", file=sys.stderr)
        return 2
    if ia is None:
        print(
            "karu: sem chave do modelo: a conversa fica desligada (KARU_IA_CHAVE).", file=sys.stderr
        )
    esquema = "https" if config.seguro else "http"
    print(
        f"Karu em {esquema}://{config.host}:{args.porta} (entrada por senha).",
        file=sys.stderr,
    )
    opcoes: dict[str, object] = {}
    if config.seguro:
        opcoes = {"ssl_certfile": str(config.cert), "ssl_keyfile": str(config.chave)}
    transporte = TransporteHttp(token) if token else None
    cliente = ClienteTelegram(transporte, token=token) if transporte else None

    def avisar(autor: str, mensagem: str) -> bool:
        chat = conversa_da_pessoa(args.cofre, autor)
        if chat is None or cliente is None:
            return False
        cliente.enviar(chat, mensagem)
        return True

    try:
        uvicorn.run(
            criar_app_servidor(
                args.cofre,
                args.portal,
                autenticador,
                hosts_aceitos=config.hosts_aceitos,
                seguro=config.seguro,
                pedidos_por_minuto=args.pedidos_por_minuto,
                ia=ia,
                curador_ativo=curador_ativo,
                avisar_curador=avisar if curador_ativo else None,
                portal_url=f"{esquema}://{config.host}:{args.porta}",
            ),
            host=config.host,
            port=args.porta,
            log_level="info",
            log_config=configuracao_logs(),
            access_log=False,
            proxy_headers=False,  # o IP do cliente é o da conexão; nunca um cabeçalho forjável
            **opcoes,  # type: ignore[arg-type]
        )
    finally:
        if transporte is not None:
            transporte.fechar()
    return 0


def _carregar_ia(args: argparse.Namespace) -> str:
    from karu.configuracao import fonte, leitura_ia, ler_ia
    from karu.ia.chave import VARIAVEL, ler_chave

    with leitura_ia() as tem_config:
        arquivo = args.chave_arquivo
        if tem_config:
            arquivo = fonte(arquivo, VARIAVEL, "ia.chave", os.environ)
        chave = ler_chave(arquivo, args.cofre)
        if tem_config and (args.url is None or args.modelo is None):
            padrao = ler_ia(args.cofre)
            args.url = args.url or padrao.get("url")
            args.modelo = args.modelo or padrao.get("modelo")
        return chave


def _provedor_real(args: argparse.Namespace, chave: str):  # type: ignore[no-untyped-def]
    """O provedor pago. Os testes trocam esta função por um provedor falso (sem rede)."""
    from karu.ia.provedor import Configuracao, ProvedorOpenAI, TransporteHttp

    padrao = Configuracao()
    config = Configuracao(args.modelo or padrao.modelo, args.url or padrao.url_base)
    return ProvedorOpenAI(config, TransporteHttp(chave), chave=chave)


def _perguntar(args: argparse.Namespace) -> int:
    from karu.ia import textos
    from karu.ia.chave import ErroChave, SemChave, mascarar
    from karu.ia.custo import ErroPrecos, carregar_precos
    from karu.ia.provedor import MODELO_PADRAO
    from karu.ia.servico import perguntar

    chave: str | None = None
    try:
        chave = _carregar_ia(args)
        precos = carregar_precos(args.precos_arquivo)
        provedor = _provedor_real(args, chave)
        resposta, medida = perguntar(
            args.cofre,
            args.estado or estado_padrao(),
            args.pessoa,
            args.pergunta,
            provedor,
            modelo=args.modelo or MODELO_PADRAO,
            precos=precos,
        )
    except SemChave:
        print(f"karu: {textos.SEM_CHAVE}", file=sys.stderr)
        return 2
    except (ErroChave, ErroPrecos, ErroMembros, ErroEstado, OSError) as erro:
        print(f"karu: {mascarar(str(erro), chave)}", file=sys.stderr)
        return 2
    print(resposta.texto)
    for escrita in resposta.escritas:
        print(f"[{escrita.ferramenta}] {escrita.caminho}", file=sys.stderr)
    print(
        f"[{medida.rodadas} rodada(s), {medida.ferramentas} ferramenta(s), "
        f"{medida.tempo_total:.1f} s, US$ {medida.custo_usd:.5f}]",
        file=sys.stderr,
    )
    return 0


def _avaliar_ia(args: argparse.Namespace) -> int:
    import math
    from datetime import datetime as _datetime

    from karu.ia.avaliador import (
        Caso,
        ErroCasos,
        ProvedorRoteirizado,
        avaliar,
        carregar_casos,
        estimar_custo_real,
        gravar_relatorio,
    )
    from karu.ia.chave import ErroChave, SemChave, ler_chave, mascarar
    from karu.ia.custo import PRECO_DESCONHECIDO, ErroPrecos, Tetos, carregar_precos
    from karu.ia.provedor import MODELO_PADRAO, Provedor

    modelo = args.modelo or MODELO_PADRAO
    chave: str | None = None
    try:
        casos = carregar_casos(args.casos)
        precos = carregar_precos(args.precos_arquivo)
        if args.estimar:
            est = estimar_custo_real(casos, precos.get(modelo, PRECO_DESCONHECIDO))
            print(
                f"Rodada real estimada: {int(est['casos'])} casos, "
                f"{int(est['tokens_entrada'])} tokens de entrada, {int(est['tokens_saida'])} de "
                f"saída, cerca de US$ {est['custo_usd']} ({modelo})."
            )
            return 0
        if args.provedor == "real":
            if args.teto_usd is None or not math.isfinite(args.teto_usd) or args.teto_usd <= 0:
                print(
                    "karu: o modo real exige --teto-usd (em dólares, maior que zero).",
                    file=sys.stderr,
                )
                return 2
            chave = ler_chave(args.chave_arquivo, args.cofre)
            real = _provedor_real(args, chave)
            fabrica: Callable[[Caso], Provedor] = lambda _caso: real  # noqa: E731
            nome = "real"
        else:
            fabrica = lambda caso: ProvedorRoteirizado(caso.roteiro)  # noqa: E731
            nome = "falso"
        tetos = Tetos.do_ambiente()
        if args.provedor == "real":
            tetos = Tetos(tetos.usd_resposta, tetos.segundos, args.teto_usd)
        estado = args.estado or estado_padrao()
        validar_estado(estado, args.cofre)
        relatorio = avaliar(
            args.cofre, casos, estado,
            provedor_do_caso=fabrica,
            nome_do_provedor=nome, modelo=modelo, precos=precos, tetos=tetos,
            agora=lambda: _datetime(2026, 11, 19, 10, 30),
            teto_da_rodada=args.teto_usd if args.provedor == "real" else None,
        )  # fmt: skip
        markdown, dados = gravar_relatorio(relatorio, estado)
    except SemChave:
        print(
            "karu: o modo real precisa de chave (KARU_IA_CHAVE ou --chave-arquivo).",
            file=sys.stderr,
        )
        return 2
    except (ErroChave, ErroPrecos, ErroCasos, ErroMembros, ErroEstado, OSError) as erro:
        print(f"karu: {mascarar(str(erro), chave)}", file=sys.stderr)
        return 2
    resumo = relatorio.resumo()
    print(f"{resumo['aprovados']}/{resumo['executados']} casos aprovados; relatório em {markdown}")
    print(f"JSON: {dados}")
    return 0 if resumo["tudo_certo"] else 1


def _medir_ia(args: argparse.Namespace) -> int:
    from karu.ia.medicao import Medidor, formatar, resumo

    medidas = Medidor(args.estado or estado_padrao()).ler()
    print(formatar(resumo(medidas, datetime.now().date())))
    return 0


def _telegram(args: argparse.Namespace) -> int:
    import logging

    from karu.busca import Busca
    from karu.enriquecedor import Enriquecedor
    from karu.escrita import Escritor
    from karu.ia.chave import ErroChave
    from karu.ia.conversa import Conversas
    from karu.ia.custo import ErroPrecos
    from karu.telegram import gmail
    from karu.telegram.bot import Bot
    from karu.telegram.cliente import ClienteTelegram, ErroTelegram, TransporteHttp
    from karu.telegram.token import ErroToken, ler_token, mascarar

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        ler_pessoas(args.cofre)
        pasta = validar_estado(args.estado or estado_padrao(), args.cofre)
        token = ler_token(args.token_arquivo, args.cofre)
        busca = Busca(args.cofre, pasta)
        ia = _config_ia(args)
    except (ErroMembros, ErroEstado, ErroToken, ErroChave, ErroPrecos, OSError) as erro:
        print(f"karu: {erro}", file=sys.stderr)
        return 2
    pasta.mkdir(parents=True, exist_ok=True, mode=0o700)
    nome = hashlib.sha256(os.path.realpath(args.cofre).encode("utf-8")).hexdigest()[:16]
    transporte = TransporteHttp(token)
    escritor = Escritor(args.cofre, pasta)
    conversas = Conversas(args.cofre, pasta, ia)
    bot = Bot(
        args.cofre,
        busca,
        ClienteTelegram(transporte, token=token),
        arquivo_offset=pasta / f"telegram-offset-{nome}.json",
        token=token,
        escritor=escritor,
        conversas=conversas,
        portal_url=args.portal_url,
        estado=pasta,
        coleta_email=gmail.configurar(escritor),
        enriquecedor=Enriquecedor(args.cofre, escritor, conversas),
    )
    print("Karu no Telegram (long polling). Ctrl+C para parar.", file=sys.stderr)
    try:
        bot.rodar(lambda: False, dormir=time.sleep)
    except KeyboardInterrupt:
        print("Parando.", file=sys.stderr)
        return 0
    except ErroTelegram as erro:
        print(f"karu: {mascarar(str(erro), token)}", file=sys.stderr)
        return 2
    finally:
        transporte.fechar()
    return 0


def _doctor(args: argparse.Namespace) -> int:
    from karu.doctor import Opcoes, executar

    relatorio = executar(
        Opcoes(
            cofre=args.cofre,
            estado=args.estado,
            portal=args.portal,
            chave_arquivo=args.chave_arquivo,
            token_arquivo=args.token_arquivo,
            rede=args.rede,
        )
    )
    print(relatorio.para_json() if args.json else relatorio.para_texto(), end="")
    return relatorio.codigo_de_saida


def principal(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.comando == "ia" or (args.comando == "telegram" and args.telegram_acao == "configurar"):
        from karu.configurar import executar

        return executar(args, ia=args.comando == "ia")
    if args.comando == "telegram" and args.cofre is None:
        parser.error("telegram precisa de --cofre para iniciar o bot")
    if args.comando in ("servir", "telegram"):
        from karu.configuracao import fonte
        from karu.telegram.token import VARIAVEL

        args.token_arquivo = fonte(args.token_arquivo, VARIAVEL, "telegram.token", os.environ)
    if args.comando == "armazenamento":
        from karu.armazenamento import servir

        return servir(args.pasta, args.porta, portal=args.portal)
    if args.comando == "init":
        return _init(args.pasta, args.pessoa)
    if args.comando == "perguntar":
        return _perguntar(args)
    if args.comando == "avaliar-ia":
        return _avaliar_ia(args)
    if args.comando == "medir-ia":
        return _medir_ia(args)
    if args.comando == "doctor":
        return _doctor(args)
    if args.comando == "convite":
        return _convite(args.pessoa, args.cofre)
    if args.comando == "telegram":
        return _telegram(args)
    return _servir(args)


if __name__ == "__main__":
    raise SystemExit(principal())
