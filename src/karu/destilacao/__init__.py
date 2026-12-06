"""Destilação: preparar plano, aguardar autorização e aplicar sem perder originais."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from karu.busca import Busca
from karu.destilacao.analise import analisar, expandir, humano, ler_origem
from karu.destilacao.lotes import organizar
from karu.escrita import Escritor
from karu.membros import Pessoa, _abrir_cofre, _ambientes_fd
from karu.nomes import nome_do_titulo, wikilink
from karu.nucleo.arquivos import gravar, ler, pai, validar_relativo
from karu.nucleo.bloco_humano import extrair_bloco_humano
from karu.nucleo.cofre import (
    AUTORIA_IA,
    Cofre,
    Conflito,
    _codificar,
    _decodificar,
    _proteger,
    _validar_criacao,
)
from karu.sessoes import validar_estado

TIPOS = {
    "area": "areas",
    "projeto": "projetos",
    "nota": "notas",
    "fonte": "fontes",
    "arquivo": "arquivo",
}


def _ler(raiz: Path, caminho: str) -> bytes | None:
    validar_relativo(caminho)
    try:
        with pai(raiz, caminho) as (fd, nome):
            return ler(fd, nome)
    except FileNotFoundError:
        return None


def _nota(
    tipo: str, ambiente: str, titulo: str, voz: bytes, complemento: str, agora: datetime
) -> bytes:
    if any(c in titulo for c in "\r\n\x00") or not titulo.strip():
        raise ValueError("Título inválido")
    if len(titulo) > 120 or len(complemento) > 12000 or "\x00" in complemento:
        raise ValueError("Texto inválido")
    cab = (
        f"---\ntipo: {tipo}\nambiente: {json.dumps(ambiente)}\nautor: "
        f'ia\ncriado: "{agora.isoformat()}"\norigem: destilacao\n---\n\n# {titulo}\n\n'
    ).encode()
    bloco = b"## Nas minhas palavras\n\n" + voz + (b"" if voz.endswith(b"\n") else b"\n")
    resultado = cab + bloco + b"\n## Complemento da IA\n\n" + complemento.encode() + b"\n"
    # A seção é montada só por código, com bytes humanos; o modelo não a fornece.
    if extrair_bloco_humano(resultado) != bloco + b"\n":
        raise ValueError("Estrutura da voz humana ambígua")
    _validar_criacao(resultado)
    return resultado


_TIPOS_DE_DESTINO = frozenset({"projeto", "area"})


class Destilador:
    def __init__(
        self, cofre: Path, estado: Path, pessoa: Pessoa, busca: Busca, agora: datetime | None = None
    ) -> None:
        self.cofre = Path(os.path.abspath(cofre))
        self.estado = validar_estado(estado, self.cofre)
        self.pessoa = pessoa
        self.busca = busca
        self.agora = agora or datetime.now(UTC)
        self.escritor = Escritor(self.cofre, self.estado)

    def analisar(self, caminhos: list[str]) -> dict[str, Any]:
        dados = analisar(self.cofre, self.pessoa, self.busca, expandir(self.cofre, caminhos))
        identificador = uuid.uuid4().hex
        publico = {
            "sucesso": True,
            "analise": identificador,
            "itens": [
                {k: v for k, v in i.items() if k not in {"bruto", "essencial"}}
                for i in dados["itens"]
            ],
            "lotes": dados["lotes"],
            # O modelo só precisa dos destinos possíveis. O índice inteiro estoura o limite
            # abaixo em cofres de algumas centenas de notas; as parecidas vêm em `relacionadas`.
            "catalogo": [n for n in dados["catalogo"] if n["tipo"] in _TIPOS_DE_DESTINO],
        }
        if len(json.dumps(publico, ensure_ascii=False)) > 60000:
            raise ValueError("Divida o lote: a leitura integral não cabe no contexto")
        dados_bytes = json.dumps(dados, ensure_ascii=False).encode()
        with _abrir_cofre(self.estado, criar=True):
            pass
        with pai(self.estado, f"destilacao/{identificador}.json", criar=True) as (fd, nome):
            gravar(fd, nome, dados_bytes, None)
        return publico

    def _analise(self, identificador: str) -> dict[str, Any]:
        if not re.fullmatch("[0-9a-f]{32}", identificador):
            raise ValueError("Análise inválida")
        bruto = _ler(self.estado, f"destilacao/{identificador}.json")
        if bruto is None:
            raise ValueError("Análise não encontrada")
        dados: dict[str, Any] = json.loads(bruto)
        if dados["pediu_por"] != self.pessoa.id:
            raise PermissionError("Só quem pediu pode propor esta destilação")
        for item in dados["itens"]:
            if hashlib.sha256(ler_origem(self.cofre, item["caminho"])).hexdigest() != item["hash"]:
                raise Conflito("Captura mudou: refaça a análise")
        return dados

    @staticmethod
    def _pendentes(nucleo: Cofre) -> list[dict[str, Any]]:
        # Chamado sob a trava do núcleo, sem adquirir um segundo flock.
        eventos = nucleo._eventos()
        usadas = {e.get("referencia") for e in eventos}
        return [e for e in eventos if e["tipo"] == "proposta" and e["id"] not in usadas]

    def propor(self, analise: str, destinos: list[dict[str, Any]]) -> dict[str, Any]:
        dados = self._analise(analise)
        if not destinos or len(destinos) > 40:
            raise ValueError("Plano sem destinos ou grande demais")
        nucleo = self.escritor.nucleo()
        origem_id = hashlib.sha256(
            json.dumps(sorted((i["caminho"], i["hash"]) for i in dados["itens"])).encode()
        ).hexdigest()
        receita = hashlib.sha256(
            json.dumps(destinos, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        with nucleo._travas():
            substitui = None
            for p in self._pendentes(nucleo):
                if (
                    p.get("origens_destilacao") == origem_id
                    and p.get("pediu_por") == self.pessoa.id
                ):
                    if p.get("receita_destilacao") == receita:
                        return {
                            "sucesso": True,
                            "proposta": p["id"],
                            "caminho": p["caminho"],
                            "plano": p["plano_destilacao"],
                            "aplicada": False,
                        }
                    if any(e.get("destilacao_id") == p["id"] for e in nucleo._eventos()):
                        raise Conflito("Aplicação em andamento: retome o plano autorizado")
                    substitui = str(p["id"])
            return self._propor(nucleo, dados, analise, destinos, origem_id, receita, substitui)

    def _propor(
        self,
        nucleo: Cofre,
        dados: dict[str, Any],
        analise: str,
        destinos: list[dict[str, Any]],
        origem_id: str,
        receita: str,
        substitui: str | None,
    ) -> dict[str, Any]:
        fontes = {i["caminho"]: i for i in dados["itens"]}
        usados: set[str] = set()
        operacoes: list[dict[str, Any]] = []
        notas_finais = []
        resumo = []
        referencias_existentes: dict[str, list[str]] = {}
        reservados = {
            op["caminho"]
            for p in self._pendentes(nucleo)
            if p["id"] != substitui
            for op in p.get("operacoes_destilacao", [{"caminho": p["caminho"]}])
        }
        with _abrir_cofre(self.cofre) as fd:
            ambientes = {a.nome for a in _ambientes_fd(fd) if a.estado != "arquivado"}

        with _abrir_cofre(self.cofre) as fd:
            arquivados = {a.nome for a in _ambientes_fd(fd) if a.estado == "arquivado"}
        if any(p.split("/")[0] in arquivados - {"arquivo"} for p in fontes):
            raise ValueError("Ambiente arquivado: só leitura")

        def criar(caminho: str, depois: bytes, *, estado: bool = False) -> None:
            raiz = self.estado if estado else self.cofre
            antes = _ler(raiz, caminho)
            if antes is not None and antes != depois:
                raise FileExistsError(caminho)
            operacoes.append(
                {
                    "caminho": caminho,
                    "estado": estado,
                    "antes": _codificar(antes),
                    "depois": self._snapshot(depois) if estado else _codificar(depois),
                }
            )

        for destino in destinos:
            tipo = destino["tipo"]
            titulo = destino["titulo"]
            ambiente = destino.get("ambiente") or self.pessoa.ambiente
            if tipo not in TIPOS or ambiente not in ambientes:
                raise ValueError("Tipo ou ambiente inválido")
            itens = [fontes[o["caminho"]] for o in destino["origens"] if o["caminho"] in fontes]
            if not itens or len(itens) != len(destino["origens"]):
                raise ValueError("Origem não analisada")
            caminhos = {i["caminho"] for i in itens}
            if len(caminhos) != len(itens):
                raise ValueError("Origem repetida no destino")
            if usados & caminhos:
                raise ValueError("Cada origem pertence a um destino")
            usados.update(caminhos)
            if tipo == "area" and destino.get("prazo"):
                raise ValueError("Área contínua não tem prazo final")
            if tipo == "projeto" and not destino.get("objetivo"):
                raise ValueError("Projeto precisa de entrega/objetivo")
            for lote in dados["lotes"]:
                if caminhos & set(lote["itens"]) and (
                    tipo != "projeto" or not set(lote["itens"]) <= caminhos
                ):
                    raise ValueError("Capturas convergentes devem formar um projeto consolidado")
            pasta = (
                f"{ambiente}/{TIPOS[tipo]}"
                if tipo in {"area", "projeto", "nota"}
                else "fontes"
                if tipo == "fonte"
                else f"arquivo/{ambiente}/notas"
            )
            caminho = ""
            for repeticao in range(1000):
                candidato = (
                    f"{pasta}/{nome_do_titulo(titulo, repeticao=repeticao, agora=self.agora)}"
                )
                if candidato not in reservados and _ler(self.cofre, candidato) is None:
                    caminho = candidato
                    reservados.add(caminho)
                    break
            if not caminho:
                raise FileExistsError("Destinos esgotados")
            complemento = destino["complemento"]
            if tipo == "projeto" and any(set(lote["itens"]) <= caminhos for lote in dados["lotes"]):
                complemento += "\n\n" + organizar(itens)
            if all(i["binario"] and not i["leitura_semantica"] for i in itens):
                complemento = "Ficha documental; conteúdo binário sem interpretação automática."
            if tipo == "arquivo":
                complemento += "\n\nEstado: concluído (arquivo histórico)."
            if destino.get("objetivo"):
                complemento += "\n\n## Objetivo\n" + destino["objetivo"]
            if destino.get("prazo"):
                complemento += "\n\nPrazo: " + destino["prazo"]
            voz = b""
            for item in itens:
                bruto = base64.b64decode(item["bruto"], validate=True)
                if item["binario"]:
                    if tipo != "fonte":
                        raise ValueError("Binário exige ficha de fonte")
                    ext = Path(item["caminho"]).suffix.lower()
                    anexo = item["hash"] + ext
                    criar(f"anexos/{anexo}", bruto, estado=True)
                    complemento += f"\n\n[Abrir documento](/api/v1/anexos/{anexo})"
                    if not item["leitura_semantica"]:
                        complemento += (
                            "\n\nConteúdo binário preservado; "
                            "sem interpretação automática disponível."
                        )
                else:
                    copia = humano(bruto)
                    # Texto bruto com títulos internos fica literal, sem virar estrutura do plano.
                    if extrair_bloco_humano(bruto) is None:
                        cerca = b"`" * (
                            max([len(m[0]) for m in re.finditer(rb"`+", copia)] or [2]) + 1
                        )
                        copia = cerca + b"text\n" + copia + b"\n" + cerca + b"\n"
                    if item["autor"] == "ia" and extrair_bloco_humano(bruto) is None:
                        complemento += "\n\n## Texto de origem gerado por IA\n\n" + copia.decode(
                            "utf-8"
                        )
                    else:
                        voz += b"### " + item["caminho"].encode() + b"\n\n" + copia + b"\n"
                    if item["interpretacoes"]:
                        complemento += "\n\n## Interpretações a confirmar\n" + json.dumps(
                            item["interpretacoes"], ensure_ascii=False
                        )
            for relacionado in destino.get("relacionadas", []):
                rel = relacionado["caminho"]
                validar_relativo(rel)
                if (
                    rel in fontes
                    or not rel.endswith(".md")
                    or rel.split("/")[0] in arquivados | {"arquivo"}
                ):
                    raise ValueError("Referência precisa ser uma nota viva distinta das origens")
                ler_origem(self.cofre, rel)
                referencias_existentes.setdefault(rel, []).append(wikilink(caminho, titulo))
                complemento += "\n\n" + wikilink(rel, relacionado.get("titulo") or Path(rel).stem)
            conteudo = _nota(
                "nota" if tipo == "arquivo" else tipo,
                ambiente,
                titulo,
                voz,
                complemento,
                self.agora,
            )
            criar(caminho, conteudo)
            notas_finais.append(caminho)
            resumo.append(
                {
                    "tipo": tipo,
                    "titulo": titulo,
                    "caminho": caminho,
                    "origens": sorted(caminhos),
                    "objetivo": destino.get("objetivo"),
                    "prazo": destino.get("prazo"),
                    "complemento": complemento,
                    "relacionadas": destino.get("relacionadas", []),
                    "vinculos": destino.get("vinculos", []),
                }
            )
        for item in resumo:
            links = []
            for vinculo in item["vinculos"]:
                outros = [r for r in resumo if r["titulo"] == vinculo["titulo"]]
                if len(outros) != 1:
                    raise ValueError("Vínculo do plano ambíguo ou ausente")
                links.append(wikilink(outros[0]["caminho"], outros[0]["titulo"]))
            if links:
                op = next(o for o in operacoes if o["caminho"] == item["caminho"])
                op["depois"] = _codificar(
                    (_decodificar(op["depois"]) or b"") + ("\n" + "\n".join(links) + "\n").encode()
                )
        for rel, links in referencias_existentes.items():
            antes = ler_origem(self.cofre, rel)
            if not antes.endswith(b"\n"):
                raise ValueError("Nota relacionada sem quebra final: ajuste-a antes de vincular")
            depois = antes + ("## Referências da destilação\n\n" + "\n".join(links) + "\n").encode()
            _proteger(antes, depois)
            operacoes.append(
                {
                    "caminho": rel,
                    "estado": False,
                    "antes": _codificar(antes),
                    "depois": _codificar(depois),
                }
            )
        if usados != set(fontes):
            raise ValueError("O plano precisa classificar todas as origens")
        identificador = uuid.uuid4().hex
        arquivo_pasta = f"arquivo/{self.pessoa.ambiente}/inbox-processado/{identificador}"
        for item in dados["itens"]:
            bruto = base64.b64decode(item["bruto"], validate=True)
            ext = Path(item["caminho"]).suffix.lower()
            for repeticao in range(1000):
                base = nome_do_titulo(item["titulo"], repeticao=repeticao, agora=self.agora)
                nome = base if item["binario"] else base.removesuffix(".md") + ext
                rel_arquivo = f"{arquivo_pasta}/{nome}"
                if nome != "leia-me.md" and not any(o["caminho"] == rel_arquivo for o in operacoes):
                    break
            else:
                raise FileExistsError("Arquivo de originais sem nome disponível")
            if item["binario"]:
                url = "/api/v1/anexos/" + item["hash"] + ext
                criar(
                    rel_arquivo,
                    _nota(
                        "fonte",
                        self.pessoa.ambiente,
                        item["titulo"],
                        b"",
                        f"[Abrir documento]({url})\n\n" + "\n".join(notas_finais),
                        self.agora,
                    ),
                )
            else:
                criar(rel_arquivo, bruto)
            operacoes.append(
                {
                    "caminho": item["caminho"],
                    "estado": False,
                    "antes": self._snapshot(bruto) if item["binario"] else item["bruto"],
                    "depois": None,
                }
            )
        referencia = "\n".join(wikilink(p, Path(p).stem) for p in notas_finais)
        # Índice ao lado dos originais arquivados: os originais permanecem byte a byte.
        criar(
            f"{arquivo_pasta}/leia-me.md",
            _nota(
                "nota", self.pessoa.ambiente, "Originais da destilação", b"", referencia, self.agora
            ),
        )
        # Publicar todas as cópias antes de remover qualquer original.
        operacoes.sort(key=lambda o: o["depois"] is None)
        evento = nucleo._evento(
            "proposta",
            notas_finais[0],
            None,
            _decodificar(next(o["depois"] for o in operacoes if o["caminho"] == notas_finais[0])),
            AUTORIA_IA,
            pediu_por=self.pessoa.id,
            analise_destilacao=analise,
            origens_destilacao=origem_id,
            receita_destilacao=receita,
            **({"referencia": substitui} if substitui else {}),
            plano_destilacao=resumo,
            operacoes_destilacao=operacoes,
        )
        nucleo._registrar(evento)
        return {
            "sucesso": True,
            "proposta": evento["id"],
            "caminho": evento["caminho"],
            "plano": resumo,
            "aplicada": False,
        }

    def _snapshot(self, dados: bytes) -> str:
        digest = hashlib.sha256(dados).hexdigest()
        rel = f"destilacao/dados/{digest}"
        with pai(self.estado, rel, criar=True) as (fd, nome):
            atual = ler(fd, nome)
            if atual is None:
                gravar(fd, nome, dados, None)
            elif atual != dados:
                raise Conflito("Snapshot binário inválido")
        return "sha256:" + digest

    def _dados(self, codificado: str | None) -> bytes | None:
        if codificado is not None and codificado.startswith("sha256:"):
            digest = codificado[7:]
            if not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("Snapshot inválido")
            dados = _ler(self.estado, f"destilacao/dados/{digest}")
            if dados is None or hashlib.sha256(dados).hexdigest() != digest:
                raise Conflito("Snapshot binário mudou")
            return dados
        return _decodificar(codificado)

    def aprovar(self, identificador: str) -> str:
        nucleo = self.escritor.nucleo()
        with nucleo._travas():
            proposta = nucleo._buscar(identificador)
            nucleo._exigir_decisao_proposta(proposta, self.pessoa.id)
            operacoes = proposta.get("operacoes_destilacao")
            if not isinstance(operacoes, list):
                raise ValueError("Não é uma destilação")
            with _abrir_cofre(self.cofre) as fd:
                arquivados = {a.nome for a in _ambientes_fd(fd) if a.estado == "arquivado"}
            if any(
                not op["estado"] and op["caminho"].split("/")[0] in arquivados - {"arquivo"}
                for op in operacoes
            ):
                raise ValueError("Ambiente arquivado: só leitura")
            iniciada = any(
                e.get("destilacao_id") == identificador and e["tipo"] == "autorizar_destilacao"
                for e in nucleo._eventos()
            )
            for op in operacoes:
                raiz = self.estado if op["estado"] else self.cofre
                atual = _ler(raiz, op["caminho"])
                antes = self._dados(op["antes"])
                depois = self._dados(op["depois"])
                if atual != antes and not (iniciada and atual == depois):
                    raise Conflito("O plano mudou: refaça a análise")
            if not iniciada:
                nucleo._registrar(
                    nucleo._evento(
                        "autorizar_destilacao",
                        proposta["caminho"],
                        None,
                        None,
                        AUTORIA_IA,
                        destilacao_id=identificador,
                        aprovador=self.pessoa.id,
                    )
                )
            for op in operacoes:
                raiz = self.estado if op["estado"] else self.cofre
                antes = self._dados(op["antes"])
                depois = self._dados(op["depois"])
                if _ler(raiz, op["caminho"]) == depois:
                    continue
                with pai(raiz, op["caminho"], criar=True) as (fd, nome):
                    gravar(fd, nome, depois, antes)
            evento = nucleo._evento(
                "aprovar",
                proposta["caminho"],
                _decodificar(proposta["antes"]),
                _decodificar(proposta["depois"]),
                AUTORIA_IA,
                referencia=identificador,
                aprovador=self.pessoa.id,
                destilacao=True,
            )
            nucleo._registrar(evento)
            return str(evento["id"])
