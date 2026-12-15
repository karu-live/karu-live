import { describe, expect, it, vi } from "vitest";
import contratoArvore from "../../../tests/contrato/fixtures/api-arvore.json";
import contratoNota from "../../../tests/contrato/fixtures/api-nota.json";
import contratoSessao from "../../../tests/contrato/fixtures/api-sessao.json";
import { ehPessoaLogadaApi, ehRespostaArvoreCofre, ehRespostaNotaCofre } from "./api";
import {
  ClienteHttpNaoLigadoError,
  criarClienteHttpDesconectado,
  criarClienteHttpReal,
  ErroClienteHttp,
  type ClienteHttp,
  type MetodoHttp,
  type OpcoesRequisicao,
  type RespostaHttp,
} from "./cliente-http";
import { criarEstado } from "./estado";
import { criarHttpComSessao } from "./sessao";
import { criarRoteadorHash } from "./roteador";
import { montarTelaNaoEncontrada } from "../telas/nao-encontrada";

function criarClienteHttpFalso(
  manipulador: (metodo: MetodoHttp, caminho: string, corpo?: unknown) => RespostaHttp<unknown>,
): ClienteHttp {
  return {
    async requisitar<T>(
      metodo: MetodoHttp,
      caminho: string,
      opcoes?: OpcoesRequisicao,
    ): Promise<RespostaHttp<T>> {
      return manipulador(metodo, caminho, opcoes?.corpo) as RespostaHttp<T>;
    },
    async obter<T>(caminho: string): Promise<RespostaHttp<T>> {
      return manipulador("GET", caminho) as RespostaHttp<T>;
    },
    async enviar<T>(caminho: string, corpo: unknown): Promise<RespostaHttp<T>> {
      return manipulador("POST", caminho, corpo) as RespostaHttp<T>;
    },
  };
}

