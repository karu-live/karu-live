import { afterEach, describe, expect, it, vi } from "vitest";
import contratoRecentes from "../../../../tests/contrato/fixtures/api-recentes.json";
import { ehRespostaRecentesApi } from "../../nucleo/api";
import { criarClienteHttpReal } from "../../nucleo/cliente-http";
import { criarEstado } from "../../nucleo/estado";
import { VOZ } from "../../voz";
import { dataDaFicha, LIMITE_FONTES, montarTelaFontes } from ".";

async function aguardar(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
}

function montar(resposta: () => Response | Promise<Response>) {
  const pedidos: string[] = [];
  const http = criarClienteHttpReal({
    fetchImpl: async (input) => {
      pedidos.push(String(input));
      return resposta();
    },
  });
  const raiz = document.createElement("div");
  document.body.append(raiz);
  const limpar = montarTelaFontes(raiz, {
    caminho: "/fontes",
    estado: criarEstado(),
    http,
    navegar: vi.fn(),
  });
  return { raiz, pedidos, limpar };
}

const json = (corpo: unknown): Response => new Response(JSON.stringify(corpo));

afterEach(() => {
  document.body.replaceChildren();
});

describe("Fontes", () => {
  it("o contrato oficial da API vale para o Portal e o resto é recusado", () => {
    expect(ehRespostaRecentesApi(contratoRecentes)).toBe(true);
    expect(ehRespostaRecentesApi({ resultados: [{ caminho: "a.md" }] })).toBe(false);
    expect(ehRespostaRecentesApi({ resultados: "nao" })).toBe(false);
    expect(ehRespostaRecentesApi(null)).toBe(false);
  });

  it("lista as fichas na ordem do servidor, com data, origem e link para a nota", async () => {
    const { raiz, pedidos, limpar } = montar(() =>
      json({
        resultados: [
          { caminho: "fontes/Relatório de 14.md", titulo: "Relatório de 14", ambiente: "fontes", tipo: "fonte", criado: "2026-12-14T13:39", origem: "telegram" },
          { caminho: "fontes/Antiga.md", titulo: "Antiga", ambiente: "fontes", tipo: "fonte", criado: null, origem: null },
        ],
      }),
    );
    await aguardar();
    expect(pedidos).toEqual([`/api/v1/recentes?tipo=fonte&limite=${LIMITE_FONTES}`]);
    const cartoes = Array.from(raiz.querySelectorAll<HTMLElement>("[data-fonte]"));
    expect(cartoes.map((c) => c.dataset["fonte"])).toEqual(["fontes/Relatório de 14.md", "fontes/Antiga.md"]);
    const link = cartoes[0]!.querySelector<HTMLAnchorElement>("a")!;
    expect(link.textContent).toBe("Relatório de 14");
    expect(link.getAttribute("href")).toBe("#/nota/fontes/Relat%C3%B3rio%20de%2014.md");
    expect(cartoes[0]!.textContent).toContain("telegram");
    expect(cartoes[0]!.textContent).toContain("13:39");
    expect(cartoes[1]!.textContent).toContain(VOZ.fontesSemData);
    expect(raiz.querySelector(".karu-inbox-status")?.textContent).toBe("");
    expect(raiz.querySelector("[aria-busy]")).toBeNull();
    if (typeof limpar === "function") limpar();
  });

  it("título com HTML aparece como texto", async () => {
    const { raiz } = montar(() =>
      json({
        resultados: [
          { caminho: "fontes/x.md", titulo: "<img src=x onerror=alert(1)>", ambiente: "fontes", tipo: "fonte", criado: null, origem: "<b>web</b>" },
        ],
      }),
    );
    await aguardar();
    expect(raiz.querySelector("img")).toBeNull();
    expect(raiz.querySelector("b")).toBeNull();
    expect(raiz.querySelector("a")?.textContent).toBe("<img src=x onerror=alert(1)>");
  });

  it("sem fichas, explica o que vai aparecer ali", async () => {
    const { raiz } = montar(() => json({ resultados: [] }));
    await aguardar();
    expect(raiz.textContent).toContain(VOZ.fontesVazioTitulo);
    expect(raiz.textContent).toContain(VOZ.fontesVazioTexto);
    expect(raiz.querySelector("[data-fonte]")).toBeNull();
  });

  it("avisa quando a lista pode ter mais fichas do que as mostradas", async () => {
    const resultados = Array.from({ length: LIMITE_FONTES }, (_, i) => ({
      caminho: `fontes/f${i}.md`, titulo: `F${i}`, ambiente: "fontes", tipo: "fonte", criado: null, origem: null,
    }));
    const { raiz } = montar(() => json({ resultados }));
    await aguardar();
    expect(raiz.querySelector(".karu-inbox-status")?.textContent).toBe(VOZ.fontesLimite);
  });

  it("falha do servidor ou resposta fora do contrato vira aviso, sem lista", async () => {
    for (const resposta of [() => new Response("{}", { status: 500 }), () => json({ outra: 1 })]) {
      const { raiz } = montar(resposta);
      await aguardar();
      expect(raiz.textContent).toContain(VOZ.fontesFalha);
      expect(raiz.querySelector("[data-fonte]")).toBeNull();
      raiz.remove();
    }
  });

  it("o botão atualiza a lista", async () => {
    let chamadas = 0;
    const { raiz, pedidos } = montar(() => {
      chamadas += 1;
      return json({ resultados: chamadas === 1 ? [] : [
        { caminho: "fontes/nova.md", titulo: "Nova", ambiente: "fontes", tipo: "fonte", criado: "2026-12-14", origem: "web" },
      ] });
    });
    await aguardar();
    expect(raiz.querySelector("[data-fonte]")).toBeNull();
    raiz.querySelector<HTMLButtonElement>("header button")!.click();
    await aguardar();
    expect(pedidos).toHaveLength(2);
    expect(raiz.querySelector("[data-fonte]")?.textContent).toContain("Nova");
  });

  it("uma resposta que chega depois de sair da tela é descartada", async () => {
    let liberar: (r: Response) => void = () => undefined;
    const { raiz, limpar } = montar(() => new Promise<Response>((resolve) => { liberar = resolve; }));
    expect(raiz.querySelector("[aria-busy]")).not.toBeNull();
    if (typeof limpar === "function") limpar();
    liberar(json({ resultados: [] }));
    await aguardar();
    expect(raiz.textContent).not.toContain(VOZ.fontesVazioTitulo);
  });

  it("dataDaFicha mostra só a data quando não há hora e devolve o texto quando não entende", () => {
    expect(dataDaFicha(null)).toBe(VOZ.fontesSemData);
    expect(dataDaFicha("2026-12-14")).toMatch(/14.*dez.*2026/);
    expect(dataDaFicha("2026-12-14")).not.toContain(":");
    expect(dataDaFicha("2026-12-14T13:39")).toContain("13:39");
    expect(dataDaFicha("ontem")).toBe("ontem");
  });
});
