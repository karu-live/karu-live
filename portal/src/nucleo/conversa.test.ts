import { beforeEach, describe, expect, it, vi } from "vitest";
import contratoArvore from "../../../tests/contrato/fixtures/api-arvore.json";
import contratoConversaCriada from "../../../tests/contrato/fixtures/api-conversa-criada.json";
import contratoConversaLida from "../../../tests/contrato/fixtures/api-conversa-lida.json";
import contratoConversaLista from "../../../tests/contrato/fixtures/api-conversa-lista.json";
import contratoPropostasLista from "../../../tests/contrato/fixtures/api-propostas-lista.json";
import contratoSessao from "../../../tests/contrato/fixtures/api-sessao.json";
import { iniciarPortal } from "../aplicacao";
import type { EventoConversa } from "../telas/conversa";
import {
  ehConversaApi,
  ehPropostaApi,
  ehConversaResumoApi,
  ehRespostaListaConversasApi,
  ehRespostaListaPropostasApi,
} from "./api";
import { criarClienteHttpReal } from "./cliente-http";
import {
  arquivarConversaApi,
  aprovarPropostaApi,
  carregarConversaApi,
  criarConversaApi,
  desfazerComandoConversaApi,
  enviarMensagemSse,
  listarConversasApi,
  listarPropostasApi,
  processarBlocoSse,
  recusarPropostaApi,
  renomearConversaApi,
  restaurarConversaApi,
} from "./conversa";

function jsonResp(dados: unknown, status = 200): Response {
  return new Response(JSON.stringify(dados), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function aguardar(ms = 30): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function sseResponse(blocos: readonly string[]): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const bloco of blocos) {
        controller.enqueue(encoder.encode(bloco));
      }
      controller.close();
    },
  });
  return new Response(stream, {
    status: 200,
    headers: { "Content-Type": "text/event-stream" },
  });
}