describe("ClienteHttp", () => {
  it("cliente padrão do esqueleto bloqueia chamadas sem tocar na rede", async () => {
    const http = criarClienteHttpDesconectado();
    await expect(http.obter("/api/v2/saude")).rejects.toThrow(ClienteHttpNaoLigadoError);
    await expect(http.enviar("/api/v2/notas", { titulo: "x" })).rejects.toThrow(
      ClienteHttpNaoLigadoError,
    );
  });

  it("permite trocar por um cliente falso no contexto da tela", async () => {
    document.body.innerHTML = '<div id="raiz"></div>';
    window.location.hash = "#/saude";
    const raiz = document.getElementById("raiz") as HTMLElement;

    const chamadas: string[] = [];
    const httpFalso = criarClienteHttpFalso((metodo, caminho) => {
      chamadas.push(`${metodo} ${caminho}`);
      return { status: 200, dados: { ok: true, versao: "v2" } };
    });

    let promessaTela: Promise<void> | undefined;

    const roteador = criarRoteadorHash({
      alvo: raiz,
      estado: criarEstado(),
      http: httpFalso,
      rotas: [
        {
          caminho: "/saude",
          titulo: "Saúde",
          montar: (el, ctx) => {
            promessaTela = ctx.http
              .obter<{ ok: boolean; versao: string }>("/api/v2/saude")
              .then((resp) => {
                const p = document.createElement("p");
                p.textContent = `${resp.status}:${resp.dados.versao}`;
                el.append(p);
              });
          },
        },
      ],
      naoEncontrada: montarTelaNaoEncontrada,
    });

    roteador.iniciar();
    await promessaTela;

    expect(chamadas).toEqual(["GET /api/v2/saude"]);
    expect(raiz.textContent).toBe("200:v2");

    roteador.destruir();
  });

  it("cliente real usa apenas GET na mesma origem com credentials same-origin", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(contratoArvore), { status: 200 }));
    const http = criarClienteHttpReal({ fetchImpl: fetchMock as typeof fetch });

    const resp = await http.obter("/api/v1/cofre/arvore");
    expect(resp.status).toBe(200);
    expect(ehRespostaArvoreCofre(resp.dados)).toBe(true);

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/cofre/arvore");
    expect(init.method).toBe("GET");
    expect(init.credentials).toBe("same-origin");
    expect(init.redirect).toBe("error");

    await expect(http.enviar("/api/v1/cofre/arvore", {})).rejects.toMatchObject({
      name: "ErroClienteHttp",
      tipo: "metodo_nao_permitido",
    });
    await expect(http.obter("https://externo.invalid/api")).rejects.toMatchObject({
      name: "ErroClienteHttp",
      tipo: "requisicao_invalida",
    });
    await expect(http.obter("//externo.invalid/api")).rejects.toMatchObject({
      name: "ErroClienteHttp",
      tipo: "requisicao_invalida",
    });
  });

  it("combina escrita e conversa sem ampliar os métodos de outras rotas", async () => {
    const fetchMock = vi.fn(async () => new Response("{}", { status: 200 }));
    const http = criarClienteHttpReal({ fetchImpl: fetchMock as typeof fetch });
    const permitidas: readonly [MetodoHttp, string][] = [
      ["POST", "/api/v1/cofre/nota"],
      ["POST", "/api/v1/cofre/nota/arquivar"],
      ["POST", "/api/v1/cofre/nota/status"],
      ["PUT", "/api/v1/cofre/nota"],
      ["POST", "/api/v1/tarefas/marcar"],
      ["POST", "/api/v1/escrita/desfazer"],
      ["POST", "/api/v1/conversas"],
      ["POST", "/api/v1/vinculos/enriquecer"],
      ["POST", "/api/v1/vinculos/jardinagem"],
      ["POST", "/api/v1/vinculos/jardinagem/aceitar"],
      ["POST", "/api/v1/vinculos/jardinagem/descartar"],
      ["POST", "/api/v1/vinculos/reconciliacao"],
      ["POST", "/api/v1/vinculos/reconciliacao/descartar"],
      ["POST", "/api/v1/vinculos/reconciliacao/restaurar"],
      ["POST", "/api/v1/inbox/curar"],
      ["POST", "/api/v1/propostas/p1/aprovar"],
      ["POST", "/api/v1/propostas/p1/recusar"],
      ["DELETE", "/api/v1/conversas/c1"],
    ];
    for (const [metodo, caminho] of permitidas) {
      await http.requisitar(metodo, caminho, { corpo: {} });
      expect(fetchMock).toHaveBeenLastCalledWith(caminho, expect.objectContaining({
        method: metodo,
        credentials: "same-origin",
        redirect: "error",
      }));
    }
    await expect(http.requisitar("PUT", "/api/v1/conversas/c1")).rejects.toMatchObject({
      tipo: "metodo_nao_permitido",
    });
    await expect(http.requisitar("DELETE", "/api/v1/cofre/nota")).rejects.toMatchObject({
      tipo: "metodo_nao_permitido",
    });
    expect(fetchMock).toHaveBeenCalledTimes(permitidas.length);
  });

  it("cliente real classifica 400, 404, 500, JSON inválido e timeout", async () => {
    const http400 = criarClienteHttpReal({
      fetchImpl: async () => new Response("{}", { status: 400 }),
    });
    await expect(http400.obter("/api/v1/cofre/nota")).rejects.toMatchObject({
      tipo: "requisicao_invalida",
      status: 400,
    });

    const http404 = criarClienteHttpReal({
      fetchImpl: async () => new Response("{}", { status: 404 }),
    });
    await expect(http404.obter("/api/v1/cofre/nota")).rejects.toMatchObject({
      tipo: "nao_encontrado",
      status: 404,
    });

    const http500 = criarClienteHttpReal({
      fetchImpl: async () => new Response("{}", { status: 500 }),
    });
    await expect(http500.obter("/api/v1/cofre/arvore")).rejects.toMatchObject({
      tipo: "erro_servidor",
      status: 500,
    });

    const httpJsonRuim = criarClienteHttpReal({
      fetchImpl: async () => new Response("<html>não é json</html>", { status: 200 }),
    });
    await expect(httpJsonRuim.obter("/api/v1/cofre/arvore")).rejects.toBeInstanceOf(ErroClienteHttp);
    await expect(httpJsonRuim.obter("/api/v1/cofre/arvore")).rejects.toMatchObject({
      tipo: "formato_invalido",
    });

    const httpLento = criarClienteHttpReal({
      timeoutMs: 15,
      fetchImpl: (_url, init) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => {
            reject(new DOMException("Aborted", "AbortError"));
          });
        }),
    });
    await expect(httpLento.obter("/api/v1/cofre/arvore")).rejects.toMatchObject({
      tipo: "tempo_esgotado",
    });

    const httpCorpoLento = criarClienteHttpReal({
      timeoutMs: 15,
      fetchImpl: async () =>
        ({
          ok: true,
          status: 200,
          json: () => new Promise(() => undefined),
        }) as unknown as Response,
    });
    await expect(httpCorpoLento.obter("/api/v1/cofre/arvore")).rejects.toMatchObject({
      tipo: "tempo_esgotado",
    });
  });

  it("cliente real permite POST apenas nas rotas de sessão e classifica 401 e 429", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(contratoSessao), { status: 200 }));
    const http = criarClienteHttpReal({ fetchImpl: fetchMock as typeof fetch });

    const resp = await http.enviar("/api/v1/sessao/entrar", {
      pessoa: "usuario1",
      senha: "segredo-longo-teste",
      lembrar: true,
    });
    expect(resp.status).toBe(200);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/sessao/entrar");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("same-origin");
    expect(init.redirect).toBe("error");
    expect(init.headers).toEqual({ "Content-Type": "application/json" });

    const http401 = criarClienteHttpReal({
      fetchImpl: async () => new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 }),
    });
    await expect(http401.obter("/api/v1/sessao")).rejects.toMatchObject({
      tipo: "nao_autorizado",
      status: 401,
    });

    const http429 = criarClienteHttpReal({
      fetchImpl: async () => new Response("{}", { status: 429, headers: { "Retry-After": "30" } }),
    });
    await expect(http429.enviar("/api/v1/sessao/entrar", {})).rejects.toMatchObject({
      tipo: "limite_excedido",
      status: 429,
    });
  });

  it("encaminha a mensagem do limite por pessoa para a interface sem expirar a sessão", async () => {
    const mensagem = "Dê um instante para eu terminar. Depois, tente de novo.";
    const aoLimite = vi.fn();
    const aoExpirar = vi.fn();
    const fetchImpl = vi.fn<typeof fetch>()
      .mockImplementationOnce(async () => new Response(JSON.stringify({
        codigo: "limite_pedidos", detail: mensagem,
      }), { status: 429, headers: { "Retry-After": "1" } }))
      .mockImplementationOnce(async () => new Response(JSON.stringify({
        detail: "O teto de custo foi atingido.",
      }), { status: 429 }));
    const http = criarHttpComSessao(criarClienteHttpReal({ fetchImpl }), aoExpirar, aoLimite);
    await expect(http.enviar("/api/v1/inbox/curar", {})).rejects.toMatchObject({
      tipo: "limite_excedido", status: 429, message: mensagem,
    });
    await expect(http.enviar("/api/v1/vinculos/enriquecer", {})).rejects.toMatchObject({
      tipo: "limite_excedido", status: 429,
    });
    expect(aoLimite).toHaveBeenCalledExactlyOnceWith(mensagem);
    expect(aoExpirar).not.toHaveBeenCalled();
  });

  it("validadores de contrato aceitam fixtures oficiais e recusam formatos inválidos", () => {
    expect(ehRespostaArvoreCofre(contratoArvore)).toBe(true);
    expect(ehRespostaNotaCofre(contratoNota)).toBe(true);
    expect(ehPessoaLogadaApi(contratoSessao)).toBe(true);
    expect(ehPessoaLogadaApi({ id: "u1", nome: "U1" })).toBe(false);

    expect(ehRespostaArvoreCofre(null)).toBe(false);
    expect(ehRespostaArvoreCofre({ ambientes: [{ nome: "x" }] })).toBe(false);
    expect(
      ehRespostaArvoreCofre({
        ambientes: [
          {
            nome: "x",
            estado: "pessoa",
            pessoa: null,
            notas: [],
            pastas: [{ nome: "p", caminho: "x/p", notas: [], subpastas: [] }],
          },
        ],
      }),
    ).toBe(false);

    expect(ehRespostaNotaCofre(null)).toBe(false);
    expect(ehRespostaNotaCofre({ caminho: "a.md", corpo: "ok", frontmatter: null })).toBe(false);
    expect(
      ehRespostaNotaCofre({
        caminho: "a.md",
        corpo: "ok",
        frontmatter: { tipo: 123, ambiente: null, autor: null, criado: null, origem: null },
      }),
    ).toBe(false);
  });
});

describe("árvore com ambiente arquivado", () => {
  it("aceita o ambiente `arquivo` criado ao arquivar capturas", () => {
    const arvore = { ambientes: [{ nome: "arquivo", estado: "arquivado", pessoa: null, notas: [], pastas: [] }] };
    expect(ehRespostaArvoreCofre(arvore)).toBe(true);
  });
});
