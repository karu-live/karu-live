"""O bot: recebe as mensagens (long polling), confere quem é e responde.

- Só conversa **privada** com pessoa humana é atendida; grupo, canal e o resto são ignorados.
- Quem não está vinculado só recebe a explicação de como vincular; nada do cofre.
- O vínculo nasce de `/vincular <código>`, com limite de tentativas por conversa (a mesma reserva
  atômica do login). `/desvincular` solta a conversa.
- Leitura (`/hoje`, `/buscar`) usa os módulos do núcleo direto, sem HTTP interno.
- Escrita (PK-V2-ESCRITA-C), só para quem tem vínculo e sempre pelo núcleo (`Cofre`), com recibo
  e a autoria da pessoa vinculada: mensagem livre vira nota em `inbox/`; `/tarefa` e `/compra`
  usam `anotar_afazer`, `/feito` marca uma tarefa e `/apagar` arquiva uma captura.
  O bot só confirma **depois** do recibo gravado, e a
  resposta traz o botão "Desfazer" (`callback_data` = `d:` + o id opaco do recibo, nunca um
  caminho). Quem toca precisa ser a pessoa vinculada **e** a autora daquele recibo, feito pelo
  Telegram. Sem IA: gravação direta e determinística.
- Nunca registra o texto das mensagens (poderia ser um código) nem o token.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from karu import tarefas
from karu.busca import Busca, ErroBusca, Resultado
from karu.credenciais import ErroCredenciais
from karu.curador_inbox import listar_capturas
from karu.doctor.backup import verificar as verificar_backup
from karu.enriquecedor import Enriquecedor
from karu.escrita import Escritor
from karu.ia.conversa import Conversas, SemIA
from karu.ia.historico import MAX_MENSAGEM, ConversaCheia, NaoEncontrada
from karu.limite import LimiteTentativas, TentativaBloqueada
from karu.membros import ErroMembros, Pessoa, ambientes
from karu.nucleo.cofre import (
    AfazerComSegredo,
    AfazerInvalido,
    Conflito,
    ReciboInexistente,
    autoria_pessoa,
    ler_nota,
)
from karu.telegram import captura, gmail, textos, vinculos
from karu.telegram.cliente import ClienteTelegram, ErroArquivoGrande, ErroTelegram
from karu.telegram.codigos import (
    SemListaDeCompras,
    anotar_compra,
    interpretar_codigo,
    propor_anotacao,
    separar_anotacao,
)
from karu.telegram.datas import DataAmbigua, aplicar_datas
from karu.telegram.formato import escapar, formatar_busca, formatar_hoje, link_nota
from karu.telegram.midia import (
    LIMITE_BYTES_ANEXO,
    LIMITE_BYTES_AUDIO,
    ErroMidia,
    TranscricaoIndisponivel,
    Transcritor,
    caminho_ficha_fonte,
    criar_transcritor_whisper,
    eh_mensagem_recebida,
    eh_ruido_silencio,
    montar_ficha_fonte,
    salvar_anexo,
    validar_conteudo_binario,
    validar_nome_e_extensao,
)
from karu.telegram.token import mascarar

RESULTADOS_BUSCA = 5
LIMITE_PREVIA_NOTA = 3000
_FRONTMATTER = re.compile(r"\A---[ \t]*\n.*?\n---[ \t]*\n", re.S)
PREFIXO_DESFAZER = "d:"
_RECIBO = re.compile(r"[0-9a-f]{32}")
_ERROS_DE_ESCRITA = (OSError, ErroMembros, ErroCredenciais, ValueError)
ESPERA_ERRO = 5.0
_LOG = logging.getLogger("karu.telegram")


def _em_segundo_plano(tarefa: Callable[[], None]) -> None:
    threading.Thread(target=tarefa, daemon=True, name="karu-enriquecimento").start()


def _comando(texto: str) -> tuple[str, str]:
    """('/hoje', 'resto') de '/hoje@meu_bot resto'; ('', texto) se não é comando."""
    if not texto.startswith("/"):
        return "", texto
    partes = texto.split(maxsplit=1)
    nome = partes[0].split("@", 1)[0].lower()
    return nome, partes[1].strip() if len(partes) > 1 else ""


def _numero(argumento: str) -> int:
    return int(argumento) if re.fullmatch(r"[0-9]+", argumento) else 0


class Bot:
    def __init__(
        self,
        cofre: Path,
        busca: Busca,
        cliente: ClienteTelegram,
        *,
        arquivo_offset: Path | None = None,
        hoje: Callable[[], date] = date.today,
        agora: Callable[[], datetime] = datetime.now,
        limite: LimiteTentativas | None = None,
        token: str | None = None,
        escritor: Escritor | None = None,
        conversas: Conversas | None = None,
        portal_url: str | None = None,
        estado: Path | None = None,
        coleta_email: Callable[[Pessoa], int] | None = None,
        transcritor: Transcritor | None = None,
        limite_bytes_midia: int = LIMITE_BYTES_ANEXO,
        limite_bytes_audio: int = LIMITE_BYTES_AUDIO,
        enriquecedor: Enriquecedor | None = None,
        executor: Callable[[Callable[[], None]], None] | None = None,
    ) -> None:
        self._cofre = cofre
        self._busca = busca
        self._cliente = cliente
        self._arquivo_offset = arquivo_offset
        self._hoje = hoje
        self._agora = agora
        self._escritor = escritor
        self._conversas = conversas
        self._portal_url = portal_url
        self._estado = estado
        self._coleta_email = coleta_email
        self._transcritor = transcritor if transcritor is not None else criar_transcritor_whisper()
        self._limite_midia = limite_bytes_midia
        self._limite_audio = limite_bytes_audio
        self._enriquecedor = enriquecedor
        self._executor = executor if executor is not None else _em_segundo_plano
        self._notas_listadas: dict[int, tuple[str, list[str]]] = {}
        self._tarefas_listadas: dict[int, tuple[str, dict[int, tuple[tarefas.Tarefa, str]]]] = {}
        self._conversas_ativas: dict[int, str] = {}
        self._conversas_listadas: dict[int, list[str]] = {}
        self._limite = limite or LimiteTentativas()
        self._token = token
        self.offset = self._ler_offset()

    # -- offset (para não reprocessar depois de reiniciar) ----------------------------------

    def _ler_offset(self) -> int:
        if self._arquivo_offset is None:
            return 0
        try:
            valor = json.loads(self._arquivo_offset.read_text(encoding="utf-8"))["offset"]
        except (OSError, ValueError, KeyError, TypeError):
            return 0
        return valor if type(valor) is int and valor >= 0 else 0

    def _gravar_offset(self) -> None:
        if self._arquivo_offset is None:
            return
        temporario = self._arquivo_offset.with_name(self._arquivo_offset.name + ".tmp")
        try:
            descritor = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descritor, "w", encoding="utf-8") as saida:
                saida.write(json.dumps({"offset": self.offset}))
            os.replace(temporario, self._arquivo_offset)
        except OSError:
            _LOG.warning("telegram: não consegui gravar o offset")

    # -- laço --------------------------------------------------------------------------------

    def uma_rodada(self, *, espera: int = 30) -> int:
        """Uma consulta ao Telegram e o tratamento do que veio. Devolve quantas novidades."""
        atualizacoes = self._cliente.buscar_atualizacoes(self.offset, espera=espera)
        for atualizacao in atualizacoes:
            numero = atualizacao.get("update_id")
            inicio = time.perf_counter()
            try:
                self.tratar(atualizacao)
            except ErroTelegram as erro:
                _LOG.warning("telegram: falha ao responder: %s", mascarar(str(erro), self._token))
            except Exception:  # um defeito numa mensagem não pode parar o bot
                _LOG.exception("telegram: erro ao tratar uma mensagem")
            finally:
                _LOG.info(
                    "telegram: processamento duracao_ms=%.3f (inclui envios)",
                    (time.perf_counter() - inicio) * 1000,
                )
            if type(numero) is int and numero >= self.offset:
                self.offset = numero + 1
                self._gravar_offset()
        return len(atualizacoes)

    def rodar(
        self,
        parar: Callable[[], bool],
        *,
        dormir: Callable[[float], None],
        espera: int = 30,
    ) -> None:
        while not parar():
            try:
                self.uma_rodada(espera=espera)
            except ErroTelegram as erro:
                _LOG.warning("telegram: %s", mascarar(str(erro), self._token))
                if erro.definitivo:
                    raise
                dormir(ESPERA_ERRO)

    # -- mensagens ---------------------------------------------------------------------------

    def tratar(self, atualizacao: dict[str, Any]) -> None:
        toque = atualizacao.get("callback_query")
        if isinstance(toque, dict):
            self._tratar_toque(toque)
            return
        mensagem = atualizacao.get("message")
        if not isinstance(mensagem, dict):
            return
        conversa = mensagem.get("chat")
        autor = mensagem.get("from")
        if (
            not isinstance(conversa, dict)
            or conversa.get("type") != "private"
            or type(conversa.get("id")) is not int
            or not isinstance(autor, dict)
            or autor.get("is_bot") is True
        ):
            return  # grupo, canal ou bot: ignorado, sem resposta
        texto = mensagem.get("text")
        voz = mensagem.get("voice")
        audio = mensagem.get("audio")
        documento = mensagem.get("document")
        fotos = mensagem.get("photo")
        tem_texto = isinstance(texto, str)
        tem_audio = isinstance(voz, dict) or isinstance(audio, dict)
        tem_documento = isinstance(documento, dict)
        tem_foto = isinstance(fotos, list) and bool(fotos) and isinstance(fotos[-1], dict)
        if not (tem_texto or tem_audio or tem_documento or tem_foto):
            return  # sticker, localização ou outro tipo não suportado: ignorado, sem resposta
        chat_id: int = conversa["id"]
        limpo = texto.strip() if isinstance(texto, str) else ""
        comando, argumento = _comando(limpo[:1000]) if tem_texto else ("", "")
        if comando == "/vincular":
            self._vincular(chat_id, argumento)
            return
        if comando == "/desvincular":
            achou = self._seguro(vinculos.desvincular_conversa, chat_id)
            self._tarefas_listadas.pop(chat_id, None)
            self._limpar_consultas(chat_id)
            self._dizer(
                chat_id, textos.VINCULO_DESFEITO if achou else textos.SEM_VINCULO_PARA_DESFAZER
            )
            return
        try:
            pessoa = vinculos.pessoa_da_conversa(self._cofre, chat_id)
        except (vinculos.ErroVinculo, ErroMembros, OSError):
            self._dizer(chat_id, textos.FALHA)
            return
        if pessoa is None:
            self._dizer(chat_id, textos.NAO_VINCULADO)
            return
        recebida = eh_mensagem_recebida(mensagem)
        bruta_legenda = mensagem.get("caption")
        legenda = bruta_legenda if isinstance(bruta_legenda, str) else ""
        if tem_audio:
            alvo_audio = voz if isinstance(voz, dict) else audio
            assert isinstance(alvo_audio, dict)
            self._tratar_audio(chat_id, pessoa, alvo_audio, recebida=recebida)
            return
        if tem_documento:
            assert isinstance(documento, dict)
            self._tratar_documento(chat_id, pessoa, documento, legenda, recebida=recebida)
            return
        if tem_foto:
            assert isinstance(fotos, list)
            assert isinstance(fotos[-1], dict)
            self._tratar_foto(chat_id, pessoa, fotos[-1], legenda, recebida=recebida)
            return
        assert isinstance(texto, str)
        if recebida:
            self._guardar(chat_id, pessoa, limpo, recebida=True)
            return
        if comando in ("/hoje", "/tarefas", "/afazeres", "/todo"):
            self._hoje_de(chat_id, pessoa, argumento)
        elif comando in ("/feito", "/concluir", "/check", "/ok", "/done"):
            self._concluir(chat_id, pessoa, argumento)
        elif comando in ("/apagar", "/descartar", "/desfazer"):
            self._apagar(chat_id, pessoa, argumento)
        elif comando == "/buscar":
            self._buscar(chat_id, pessoa, argumento)
        elif comando == "/open":
            self._abrir(chat_id, pessoa, argumento)
        elif comando == "/status":
            self._status(chat_id, argumento)
        elif comando == "/portal":
            if argumento:
                self._dizer(chat_id, textos.PORTAL_USO)
            else:
                self._dizer(chat_id, self._portal_url or textos.PORTAL_INDISPONIVEL)
        elif comando == "/email":
            self._email(chat_id, pessoa, argumento)
        elif comando == "/pergunta":
            self._perguntar(chat_id, pessoa, limpo.split(maxsplit=1)[-1] if argumento else "")
        elif comando in ("/ajuda", "/start"):
            self._dizer(chat_id, textos.AJUDA)
        elif comando == "/tarefa":
            self._tarefa(chat_id, pessoa, argumento)
        elif comando == "/compra":
            self._compra(chat_id, pessoa, argumento)
        elif comando == "/conversas":
            self._conversas_de(chat_id, pessoa, argumento)
        elif comando:
            self._dizer(chat_id, textos.COMANDO_DESCONHECIDO)
        elif re.match(r"^\?(?:\s|$)", texto):
            self._perguntar(chat_id, pessoa, texto[1:].strip())
        elif re.fullmatch(r"[0-9]+", limpo) and chat_id in self._notas_listadas:
            self._abrir_numero(chat_id, pessoa, limpo)
        else:
            codigo = interpretar_codigo(texto)
            if codigo is not None:
                acao, resto = codigo
                if acao == "tarefa":
                    self._tarefa(chat_id, pessoa, resto)
                elif acao == "compra":
                    self._compra(chat_id, pessoa, resto)
                elif acao == "anotar":
                    self._anotacao(chat_id, pessoa, resto)
                else:
                    self._dizer(chat_id, textos.MODO_AVANCADO_INDISPONIVEL)
            else:
                self._guardar(chat_id, pessoa, texto.strip())

    def _conversas_de(self, chat_id: int, pessoa: Pessoa, argumento: str) -> None:
        if self._conversas is None:
            self._dizer(chat_id, textos.CONVERSAS_INDISPONIVEIS)
            return
        partes = argumento.split(maxsplit=1)
        modo = partes[0].lower() if partes else ""
        resto = partes[1].strip() if len(partes) > 1 else ""
        if modo == "sair":
            self._conversas_ativas.pop(chat_id, None)
            self._dizer(chat_id, textos.CONVERSA_ENCERRADA)
            return
        if modo == "continuar":
            ids = self._conversas_listadas.get(chat_id, [])
            try:
                indice = int(resto) - 1
                escolhido = ids[indice] if 0 <= indice < len(ids) else ""
                if not escolhido:
                    raise ValueError
                self._conversas.historico.obter(pessoa.id, escolhido, ativa=True)
            except (ValueError, NaoEncontrada):
                self._dizer(chat_id, textos.CONVERSA_INVALIDA)
                return
            self._conversas_ativas[chat_id] = escolhido
            self._dizer(chat_id, textos.CONVERSA_CONTINUAR)
            return
        if modo not in ("", "buscar") or (modo == "buscar" and not resto):
            self._dizer(chat_id, textos.CONVERSAS_USO)
            return
        try:
            filtradas = self._conversas.historico.listar(pessoa.id, termo=resto)[:20]
        except (OSError, ValueError):
            self._dizer(chat_id, textos.FALHA)
            return
        self._conversas_listadas[chat_id] = [c.id for c in filtradas]
        if not filtradas:
            self._dizer(chat_id, textos.CONVERSAS_VAZIAS)
            return
        linhas = [textos.CONVERSAS_CABECALHO]
        linhas += [
            f"{i}. {c.titulo or textos.CONVERSA_SEM_TITULO}" for i, c in enumerate(filtradas, 1)
        ]
        linhas.append(textos.CONVERSAS_USO)
        self._dizer(chat_id, "\n".join(linhas))

    def _perguntar(self, chat_id: int, pessoa: Pessoa, texto: str) -> None:
        if not texto:
            self._dizer(chat_id, textos.PERGUNTA_USO)
            return
        if len(texto) > MAX_MENSAGEM:
            self._dizer(chat_id, textos.PERGUNTA_LONGA.format(limite=MAX_MENSAGEM))
            return
        if self._conversas is None or self._conversas.ia is None:
            self._dizer(chat_id, textos.PERGUNTA_INDISPONIVEL)
            return
        try:
            conversa = self._conversas_ativas.get(chat_id)
            if conversa is None:
                conversa = self._conversas.historico.criar(pessoa.id).id
            turno = self._conversas.preparar(pessoa, conversa, texto)
            partes: list[str] = []
            falha: str | None = None
            for evento in turno.eventos():
                if evento["evento"] == "recomecar":
                    partes.clear()
                elif evento["evento"] == "texto":
                    partes.append(str(evento["dados"]["delta"]))
                elif evento["evento"] == "erro":
                    falha = str(evento["dados"]["mensagem"])
            self._dizer(chat_id, falha or "".join(partes) or textos.FALHA)
        except NaoEncontrada:
            self._conversas_ativas.pop(chat_id, None)
            self._dizer(chat_id, textos.CONVERSA_INVALIDA)
        except (SemIA, ConversaCheia, OSError, ValueError):
            self._dizer(chat_id, textos.PERGUNTA_INDISPONIVEL)

    def _anotacao(self, chat_id: int, pessoa: Pessoa, texto: str) -> None:
        if self._escritor is None:
            self._dizer(chat_id, textos.FALHA)
            return
        try:
            alvo, corpo = separar_anotacao(texto)
            if not alvo or not corpo:
                raise ValueError("Anotação incompleta")
            _, caminho = propor_anotacao(self._escritor, self._busca, pessoa, alvo, corpo)
        except (OSError, ValueError, ErroMembros):
            self._dizer(chat_id, textos.ANOTACAO_INVALIDA)
            return
        self._dizer(chat_id, textos.ANOTACAO_PROPOSTA.format(caminho=caminho))

    def _seguro(self, funcao: Callable[[Path, int], bool], chat_id: int) -> bool:
        try:
            return funcao(self._cofre, chat_id)
        except (vinculos.ErroVinculo, ErroMembros, OSError):
            return False

    def _dizer(
        self,
        chat_id: int,
        texto: str,
        *,
        markdown: bool = False,
        botao: tuple[str, str] | None = None,
    ) -> None:
        self._cliente.enviar(chat_id, texto, markdown=markdown, botao=botao)

    # -- escrita -----------------------------------------------------------------------------

    def _dizer_feito(self, chat_id: int, texto: str, recibo: str) -> None:
        """Só chamada **depois** do recibo gravado."""
        self._dizer(chat_id, texto, botao=(textos.ROTULO_DESFAZER, PREFIXO_DESFAZER + recibo))

    def _guardar(self, chat_id: int, pessoa: Pessoa, texto: str, *, recebida: bool = False) -> None:
        if self._escritor is None or not texto:
            self._dizer(chat_id, textos.FALHA)
            return
        agora = self._agora()
        try:
            nucleo = self._escritor.nucleo()
            conteudo = captura.montar(texto, pessoa, agora, recebida=recebida)
            for repeticao in range(50):
                nome_gravado = captura.caminho_da(texto, agora, repeticao)
                try:
                    recibo = nucleo.criar_como_pessoa(
                        nome_gravado,
                        conteudo,
                        autoria_pessoa(pessoa.id),
                        ambiente=pessoa.ambiente,
                        canal="telegram",
                    )
                    break
                except FileExistsError:
                    continue
            else:
                raise OSError("nome de nota esgotado")
        except _ERROS_DE_ESCRITA:
            _LOG.warning("telegram: não consegui guardar uma mensagem")
            self._dizer(chat_id, textos.NAO_GUARDEI)
            return
        analisar = self._enriquecedor is not None and self._enriquecedor.disponivel()
        if recebida:
            modelo = textos.RECEBIDA_GUARDADA_ANALISANDO if analisar else textos.RECEBIDA_GUARDADA
        else:
            modelo = textos.GUARDEI_ANALISANDO if analisar else textos.GUARDEI
        titulo = captura.titulo_da(texto)
        self._dizer_feito(chat_id, modelo.format(titulo=titulo), recibo)
        if analisar:
            self._executor(
                lambda: self._enriquecer(chat_id, pessoa, nome_gravado, titulo, recebida)
            )

    def _enriquecer(
        self, chat_id: int, pessoa: Pessoa, caminho: str, titulo: str, recebida: bool
    ) -> None:
        """Em segundo plano: preenche o Complemento da IA e avisa. Nunca levanta."""
        try:
            assert self._enriquecedor is not None
            resultado = self._enriquecedor.executar(caminho, pessoa.ambiente, terceiro=recebida)
            if resultado.estado == "ok":
                detalhes = ", ".join(resultado.tags) if resultado.tags else "sem tags"
                self._dizer(chat_id, textos.ENRIQUECIDA.format(titulo=titulo, detalhes=detalhes))
            elif resultado.estado == "teto":
                self._dizer(chat_id, textos.ENRIQUECIMENTO_SEM_ORCAMENTO.format(titulo=titulo))
        except Exception:  # o aviso é cortesia: nunca derruba o bot
            _LOG.warning("telegram: não consegui avisar do enriquecimento")

    def _pasta_estado(self) -> Path | None:
        if self._estado is not None:
            return self._estado
        if self._escritor is not None:
            return getattr(self._escritor, "_estado", None)
        return None

    def _responder_erro_midia(self, chat_id: int, erro: ErroMidia) -> None:
        mensagens = {
            "nome_invalido": textos.MIDIA_NOME_INVALIDO,
            "tipo_proibido": textos.MIDIA_TIPO_PROIBIDO,
            "grande": textos.MIDIA_GRANDE,
            "vazio": textos.MIDIA_VAZIA,
            "audio_formato": textos.AUDIO_FORMATO,
        }
        self._dizer(chat_id, mensagens.get(erro.codigo, textos.FALHA))

    def _baixar_midia(
        self, chat_id: int, objeto: dict[str, Any], limite_bytes: int
    ) -> bytes | None:
        file_id = objeto.get("file_id")
        if not isinstance(file_id, str) or not file_id.strip():
            self._dizer(chat_id, textos.MIDIA_DOWNLOAD_FALHOU)
            return None
        tamanho_informado = objeto.get("file_size")
        if type(tamanho_informado) is int and tamanho_informado > limite_bytes:
            self._dizer(chat_id, textos.MIDIA_GRANDE)
            return None
        try:
            caminho, tamanho_api = self._cliente.obter_arquivo(file_id)
            if tamanho_api is not None and tamanho_api > limite_bytes:
                self._dizer(chat_id, textos.MIDIA_GRANDE)
                return None
            return self._cliente.baixar_arquivo(caminho, limite_bytes=limite_bytes)
        except ErroArquivoGrande:
            self._dizer(chat_id, textos.MIDIA_GRANDE)
            return None
        except ErroTelegram as erro:
            _LOG.warning("telegram: falha no download: %s", mascarar(str(erro), self._token))
            self._dizer(chat_id, textos.MIDIA_DOWNLOAD_FALHOU)
            return None

    def _tratar_audio(
        self,
        chat_id: int,
        pessoa: Pessoa,
        audio: dict[str, Any],
        *,
        recebida: bool = False,
    ) -> None:
        if self._escritor is None:
            self._dizer(chat_id, textos.FALHA)
            return
        dados = self._baixar_midia(chat_id, audio, self._limite_audio)
        if dados is None:
            return
        bruto_mime = audio.get("mime_type")
        mime = bruto_mime if isinstance(bruto_mime, str) else "audio/ogg"
        try:
            transcricao = self._transcritor(dados, mime)
        except TranscricaoIndisponivel:
            self._dizer(chat_id, textos.AUDIO_SEM_CONFIG)
            return
        except ErroMidia as erro:
            self._responder_erro_midia(chat_id, erro)
            return
        except (OSError, RuntimeError, ValueError):
            _LOG.warning("telegram: falha ao transcrever áudio")
            self._dizer(chat_id, textos.AUDIO_FALHOU)
            return
        if eh_ruido_silencio(transcricao):
            self._dizer(chat_id, textos.AUDIO_RUIDO)
            return
        self._guardar(chat_id, pessoa, transcricao.strip(), recebida=recebida)

    def _tratar_foto(
        self,
        chat_id: int,
        pessoa: Pessoa,
        foto: dict[str, Any],
        legenda: str,
        *,
        recebida: bool = False,
    ) -> None:
        agora = self._agora()
        doc = {
            "file_id": foto.get("file_id"),
            "file_size": foto.get("file_size"),
            "file_name": f"foto-{agora:%Y%m%d-%H%M%S}.jpg",
            "mime_type": "image/jpeg",
        }
        self._tratar_documento(chat_id, pessoa, doc, legenda, recebida=recebida)

    def _tratar_documento(
        self,
        chat_id: int,
        pessoa: Pessoa,
        doc: dict[str, Any],
        legenda: str,
        *,
        recebida: bool = False,
    ) -> None:
        pasta_estado = self._pasta_estado()
        if self._escritor is None or pasta_estado is None:
            self._dizer(chat_id, textos.FALHA)
            return
        nome_bruto = doc.get("file_name") if isinstance(doc.get("file_name"), str) else None
        mime = doc.get("mime_type") if isinstance(doc.get("mime_type"), str) else None
        try:
            titulo, extensao = validar_nome_e_extensao(nome_bruto, mime)
        except ErroMidia as erro:
            self._responder_erro_midia(chat_id, erro)
            return
        dados = self._baixar_midia(chat_id, doc, self._limite_midia)
        if dados is None:
            return
        try:
            validar_conteudo_binario(dados, extensao, limite_bytes=self._limite_midia)
            anexo = salvar_anexo(pasta_estado, dados, extensao)
        except ErroMidia as erro:
            self._responder_erro_midia(chat_id, erro)
            return
        except OSError:
            _LOG.warning("telegram: não consegui gravar o anexo")
            self._dizer(chat_id, textos.NAO_GUARDEI)
            return

        agora = self._agora()
        nome_seguro = f"{titulo}{extensao}"
        conteudo = montar_ficha_fonte(
            titulo=titulo,
            nome_original=nome_seguro,
            anexo=anexo,
            pessoa=pessoa,
            agora=agora,
            legenda=legenda,
            recebida=recebida,
        )
        try:
            nucleo = self._escritor.nucleo()
            for repeticao in range(50):
                caminho = caminho_ficha_fonte(titulo, agora, repeticao)
                try:
                    recibo = nucleo.criar_como_pessoa(
                        caminho,
                        conteudo,
                        autoria_pessoa(pessoa.id),
                        ambiente=pessoa.ambiente,
                        canal="telegram",
                    )
                    break
                except FileExistsError:
                    continue
            else:
                raise OSError("nome de ficha esgotado")
        except _ERROS_DE_ESCRITA:
            _LOG.warning("telegram: não consegui gravar ficha de fonte")
            self._dizer(chat_id, textos.NAO_GUARDEI)
            return
        self._dizer_feito(chat_id, textos.FONTE_GUARDADA.format(caminho=caminho), recibo)

    def _anotar(
        self, chat_id: int, pessoa: Pessoa, texto: str, *, compras: bool = False
    ) -> tuple[str, str] | None:
        """(recibo, linha anotada) ou `None` (já respondeu a falha)."""
        if self._escritor is None:
            self._dizer(chat_id, textos.FALHA)
            return None
        try:
            if compras:
                recibo = anotar_compra(self._escritor, pessoa, texto, canal="telegram")
                return recibo, " ".join(texto.split())
            final = aplicar_datas(texto, self._hoje())
            recibo = self._escritor.nucleo().anotar_afazer(
                pessoa.ambiente, final, autoria=autoria_pessoa(pessoa.id), canal="telegram"
            )
        except SemListaDeCompras:
            self._dizer(chat_id, textos.SEM_LISTA_DE_COMPRAS)
            return None
        except DataAmbigua:
            self._dizer(chat_id, textos.DATA_AMBIGUA)
            return None
        except AfazerComSegredo:
            self._dizer(chat_id, textos.TEXTO_COM_SEGREDO)
            return None
        except AfazerInvalido:
            self._dizer(chat_id, textos.TEXTO_LONGO)
            return None
        except _ERROS_DE_ESCRITA:
            _LOG.warning("telegram: não consegui anotar um afazer")
            self._dizer(chat_id, textos.NAO_GUARDEI)
            return None
        return recibo, " ".join(final.split())

    def _tarefa(self, chat_id: int, pessoa: Pessoa, texto: str) -> None:
        if not texto:
            self._dizer(chat_id, textos.SEM_TEXTO_TAREFA)
            return
        if self._escritor is None:
            self._dizer(chat_id, textos.FALHA)
            return
        try:
            gravadas = self._escritor.anotar_tarefas(
                pessoa,
                texto,
                canal="telegram",
                data_ref=self._hoje(),
            )
        except DataAmbigua:
            self._dizer(chat_id, textos.DATA_AMBIGUA)
            return
        except AfazerComSegredo:
            self._dizer(chat_id, textos.TEXTO_COM_SEGREDO)
            return
        except AfazerInvalido:
            self._dizer(chat_id, textos.TEXTO_LONGO)
            return
        except _ERROS_DE_ESCRITA:
            _LOG.warning("telegram: não consegui anotar um afazer")
            self._dizer(chat_id, textos.NAO_GUARDEI)
            return
        if len(gravadas) == 1:
            unica = gravadas[0]
            assert unica.recibo is not None
            self._dizer_feito(
                chat_id,
                textos.TAREFA_ANOTADA.format(linha=" ".join(unica.texto.split())),
                unica.recibo,
            )
            return
        linhas = [f"• {g.texto} ({g.caminho})" for g in gravadas]
        botoes = [
            (f"{textos.ROTULO_DESFAZER}: {g.texto[:32]}", PREFIXO_DESFAZER + g.recibo)
            for g in gravadas
            if g.recibo is not None
        ]
        self._cliente.enviar(
            chat_id,
            textos.TAREFAS_ANOTADAS.format(total=len(gravadas), lista="\n".join(linhas)),
            botoes=botoes or None,
        )

    def _compra(self, chat_id: int, pessoa: Pessoa, texto: str) -> None:
        if not texto:
            self._dizer(chat_id, textos.SEM_TEXTO_COMPRA)
            return
        feito = self._anotar(chat_id, pessoa, texto, compras=True)
        if feito is not None:
            self._dizer_feito(chat_id, textos.COMPRA_ANOTADA.format(item=feito[1]), feito[0])

    # -- desfazer pelo botão -------------------------------------------------------------------

    def _tratar_toque(self, toque: dict[str, Any]) -> None:
        identificador = toque.get("id")
        quem = toque.get("from")
        mensagem = toque.get("message")
        dados = toque.get("data")
        conversa = mensagem.get("chat") if isinstance(mensagem, dict) else None
        if (
            not isinstance(identificador, str)
            or not isinstance(quem, dict)
            or quem.get("is_bot") is True
            or type(quem.get("id")) is not int
            or not isinstance(mensagem, dict)
            or not isinstance(conversa, dict)
            or conversa.get("type") != "private"
            or conversa.get("id") != quem.get("id")
            or type(mensagem.get("message_id")) is not int
            or not isinstance(dados, str)
        ):
            return
        chat_id: int = conversa["id"]
        mensagem_id: int = mensagem["message_id"]
        resposta, desfeito = self._desfazer(chat_id, dados)
        self._cliente.responder_toque(identificador, resposta)
        if desfeito:
            self._cliente.tirar_botao(chat_id, mensagem_id)
            self._dizer(chat_id, textos.DESFEITO)
        elif resposta != textos.DESFAZER_FALHOU:
            self._dizer(chat_id, resposta)

    def _desfazer(self, chat_id: int, dados: str) -> tuple[str, bool]:
        """(texto para o usuário, se desfez). Nada aqui confia no `callback_data`: confere
        quem toca, de quem é o recibo e por onde ele nasceu."""
        recibo = dados[len(PREFIXO_DESFAZER) :]
        if (
            not dados.startswith(PREFIXO_DESFAZER)
            or len(dados) > 64
            or _RECIBO.fullmatch(recibo) is None
            or self._escritor is None
        ):
            return textos.DESFAZER_JA_FEITO, False
        try:
            pessoa = vinculos.pessoa_da_conversa(self._cofre, chat_id)
            if pessoa is None:
                return textos.DESFAZER_NEGADO, False
            nucleo = self._escritor.nucleo()
            evento = nucleo.buscar_recibo(recibo)
            if evento is None:
                return textos.DESFAZER_JA_FEITO, False
            if (
                evento.get("canal") != "telegram"
                or evento.get("quem") != pessoa.id
                or evento.get("como") != "humano"
                or evento.get("tipo")
                not in ("criar", "afazer", "marcar", "descartar_inbox", "editar")
            ):
                return textos.DESFAZER_NEGADO, False
            # Estrito: o botão só desfaz se o arquivo está exatamente como o bot o deixou.
            nucleo.desfazer_como_pessoa(recibo, autoria_pessoa(pessoa.id), estrito=True)
        except ReciboInexistente:
            return textos.DESFAZER_JA_FEITO, False
        except Conflito:
            return textos.DESFAZER_MUDOU, False
        except (*_ERROS_DE_ESCRITA, vinculos.ErroVinculo):
            _LOG.warning("telegram: não consegui desfazer")
            return textos.DESFAZER_FALHOU, False
        return textos.DESFEITO, True

    def _limpar_consultas(self, chat_id: int) -> None:
        self._notas_listadas.pop(chat_id, None)
        self._conversas_ativas.pop(chat_id, None)
        self._conversas_listadas.pop(chat_id, None)

    def _vincular(self, chat_id: int, codigo: str) -> None:
        if not codigo:
            self._dizer(chat_id, textos.SEM_CODIGO)
            return
        chave = f"vincular:chat:{chat_id}"
        try:
            reserva = self._limite.reservar(chave)
        except TentativaBloqueada as erro:
            self._dizer(chat_id, textos.LIMITE.format(segundos=max(1, int(erro.espera) + 1)))
            return
        erro_de_codigo = False
        pessoa: Pessoa | None = None
        try:
            pessoa = vinculos.vincular(self._cofre, chat_id, codigo[:64])
        except vinculos.CodigoInvalido:
            erro_de_codigo = True
        except (vinculos.ErroVinculo, ErroMembros, OSError):
            pessoa = None
        finally:
            self._limite.finalizar(reserva, erro=erro_de_codigo, acerto=chave if pessoa else None)
        if pessoa is not None:
            self._tarefas_listadas.pop(chat_id, None)
            self._dizer(chat_id, textos.VINCULO_FEITO.format(nome=pessoa.nome))
        elif erro_de_codigo:
            self._dizer(chat_id, textos.CODIGO_RECUSADO)
        else:
            self._dizer(chat_id, textos.FALHA)

    def _hoje_de(self, chat_id: int, pessoa: Pessoa, argumento: str) -> None:
        referencia = self._hoje()
        dias = _numero(argumento) if argumento else 1
        if not 1 <= dias <= (date.max - referencia).days + 1:
            self._dizer(chat_id, textos.HOJE_USO)
            return
        inicio = referencia.isoformat()
        fim = (referencia + timedelta(days=dias - 1)).isoformat()
        try:
            existentes = {a.nome for a in ambientes(self._cofre)}
            coletas = [
                tarefas.coletar(self._cofre, nome)
                for nome in dict.fromkeys((pessoa.ambiente, "compartilhado"))
                if nome in existentes
            ]
        except (ErroMembros, OSError, tarefas.AmbienteInexistente):
            self._dizer(chat_id, textos.FALHA)
            return
        lista = sorted(
            (
                (t, coleta.versoes[t.caminho])
                for coleta in coletas
                for t in coleta.tarefas
                if not t.concluida and t.origem != "compra" and t.prazo and inicio <= t.prazo <= fim
            ),
            key=lambda item: (
                item[0].prazo or "",
                item[0].horario or "99:99",
                item[0].caminho,
                item[0].linha,
            ),
        )
        if lista:
            titulo = (
                referencia.strftime("%d/%m/%Y")
                if dias == 1
                else textos.HOJE_PERIODO.format(dias=dias)
            )
            resposta = formatar_hoje([t for t, _ in lista], titulo)
        else:
            resposta = escapar(textos.HOJE_VAZIO if dias == 1 else textos.HOJE_PERIODO_VAZIO)
        if not argumento:
            resposta += "\n\n" + escapar(textos.HOJE_DICA)
        self._tarefas_listadas.pop(chat_id, None)
        self._dizer(chat_id, resposta, markdown=True)
        self._tarefas_listadas[chat_id] = pessoa.id, dict(enumerate(lista, 1))

    def _concluir(self, chat_id: int, pessoa: Pessoa, argumento: str) -> None:
        numero = _numero(argumento)
        if not numero:
            self._dizer(chat_id, textos.FEITO_USO)
            return
        titular, lista = self._tarefas_listadas.get(chat_id, ("", {}))
        alvo = lista.get(numero) if titular == pessoa.id else None
        if alvo is None:
            self._dizer(chat_id, textos.FEITO_SEM_TAREFA)
            return
        if self._escritor is None:
            self._dizer(chat_id, textos.FALHA)
            return
        tarefa, versao = alvo
        try:
            gravada = self._escritor.marcar(
                pessoa,
                tarefa.caminho,
                linha=tarefa.linha,
                texto=tarefa.texto,
                versao=versao,
                concluida=True,
                id_tarefa=tarefa.id,
                canal="telegram",
                data_ref=self._hoje(),
            )
        except (Conflito, FileNotFoundError):
            self._dizer(chat_id, textos.FEITO_LISTA_MUDOU)
            return
        except _ERROS_DE_ESCRITA:
            self._dizer(chat_id, textos.FALHA)
            return
        if gravada.recibo is None or gravada.versao is None:
            self._dizer(chat_id, textos.FEITO_LISTA_MUDOU)
            return
        del lista[numero]
        for indice, (outra, anterior) in lista.items():
            if outra.caminho == tarefa.caminho and anterior == versao:
                lista[indice] = outra, gravada.versao
        self._dizer_feito(
            chat_id, textos.FEITO_CONCLUIDO.format(tarefa=tarefa.texto), gravada.recibo
        )

    def _apagar(self, chat_id: int, pessoa: Pessoa, argumento: str) -> None:
        if argumento:
            self._dizer(chat_id, textos.APAGAR_USO)
            return
        if self._escritor is None:
            self._dizer(chat_id, textos.FALHA)
            return
        try:
            capturas = listar_capturas(self._cofre, pessoa=pessoa)
            if not capturas:
                self._dizer(chat_id, textos.APAGAR_VAZIO)
                return
            captura = capturas[0]
            recibo = self._escritor.nucleo().descartar_inbox_telegram(
                str(captura["caminho"]), pessoa.id, str(captura["versao"])
            )
        except (Conflito, FileNotFoundError):
            self._dizer(chat_id, textos.APAGAR_CONFLITO)
            return
        except _ERROS_DE_ESCRITA:
            self._dizer(chat_id, textos.FALHA)
            return
        self._dizer_feito(chat_id, textos.APAGAR_FEITO.format(titulo=captura["titulo"]), recibo)

    def _buscar(self, chat_id: int, pessoa: Pessoa, termo: str, *, abrir: bool = False) -> None:
        self._notas_listadas.pop(chat_id, None)
        if not termo:
            self._dizer(chat_id, textos.BUSCA_SEM_TERMO)
            return
        try:
            achados = self._busca.buscar(termo, limite=RESULTADOS_BUSCA)
        except ErroBusca:
            self._dizer(chat_id, textos.BUSCA_LONGA)
            return
        except (ErroMembros, OSError, ValueError):
            self._dizer(chat_id, textos.FALHA)
            return
        except Exception:
            _LOG.exception("telegram: erro na busca")
            self._dizer(chat_id, textos.FALHA)
            return
        if not achados:
            self._dizer(chat_id, textos.BUSCA_VAZIA)
            return
        if abrir and len(achados) == 1:
            self._mostrar_nota(chat_id, achados[0].caminho)
            return
        self._listar_notas(chat_id, pessoa, achados)

    def _listar_notas(self, chat_id: int, pessoa: Pessoa, achados: list[Resultado]) -> None:
        self._notas_listadas[chat_id] = (pessoa.id, [r.caminho for r in achados])
        self._dizer(chat_id, formatar_busca(achados), markdown=True)

    def _abrir(self, chat_id: int, pessoa: Pessoa, termo: str) -> None:
        if not termo:
            self._dizer(chat_id, textos.OPEN_USO)
        elif re.fullmatch(r"[0-9]+", termo):
            self._abrir_numero(chat_id, pessoa, termo)
        elif "/" in termo and termo.endswith(".md"):
            self._mostrar_nota(chat_id, termo)
        else:
            self._buscar(chat_id, pessoa, termo, abrir=True)

    def _abrir_numero(self, chat_id: int, pessoa: Pessoa, argumento: str) -> None:
        lista = self._notas_listadas.get(chat_id)
        numero = _numero(argumento[:1000])
        if lista is None or lista[0] != pessoa.id or not 1 <= numero <= len(lista[1]):
            self._dizer(chat_id, textos.OPEN_NUMERO_INVALIDO)
            return
        self._mostrar_nota(chat_id, lista[1][numero - 1])

    def _mostrar_nota(self, chat_id: int, caminho: str) -> None:
        try:
            raiz, separador, _ = caminho.partition("/")
            if not separador or raiz not in self._busca.ambientes_validos():
                raise ValueError("Caminho fora dos ambientes")
            bruto = ler_nota(self._cofre.absolute(), caminho)
            if bruto is None:
                raise FileNotFoundError
            texto = bruto.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        except (OSError, ErroMembros, ValueError):
            self._dizer(chat_id, textos.OPEN_NAO_ENCONTRADA)
            return

        corpo = _FRONTMATTER.sub("", texto).strip()
        previa = corpo[:LIMITE_PREVIA_NOTA]
        if len(previa) < len(corpo):
            previa += "\n\n" + textos.OPEN_PREVIA
        if self._portal_url:
            previa += "\n\n" + link_nota(self._portal_url, caminho)
        self._dizer(chat_id, f"{caminho}\n\n{previa}".rstrip())

    def _status(self, chat_id: int, argumento: str) -> None:
        if argumento:
            self._dizer(chat_id, textos.STATUS_USO)
            return
        try:
            ambientes(self._cofre)
            livre = shutil.disk_usage(self._cofre).free / (1024**3)
        except (OSError, ErroMembros):
            self._dizer(chat_id, textos.STATUS_COFRE_INDISPONIVEL)
            return
        linhas = [
            textos.STATUS_CABECALHO,
            textos.STATUS_DISCO.format(livre=f"{livre:.1f}".replace(".", ",")),
            textos.STATUS_IA if self._conversas and self._conversas.ia else textos.STATUS_SEM_IA,
        ]
        if self._estado is not None:
            linhas.extend(
                item.mensagem for item in verificar_backup(self._cofre, self._estado, self._agora())
            )
        self._dizer(chat_id, "\n".join(linhas))

    def _email(self, chat_id: int, pessoa: Pessoa, argumento: str) -> None:
        if argumento:
            self._dizer(chat_id, textos.EMAIL_USO)
            return
        if self._coleta_email is None:
            self._dizer(chat_id, textos.EMAIL_INDISPONIVEL)
            return
        try:
            total = self._coleta_email(pessoa)
        except gmail.ErroColeta:
            self._dizer(chat_id, textos.EMAIL_FALHOU)
            return
        self._dizer(
            chat_id, textos.EMAIL_RESULTADO.format(total=total) if total else textos.EMAIL_VAZIO
        )
