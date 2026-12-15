"""Validação, armazenamento de anexos, fichas de fonte e transcrição local de áudio do Telegram.

Todos os arquivos baixados do Telegram vêm de terceiros:
- limite estrito de tamanho (rejeitado antes e durante o download);
- lista fechada de extensões permitidas (alinhada com `karu.api.anexos`);
- conferência de assinatura de bytes (magic bytes) e recusa de executáveis;
- recusa explícita de nomes com travessia (`..`, barras ou caracteres de controle);
- armazenamento em `<estado>/anexos/<sha256>.<ext>` com permissão 0600 e escrita atômica.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from karu.membros import Pessoa
from karu.nomes import nome_do_titulo

LIMITE_BYTES_AUDIO = 20 * 1024 * 1024
LIMITE_WAV = 64 * 1024 * 1024  # mais de 30 min de PCM mono para transcrição
LIMITE_TRANSCRICAO = 1024 * 1024
LIMITE_BYTES_ANEXO = 20 * 1024 * 1024

EXTENSOES_PERMITIDAS = frozenset(
    {".pdf", ".png", ".jpg", ".jpeg", ".mp3", ".wav", ".docx", ".xlsx", ".mp4"}
)
ASSINATURA_OGG = b"OggS"
EXTENSOES_AUDIO = frozenset({".ogg", ".oga", ".opus", ".mp3", ".wav", ".m4a"})

_CHAVES_ENCAMINHAMENTO = (
    "forward_origin",
    "forward_from",
    "forward_from_chat",
    "forward_from_message_id",
    "forward_signature",
    "forward_sender_name",
    "forward_date",
)

_RUIDOS_SILENCIO = frozenset(
    {
        "(musica de fundo)",
        "(música de fundo)",
        "[musica]",
        "[música]",
        "(musica)",
        "(música)",
        "(ruido)",
        "(ruído)",
        "(silencio)",
        "(silêncio)",
        "legenda",
        "legendas pela comunidade",
        "obrigado por assistir",
    }
)

_ASSINATURAS_EXECUTAVEIS = (
    b"\x7fELF",  # ELF Linux
    b"MZ",  # PE/EXE Windows
    b"#!",  # script shebang
    b"\xfe\xed\xfa\xce",  # Mach-O
    b"\xfe\xed\xfa\xcf",
    b"\xce\xfa\xed\xfe",
    b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",
)

_EXT_POR_MIME: dict[str, str] = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "audio/mpeg": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "video/mp4": ".mp4",
}


class ErroMidia(ValueError):
    """Arquivo rejeitado (codigo: nome_invalido, tipo_proibido, grande, vazio, audio_formato)."""

    def __init__(self, codigo: str, mensagem: str) -> None:
        super().__init__(mensagem)
        self.codigo = codigo


class TranscricaoIndisponivel(RuntimeError):
    """Whisper local ou modelo não configurados nesta instalação."""


@dataclass(frozen=True)
class AnexoSalvo:
    identificador: str
    sha256: str
    tamanho: int
    extensao: str


@dataclass(frozen=True)
class ConfigWhisper:
    binario: Path | None = None
    modelo: Path | None = None
    ffmpeg: str = "ffmpeg"
    prompt: str = ""


Transcritor = Callable[[bytes, str], str]


def eh_mensagem_recebida(mensagem: Mapping[str, Any]) -> bool:
    """Detecta mensagem encaminhada conforme as chaves da Telegram Bot API."""
    return any(chave in mensagem for chave in _CHAVES_ENCAMINHAMENTO)


def _sem_acento(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def eh_ruido_silencio(texto: str) -> bool:
    """Descarta alucinações clássicas de silêncio do Whisper (paridade com a v1)."""
    limpo = (texto or "").strip()
    if not limpo:
        return True
    minusculo = limpo.lower()
    normalizado = _sem_acento(limpo)
    if minusculo in _RUIDOS_SILENCIO or normalizado in _RUIDOS_SILENCIO:
        return True
    return bool(re.fullmatch(r"^[\(\[\*].*[\)\]\*]$", limpo) and len(limpo) < 40)


def validar_nome_e_extensao(nome_bruto: str | None, mime: str | None = None) -> tuple[str, str]:
    """Valida nome e extensão contra travessia e lista fechada. Devolve `(titulo, extensao)`."""
    bruto = (nome_bruto or "").strip()
    if bruto:
        if (
            "\x00" in bruto
            or "/" in bruto
            or "\\" in bruto
            or ".." in bruto
            or any(ord(c) < 32 or ord(c) == 127 for c in bruto)
        ):
            raise ErroMidia("nome_invalido", "Nome de arquivo inválido.")
        ext = Path(bruto).suffix.lower()
        stem = Path(bruto).stem.strip()
    else:
        ext = ""
        stem = ""

    if not ext and mime:
        ext = _EXT_POR_MIME.get(mime.split(";", 1)[0].strip().lower(), "")

    if ext not in EXTENSOES_PERMITIDAS:
        raise ErroMidia(
            "tipo_proibido", f"Tipo de arquivo não permitido ({ext or 'sem extensão'})."
        )

    titulo = " ".join(stem.replace("_", " ").split()).strip()[:120] or "Documento"
    return titulo, ext


def validar_conteudo_binario(dados: bytes, extensao: str, *, limite_bytes: int) -> None:
    """Confere tamanho, recusa executáveis e valida assinatura do formato declarado."""
    if not dados:
        raise ErroMidia("vazio", "Arquivo vazio.")
    if len(dados) > limite_bytes:
        raise ErroMidia("grande", "Arquivo maior que o limite permitido.")
    for assinatura in _ASSINATURAS_EXECUTAVEIS:
        if dados.startswith(assinatura):
            raise ErroMidia("tipo_proibido", "Arquivo executável recusado.")

    if extensao == ".pdf" and not dados.startswith(b"%PDF-"):
        raise ErroMidia("tipo_proibido", "Conteúdo não corresponde a um PDF válido.")
    if extensao == ".png" and not dados.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ErroMidia("tipo_proibido", "Conteúdo não corresponde a um PNG válido.")
    if extensao in {".jpg", ".jpeg"} and not dados.startswith(b"\xff\xd8\xff"):
        raise ErroMidia("tipo_proibido", "Conteúdo não corresponde a uma imagem JPEG válida.")
    if extensao in {".docx", ".xlsx"} and not dados.startswith(b"PK\x03\x04"):
        raise ErroMidia("tipo_proibido", "Conteúdo não corresponde a um documento Office válido.")
    if extensao == ".wav" and not (
        len(dados) >= 12 and dados[:4] == b"RIFF" and dados[8:12] == b"WAVE"
    ):
        raise ErroMidia("tipo_proibido", "Conteúdo não corresponde a um áudio WAV válido.")
    if extensao == ".mp3" and not (
        dados.startswith(b"ID3")
        or (len(dados) >= 2 and dados[0] == 0xFF and (dados[1] & 0xE0) == 0xE0)
    ):
        raise ErroMidia("tipo_proibido", "Conteúdo não corresponde a um áudio MP3 válido.")
    if extensao == ".mp4" and not (len(dados) >= 12 and dados[4:8] == b"ftyp"):
        raise ErroMidia("tipo_proibido", "Conteúdo não corresponde a um vídeo MP4 válido.")


def salvar_anexo(estado: Path, dados: bytes, extensao: str) -> AnexoSalvo:
    """Grava `<estado>/anexos/<sha256><ext>` atomicamente, compatível com `karu.api.anexos`."""
    pasta = estado / "anexos"
    pasta.mkdir(parents=True, exist_ok=True, mode=0o700)
    sha256 = hashlib.sha256(dados).hexdigest()
    identificador = f"{sha256}{extensao}"
    destino = pasta / identificador
    if not destino.exists():
        temporario = pasta / f".{identificador}.{os.getpid()}.tmp"
        descritor = os.open(
            temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600
        )
        try:
            with os.fdopen(descritor, "wb") as saida:
                saida.write(dados)
                saida.flush()
                os.fsync(saida.fileno())
            os.replace(temporario, destino)
        except BaseException:
            if temporario.exists():
                temporario.unlink(missing_ok=True)
            raise
    return AnexoSalvo(
        identificador=identificador,
        sha256=sha256,
        tamanho=len(dados),
        extensao=extensao,
    )


def caminho_ficha_fonte(titulo: str, agora: datetime, repeticao: int = 0) -> str:
    nome = nome_do_titulo(titulo, repeticao=repeticao, agora=agora)
    return f"fontes/{nome}"


def montar_ficha_fonte(
    *,
    titulo: str,
    nome_original: str,
    anexo: AnexoSalvo,
    pessoa: Pessoa,
    agora: datetime,
    legenda: str = "",
    recebida: bool = False,
) -> bytes:
    """Ficha de fonte em `fontes/` com 5 campos de frontmatter e link para `/api/v1/anexos/`."""
    legenda_limpa = legenda.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "").strip()
    if legenda_limpa and recebida:
        bloco_humano = f"> *Mensagem recebida*\n\n{legenda_limpa}"
    elif legenda_limpa:
        bloco_humano = legenda_limpa
    elif recebida:
        bloco_humano = "> *Mensagem recebida*"
    else:
        bloco_humano = "*(vazio)*"

    detalhes = [
        f"- **Arquivo:** `{nome_original}`",
        f"- **Tamanho:** {anexo.tamanho} bytes",
        f"- **SHA-256:** `{anexo.sha256}`",
        f"- **Anexo:** [Abrir arquivo](/api/v1/anexos/{anexo.identificador})",
    ]
    if recebida:
        detalhes.append("- **Procedência:** mensagem recebida")

    conteudo = (
        "---\n"
        "tipo: fonte\n"
        f"ambiente: {pessoa.ambiente}\n"
        f"autor: {pessoa.id}\n"
        f'criado: "{agora:%Y-%m-%dT%H:%M}"\n'
        "origem: telegram\n"
        "---\n\n"
        f"# {titulo}\n\n"
        "## Nas minhas palavras\n\n"
        f"{bloco_humano}\n\n"
        "## Complemento da IA\n\n" + "\n".join(detalhes) + "\n"
    )
    return conteudo.encode("utf-8")


def _localizar_whisper(config: ConfigWhisper | None = None) -> tuple[Path, Path, str, str]:
    env_bin = (os.environ.get("KARU_WHISPER_BIN") or os.environ.get("WHISPER_BIN") or "").strip()
    candidatos_bin: list[Path] = []
    if config and config.binario is not None:
        candidatos_bin.append(config.binario)
    if env_bin:
        candidatos_bin.append(Path(env_bin))
    no_path = shutil.which("whisper-cli")
    if no_path:
        candidatos_bin.append(Path(no_path))
    candidatos_bin.extend(
        [
            Path("/opt/whisper.cpp/build/bin/whisper-cli"),
            Path("/opt/whisper.cpp/whisper-cli"),
            Path.home() / ".local/share/whisper.cpp/build/bin/whisper-cli",
            Path.home() / ".local/bin/whisper-cli",
        ]
    )
    binario = next((p for p in candidatos_bin if p.is_file() and os.access(p, os.X_OK)), None)

    env_mod = (
        os.environ.get("KARU_WHISPER_MODEL") or os.environ.get("WHISPER_MODEL") or ""
    ).strip()
    candidatos_mod: list[Path] = []
    if config and config.modelo is not None:
        candidatos_mod.append(config.modelo)
    if env_mod:
        candidatos_mod.append(Path(env_mod))
    candidatos_mod.extend(
        [
            Path("/opt/whisper.cpp/models/ggml-base.bin"),
            Path("/opt/whisper.cpp/models/ggml-small.bin"),
            Path.home() / ".local/share/whisper.cpp/models/ggml-base.bin",
            Path.home() / ".local/share/whisper.cpp/models/ggml-small.bin",
        ]
    )
    modelo = next((p for p in candidatos_mod if p.is_file()), None)

    ffmpeg = shutil.which((config.ffmpeg if config else "") or "ffmpeg")
    if binario is None or modelo is None or ffmpeg is None:
        raise TranscricaoIndisponivel("Whisper local ou ffmpeg não configurados.")

    prompt = (
        (config.prompt if config else "")
        or os.environ.get("KARU_WHISPER_PROMPT")
        or os.environ.get("WHISPER_INITIAL_PROMPT")
        or ""
    ).strip()
    return binario.absolute(), modelo.absolute(), os.path.abspath(ffmpeg), prompt


def criar_transcritor_whisper(config: ConfigWhisper | None = None) -> Transcritor:
    """Cria transcritor local baseado em ffmpeg + whisper.cpp (sem nuvem)."""

    def transcrever(dados_audio: bytes, mime: str) -> str:
        try:
            return _transcrever(dados_audio, mime)
        except subprocess.TimeoutExpired:
            raise RuntimeError("A transcrição demorou além do limite.") from None

    def _transcrever(dados_audio: bytes, mime: str) -> str:
        if not dados_audio:
            raise ErroMidia("vazio", "Áudio vazio.")
        if len(dados_audio) > LIMITE_BYTES_AUDIO:
            raise ErroMidia("grande", "Áudio maior que o limite permitido.")
        binario, modelo, ffmpeg, prompt = _localizar_whisper(config)
        # Só o áudio de voz do Telegram (OGG/Opus). O formato vem do conteúdo, nunca do `mime`,
        # que quem manda pode inventar; assim o ffmpeg só abre o leitor de OGG.
        if not dados_audio.startswith(ASSINATURA_OGG):
            raise ErroMidia("audio_formato", "O áudio não está em OGG.")
        with tempfile.TemporaryDirectory(prefix="karu-audio-") as tmpdir:
            entrada = Path(tmpdir) / "entrada.ogg"
            wav = Path(tmpdir) / "convertido.wav"
            entrada.write_bytes(dados_audio)
            env = {"HOME": tmpdir, "TMPDIR": tmpdir, "PATH": os.defpath, "LANG": "C.UTF-8"}
            res_ff = subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-f",
                    "ogg",
                    "-i",
                    str(entrada),
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-c:a",
                    "pcm_s16le",
                    "-fs",
                    str(LIMITE_WAV),
                    str(wav),
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                cwd=tmpdir,
                env=env,
                timeout=60,
                check=False,
            )
            if res_ff.returncode != 0 or not wav.is_file():
                raise RuntimeError("Falha ao converter áudio com ffmpeg.")
            if wav.stat().st_size >= LIMITE_WAV:
                raise RuntimeError("O áudio convertido ultrapassou o limite da transcrição.")

            comando = [str(binario), "-m", str(modelo), "-f", str(wav), "-l", "pt", "-nt"]
            if prompt:
                comando.extend(["--prompt", prompt])
            with (Path(tmpdir) / "transcricao.txt").open("w+b") as saida:
                res_w = subprocess.run(
                    comando,
                    stdin=subprocess.DEVNULL,
                    stdout=saida,
                    stderr=subprocess.DEVNULL,
                    cwd=tmpdir,
                    env=env,
                    timeout=180,
                    check=False,
                )
                if res_w.returncode != 0:
                    raise RuntimeError("Falha ao transcrever áudio com whisper.cpp.")
                saida.seek(0)
                bruto = saida.read(LIMITE_TRANSCRICAO + 1)
            if len(bruto) > LIMITE_TRANSCRICAO:
                raise RuntimeError("A transcrição ultrapassou o limite de texto.")
            linhas = [
                linha.strip()
                for linha in bruto.decode("utf-8", errors="replace").splitlines()
                if linha.strip() and not linha.startswith("whisper_")
            ]
            return " ".join(linhas).strip()

    return transcrever
