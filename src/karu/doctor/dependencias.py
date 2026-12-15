"""As ferramentas de fora do código (ffmpeg e whisper.cpp): o que há e se a versão está antiga.

Só leitura. Elas são opcionais: sem elas o Karu funciona, só não transcreve áudio do Telegram. Por
isso "não achei" é um item ✅ ("desligada"), e só uma versão **antiga** do `ffmpeg` vira ⚠️.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from karu.doctor.modelo import Item, aviso, ok

AREA = "As ferramentas de fora"
# Recomendada, não exigida: o ffmpeg abre arquivos que vêm de fora, e as versões novas trazem
# correções de segurança dos leitores de formato. O Karu foi testado com a 8.0.
FFMPEG_RECOMENDADO = (7, 0)
_VERSAO = re.compile(r"ffmpeg version n?(\d+)\.(\d+)")
_TEMPO_LIMITE = 10


@dataclass(frozen=True)
class Sonda:
    """O que se achou na máquina. `ffmpeg` é a primeira linha de `ffmpeg -version`, ou `None`."""

    ffmpeg: str | None
    whisper: bool


def sondar() -> Sonda:
    """Procura as ferramentas de verdade (o `karu doctor` usa esta; os testes passam outra)."""
    from karu.telegram.midia import TranscricaoIndisponivel, _localizar_whisper

    try:
        saida = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True,
            text=True,
            timeout=_TEMPO_LIMITE,
            check=False,
        ).stdout
        ffmpeg = saida.splitlines()[0] if saida.strip() else None
    except (OSError, subprocess.SubprocessError):
        ffmpeg = None
    try:
        _localizar_whisper()
        whisper = True
    except TranscricaoIndisponivel:
        whisper = False
    return Sonda(ffmpeg=ffmpeg, whisper=whisper)


def verificar(sonda: Callable[[], Sonda] = sondar) -> list[Item]:
    achado = sonda()
    itens: list[Item] = []
    if achado.ffmpeg is None:
        itens.append(
            ok(
                "dependencias.ffmpeg",
                AREA,
                "ffmpeg: não achei (a transcrição de áudio fica desligada).",
            )
        )
    else:
        encontrada = _VERSAO.search(achado.ffmpeg)
        if encontrada is None:
            itens.append(
                ok(
                    "dependencias.ffmpeg",
                    AREA,
                    "ffmpeg encontrado (não reconheci o número da versão).",
                )
            )
        else:
            versao = (int(encontrada.group(1)), int(encontrada.group(2)))
            texto = f"{versao[0]}.{versao[1]}"
            if versao < FFMPEG_RECOMENDADO:
                recomendada = ".".join(map(str, FFMPEG_RECOMENDADO))
                itens.append(
                    aviso(
                        "dependencias.ffmpeg",
                        AREA,
                        f"O ffmpeg {texto} está antigo (recomendo a {recomendada} ou mais nova).",
                        "Atualize o ffmpeg pelo gerenciador de pacotes do sistema.",
                    )
                )
            else:
                itens.append(ok("dependencias.ffmpeg", AREA, f"ffmpeg {texto}."))
    if achado.whisper:
        itens.append(
            ok("dependencias.whisper", AREA, "whisper.cpp e o modelo de voz: prontos para o áudio.")
        )
    else:
        itens.append(
            ok(
                "dependencias.whisper",
                AREA,
                "whisper.cpp: não configurado (o áudio do Telegram não é transcrito).",
            )
        )
    return itens
