import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../voz";
import {
  criarTrechoDestacado,
  montarBuscaTopo,
  rotuloDoTipo,
  type ConsultaBusca,
  type OpcoesBusca,
  type ResultadoBuscaApi,
  type ResultadoDaBusca,
} from "./busca";

const RESULTADOS: readonly ResultadoBuscaApi[] = [
  {
    caminho: "usuario1/notas/Fermentação natural.md",
    titulo: "Fermentação natural",
    ambiente: "usuario1",
    tipo: "nota",
    trecho: "A \u0002fermentação\u0003 natural leva tempo.",
    pontuacao: 2.6,
  },
  {
    caminho: "fontes/Artigo sobre fermentação.md",
    titulo: "Artigo sobre fermentação",
    ambiente: "fontes",
    tipo: "fonte",
    trecho: "ficha sobre \u0002fermentação\u0003",
    pontuacao: 1.2,
  },
];

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="topo"></div>';
  return document.getElementById("topo") as HTMLElement;
}

function opcoes(parcial: Partial<OpcoesBusca> = {}): OpcoesBusca {
  return {
    buscar: async () => ({ ok: true, resultados: RESULTADOS }),
    obterAmbientes: () => [
      { id: "usuario1", rotulo: "Usuário 1" },
      { id: "compartilhado", rotulo: "compartilhado" },
    ],
    aoAbrirNota: () => undefined,
    esperaMs: 0,
    ...parcial,
  };
}

/** Mock com a assinatura certa, para `mock.calls` ser tipado. */
function buscaFake(resultado: ResultadoDaBusca) {
  return vi.fn<(consulta: ConsultaBusca, sinal: AbortSignal) => Promise<ResultadoDaBusca>>(
    async (_consulta, _sinal) => resultado,
  );
}

describe("criarTrechoDestacado", () => {
  it("marca o termo entre os delimitadores", () => {
    const container = document.createElement("p");
    container.append(criarTrechoDestacado("A \u0002fermentação\u0003 natural"));
    const marcas = container.querySelectorAll("mark.karu-busca-destaque");
    expect(marcas).toHaveLength(1);
    expect(marcas[0]?.textContent).toBe("fermentação");
    expect(container.textContent).toBe("A fermentação natural");
  });

  it("aguenta vários trechos marcados", () => {
    const container = document.createElement("p");
    container.append(criarTrechoDestacado("\u0002a\u0003 e \u0002b\u0003"));
    expect(container.querySelectorAll("mark")).toHaveLength(2);
  });

  it("trata delimitador malformado como texto comum", () => {
    const semFim = document.createElement("p");
    semFim.append(criarTrechoDestacado("antes \u0002aberto e solto"));
    expect(semFim.querySelectorAll("mark")).toHaveLength(0);
    expect(semFim.textContent).toBe("antes aberto e solto");

    const fimSolto = document.createElement("p");
    fimSolto.append(criarTrechoDestacado("um \u0003 fim solto"));
    expect(fimSolto.querySelectorAll("mark")).toHaveLength(0);
    expect(fimSolto.textContent).toBe("um \u0003 fim solto");
  });

  it("nunca interpreta o conteúdo como HTML", () => {
    const container = document.createElement("p");
    container.append(criarTrechoDestacado("veja <script>alert(1)</script> e \u0002isto\u0003"));
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toBe("veja <script>alert(1)</script> e isto");
    expect(container.querySelector("mark")?.textContent).toBe("isto");
  });
});

describe("rotuloDoTipo", () => {
  it("traduz os tipos do motor", () => {
    expect(rotuloDoTipo("nota")).toBe(VOZ.tipoBusca.nota);
    expect(rotuloDoTipo("tarefas_avulsas")).toBe(VOZ.tipoBusca.tarefas);
    expect(rotuloDoTipo("desconhecido")).toBe("desconhecido");
  });
});

