"""Gera os JSON do contrato da API (`tests/contrato/fixtures/api-*.json`).

São as respostas reais da API sobre uma **cópia** de `fixtures/cofre-exemplo` (o cofre versionado
nunca recebe credenciais): árvore, nota, painel de tarefas e as respostas da sessão
(quem sou eu, erros, convite gerado por outra pessoa e o aviso dele).
O Portal (Vitest) e o teste Python leem os mesmos arquivos. Rode depois de mudar a API:

    uv run python scripts/gerar_contrato_api.py
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from karu.api import criar_app  # noqa: E402
from karu.autenticacao import Autenticador  # noqa: E402
from karu.credenciais import emitir_convite  # noqa: E402
from karu.ia.conversa import ConfigIA  # noqa: E402
from karu.ia.custo import Preco, Tetos  # noqa: E402
from karu.ia.provedor import ChamadaFerramenta, Texto, Uso, UsoInformado  # noqa: E402

COFRE = RAIZ / "fixtures" / "cofre-exemplo"
DESTINO = RAIZ / "tests" / "contrato" / "fixtures"
NOTA = "usuario1/notas/Fermentação natural.md"
BASE = "http://127.0.0.1"
SENHA_DE_TESTE = "senha-do-contrato-123"
DATA_TAREFAS = "2026-11-18"


def gerar() -> dict[str, str]:
    """Nome do arquivo -> conteúdo JSON (texto) que a API devolve hoje."""
    with tempfile.TemporaryDirectory(prefix="karu-contrato-") as bruto:
        base = Path(bruto)
        cofre = base / "cofre"
        shutil.copytree(COFRE, cofre)
        roteiro = _Roteiro()
        ia = ConfigIA(
            roteiro, "modelo-do-contrato", Tetos(), {"modelo-do-contrato": Preco(1.0, 2.0, 0.5)}
        )
        app = criar_app(cofre, Autenticador(cofre, base / "estado"), ia=ia)

        def novo() -> TestClient:
            return TestClient(app, base_url=BASE, headers={"Origin": BASE})

        anonimo = novo()
        respostas: dict[str, object] = {}

        def corpo(nome: str, resposta: object) -> None:
            respostas[nome] = resposta.json()  # type: ignore[attr-defined]

        corpo("api-sessao-401.json", anonimo.get("/api/v1/sessao"))
        corpo("api-arvore-401.json", anonimo.get("/api/v1/cofre/arvore"))
        corpo(
            "api-primeiro-acesso-invalido.json",
            anonimo.post(
                "/api/v1/sessao/primeiro-acesso",
                json={
                    "pessoa": "usuario1",
                    "convite": "AAAA-AAAA-AAAA-AAAA",
                    "senha": SENHA_DE_TESTE,
                },
            ),
        )
        codigo, _ = emitir_convite(cofre, "usuario1")
        corpo(
            "api-senha-curta.json",
            anonimo.post(
                "/api/v1/sessao/primeiro-acesso",
                json={"pessoa": "usuario1", "convite": codigo, "senha": "curta"},
            ),
        )
        logado = novo()
        entrada = logado.post(
            "/api/v1/sessao/primeiro-acesso",
            json={"pessoa": "usuario1", "convite": codigo, "senha": SENHA_DE_TESTE},
        )
        entrada.raise_for_status()
        corpo("api-sessao.json", logado.get("/api/v1/sessao"))
        corpo(
            "api-entrar-incorreta.json",
            novo().post(
                "/api/v1/sessao/entrar",
                json={"pessoa": "usuario1", "senha": "senha-errada-qualquer"},
            ),
        )
        limite = None
        for _ in range(6):
            limite = novo().post(
                "/api/v1/sessao/entrar",
                json={"pessoa": "usuario2", "senha": "senha-errada-qualquer"},
            )
        assert limite is not None
        assert limite.status_code == 429
        corpo("api-entrar-limite.json", limite)
        arvore = logado.get("/api/v1/cofre/arvore")
        nota = logado.get("/api/v1/cofre/nota", params={"caminho": NOTA})
        arvore.raise_for_status()
        nota.raise_for_status()
        respostas["api-arvore.json"] = arvore.json()
        respostas["api-nota.json"] = nota.json()
        tarefas = logado.get("/api/v1/tarefas/painel", params={"data": DATA_TAREFAS})
        tarefas.raise_for_status()
        dados_tarefas = tarefas.json()
        assert dados_tarefas["contagens"]["compras"] == len(dados_tarefas["compras"])
        assert isinstance(dados_tarefas["cronograma"], dict)
        respostas["api-tarefas.json"] = dados_tarefas
        busca = logado.get("/api/v1/busca", params={"q": "fermentacao"})
        busca.raise_for_status()
        respostas["api-busca.json"] = busca.json()
        corpo("api-busca-401.json", anonimo.get("/api/v1/busca", params={"q": "fermentacao"}))
        recentes = logado.get("/api/v1/recentes", params={"tipo": "fonte"})
        recentes.raise_for_status()
        respostas["api-recentes.json"] = recentes.json()
        corpo("api-recentes-401.json", anonimo.get("/api/v1/recentes", params={"tipo": "fonte"}))
        _convites(cofre, novo, logado, anonimo, corpo)
        _escrita(corpo, anonimo, logado, cofre)
        _conversas(corpo, respostas, anonimo, logado, roteiro)
        _telegram(logado, anonimo, corpo)
    return {nome: _formatar(dados) for nome, dados in sorted(respostas.items())}


class _Roteiro:
    """Provedor de modelo falso do contrato: cada chamada consome um turno combinado."""

    def __init__(self) -> None:
        self.turnos: list[list[object]] = []

    def conversar(self, mensagens: object, ferramentas: object, **_: object):  # type: ignore[no-untyped-def]
        yield from self.turnos.pop(0)


def _sse(resposta: object) -> dict[str, object]:
    """Os eventos SSE como dados. O tempo é normalizado: ele muda a cada execução."""
    eventos = []
    for bloco in resposta.text.strip().split("\n\n"):  # type: ignore[attr-defined]
        linhas = bloco.split("\n")
        dados = json.loads(linhas[1].removeprefix("data: "))
        if linhas[0] == "event: fim":
            dados["uso"]["tempo_total"] = 0.0
            dados["uso"]["tempo_primeiro_token"] = 0.0
        eventos.append({"evento": linhas[0].removeprefix("event: "), "dados": dados})
    return {"eventos": eventos}


def _conversas(
    corpo: Any,
    respostas: dict[str, object],
    anonimo: TestClient,
    logado: TestClient,
    roteiro: _Roteiro,
) -> None:
    """A conversa com o Karu e as propostas, com ids, horas e o provedor combinados."""
    contador = iter(range(1, 1000))

    def uuid_fixo() -> SimpleNamespace:
        return SimpleNamespace(hex=f"{next(contador) + 4096:032x}")

    def usar(entrada: int, saida: int, cache: int = 0) -> UsoInformado:
        return UsoInformado(Uso(entrada, saida, cache))

    base = "/api/v1/conversas"
    propostas = "/api/v1/propostas"
    with (
        patch("karu.nucleo.cofre.datetime", _Relogio),
        patch("karu.ia.historico.uuid.uuid4", uuid_fixo),
        patch("karu.nucleo.cofre.uuid.uuid4", uuid_fixo),
        patch(
            "karu.ia.historico.Historico._agora",
            staticmethod(lambda: "2026-11-19T12:00:00+00:00"),
        ),
    ):
        corpo("api-conversa-401.json", anonimo.post(base))
        criada = logado.post(base)
        criada.raise_for_status()
        corpo("api-conversa-criada.json", criada)
        conversa = criada.json()["id"]
        roteiro.turnos = [
            [ChamadaFerramenta("c1", "buscar", '{"q": "fermentacao"}'), usar(1200, 40, 800)],
            [Texto("A fermentação natural usa leveduras e bactérias. 🦜"), usar(1800, 60)],
            [Texto("Fermentação natural"), usar(100, 4)],
        ]
        pergunta = {"texto": "O que é fermentação natural?"}
        enviada = logado.post(f"{base}/{conversa}/mensagens", json=pergunta)
        enviada.raise_for_status()
        respostas["api-conversa-mensagem.json"] = _sse(enviada)
        corpo("api-conversa-lida.json", logado.get(f"{base}/{conversa}"))
        corpo("api-conversa-lista.json", logado.get(base))
        corpo("api-conversa-inexistente.json", logado.get(f"{base}/{'0' * 32}"))
        corpo("api-propostas-401.json", anonimo.get(propostas))
        operacao = {"tipo": "acrescentar", "texto": "- [[Padaria de sábado]]"}
        pedido = json.dumps({"caminho": NOTA, "operacoes": [operacao]})
        roteiro.turnos = [
            [ChamadaFerramenta("c2", "propor_alteracao", pedido), usar(900, 50)],
            [Texto("Propus um vínculo novo; ele aguarda a sua aprovação."), usar(1500, 30)],
        ]
        segunda = {"texto": "Proponha ligar à Padaria de sábado"}
        logado.post(f"{base}/{conversa}/mensagens", json=segunda).raise_for_status()
        lista = logado.get(propostas)
        lista.raise_for_status()
        corpo("api-propostas-lista.json", lista)
        proposta = lista.json()["propostas"][0]["id"]
        inexistente = logado.post(f"{propostas}/{'0' * 32}/aprovar")
        corpo("api-propostas-aprovar-inexistente.json", inexistente)
        aprovada = logado.post(f"{propostas}/{proposta}/aprovar")
        aprovada.raise_for_status()
        corpo("api-propostas-aprovada.json", aprovada)


class _Relogio(datetime):
    """`datetime` com o "agora" fixo: o contrato do convite não pode mudar a cada geração."""

    @classmethod
    def now(cls, tz: object = None) -> _Relogio:  # type: ignore[override]
        return cls(2026, 11, 19, 12, 0, 0, tzinfo=UTC)


def _convites(cofre: Path, novo, logado, anonimo, corpo) -> None:  # type: ignore[no-untyped-def]
    """Convite gerado por outra pessoa (código e hora fixos), e o aviso da pessoa-alvo."""
    outra = novo()
    codigo, _ = emitir_convite(cofre, "usuario2")
    outra.post(
        "/api/v1/sessao/primeiro-acesso",
        json={"pessoa": "usuario2", "convite": codigo, "senha": SENHA_DE_TESTE},
    ).raise_for_status()
    url = "/api/v1/sessao/convites"
    corpo("api-convite-401.json", anonimo.post(url, json={}))
    corpo(
        "api-convite-propria.json",
        logado.post(url, json={"pessoa": "usuario1", "senha_atual": SENHA_DE_TESTE}),
    )
    corpo(
        "api-convite-inexistente.json",
        logado.post(url, json={"pessoa": "ninguem", "senha_atual": SENHA_DE_TESTE}),
    )
    corpo(
        "api-convite-senha-incorreta.json",
        logado.post(url, json={"pessoa": "usuario2", "senha_atual": "senha-errada-qualquer"}),
    )
    with (
        patch("karu.credenciais._novo_codigo", return_value="AAAA-BBBB-CCCC-DDDD"),
        patch("karu.credenciais.datetime", _Relogio),
        patch("karu.convites.datetime", _Relogio),
        patch("karu.convites.uuid.uuid4", return_value=SimpleNamespace(hex="a" * 32)),
    ):
        gerado = logado.post(url, json={"pessoa": "usuario2", "senha_atual": SENHA_DE_TESTE})
        gerado.raise_for_status()
        corpo("api-convite-gerado.json", gerado)
        corpo("api-sessao-aviso.json", outra.get("/api/v1/sessao"))


def _escrita(corpo: object, anonimo: TestClient, logado: TestClient, cofre: Path) -> None:
    """A porta de escrita: hora, ids de recibo e a data do dia fixos."""
    from datetime import date

    contador = iter(range(1, 1000))

    def uuid_fixo() -> SimpleNamespace:
        return SimpleNamespace(hex=f"{next(contador):032x}")

    nota_url = "/api/v1/cofre/nota"
    with (
        patch("karu.nucleo.cofre.datetime", _Relogio),
        patch("karu.escrita.agora", lambda: _Relogio.now()),
        patch("karu.escrita.hoje", lambda: date(2026, 11, 19)),
        patch("karu.nucleo.cofre.uuid.uuid4", uuid_fixo),
    ):
        pedido = {"caminho": NOTA, "conteudo": "x", "versao": "0" * 64}
        corpo("api-escrita-401.json", anonimo.put(nota_url, json=pedido))  # type: ignore[operator]
        atual = logado.get(nota_url, params={"caminho": NOTA}).json()
        # o conteúdo (frontmatter e as palavras da pessoa) segue igual; só acrescenta uma linha
        novo = atual["conteudo"] + "\nMais uma linha escrita pelo Portal.\n"
        editada = logado.put(
            nota_url, json={"caminho": NOTA, "conteudo": novo, "versao": atual["versao"]}
        )
        editada.raise_for_status()
        corpo("api-escrita-editar.json", editada)  # type: ignore[operator]
        corpo(  # type: ignore[operator]
            "api-escrita-conflito.json",
            logado.put(
                nota_url, json={"caminho": NOTA, "conteudo": novo + "x", "versao": atual["versao"]}
            ),
        )
        criada = logado.post(
            nota_url,
            json={
                "ambiente": "usuario1",
                "pasta": "notas",
                "titulo": "Pão de queijo",
                "corpo": "Oi",
            },
        )
        criada.raise_for_status()
        corpo("api-escrita-criar.json", criada)  # type: ignore[operator]
        corpo(  # type: ignore[operator]
            "api-escrita-criar-repetida.json",
            logado.post(
                nota_url,
                json={"ambiente": "usuario1", "pasta": "notas", "titulo": "Pão de queijo"},
            ),
        )
        arquivo = "usuario1/tarefas.md"
        lida = logado.get(nota_url, params={"caminho": arquivo}).json()
        painel = logado.get("/api/v1/tarefas/painel", params={"data": DATA_TAREFAS}).json()
        tarefa = next(t for t in painel["avulsas"] if t["caminho"] == arquivo)
        marcada = logado.post(
            "/api/v1/tarefas/marcar",
            json={
                "caminho": arquivo,
                "linha": tarefa["linha"],
                "texto": tarefa["texto"],
                "versao": lida["versao"],
                "concluida": True,
                "id": tarefa["id"],
            },
        )
        marcada.raise_for_status()
        corpo("api-escrita-marcar.json", marcada)  # type: ignore[operator]
        desfeita = logado.post(
            "/api/v1/escrita/desfazer", json={"recibo": marcada.json()["recibo"]}
        )
        desfeita.raise_for_status()
        corpo("api-escrita-desfazer.json", desfeita)  # type: ignore[operator]
        corpo("api-escrita-recibos.json", logado.get("/api/v1/escrita/recibos"))  # type: ignore[operator]


def _telegram(logado, anonimo, corpo) -> None:  # type: ignore[no-untyped-def]
    """Vínculo com o Telegram: estado, código (fixo) e o 401 sem sessão."""
    url = "/api/v1/telegram/vinculo"
    corpo("api-telegram-vinculo-401.json", anonimo.get(url))
    corpo("api-telegram-vinculo.json", logado.get(url))
    with (
        patch("karu.telegram.vinculos._novo_codigo", return_value="ABCD-EFGH"),
        patch("karu.telegram.vinculos.datetime", _Relogio),
    ):
        gerado = logado.post(url)
        gerado.raise_for_status()
        corpo("api-telegram-codigo.json", gerado)
    logado.delete(url).raise_for_status()


def _formatar(dados: object) -> str:
    return json.dumps(dados, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> None:
    DESTINO.mkdir(parents=True, exist_ok=True)
    for nome, conteudo in gerar().items():
        (DESTINO / nome).write_text(conteudo, encoding="utf-8")
        print(f"gravado: {DESTINO / nome}")


if __name__ == "__main__":
    main()
