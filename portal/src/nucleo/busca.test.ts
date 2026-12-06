import { beforeEach, describe, expect, it, vi } from "vitest";
import contratoArvore from "../../../tests/contrato/fixtures/api-arvore.json";
import contratoBusca from "../../../tests/contrato/fixtures/api-busca.json";
import contratoNota from "../../../tests/contrato/fixtures/api-nota.json";
import contratoSessao from "../../../tests/contrato/fixtures/api-sessao.json";
import { iniciarPortal } from "../aplicacao";
import { montarBuscaTopo } from "../componentes/busca";
import { VOZ } from "../voz";
import { ehRespostaBuscaApi } from "./api";
import {
  caminhoBuscaComConsulta,
  executarBusca,
  extrairConsultaBuscaDaRota,
} from "./busca";
import { criarClienteHttpReal } from "./cliente-http";

async function aguardar(ms = 0): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, ms));
  await new Promise((resolve) => setTimeout(resolve, 0));
}

describe("lógica da caixa de busca", () => {
  beforeEach(() => {
    document.body.innerHTML = '<main id="app"></main>';
    window.location.hash = "";
    window.localStorage.clear();
  });

  it("valida o fixture oficial de busca e recusa formatos inválidos", () => {
    expect(ehRespostaBuscaApi(contratoBusca)).toBe(true);
    expect(ehRespostaBuscaApi(null)).toBe(false);
    expect(ehRespostaBuscaApi({ resultados: "nao" })).toBe(false);
    expect(ehRespostaBuscaApi({ resultados: [{ caminho: "a.md" }] })).toBe(false);
  });

  it("extrai e monta a consulta na hash #/busca?q=", () => {
    expect(extrairConsultaBuscaDaRota("/inicio")).toBe("");
    expect(extrairConsultaBuscaDaRota("/busca")).toBe("");
    expect(extrairConsultaBuscaDaRota("/busca?q=fermenta%C3%A7%C3%A3o")).toBe("fermentação");

    expect(caminhoBuscaComConsulta("")).toBe("/inicio");
    expect(caminhoBuscaComConsulta("  pão  ")).toBe("/busca?q=p%C3%A3o");
  });

  it("executarBusca envia filtros, valida resposta, mapeia erros e propaga 401/abort", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(contratoBusca), { status: 200 }));
    const http = criarClienteHttpReal({ fetchImpl: fetchMock as typeof fetch });
    const ac = new AbortController();

    const ok = await executarBusca(
      http,
      { q: "fermentação", ambiente: "usuario1", tipo: "nota" },
      ac.signal,
    );
    expect(ok.ok).toBe(true);
    expect((fetchMock.mock.calls[0] as unknown as [string])[0]).toBe(
      "/api/v1/busca?q=fermenta%C3%A7%C3%A3o&ambiente=usuario1&tipo=nota",
    );

    expect(await executarBusca(http, { q: "   " }, ac.signal)).toEqual({
      ok: false,
      falha: "consultaVazia",
    });
    expect(await executarBusca(http, { q: "a".repeat(201) }, ac.signal)).toEqual({
      ok: false,
      falha: "consultaLonga",
    });

    const http404 = criarClienteHttpReal({ fetchImpl: async () => new Response("{}", { status: 404 }) });
    expect(await executarBusca(http404, { q: "x", ambiente: "inexistente" }, ac.signal)).toEqual({
      ok: false,
      falha: "ambiente",
    });

    const http429 = criarClienteHttpReal({ fetchImpl: async () => new Response("{}", { status: 429 }) });
    expect(await executarBusca(http429, { q: "x" }, ac.signal)).toEqual({
      ok: false,
      falha: "limite",
    });

    const http401 = criarClienteHttpReal({
      fetchImpl: async () => new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 }),
    });
    await expect(executarBusca(http401, { q: "x" }, ac.signal)).rejects.toMatchObject({
      tipo: "nao_autorizado",
    });
  });

  it("integra busca no Portal: restaura da hash, grava hash ao digitar, abre nota e trata 401", async () => {
    window.location.hash = "#/busca?q=fermentacao";
    let autenticado = true;
    let expirarNaBusca = false;
    const chamadas: string[] = [];

    const http = criarClienteHttpReal({
      fetchImpl: async (input, init) => {
        const url = typeof input === "string" ? input : input.toString();
        const metodo = init?.method ?? "GET";
        chamadas.push(`${metodo} ${url}`);
        const caminho = url.split("?")[0] ?? "";

        if (caminho === "/api/v1/sessao" && metodo === "GET") {
          return autenticado
            ? new Response(JSON.stringify(contratoSessao), { status: 200 })
            : new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 });
        }
        if (caminho === "/api/v1/sessao/entrar" && metodo === "POST") {
          autenticado = true;
          expirarNaBusca = false;
          return new Response(JSON.stringify(contratoSessao), { status: 200 });
        }
        if (!autenticado) {
          return new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 });
        }
        if (caminho === "/api/v1/cofre/arvore") {
          await aguardar(20);
          return new Response(JSON.stringify(contratoArvore), { status: 200 });
        }
        if (caminho === "/api/v1/busca") {
          if (expirarNaBusca) {
            autenticado = false;
            return new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 });
          }
          return new Response(JSON.stringify(contratoBusca), { status: 200 });
        }
        if (caminho === "/api/v1/cofre/nota") {
          return new Response(JSON.stringify(contratoNota), { status: 200 });
        }
        return new Response("{}", { status: 404 });
      },
    });

    const app = document.getElementById("app") as HTMLElement;
    const destruir = iniciarPortal(app, { http });
    await aguardar(20);

    const entrada = app.querySelector(".karu-busca-topo .karu-busca-entrada") as HTMLInputElement;
    expect(entrada).not.toBeNull();
    expect(entrada.disabled).toBe(false);
    expect(entrada.value).toBe("fermentacao");

    // Restaura da hash e executa a busca automaticamente, sem evento artificial de input
    await aguardar(30);
    expect(chamadas).toContain("GET /api/v1/busca?q=fermentacao");

    // Filtro de ambientes recebe as pessoas carregadas assincronamente da árvore
    const filtroAmbiente = app.querySelector("select.karu-busca-filtro") as HTMLSelectElement;
    const valoresFiltro = Array.from(filtroAmbiente.options).map((o) => o.value);
    expect(valoresFiltro).toContain("usuario1");
    expect(valoresFiltro).toContain("usuario2");
    expect(valoresFiltro).toContain("usuario3");

    const itens = app.querySelectorAll(".karu-busca-item");
    expect(itens.length).toBe(4);
    expect(app.querySelectorAll(".karu-busca-item mark").length).toBeGreaterThan(0);

    // Navegar pelo histórico da hash atualiza a entrada e executa a nova busca
    window.location.hash = "#/busca?q=farinha";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    await aguardar(300);
    expect(entrada.value).toBe("farinha");
    expect(chamadas).toContain("GET /api/v1/busca?q=farinha");

    // 401 na busca guarda a hash "#/busca?q=pao" e volta para ela após entrar
    expirarNaBusca = true;
    entrada.value = "pao";
    entrada.dispatchEvent(new Event("input"));
    await aguardar(300);

    expect(app.querySelector('[data-tela="sessao-expirada"]')).not.toBeNull();
    expect(window.location.hash).toBe("#/busca?q=pao");

    (app.querySelector('input[name="pessoa"]') as HTMLInputElement).value = "usuario1";
    (app.querySelector('input[name="senha"]') as HTMLInputElement).value = "segredo-super-seguro";
    (app.querySelector("form") as HTMLFormElement).dispatchEvent(
      new Event("submit", { cancelable: true }),
    );
    await aguardar(20);

    expect(app.querySelector(".karu-layout")).not.toBeNull();
    expect(window.location.hash).toBe("#/busca?q=pao");
    const entradaDepois = app.querySelector(
      ".karu-busca-topo .karu-busca-entrada",
    ) as HTMLInputElement;
    expect(entradaDepois.value).toBe("pao");

    destruir();
  });

  it("cancela pedido em andamento ao limpar, exceder 200 caracteres, trocar consulta ou desmontar e ignora respostas tardias", async () => {
    const host = document.createElement("div");
    document.body.append(host);

    const sinais: AbortSignal[] = [];
    const resolvers: Array<(r: { ok: true; resultados: [] } | { ok: false; falha: "generica" }) => void> = [];
    const rejectors: Array<(e: unknown) => void> = [];

    const controle = montarBuscaTopo(host, {
      esperaMs: 0,
      obterAmbientes: () => [],
      aoAbrirNota: () => undefined,
      buscar: (_q, sinal) => {
        sinais.push(sinal);
        return new Promise((resolve, reject) => {
          resolvers.push(resolve);
          rejectors.push(reject);
        });
      },
    });

    const campo = host.querySelector("input") as HTMLInputElement;

    // 1) Limpar a consulta aborta o pedido e ignora resposta tardia de sucesso
    campo.value = "pao";
    campo.dispatchEvent(new Event("input"));
    await aguardar(10);
    expect(sinais[0]?.aborted).toBe(false);

    campo.value = "";
    campo.dispatchEvent(new Event("input"));
    await aguardar(10);
    expect(sinais[0]?.aborted).toBe(true);
    resolvers[0]?.({ ok: true, resultados: [] });
    await aguardar(10);
    expect(host.querySelector('[data-estado="dica"]')).not.toBeNull();
    expect(host.querySelector('[data-estado="vazio"]')).toBeNull();

    // 2) Exceder 200 caracteres aborta o pedido anterior e ignora erro tardio
    campo.value = "fermento";
    campo.dispatchEvent(new Event("input"));
    await aguardar(10);
    expect(sinais[1]?.aborted).toBe(false);

    campo.value = "a".repeat(201);
    campo.dispatchEvent(new Event("input"));
    await aguardar(10);
    expect(sinais[1]?.aborted).toBe(true);
    rejectors[1]?.(new Error("falha tardia"));
    await aguardar(10);
    expect(host.querySelector('[data-estado="erro"]')?.textContent).toContain(
      VOZ.erroBusca.consultaLonga.titulo,
    );

    // 3) Trocar entre duas consultas válidas aborta a primeira; 4) desmontar aborta a segunda
    campo.value = "um";
    campo.dispatchEvent(new Event("input"));
    await aguardar(10);
    campo.value = "dois";
    campo.dispatchEvent(new Event("input"));
    await aguardar(10);
    expect(sinais[2]?.aborted).toBe(true);
    expect(sinais[3]?.aborted).toBe(false);

    controle.destruir();
    expect(sinais[3]?.aborted).toBe(true);
  });
});