describe("montarBuscaTopo", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    preparar();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  function digitar(topo: HTMLElement, texto: string): void {
    const entrada = topo.querySelector(".karu-busca-entrada") as HTMLInputElement;
    entrada.value = texto;
    entrada.dispatchEvent(new Event("input", { bubbles: true }));
  }

  async function avancar(): Promise<void> {
    await vi.advanceTimersByTimeAsync(300);
  }

  it("mostra a entrada e o painel fechado de início", () => {
    const topo = preparar();
    const controle = montarBuscaTopo(topo, opcoes());

    expect(topo.querySelector(".karu-busca-entrada")).not.toBeNull();
    expect((topo.querySelector(".karu-busca-painel") as HTMLElement).classList).toContain(
      "karu-oculto",
    );
    expect(topo.querySelector(".karu-busca-abrir")).not.toBeNull();

    controle.destruir();
  });

  it("busca depois da espera e desenha os resultados com o termo destacado", async () => {
    const topo = preparar();
    const buscar = buscaFake({ ok: true, resultados: RESULTADOS });
    const controle = montarBuscaTopo(topo, opcoes({ buscar }));

    digitar(topo, "fermentação");
    await avancar();

    expect(buscar).toHaveBeenCalledTimes(1);
    expect(buscar.mock.calls[0]?.[0]).toMatchObject({ q: "fermentação" });

    expect(topo.querySelectorAll(".karu-busca-item")).toHaveLength(2);
    expect(topo.querySelector(".karu-busca-item-titulo")?.textContent).toBe("Fermentação natural");
    expect(topo.querySelector(".karu-busca-item-ambiente")?.textContent).toBe("Usuário 1");
    expect(topo.querySelector(".karu-busca-item-tipo")?.textContent).toBe(VOZ.tipoBusca.nota);
    expect(topo.querySelector(".karu-busca-destaque")?.textContent).toBe("fermentação");

    controle.destruir();
  });

  it("não dispara a cada tecla: só depois da espera", async () => {
    const topo = preparar();
    const buscar = buscaFake({ ok: true, resultados: RESULTADOS });
    const controle = montarBuscaTopo(topo, opcoes({ buscar, esperaMs: 250 }));

    digitar(topo, "fe");
    digitar(topo, "fer");
    digitar(topo, "ferm");
    await vi.advanceTimersByTimeAsync(100);
    expect(buscar).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(300);

    expect(buscar).toHaveBeenCalledTimes(1);
    expect(buscar.mock.calls[0]?.[0]).toMatchObject({ q: "ferm" });

    controle.destruir();
  });

  it("manda os filtros escolhidos", async () => {
    const topo = preparar();
    const buscar = buscaFake({ ok: true, resultados: RESULTADOS });
    const controle = montarBuscaTopo(topo, opcoes({ buscar }));

    digitar(topo, "fermentação");
    await avancar();

    const ambiente = topo.querySelector(".karu-busca-filtros select") as HTMLSelectElement;
    ambiente.value = "usuario1";
    ambiente.dispatchEvent(new Event("change", { bubbles: true }));
    await avancar();
    expect(buscar.mock.calls.at(-1)?.[0]).toMatchObject({ q: "fermentação", ambiente: "usuario1" });

    const tipo = topo.querySelectorAll(".karu-busca-filtros select")[1] as HTMLSelectElement;
    tipo.value = "nota";
    tipo.dispatchEvent(new Event("change", { bubbles: true }));
    await avancar();
    expect(buscar.mock.calls.at(-1)?.[0]).toMatchObject({ tipo: "nota" });

    controle.destruir();
  });

  it("mostra o vazio na voz", async () => {
    const topo = preparar();
    const buscar = buscaFake({ ok: true, resultados: [] });
    const controle = montarBuscaTopo(topo, opcoes({ buscar }));

    digitar(topo, "nada");
    await avancar();

    const estado = topo.querySelector('[data-estado="vazio"]');
    expect(estado).not.toBeNull();
    expect(estado?.textContent).toContain(VOZ.buscaVazioTitulo);

    controle.destruir();
  });

  it("mostra o erro da lógica", async () => {
    const topo = preparar();
    const buscar = buscaFake({ ok: false, falha: "semResposta" });
    const controle = montarBuscaTopo(topo, opcoes({ buscar }));

    digitar(topo, "fermentação");
    await avancar();

    expect(topo.querySelector('[data-estado="erro"]')?.textContent).toContain(
      VOZ.erroBusca.semResposta.titulo,
    );

    controle.destruir();
  });

  it("avisa quando a consulta passa de 200 caracteres, sem chamar a busca", async () => {
    const topo = preparar();
    const buscar = buscaFake({ ok: true, resultados: RESULTADOS });
    const controle = montarBuscaTopo(topo, opcoes({ buscar }));

    digitar(topo, "a".repeat(201));
    await avancar();

    expect(buscar).not.toHaveBeenCalled();
    expect(topo.querySelector('[data-estado="erro"]')?.textContent).toContain(
      VOZ.erroBusca.consultaLonga.titulo,
    );

    controle.destruir();
  });

  it("clicar num resultado abre a nota", async () => {
    const topo = preparar();
    const aoAbrirNota = vi.fn();
    const controle = montarBuscaTopo(topo, opcoes({ aoAbrirNota }));

    digitar(topo, "fermentação");
    await avancar();

    (topo.querySelector(".karu-busca-item") as HTMLElement).click();
    expect(aoAbrirNota).toHaveBeenCalledWith("usuario1/notas/Fermentação natural.md");

    controle.destruir();
  });

  it("a fonte abre como qualquer outro resultado, sem selo de \"em breve\"", async () => {
    const topo = preparar();
    const aoAbrirNota = vi.fn();
    const controle = montarBuscaTopo(topo, opcoes({ aoAbrirNota }));

    digitar(topo, "fermentação");
    await avancar();

    const fonte = topo.querySelector('[data-caminho^="fontes/"]') as HTMLElement;
    expect(fonte).not.toBeNull();
    expect(fonte.getAttribute("aria-disabled")).toBeNull();
    expect(fonte.querySelector(".karu-busca-item-selo")).toBeNull();
    expect(fonte.querySelector(".karu-busca-item-tipo")?.textContent).toBe(VOZ.tipoBusca.fonte);

    fonte.click();
    expect(aoAbrirNota).toHaveBeenCalledWith(fonte.dataset["caminho"]);

    controle.destruir();
  });

  it("navega com as setas e abre com Enter", async () => {
    const topo = preparar();
    const aoAbrirNota = vi.fn();
    const controle = montarBuscaTopo(topo, opcoes({ aoAbrirNota }));

    digitar(topo, "fermentação");
    await avancar();

    const entrada = topo.querySelector(".karu-busca-entrada") as HTMLInputElement;
    entrada.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }));
    // as setas passam por todos os resultados, as fontes inclusive
    const ativo = (): string | undefined =>
      (topo.querySelector(".karu-busca-item--ativo") as HTMLElement | null)?.dataset["caminho"];
    const caminhos = Array.from(topo.querySelectorAll<HTMLElement>(".karu-busca-item")).map(
      (item) => item.dataset["caminho"],
    );
    expect(ativo()).toBe(caminhos[0]);
    entrada.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }));
    expect(ativo()).toBe(caminhos[1]);
    entrada.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowUp", bubbles: true }));
    expect(ativo()).toBe(caminhos[0]);

    entrada.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    expect(aoAbrirNota).toHaveBeenCalledWith("usuario1/notas/Fermentação natural.md");

    controle.destruir();
  });

  it("Esc fecha o painel", async () => {
    const topo = preparar();
    const controle = montarBuscaTopo(topo, opcoes());

    digitar(topo, "fermentação");
    await avancar();
    const painel = topo.querySelector(".karu-busca-painel") as HTMLElement;
    expect(painel.classList.contains("karu-oculto")).toBe(false);

    (topo.querySelector(".karu-busca-entrada") as HTMLInputElement).dispatchEvent(
      new KeyboardEvent("keydown", { key: "Escape", bubbles: true }),
    );
    expect(painel.classList.contains("karu-oculto")).toBe(true);

    controle.destruir();
  });

  it("o Ctrl+K e a barra focam a caixa", () => {
    const topo = preparar();
    const controle = montarBuscaTopo(topo, opcoes());
    const entrada = topo.querySelector(".karu-busca-entrada") as HTMLInputElement;

    document.dispatchEvent(new KeyboardEvent("keydown", { key: "k", ctrlKey: true }));
    expect(document.activeElement).toBe(entrada);

    entrada.blur();
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "/" }));
    expect(document.activeElement).toBe(entrada);

    controle.destruir();
  });

  it("avisa a consulta e aceita uma consulta de fora", async () => {
    const topo = preparar();
    const aoMudarConsulta = vi.fn();
    const buscar = buscaFake({ ok: true, resultados: RESULTADOS });
    const controle = montarBuscaTopo(
      topo,
      opcoes({ aoMudarConsulta, buscar, consultaInicial: "inicial" }),
    );

    expect((topo.querySelector(".karu-busca-entrada") as HTMLInputElement).value).toBe("inicial");

    digitar(topo, "outra");
    await avancar();
    expect(aoMudarConsulta).toHaveBeenCalledWith("outra");

    controle.definirConsulta("da hash");
    await avancar();
    expect((topo.querySelector(".karu-busca-entrada") as HTMLInputElement).value).toBe("da hash");

    controle.destruir();
  });

  it("destruir tira os atalhos do documento", () => {
    const topo = preparar();
    const controle = montarBuscaTopo(topo, opcoes());
    controle.destruir();

    expect(topo.querySelector(".karu-busca-entrada")).toBeNull();
    expect(() =>
      document.dispatchEvent(new KeyboardEvent("keydown", { key: "k", ctrlKey: true })),
    ).not.toThrow();
  });
});
