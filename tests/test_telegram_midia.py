"""Testes de mídia e mensagem recebida no Telegram (PK-V2-P7).

Todos os testes usam transporte e transcritor falsos, sem rede e sem subprocessos.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest

from karu.busca import Busca
from karu.escrita import Escritor
from karu.telegram import textos, vinculos
from karu.telegram.bot import Bot
from karu.telegram.cliente import ClienteTelegram, ErroArquivoGrande, ErroTelegram
from karu.telegram.midia import TranscricaoIndisponivel, eh_ruido_silencio
from tests.test_telegram import TOKEN, Falso, _cofre, _msg

HOJE = date(2026, 11, 26)
AGORA = datetime(2026, 11, 26, 10, 30)
PDF_VALIDO = b"%PDF-1.4\n1 0 obj <<>> endobj\n%%EOF\n"
JPEG_VALIDO = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
OGG_FALSO = b"OggS\x00\x02conteudo-audio-falso"


class _TransporteMidia(Falso):
    """Transporte falso com suporte a getFile e download de bytes sem rede."""

    def __init__(self) -> None:
        super().__init__()
        self.arquivos: dict[str, tuple[str, bytes]] = {}
        self.falhar_download: ErroTelegram | None = None
        self.downloads: list[str] = []

    def registrar(self, file_id: str, file_path: str, dados: bytes) -> None:
        self.arquivos[file_id] = (file_path, dados)

    def chamar(self, metodo: str, parametros: Any, tempo_limite: float) -> Any:
        if metodo == "getFile":
            fid = str(parametros.get("file_id", ""))
            if fid not in self.arquivos:
                raise ErroTelegram(f"arquivo não encontrado ({TOKEN})", definitivo=True)
            caminho, dados = self.arquivos[fid]
            return {"file_id": fid, "file_path": caminho, "file_size": len(dados)}
        return super().chamar(metodo, parametros, tempo_limite)

    def baixar_arquivo(self, caminho: str, *, limite_bytes: int, tempo_limite: float) -> bytes:
        self.downloads.append(caminho)
        if self.falhar_download is not None:
            raise self.falhar_download
        for _fid, (fp, dados) in self.arquivos.items():
            if fp == caminho:
                if len(dados) > limite_bytes:
                    raise ErroArquivoGrande(limite_bytes)
                return dados
        raise ErroTelegram("arquivo ausente no servidor falso", definitivo=True)


def _criar_mundo(
    tmp_path: Path,
    *,
    transcritor: Any = None,
    limite_midia: int = 1024 * 1024,
    limite_audio: int = 1024 * 1024,
) -> tuple[Bot, _TransporteMidia, Path, Path]:
    cofre = _cofre(tmp_path)
    estado = tmp_path / "estado"
    transporte = _TransporteMidia()
    cliente = ClienteTelegram(transporte, token=TOKEN, dormir=lambda _s: None)
    busca = Busca(cofre, estado, intervalo=0)
    bot = Bot(
        cofre,
        busca,
        cliente,
        hoje=lambda: HOJE,
        agora=lambda: AGORA,
        token=TOKEN,
        escritor=Escritor(cofre, estado),
        estado=estado,
        transcritor=transcritor,
        limite_bytes_midia=limite_midia,
        limite_bytes_audio=limite_audio,
    )
    codigo, _ = vinculos.gerar_codigo(cofre, "usuario1")
    bot.tratar(_msg(1, 77, f"/vincular {codigo}"))
    transporte.enviadas.clear()
    return bot, transporte, cofre, estado


def _update_midia(chat: int, **campos: Any) -> dict[str, Any]:
    mensagem: dict[str, Any] = {
        "message_id": 10,
        "chat": {"id": chat, "type": "private"},
        "from": {"id": chat, "is_bot": False},
        **campos,
    }
    return {"update_id": 2, "message": mensagem}


def test_audio_com_whisper_falso_grava_inbox_com_recibo_e_desfazer(tmp_path: Path) -> None:
    bot, transporte, cofre, _estado = _criar_mundo(
        tmp_path, transcritor=lambda _dados, _mime: "Ideia sobre o jardim da frente"
    )
    transporte.registrar("voz-1", "voice/file_1.oga", OGG_FALSO)

    bot.tratar(_update_midia(77, voice={"file_id": "voz-1", "mime_type": "audio/ogg"}))

    assert len(transporte.enviadas) == 1
    enviada = transporte.enviadas[0]
    assert "Ideia sobre o jardim da frente" in enviada["text"]
    teclado = enviada["reply_markup"]["inline_keyboard"]
    assert teclado[0][0]["text"] == textos.ROTULO_DESFAZER

    notas = list((cofre / "inbox").glob("*.md"))
    assert len(notas) == 1
    conteudo = notas[0].read_text(encoding="utf-8")
    assert "origem: telegram" in conteudo
    assert "Ideia sobre o jardim da frente" in conteudo

    # Desfazer pelo botão remove a nota criada
    callback = teclado[0][0]["callback_data"]
    bot.tratar(
        {
            "update_id": 3,
            "callback_query": {
                "id": "cb-1",
                "from": {"id": 77, "is_bot": False},
                "message": {"message_id": 10, "chat": {"id": 77, "type": "private"}},
                "data": callback,
            },
        }
    )
    assert list((cofre / "inbox").glob("*.md")) == []


def test_audio_sem_configuracao_responde_aviso_sem_quebrar(tmp_path: Path) -> None:
    def sem_config(_dados: bytes, _mime: str) -> str:
        raise TranscricaoIndisponivel("sem whisper")

    bot, transporte, cofre, _estado = _criar_mundo(tmp_path, transcritor=sem_config)
    transporte.registrar("voz-2", "voice/file_2.oga", OGG_FALSO)

    bot.tratar(_update_midia(77, voice={"file_id": "voz-2", "mime_type": "audio/ogg"}))

    assert transporte.enviadas[-1]["text"] == textos.AUDIO_SEM_CONFIG
    assert list((cofre / "inbox").glob("*.md")) == []


@pytest.mark.parametrize(
    "ruido",
    ["(música de fundo)", "[música]", "(silêncio)", "legendas pela comunidade", "   "],
)
def test_audio_ruido_descartado_nao_grava_no_cofre(tmp_path: Path, ruido: str) -> None:
    assert eh_ruido_silencio(ruido)
    bot, transporte, cofre, _estado = _criar_mundo(
        tmp_path, transcritor=lambda _dados, _mime: ruido
    )
    transporte.registrar("voz-r", "voice/ruido.oga", OGG_FALSO)

    bot.tratar(_update_midia(77, voice={"file_id": "voz-r", "mime_type": "audio/ogg"}))

    assert transporte.enviadas[-1]["text"] == textos.AUDIO_RUIDO
    assert list((cofre / "inbox").glob("*.md")) == []


def test_foto_com_legenda_salva_anexo_e_ficha_em_fontes(tmp_path: Path) -> None:
    bot, transporte, cofre, estado = _criar_mundo(tmp_path)
    transporte.registrar("foto-alta", "photos/img_hi.jpg", JPEG_VALIDO)

    bot.tratar(
        _update_midia(
            77,
            photo=[
                {"file_id": "foto-baixa", "file_size": 10},
                {"file_id": "foto-alta", "file_size": len(JPEG_VALIDO)},
            ],
            caption="Receita anotada no quadro",
        )
    )

    assert len(transporte.enviadas) == 1
    assert "fontes/" in transporte.enviadas[0]["text"]
    sha = hashlib.sha256(JPEG_VALIDO).hexdigest()
    anexo = estado / "anexos" / f"{sha}.jpg"
    assert anexo.is_file()
    assert anexo.read_bytes() == JPEG_VALIDO

    fichas = list((cofre / "fontes").glob("*.md"))
    assert len(fichas) == 1
    texto = fichas[0].read_text(encoding="utf-8")
    assert "tipo: fonte" in texto
    assert "ambiente: usuario1" in texto
    assert "autor: usuario1" in texto
    assert "origem: telegram" in texto
    assert "Receita anotada no quadro" in texto
    assert f"/api/v1/anexos/{sha}.jpg" in texto


def test_pdf_valido_salva_anexo_e_ficha(tmp_path: Path) -> None:
    bot, transporte, cofre, estado = _criar_mundo(tmp_path)
    transporte.registrar("doc-pdf", "documents/relatorio.pdf", PDF_VALIDO)

    bot.tratar(
        _update_midia(
            77,
            document={
                "file_id": "doc-pdf",
                "file_name": "Relatório Mensal.pdf",
                "mime_type": "application/pdf",
                "file_size": len(PDF_VALIDO),
            },
            caption="Conferir tabela da página 2",
        )
    )

    sha = hashlib.sha256(PDF_VALIDO).hexdigest()
    assert (estado / "anexos" / f"{sha}.pdf").is_file()
    ficha = cofre / "fontes" / "relatorio-mensal.md"
    assert ficha.is_file()
    conteudo = ficha.read_text(encoding="utf-8")
    assert "Conferir tabela da página 2" in conteudo
    assert f"/api/v1/anexos/{sha}.pdf" in conteudo


def test_tipo_proibido_e_executavel_disfarcado_recusados(tmp_path: Path) -> None:
    bot, transporte, cofre, estado = _criar_mundo(tmp_path)
    transporte.registrar("exe-1", "documents/app.exe", b"MZ\x90\x00executavel")
    transporte.registrar("elf-pdf", "documents/falso.pdf", b"\x7fELF\x02\x01\x01\x00")

    # 1. Extensão proibida (.exe) é recusada antes de baixar
    bot.tratar(
        _update_midia(
            77,
            document={"file_id": "exe-1", "file_name": "instalador.exe"},
        )
    )
    assert transporte.enviadas[-1]["text"] == textos.MIDIA_TIPO_PROIBIDO
    assert transporte.downloads == []

    # 2. Executável ELF renomeado para .pdf é recusado na validação de conteúdo
    bot.tratar(
        _update_midia(
            77,
            document={
                "file_id": "elf-pdf",
                "file_name": "falso.pdf",
                "mime_type": "application/pdf",
            },
        )
    )
    assert transporte.enviadas[-1]["text"] == textos.MIDIA_TIPO_PROIBIDO
    assert not (estado / "anexos").exists()
    assert list((cofre / "fontes").glob("*.md")) == []


def test_arquivo_grande_demais_recusado_antes_e_durante_download(tmp_path: Path) -> None:
    bot, transporte, cofre, estado = _criar_mundo(tmp_path, limite_midia=64)
    grande = b"%PDF-1.4\n" + (b"A" * 200)
    transporte.registrar("pdf-g1", "documents/g1.pdf", grande)
    transporte.registrar("pdf-g2", "documents/g2.pdf", grande)

    # 1. Rejeitado pelo file_size informado antes de chamar download
    bot.tratar(
        _update_midia(
            77,
            document={"file_id": "pdf-g1", "file_name": "grande.pdf", "file_size": 500},
        )
    )
    assert transporte.enviadas[-1]["text"] == textos.MIDIA_GRANDE
    assert transporte.downloads == []

    # 2. Mesmo omitindo file_size na mensagem, getFile/download rejeita pelo limite
    bot.tratar(
        _update_midia(
            77,
            document={"file_id": "pdf-g2", "file_name": "grande2.pdf"},
        )
    )
    assert transporte.enviadas[-1]["text"] == textos.MIDIA_GRANDE
    assert not (estado / "anexos").exists()
    assert list((cofre / "fontes").glob("*.md")) == []


@pytest.mark.parametrize(
    "nome_ruim",
    ["../segredo.pdf", "../../etc/passwd.pdf", "sub/arquivo.pdf", "sub\\arquivo.pdf", "a\x00b.pdf"],
)
def test_nome_malicioso_recusado_antes_de_baixar(tmp_path: Path, nome_ruim: str) -> None:
    bot, transporte, cofre, _estado = _criar_mundo(tmp_path)
    transporte.registrar("doc-m", "documents/ok.pdf", PDF_VALIDO)

    bot.tratar(
        _update_midia(
            77,
            document={"file_id": "doc-m", "file_name": nome_ruim, "mime_type": "application/pdf"},
        )
    )
    assert transporte.enviadas[-1]["text"] == textos.MIDIA_NOME_INVALIDO
    assert transporte.downloads == []
    assert list((cofre / "fontes").glob("*.md")) == []


def test_mensagem_recebida_encaminhada_marca_texto_audio_e_documento(tmp_path: Path) -> None:
    bot, transporte, cofre, _estado = _criar_mundo(
        tmp_path, transcritor=lambda _dados, _mime: "Recado encaminhado em voz"
    )
    transporte.registrar("voz-enc", "voice/enc.oga", OGG_FALSO)
    transporte.registrar("doc-enc", "documents/guia.pdf", PDF_VALIDO)

    # 1. Texto encaminhado (mesmo parecendo comando, é guardado como mensagem recebida)
    bot.tratar(
        _update_midia(
            77,
            text="/hoje texto encaminhado de terceiro",
            forward_origin={"type": "user", "date": 1700000000},
        )
    )
    assert "mensagem recebida" in transporte.enviadas[-1]["text"].lower()

    # 2. Áudio encaminhado
    bot.tratar(
        _update_midia(
            77,
            voice={"file_id": "voz-enc", "mime_type": "audio/ogg"},
            forward_date=1700000001,
        )
    )
    assert "mensagem recebida" in transporte.enviadas[-1]["text"].lower()

    # 3. Documento encaminhado
    bot.tratar(
        _update_midia(
            77,
            document={"file_id": "doc-enc", "file_name": "Guia Encaminhado.pdf"},
            caption="Material enviado pelo grupo",
            forward_sender_name="Contato",
        )
    )
    notas_inbox = sorted((cofre / "inbox").glob("*.md"))
    assert len(notas_inbox) == 2
    for nota in notas_inbox:
        assert "mensagem recebida" in nota.read_text(encoding="utf-8").lower()

    ficha = cofre / "fontes" / "guia-encaminhado.md"
    assert ficha.is_file()
    texto_ficha = ficha.read_text(encoding="utf-8")
    assert "mensagem recebida" in texto_ficha.lower()
    assert "Material enviado pelo grupo" in texto_ficha


def test_falha_de_download_mascara_token_e_nao_grava(tmp_path: Path) -> None:
    bot, transporte, cofre, _estado = _criar_mundo(tmp_path)
    transporte.registrar("doc-fail", "documents/fail.pdf", PDF_VALIDO)
    transporte.falhar_download = ErroTelegram(f"erro de rede com {TOKEN}", definitivo=True)

    bot.tratar(
        _update_midia(
            77,
            document={"file_id": "doc-fail", "file_name": "relatorio.pdf"},
        )
    )
    assert transporte.enviadas[-1]["text"] == textos.MIDIA_DOWNLOAD_FALHOU
    assert TOKEN not in transporte.enviadas[-1]["text"]
    assert list((cofre / "fontes").glob("*.md")) == []


def test_ajuda_cita_audio_foto_documento_e_mensagem_recebida(tmp_path: Path) -> None:
    bot, transporte, _cofre, _estado = _criar_mundo(tmp_path)
    bot.tratar(_msg(5, 77, "/ajuda"))
    ajuda = transporte.enviadas[-1]["text"].lower()
    assert "áudio" in ajuda
    assert "foto" in ajuda
    assert "documento" in ajuda
    assert "mensagem recebida" in ajuda


def test_transcricao_que_estoura_o_tempo_vira_erro_tratavel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess

    from karu.telegram import midia

    binario = tmp_path / "whisper"
    modelo = tmp_path / "modelo.bin"
    binario.write_text("x")
    binario.chmod(0o755)
    modelo.write_text("x")
    monkeypatch.setattr(midia.shutil, "which", lambda _nome: "/usr/bin/ffmpeg")

    def estoura(*_a: object, **_k: object) -> None:
        raise subprocess.TimeoutExpired("ffmpeg", 1)

    monkeypatch.setattr(midia.subprocess, "run", estoura)
    transcrever = midia.criar_transcritor_whisper(
        midia.ConfigWhisper(binario=binario, modelo=modelo, ffmpeg="ffmpeg")
    )
    with pytest.raises(RuntimeError, match="demorou"):
        transcrever(OGG_FALSO, "audio/ogg")


@pytest.mark.parametrize("saida_grande", [False, True])
def test_transcricao_usa_ambiente_minimo_e_diretorio_proprio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, saida_grande: bool
) -> None:
    import os
    import subprocess

    from karu.telegram import midia

    ffmpeg = tmp_path / "ffmpeg"
    whisper = tmp_path / "whisper-cli"
    modelo = tmp_path / "modelo.bin"
    for arquivo in (ffmpeg, whisper, modelo):
        arquivo.touch()
        arquivo.chmod(0o700)
    monkeypatch.setenv("KARU_TELEGRAM_TOKEN", "ficticio")
    monkeypatch.setenv("KARU_GMAIL_SENHA_APP", "ficticio")
    monkeypatch.setenv("KARU_IA_CHAVE", "ficticio")

    diretorios = []

    def executar(comando: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        pasta = Path(kw["cwd"])
        diretorios.append(pasta)
        assert pasta.is_dir()
        assert kw["env"] == {
            "HOME": str(pasta),
            "TMPDIR": str(pasta),
            "PATH": os.defpath,
            "LANG": "C.UTF-8",
        }
        if comando[0] == str(ffmpeg):
            inicio = comando.index("-protocol_whitelist")
            assert comando[inicio + 1] == "file,pipe"
            assert inicio < comando.index("-i")
            # só o leitor de OGG é aberto, antes da entrada
            assert comando[comando.index("-f") : comando.index("-f") + 2] == ["-f", "ogg"]
            assert comando.index("-f") < comando.index("-i")
            assert kw["timeout"] == 60
            assert comando[comando.index("-fs") + 1] == str(midia.LIMITE_WAV)
            Path(comando[-1]).write_bytes(b"WAV")
        else:
            assert comando[0] == str(whisper)
            assert kw["timeout"] == 180
            bruto = (
                b"x" * (midia.LIMITE_TRANSCRICAO + 1)
                if saida_grande
                else "Texto sintético.\n".encode()
            )
            kw["stdout"].write(bruto)
        return subprocess.CompletedProcess(comando, 0)

    monkeypatch.setattr(midia.subprocess, "run", executar)
    transcrever = midia.criar_transcritor_whisper(
        midia.ConfigWhisper(binario=whisper, modelo=modelo, ffmpeg=str(ffmpeg))
    )
    if saida_grande:
        with pytest.raises(RuntimeError, match="limite de texto"):
            transcrever(OGG_FALSO, "audio/ogg")
    else:
        assert transcrever(OGG_FALSO, "audio/ogg") == "Texto sintético."
    assert len(diretorios) == 2
    assert diretorios[0] == diretorios[1]
    assert not diretorios[0].exists()


@pytest.mark.parametrize(
    "dados",
    [b"ID3\x04\x00mp3 sintetico", b"RIFF\x00\x00\x00\x00WAVEfmt ", b"\x00\x00\x00 ftypM4A "],
    ids=["mp3", "wav", "m4a"],
)
def test_so_aceita_ogg_pelo_conteudo_mesmo_com_mime_de_ogg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dados: bytes
) -> None:
    from karu.telegram import midia

    ffmpeg, whisper, modelo = (tmp_path / n for n in ("ffmpeg", "whisper-cli", "modelo.bin"))
    for arquivo in (ffmpeg, whisper, modelo):
        arquivo.touch()
        arquivo.chmod(0o700)

    def nao_deve_rodar(*_a: object, **_k: object) -> None:
        raise AssertionError("o ffmpeg não pode abrir um arquivo que não é OGG")

    monkeypatch.setattr(midia.subprocess, "run", nao_deve_rodar)
    transcrever = midia.criar_transcritor_whisper(
        midia.ConfigWhisper(binario=whisper, modelo=modelo, ffmpeg=str(ffmpeg))
    )
    with pytest.raises(midia.ErroMidia) as achado:
        transcrever(dados, "audio/ogg")
    assert achado.value.codigo == "audio_formato"


def test_bot_explica_quando_o_audio_nao_e_ogg(tmp_path: Path) -> None:
    from karu.telegram import midia

    def recusa(_dados: bytes, _mime: str) -> str:
        raise midia.ErroMidia("audio_formato", "O áudio não está em OGG.")

    bot, transporte, cofre, _estado = _criar_mundo(tmp_path, transcritor=recusa)
    transporte.registrar("voz-mp3", "voice/file_mp3.oga", b"ID3\x04\x00mp3 sintetico")

    bot.tratar(_update_midia(77, voice={"file_id": "voz-mp3", "mime_type": "audio/mpeg"}))

    assert transporte.enviadas[-1]["text"] == textos.AUDIO_FORMATO
    assert list((cofre / "inbox").glob("*.md")) == []