describe("lógica da tela de conversa com o Karu", () => {
  beforeEach(() => {
    document.body.innerHTML = '<div id="app"></div>';
    window.localStorage.clear();
    window.location.hash = "";
  });

  it("valida os fixtures oficiais de conversas e propostas", () => {
    expect(ehConversaResumoApi(contratoConversaCriada)).toBe(true);
    expect(ehRespostaListaConversasApi(contratoConversaLista)).toBe(true);
    expect(ehConversaApi(contratoConversaLida)).toBe(true);
    expect(ehRespostaListaPropostasApi(contratoPropostasLista)).toBe(true);
  });

  it.each(["\n", "\r\n"])("recebe só a identificação SSE, sem confiar em campos de aprovação (%j)", separador => {
    const eventos: EventoConversa[] = [];
    const referencia = { id: "p1", caminho: "usuario1/notas/X.md" };
    const dados = { ...referencia, pode_aprovar: true, diff: ["+não usar do SSE"] };
    processarBlocoSse(`event: proposta${separador}data: ${JSON.stringify(dados)}`, ev => eventos.push(ev));
    expect(eventos).toEqual([{ tipo: "proposta", proposta: referencia }]);
    expect(ehPropostaApi(referencia)).toBe(false);
    expect(ehRespostaListaPropostasApi({ propostas: [referencia] })).toBe(false);
  });

  it("recusa referências SSE malformadas", () => {
    const eventos: EventoConversa[] = [];
    for (const dados of [null, [], {}, { id: "p1" }, { caminho: "nota.md" },
      { id: 1, caminho: "nota.md" }, { id: "p1", caminho: false },
      { id: "", caminho: "nota.md" }, { id: "p1", caminho: " " }]) {
      processarBlocoSse(`event: proposta\ndata: ${JSON.stringify(dados)}`, ev => eventos.push(ev));
    }
    expect(eventos).toEqual([]);
  });

  it("distingue o limite de pedidos do teto de custo no SSE", async () => {
    const mensagem = "Dê um instante para eu terminar. Depois, tente de novo.";
    const eventos: EventoConversa[] = [];
    const sinal = new AbortController().signal;
    for (const corpo of [{ codigo: "limite_pedidos", detail: mensagem }, { detail: "Custo." }]) {
      await enviarMensagemSse("c1", "Texto", e => eventos.push(e), sinal, {
        fetchImpl: async () => jsonResp(corpo, 429),
      });
    }
    expect(eventos).toEqual([
      { tipo: "limite", mensagem },
      { tipo: "erro", falha: "custo" },
    ]);
  });

  it("streaming SSE falso processa ferramenta, texto, proposta, fim, titulo e teto de custo", async () => {
    const eventos: EventoConversa[] = [];
    const controlador = new AbortController();

    await enviarMensagemSse(
      "00000000000000000000000000001001",
      "olá",
      (ev) => eventos.push(ev),
      controlador.signal,
      {
        fetchImpl: (async () =>
          sseResponse([
            'event: ferramenta\ndata: {"fase":"chamada","nome":"buscar","resumo":"buscando"}\n\n',
            'event: ferramenta\ndata: {"fase":"resultado","nome":"buscar","sucesso":true}\n\n',
            'event: texto\ndata: {"delta":"Olá "}\n\n',
            'event: texto\ndata: {"delta":"mundo"}\n\n',
            `event: proposta\ndata: ${JSON.stringify({ id: contratoPropostasLista.propostas[0]!.id, caminho: contratoPropostasLista.propostas[0]!.caminho })}\n\n`,
            'event: fim\ndata: {"parada":null,"rodadas":1}\n\n',
            'event: titulo\ndata: {"titulo":"Saudação"}\n\n',
          ])) as typeof fetch,
      },
    );

    expect(eventos.map((e) => e.tipo)).toEqual([
      "ferramenta",
      "ferramenta",
      "texto",
      "texto",
      "proposta",
      "fim",
      "titulo",
    ]);

    const eventosCusto: EventoConversa[] = [];
    await enviarMensagemSse(
      "00000000000000000000000000001001",
      "oi",
      (ev) => eventosCusto.push(ev),
      new AbortController().signal,
      {
        fetchImpl: (async () =>
          sseResponse(['event: fim\ndata: {"parada":"custo","rodadas":1}\n\n'])) as typeof fetch,
      },
    );
    expect(eventosCusto).toEqual([{ tipo: "erro", falha: "custo" }]);
  });

  it("Parar aborta o streaming via AbortController sem emitir erro genérico", async () => {
    const eventos: EventoConversa[] = [];
    const controlador = new AbortController();
    const encoder = new TextEncoder();

    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(encoder.encode('event: texto\ndata: {"delta":"Parcial"}\n\n'));
      },
    });

    const promessa = enviarMensagemSse(
      "00000000000000000000000000001001",
      "explique",
      (ev) => {
        eventos.push(ev);
        if (ev.tipo === "texto") {
          controlador.abort();
        }
      },
      controlador.signal,
      {
        fetchImpl: (async () =>
          new Response(stream, {
            status: 200,
            headers: { "Content-Type": "text/event-stream" },
          })) as typeof fetch,
      },
    );

    await promessa;
    expect(eventos).toEqual([{ tipo: "texto", delta: "Parcial" }]);
  });

  it("401 avisa a conversa antes de desmontar a tela para entrar novamente", async () => {
    const ordem: string[] = [];
    await enviarMensagemSse("00000000000000000000000000001001", "Pergunta", e => { ordem.push(e.tipo); }, new AbortController().signal, {
      fetchImpl: (async () => jsonResp({}, 401)) as typeof fetch,
      aoNaoAutorizado: () => { ordem.push("desmontar"); },
    });
    expect(ordem).toEqual(["erro", "desmontar"]);
  });

  it("histórico abre sobre a lateral, seleção abre o chat e Fechar devolve o rascunho à leitura", async () => {
    const app = document.getElementById("app") as HTMLElement;
    let criacoes = 0;
    const http = criarClienteHttpReal({ fetchImpl: (async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/v1/sessao") return jsonResp(contratoSessao);
      if (url === "/api/v1/cofre/arvore") return jsonResp(contratoArvore);
      if (url === "/api/v1/conversas" && init?.method === "POST") { criacoes++; return jsonResp(contratoConversaCriada, 201); }
      if (url === "/api/v1/conversas") return jsonResp(contratoConversaLista);
      if (url.startsWith("/api/v1/conversas/")) return jsonResp(contratoConversaLida);
      if (url === "/api/v1/propostas") return jsonResp({ propostas: [] });
      return jsonResp({}, 404);
    }) as typeof fetch });
    const parar = iniciarPortal(app, { http });
    try {
      await aguardar(); const rotaLeitura = window.location.hash;
      (app.querySelector(".karu-conversas-rodape") as HTMLButtonElement).click(); await aguardar();
      const historico = app.querySelector(".karu-historico-conversas") as HTMLElement;
      expect(historico.hidden).toBe(false); expect(window.location.hash).toBe(rotaLeitura);
      expect(historico.closest(".karu-barra-lateral")).not.toBeNull();
      (historico.querySelector(".karu-conversa-item-abrir") as HTMLButtonElement).click(); await aguardar();
      expect(window.location.hash).toBe("#/conversa");
      expect(app.querySelector(".karu-conversa-lista")).toBeNull();
      (app.querySelector(".karu-conversa-cabecalho-acoes button") as HTMLButtonElement).click(); await aguardar();
      expect((app.querySelector(".karu-historico-conversas") as HTMLElement).hidden).toBe(false);
      document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
      const campo = app.querySelector(".karu-conversa-campo") as HTMLTextAreaElement;
      campo.value = "Continuar depois"; campo.dispatchEvent(new Event("input", { bubbles: true }));
      (app.querySelector(".karu-conversa-fechar") as HTMLButtonElement).click(); await aguardar();
      expect(window.location.hash).toBe(rotaLeitura);
      expect((app.querySelector(".karu-barra-karu-campo") as HTMLTextAreaElement).value).toBe("Continuar depois");
      (app.querySelector(".karu-nova-conversa-rodape") as HTMLButtonElement).click(); await aguardar();
      expect(criacoes).toBe(1); expect(window.location.hash).toBe("#/conversa");
      expect({ ...window.localStorage }).toEqual({
        "karu-sidebar-collapsed": "false",
        "karu:conversa-ativa:usuario1": contratoConversaCriada.id,
      });
      expect(window.localStorage.getItem("karu-sidebar-collapsed")).toBe("false");
    } finally { parar(); }
  });

  it("CRUD de conversas e propostas trata 409 como nota mudou", async () => {
    let conflitoAprovar = true;
    const http = criarClienteHttpReal({
      fetchImpl: (async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const metodo = init?.method ?? "GET";
        if (url === "/api/v1/conversas" && metodo === "GET") return jsonResp(contratoConversaLista, 200);
        if (url === "/api/v1/conversas" && metodo === "POST") return jsonResp(contratoConversaCriada, 201);
        if (url.startsWith("/api/v1/conversas/") && metodo === "GET") return jsonResp(contratoConversaLida, 200);
        if (url.startsWith("/api/v1/conversas/") && metodo === "DELETE") return jsonResp({ ok: true }, 200);
        if (url === "/api/v1/propostas" && metodo === "GET") return jsonResp(contratoPropostasLista, 200);
        if (url.endsWith("/aprovar") && metodo === "POST") {
          return conflitoAprovar ? jsonResp({ detail: "Mudou." }, 409) : jsonResp({ recibo: "r1" }, 200);
        }
        if (url.endsWith("/recusar") && metodo === "POST") return jsonResp({ recibo: "r2" }, 200);
        return jsonResp({}, 404);
      }) as typeof fetch,
    });

    expect((await listarConversasApi(http)).ok).toBe(true);
    expect((await criarConversaApi(http)).ok).toBe(true);
    expect((await carregarConversaApi(http, "00000000000000000000000000001001")).ok).toBe(true);
    expect(await arquivarConversaApi(http, "00000000000000000000000000001001")).toEqual({ ok: true });
    expect((await listarPropostasApi(http)).ok).toBe(true);
    expect(await aprovarPropostaApi(http, "p1")).toEqual({ ok: false, falha: "mudou" });

    conflitoAprovar = false;
    expect(await aprovarPropostaApi(http, "p1")).toEqual({ ok: true, recibo: "r1" });
    expect(await recusarPropostaApi(http, "p1")).toEqual({ ok: true, recibo: "r2" });
  });

  it("transporta busca, restauração, título e desfazer pela API da conversa", async () => {
    const id = contratoConversaCriada.id;
    const rota = `/api/v1/conversas/${id}`;
    const sistema = { id: 7, papel: "system", conteudo: "Desfeito.", acoes: [], quando: "", desfazivel: false };
    const fetchImpl = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/v1/conversas?arquivadas=1&q=p%C3%A3o+%26+sal") return jsonResp(contratoConversaLista);
      if (url === rota && init?.method === "PATCH") return jsonResp(JSON.parse(String(init.body)));
      if (url === `${rota}/restaurar` && init?.method === "POST") return jsonResp({ ok: true });
      if (url === `${rota}/mensagens/7/desfazer` && init?.method === "POST") return jsonResp(sistema);
      return jsonResp({}, 404);
    });
    const http = criarClienteHttpReal({ fetchImpl });
    expect((await listarConversasApi(http, true, " pão & sal ")).ok).toBe(true);
    expect(await renomearConversaApi(http, id, "Receitas")).toBe("Receitas");
    expect(await restaurarConversaApi(http, id)).toEqual({ ok: true });
    expect(await desfazerComandoConversaApi(http, id, 7)).toEqual(sistema);

    const aoEvento = vi.fn();
    processarBlocoSse(`event: comando\ndata: ${JSON.stringify(sistema)}`, aoEvento);
    expect(aoEvento).toHaveBeenCalledExactlyOnceWith({ tipo: "comando", mensagem: sistema });
    processarBlocoSse('event: comando_invalido\ndata: {"mensagem":"Indique o arquivo."}', aoEvento);
    expect(aoEvento).toHaveBeenLastCalledWith({ tipo: "comando_invalido", mensagem: "Indique o arquivo." });
  });

  it("integra conversa no Portal: envia pela barra, renderiza HTML como texto e guarda rascunho em memória no 401", async () => {
    const app = document.getElementById("app") as HTMLElement;
    let autenticado = true;
    let enviar401 = false;

    const http = criarClienteHttpReal({
      fetchImpl: (async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const metodo = init?.method ?? "GET";

        if (url === "/api/v1/sessao" && metodo === "GET") {
          return autenticado ? jsonResp(contratoSessao, 200) : jsonResp({ detail: "Não." }, 401);
        }
        if (url === "/api/v1/sessao/entrar" && metodo === "POST") {
          autenticado = true;
          return jsonResp(contratoSessao, 200);
        }
        if (url === "/api/v1/cofre/arvore") {
          return jsonResp(contratoArvore, 200);
        }
        if (url === "/api/v1/conversas" && metodo === "GET") {
          if (!autenticado || enviar401) {
            autenticado = false;
            enviar401 = false;
            return jsonResp({ detail: "Expirou." }, 401);
          }
          return jsonResp(contratoConversaLista, 200);
        }
        if (url === "/api/v1/conversas" && metodo === "POST") {
          return jsonResp(contratoConversaCriada, 201);
        }
        if (url.endsWith("/mensagens") && metodo === "POST") {
          if (enviar401) {
            autenticado = false;
            enviar401 = false;
            return jsonResp({ detail: "Expirou." }, 401);
          }
          return sseResponse([
            'event: texto\ndata: {"delta":"Resposta com <b>HTML</b> literal."}\n\n',
            'event: fim\ndata: {"parada":null,"rodadas":1}\n\n',
          ]);
        }
        if (url.startsWith("/api/v1/conversas/") && metodo === "GET") {
          return jsonResp(contratoConversaLida, 200);
        }
        if (url === "/api/v1/propostas" && metodo === "GET") {
          return jsonResp({ propostas: [] }, 200);
        }
        return jsonResp({}, 404);
      }) as typeof fetch,
    });

    const parar = iniciarPortal(app, { http });
    await aguardar(40);

    // 1. Barra do rodapé está habilitada e envia mensagem inicial abrindo /conversa
    const campoRodape = app.querySelector(".karu-barra-karu-campo") as HTMLInputElement;
    expect(campoRodape).not.toBeNull();
    expect(campoRodape.disabled).toBe(false);
    campoRodape.value = "Oi Karu";
    campoRodape.dispatchEvent(new Event("input", { bubbles: true }));
    campoRodape.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    await aguardar(60);

    expect(window.location.hash).toBe("#/conversa");
    const mensagensTexto = app.querySelector(".karu-conversa-mensagens")?.textContent ?? "";
    expect(mensagensTexto).toContain("<b>HTML</b>");
    expect(app.querySelector(".karu-conversa-mensagens b")).toBeNull();

    // 2. Digitar rascunho na tela de conversa e tomar 401 -> volta para login com o rascunho apenas em memória
    const campoConversa = app.querySelector(".karu-conversa-campo") as HTMLTextAreaElement;
    expect(campoConversa).not.toBeNull();
    campoConversa.value = "Pergunta em rascunho";
    campoConversa.dispatchEvent(new Event("input", { bubbles: true }));
    expect({ ...window.localStorage }).toEqual({ "karu:conversa-ativa:usuario1": contratoConversaLida.id });

    enviar401 = true;
    (app.querySelector(".karu-conversa-enviar") as HTMLButtonElement).click();
    await aguardar(50);

    const formEntrar = app.querySelector('[data-tela="sessao-expirada"] form') as HTMLFormElement;
    expect(formEntrar).not.toBeNull();
    expect({ ...window.localStorage }).toEqual({ "karu:conversa-ativa:usuario1": contratoConversaLida.id });

    // 3. Logar novamente -> volta para /conversa com o texto preservado em memória
    const pessoaInput = formEntrar.querySelector('input[name="pessoa"]') as HTMLInputElement;
    const senhaInput = formEntrar.querySelector('input[name="senha"]') as HTMLInputElement;
    pessoaInput.value = "usuario1";
    senhaInput.value = "segredo-valido";
    formEntrar.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    await aguardar(60);

    const campoRestaurado = app.querySelector(".karu-conversa-campo") as HTMLTextAreaElement;
    expect(campoRestaurado).not.toBeNull();
    expect(campoRestaurado.value).toBe("Pergunta em rascunho");

    parar();
  });
});
