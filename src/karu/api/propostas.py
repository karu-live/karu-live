"""Rotas das propostas da IA: listar as pendentes, aprovar e recusar.

- Uma proposta é uma mudança que o Karu **sugeriu** numa nota; nada muda até a pessoa aprovar.
- "Cada um aprova a sua": só quem pediu a proposta aprova ou recusa (outra pessoa recebe 403). Todas
  as pessoas veem as pendentes (o cofre é colaborativo), com quem pediu e um diff legível.
- Aprovar usa o `aprovar` do núcleo, com o aprovador vindo da sessão; se a nota mudou desde a
  proposta, 409 e nada é gravado. O que aprova e o que recusa deixam recibo.
"""

from __future__ import annotations

import base64
import difflib
import hashlib
import logging
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from karu.api.escrita import reindexar, traduzir
from karu.busca import Busca
from karu.destilacao import Destilador
from karu.escrita import Escritor
from karu.membros import ler_dono
from karu.nucleo.cofre import Cofre, PropostaNegada, pode_decidir_proposta

LIMITE_HISTORICO = 50
_ID = re.compile(r"[0-9a-f]{32}")
LIMITE_DIFF = 200
_LOG = logging.getLogger("karu.curador")


class EdicaoInbox(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caminho: str = Field(min_length=1, max_length=512)
    conteudo: str = Field(max_length=1_000_000)
    versao: str = Field(pattern=r"^[0-9a-f]{64}$")


def _texto(codificado: str | None) -> list[str]:
    if codificado is None:
        return []
    return base64.b64decode(codificado).decode("utf-8", errors="replace").splitlines()


def diff_legivel(evento: dict[str, Any]) -> list[str]:
    if evento.get("plano_destilacao"):
        plano = ["Plano de destilação — nada aplicado; confira os destinos e as origens:"]
        for item in evento["plano_destilacao"]:
            plano.extend(
                [
                    f"{item['tipo']}: {item['titulo']} → {item['caminho']}",
                    "Origens: " + ", ".join(item["origens"]),
                    "Objetivo: " + str(item.get("objetivo") or ""),
                    "Prazo: " + str(item.get("prazo") or ""),
                    "Relacionadas: " + str(item.get("relacionadas") or []),
                    "Vínculos entre destinos: " + str(item.get("vinculos") or []),
                ]
            )
            plano.extend(item["complemento"].splitlines())
        return [
            *plano,
            "Aprovar cria os destinos, conserva os originais no arquivo com "
            "referências e retira-os da pasta de origem.",
        ]
    linhas = difflib.unified_diff(
        _texto(evento.get("antes")),
        _texto(evento.get("depois")),
        fromfile="antes",
        tofile="depois",
        lineterm="",
        n=2,
    )
    partes = list(linhas)
    return partes if evento.get("origem_inbox") else partes[:LIMITE_DIFF]


def _nao_encontrada() -> JSONResponse:
    return JSONResponse({"detail": "Proposta não encontrada."}, status_code=404)


def _reabrir_inbox_recusada(nucleo: Cofre, origem: str) -> None:
    """Após decidir o grupo, volta a oferecer a captura se alguma saída foi recusada."""
    atual = nucleo.conteudo_atual(origem)
    if atual is None:
        return
    achado = re.search(rb'(?m)^curador_id: "([0-9a-f]{32})"\r?$', atual)
    if achado is None:
        return
    identidade = achado[1].decode("ascii")
    eventos = nucleo.recibos()
    grupo = [
        e
        for e in eventos
        if e.get("tipo") == "proposta"
        and e.get("origem_inbox") == origem
        and e.get("id_captura") == identidade
    ]
    decididas = {e.get("referencia") for e in eventos if e.get("tipo") in {"aprovar", "recusar"}}
    recusadas = {
        e.get("referencia")
        for e in eventos
        if e.get("tipo") == "recusar" and not e.get("substituida_por")
    }
    if (
        grupo
        and all(e["id"] in decididas for e in grupo)
        and any(e["id"] in recusadas for e in grupo)
    ):
        nucleo.marcar_curadoria(
            origem,
            {"curado_em": "", "curando_em": "", "curador_tentativas": 0, "proposta_id": ""},
            esperado=atual,
        )


def criar_rotas_propostas(cofre: Path, estado: Path, busca: Busca) -> APIRouter:
    rotas = APIRouter(prefix="/api/v1/propostas")
    escritor = Escritor(cofre, estado)

    def achar(nucleo: Cofre, identificador: str) -> dict[str, Any] | None:
        if not _ID.fullmatch(identificador):
            return None
        return next((p for p in nucleo.propostas_pendentes() if p["id"] == identificador), None)

    @rotas.get("")
    def listar(request: Request) -> JSONResponse:
        eu = request.state.pessoa.id
        try:
            pendentes = escritor.nucleo().propostas_pendentes()
            dono = ler_dono(cofre) if any(p.get("pediu_por") is None for p in pendentes) else None
        except Exception as erro:
            return traduzir(erro)
        itens = [
            {
                "id": p["id"],
                "caminho": p["caminho"],
                "pediu_por": p.get("pediu_por"),
                "quando": p["quando"],
                "pode_aprovar": pode_decidir_proposta(p.get("pediu_por"), eu, dono),
                "origem_inbox": p.get("origem_inbox"),
                "justificativa": p.get("justificativa"),
                "diff": diff_legivel(p),
                **(
                    {
                        "depois": base64.b64decode(p["depois"]).decode("utf-8"),
                        "versao": p["hash_depois"],
                        "grupo_total": p.get("grupo_total", 1),
                        "classe_inbox": p.get("classe_inbox"),
                        "id_captura": p.get("id_captura"),
                    }
                    if p.get("origem_inbox")
                    else {}
                ),
            }
            for p in reversed(pendentes)
        ]
        return JSONResponse({"propostas": itens})

    @rotas.get("/historico")
    def historico(request: Request, estado: str = "todas") -> JSONResponse:
        """As propostas já decididas (aplicada, recusada, desfeita), da mais recente."""
        try:
            eventos = escritor.nucleo().recibos()
        except Exception as erro:
            return traduzir(erro)
        decisoes = {
            e["referencia"]: e
            for e in eventos
            if e.get("tipo") in {"aprovar", "recusar"} and e.get("referencia")
        }
        desfeitas = {e.get("referencia") for e in eventos if e.get("tipo") == "desfazer"}
        itens: list[dict[str, Any]] = []
        for p in reversed(eventos):
            decisao = decisoes.get(p["id"]) if p.get("tipo") == "proposta" else None
            if decisao is None:
                continue
            situacao = (
                "recusada"
                if decisao["tipo"] == "recusar"
                else "desfeita"
                if decisao["id"] in desfeitas
                else "aplicada"
            )
            if estado not in ("todas", situacao):
                continue
            itens.append(
                {
                    "id": p["id"],
                    "caminho": p["caminho"],
                    "pediu_por": p.get("pediu_por"),
                    "quando": decisao["quando"],
                    "estado": situacao,
                    "origem_inbox": p.get("origem_inbox"),
                    "justificativa": p.get("justificativa"),
                    "diff": diff_legivel(p),
                }
            )
            if len(itens) >= LIMITE_HISTORICO:
                break
        return JSONResponse({"propostas": itens})

    def decidir(identificador: str, request: Request, aprovar: bool) -> JSONResponse:
        eu = request.state.pessoa.id
        try:
            nucleo = escritor.nucleo()
            proposta = achar(nucleo, identificador)
            if proposta is None:
                return _nao_encontrada()
            if aprovar:
                recibo = (
                    Destilador(cofre, estado, request.state.pessoa, busca).aprovar(identificador)
                    if proposta.get("operacoes_destilacao")
                    else nucleo.aprovar(identificador, aprovador=eu)
                )
                arquivado = None
                arquivamento_pendente = False
                if proposta.get("origem_inbox"):
                    try:
                        arquivado = nucleo.arquivar_inbox_aprovada(str(proposta["origem_inbox"]))
                        if arquivado is None:
                            _reabrir_inbox_recusada(nucleo, str(proposta["origem_inbox"]))
                            eventos = nucleo.recibos()
                            recusadas = {
                                e.get("referencia") for e in eventos if e.get("tipo") == "recusar"
                            }
                            grupo = [
                                e
                                for e in eventos
                                if e.get("tipo") == "proposta"
                                and e.get("origem_inbox") == proposta["origem_inbox"]
                                and e.get("id_captura") == proposta.get("id_captura")
                                and e["id"] not in recusadas
                            ]
                            aprovadas = {
                                e.get("referencia") for e in eventos if e.get("tipo") == "aprovar"
                            }
                            if len(grupo) == proposta.get("grupo_total") and all(
                                e["id"] in aprovadas for e in grupo
                            ):
                                arquivamento_pendente = True
                    except Exception as erro:
                        arquivamento_pendente = True
                        _LOG.warning("curador: arquivamento pendente (%s)", type(erro).__name__)
                atual = nucleo.conteudo_atual(proposta["caminho"])
                resposta: dict[str, Any] = {
                    "recibo": recibo,
                    "caminho": proposta["caminho"],
                    "versao": hashlib.sha256(atual).hexdigest() if atual is not None else None,
                    **({"inbox_arquivada": arquivado} if arquivado else {}),
                    **({"inbox_arquivamento_pendente": True} if arquivamento_pendente else {}),
                }
            else:
                resposta = {"recibo": nucleo.recusar(identificador, por=eu)}
                if proposta.get("origem_inbox"):
                    try:
                        _reabrir_inbox_recusada(nucleo, str(proposta["origem_inbox"]))
                    except Exception as erro:
                        _LOG.warning(
                            "curador: retomada da inbox pendente (%s)", type(erro).__name__
                        )
        except PropostaNegada as erro:
            return JSONResponse({"detail": str(erro)}, status_code=403)
        except Exception as erro:
            return traduzir(erro)
        if aprovar:
            reindexar(busca)
        return JSONResponse(resposta)

    @rotas.post("/{proposta}/aprovar")
    def aprovar(proposta: str, request: Request) -> JSONResponse:
        return decidir(proposta, request, True)

    @rotas.post("/{proposta}/recusar")
    def recusar(proposta: str, request: Request) -> JSONResponse:
        return decidir(proposta, request, False)

    @rotas.post("/{proposta}/editar")
    def editar(proposta: str, pedido: EdicaoInbox, request: Request) -> JSONResponse:
        if not _ID.fullmatch(proposta):
            return _nao_encontrada()
        nucleo = escritor.nucleo()
        pendente = achar(nucleo, proposta)
        if pendente is None:
            return _nao_encontrada()
        if pendente.get("pediu_por") != request.state.pessoa.id:
            return JSONResponse(
                {"detail": "Só quem pediu pode editar a proposta."}, status_code=403
            )
        try:
            nova, recibo = nucleo.editar_proposta_inbox(
                proposta,
                pedido.caminho,
                pedido.conteudo.encode("utf-8"),
                pedido.versao,
                por=request.state.pessoa.id,
            )
        except Exception as erro:
            return traduzir(erro)
        return JSONResponse({"id": nova, "recibo": recibo})

    return rotas
