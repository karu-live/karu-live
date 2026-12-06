import { beforeEach, describe, expect, it, vi } from "vitest";
import contratoArvore from "../../../tests/contrato/fixtures/api-arvore.json";
import contratoNota from "../../../tests/contrato/fixtures/api-nota.json";
import contratoSessao from "../../../tests/contrato/fixtures/api-sessao.json";
import contratoTarefas from "../../../tests/contrato/fixtures/api-tarefas.json";
import { iniciarPortal } from "../aplicacao";
import { AMBIENTE_TODOS } from "../telas/tarefas";
import { ehPainelTarefasApi } from "./api";
import { criarClienteHttpReal, ErroClienteHttp } from "./cliente-http";
import {
  caminhoComFiltroAmbiente,
  carregarPainelTarefas,
  extrairAmbienteDaRota,
  extrairModoTarefas,
} from "./tarefas";

async function aguardarMicrotarefas(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
}

describe("lógica da tela de Tarefas", () => {
  beforeEach(() => {
    document.body.innerHTML = '<main id="app"></main>';
    window.location.hash = "";
    window.localStorage.clear();
  });

  it("valida o fixture oficial de tarefas e recusa formatos inválidos", () => {
    expect(ehPainelTarefasApi(contratoTarefas)).toBe(true);
    expect(ehPainelTarefasApi(null)).toBe(false);
    expect(ehPainelTarefasApi({ ...contratoTarefas, total_pendentes: "15" })).toBe(false);
    expect(ehPainelTarefasApi({ ...contratoTarefas, contagens: { atrasadas: 0 } })).toBe(false);
    expect(ehPainelTarefasApi({ ...contratoTarefas, compras: undefined })).toBe(false);
    expect(ehPainelTarefasApi({ ...contratoTarefas, cronograma: undefined })).toBe(false);
    expect(ehPainelTarefasApi({ ...contratoTarefas, projetos_ativos: undefined })).toBe(false);
    expect(ehPainelTarefasApi({
      ...contratoTarefas,
      areas_ativas: [{ ambiente: "usuario1", caminho: "usuario1/areas/rotina.md", titulo: "Rotina",
        prazo: null, origem: "area", tarefas: [], abertas: 1 }],
    })).toBe(false);
    expect(ehPainelTarefasApi({ ...contratoTarefas, contagens: { ...contratoTarefas.contagens, compras: undefined } })).toBe(false);
    expect(
      ehPainelTarefasApi({
        ...contratoTarefas,
        avulsas: [{ id: "x" }],
      }),
    ).toBe(false);
  });

  it("lê e grava o filtro de ambiente na hash da rota", () => {
    expect(extrairAmbienteDaRota("/tarefas")).toBe(AMBIENTE_TODOS);
    expect(extrairAmbienteDaRota("/tarefas?ambiente=")).toBe(AMBIENTE_TODOS);
    expect(extrairAmbienteDaRota("/tarefas?ambiente=usuario1")).toBe("usuario1");

    expect(caminhoComFiltroAmbiente(AMBIENTE_TODOS)).toBe("/tarefas");
    expect(caminhoComFiltroAmbiente("")).toBe("/tarefas");
    expect(caminhoComFiltroAmbiente("usuario1")).toBe("/tarefas?ambiente=usuario1");
  });

  it("preserva a apresentação de projetos no filtro e ignora modos desconhecidos", () => {
    expect(caminhoComFiltroAmbiente("usuario1", "projetos")).toBe("/tarefas?ambiente=usuario1&modo=projetos");
    expect(caminhoComFiltroAmbiente(AMBIENTE_TODOS, "projetos")).toBe("/tarefas?modo=projetos");
    expect(caminhoComFiltroAmbiente("usuario1", "areas")).toBe("/tarefas?ambiente=usuario1&modo=areas");
    expect(extrairModoTarefas("/tarefas?modo=areas")).toBe("areas");
    expect(caminhoComFiltroAmbiente("usuario1", "compras")).toBe("/tarefas?ambiente=usuario1&modo=compras");
    expect(extrairModoTarefas("/tarefas?modo=compras")).toBe("compras");
    expect(extrairModoTarefas("/tarefas?ambiente=usuario1&modo=projetos")).toBe("projetos");
    expect(extrairModoTarefas("/tarefas?modo=outro")).toBe("tarefas");
  });

  it("carregarPainelTarefas omite ?ambiente em todos e envia em filtro específico", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(contratoTarefas), { status: 200 }));
    const http = criarClienteHttpReal({ fetchImpl: fetchMock as typeof fetch });

    await carregarPainelTarefas(http, AMBIENTE_TODOS);
    expect((fetchMock.mock.calls[0] as unknown as [string])[0]).toBe("/api/v1/tarefas/painel");

    await carregarPainelTarefas(http, "usuario1");
    expect((fetchMock.mock.calls[1] as unknown as [string])[0]).toBe(
      "/api/v1/tarefas/painel?ambiente=usuario1",
    );

    const httpInvalido = criarClienteHttpReal({
      fetchImpl: async () => new Response(JSON.stringify({ inesperado: true }), { status: 200 }),
    });
    await expect(carregarPainelTarefas(httpInvalido, AMBIENTE_TODOS)).rejects.toBeInstanceOf(
      ErroClienteHttp,
    );
    await expect(carregarPainelTarefas(httpInvalido, AMBIENTE_TODOS)).rejects.toMatchObject({
      tipo: "formato_invalido",
    });
  });

  it("liga abas, filtro persistido e contagem da lateral no Portal", async () => {
    window.location.hash = "#/tarefas?ambiente=usuario1&modo=projetos";
    const chamadas: string[] = [];
    const http = criarClienteHttpReal({ fetchImpl: async (input) => {
      const url = String(input); chamadas.push(url);
      if (url.startsWith("/api/v1/tarefas/painel")) {
        const ambiente = new URL(url, "https://portal.invalid").searchParams.get("ambiente");
        const filtrar = <T extends { ambiente: string }>(itens: readonly T[]) => itens.filter((t) => ambiente === null || t.ambiente === ambiente);
        const base = contratoTarefas;
        const hoje = filtrar(base.hoje), atrasadas = filtrar(base.atrasadas), avulsas = filtrar(base.avulsas), projetos = filtrar(base.projetos), compras = filtrar(base.compras), vencidos = filtrar(base.projetos_vencidos);
        return new Response(JSON.stringify({ ...base, hoje, atrasadas, avulsas, projetos, compras, projetos_vencidos: vencidos, total_pendentes: hoje.length + atrasadas.length + avulsas.length + projetos.length + compras.length, contagens: { hoje: hoje.length, atrasadas: atrasadas.length, avulsas: avulsas.length, projetos: projetos.length, compras: compras.length, projetos_vencidos: vencidos.length } }), { status: 200 });
      }
      return new Response(JSON.stringify(url.includes("/cofre/arvore") ? contratoArvore : contratoSessao), { status: 200 });
    } });
    const app = document.getElementById("app")!;
    const limpar = iniciarPortal(app, { http });
    await aguardarMicrotarefas();
    expect(app.querySelector('#karu-aba-projetos')?.getAttribute("aria-selected")).toBe("true");
    const inicial = app.querySelector('.karu-tarefas-total')?.textContent;
    app.querySelector<HTMLButtonElement>('.karu-tarefas-filtro[data-ambiente="todos"]')!.click();
    await aguardarMicrotarefas();
    expect(window.location.hash).toBe("#/tarefas?modo=projetos");
    expect(app.querySelector('#karu-aba-projetos')?.getAttribute("aria-selected")).toBe("true");
    expect(app.querySelector('.karu-tarefas-total')?.textContent).toBe(String(contratoTarefas.total_pendentes));
    expect(app.querySelector('.karu-tarefas-total')?.textContent).not.toBe(inicial);
    const antes = chamadas.length;
    app.querySelector<HTMLButtonElement>('#karu-aba-tarefas')!.click();
    await aguardarMicrotarefas();
    expect(window.location.hash).toBe("#/tarefas?ambiente=usuario1");
    expect(app.querySelector<HTMLElement>('#karu-painel-projetos')?.hidden).toBe(true);
    expect(app.querySelector('.karu-tarefas-filtro[aria-pressed="true"]')?.getAttribute("data-ambiente")).toBe("usuario1");
    expect(chamadas.length).toBeGreaterThanOrEqual(antes);
    limpar();
  });

  it("integra /tarefas no Portal: grupos, filtro na hash, link da nota e 401 preservando filtro", async () => {
    window.location.hash = "#/tarefas?ambiente=usuario1";
    let expirarTarefas = false;
    let autenticado = true;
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
          expirarTarefas = false;
          return new Response(JSON.stringify(contratoSessao), { status: 200 });
        }
        if (!autenticado) {
          return new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 });
        }
        if (caminho === "/api/v1/cofre/arvore") {
          return new Response(JSON.stringify(contratoArvore), { status: 200 });
        }
        if (caminho === "/api/v1/tarefas/painel") {
          if (expirarTarefas) {
            autenticado = false;
            return new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 });
          }
          return new Response(JSON.stringify(contratoTarefas), { status: 200 });
        }
        if (caminho === "/api/v1/cofre/nota") {
          return new Response(JSON.stringify(contratoNota), { status: 200 });
        }
        return new Response("{}", { status: 404 });
      },
    });

    const app = document.getElementById("app") as HTMLElement;
    const destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    expect(chamadas).toContain("GET /api/v1/tarefas/painel?ambiente=usuario1");
    expect(app.querySelector('[data-tela="tarefas"]')).not.toBeNull();
    expect(app.querySelectorAll(".karu-tarefas-grupo")).toHaveLength(10);
    expect(
      app.querySelector('.karu-ferramenta[data-rota="/tarefas"]')?.getAttribute("aria-current"),
    ).toBe("page");
    expect(
      app
        .querySelector('.karu-tarefas-filtro[data-ambiente="usuario1"]')
        ?.getAttribute("aria-pressed"),
    ).toBe("true");

    // 401 em /tarefas?ambiente=usuario1 leva à entrada e volta preservando o filtro
    expirarTarefas = true;
    (app.querySelector('.karu-tarefas-filtro[data-ambiente="todos"]') as HTMLButtonElement).click();
    await aguardarMicrotarefas();

    expect(app.querySelector('[data-tela="sessao-expirada"]')).not.toBeNull();
    (app.querySelector('input[name="pessoa"]') as HTMLInputElement).value = "usuario1";
    (app.querySelector('input[name="senha"]') as HTMLInputElement).value = "segredo-super-seguro";
    (app.querySelector("form") as HTMLFormElement).dispatchEvent(
      new Event("submit", { cancelable: true }),
    );
    await aguardarMicrotarefas();

    expect(app.querySelector('[data-tela="tarefas"]')).not.toBeNull();
    expect(window.location.hash).toBe("#/tarefas");

    // Abrir nota de origem a partir de uma tarefa
    const botaoOrigem = app.querySelector(".karu-tarefas-item-nota") as HTMLButtonElement;
    expect(botaoOrigem).not.toBeNull();
    botaoOrigem.click();
    await aguardarMicrotarefas();
    expect(app.querySelector('[data-tela="nota"]')).not.toBeNull();

    destruir();
  });
});
