"""Leitura autenticada dos binários preservados pela destilação, confinados ao estado local."""

import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Response

from karu.nucleo.arquivos import ler, pai


def criar_rotas_anexos(estado: Path) -> APIRouter:
    rotas = APIRouter()

    @rotas.get("/api/v1/anexos/{identificador}")
    def abrir(identificador: str) -> Response:
        if not re.fullmatch(
            r"[0-9a-f]{64}\.(pdf|png|jpg|jpeg|mp3|wav|docx|xlsx|mp4)", identificador
        ):
            raise HTTPException(status_code=404, detail="Documento não encontrado.")
        try:
            with pai(estado, "anexos/" + identificador) as (fd, nome):
                dados = ler(fd, nome)
        except (FileNotFoundError, OSError, ValueError):
            dados = None
        if dados is None:
            raise HTTPException(status_code=404, detail="Documento não encontrado.")
        return Response(
            dados,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{identificador}"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    return rotas
