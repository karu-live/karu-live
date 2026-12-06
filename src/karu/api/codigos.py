"""Leitura da mesma tabela YAML usada pelo bot, para a caixa do Portal."""

from fastapi import APIRouter

from karu.telegram.codigos import ler_codigos


def criar_rotas_codigos() -> APIRouter:
    rotas = APIRouter()

    @rotas.get("/api/v1/codigos-rapidos")
    def listar() -> dict[str, object]:
        return ler_codigos()

    return rotas
