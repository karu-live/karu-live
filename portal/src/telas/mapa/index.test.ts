import { beforeEach, describe, expect, it, vi } from "vitest";
import { GRAFO_EXEMPLO } from "../../dados/grafo-exemplo";
import { criarEstado } from "../../nucleo/estado";
import { filtrarGrafoLocal, type RespostaGrafoApi } from "../../nucleo/grafo";
import type { ContextoTela } from "../../nucleo/roteador";
import { VOZ } from "../../voz";
import { criarMontadorTelaMapa, type OpcoesTelaMapa } from "./index";

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

function preparar(): { raiz: HTMLElement; contexto: ContextoTela; destinos: string[] } {
  document.body.innerHTML = '<div id="leitura"></div>';
  const raiz = document.getElementById("leitura") as HTMLElement;
  const destinos: string[] = [];
  const contexto: ContextoTela = {
    caminho: "/mapa",
    estado: criarEstado(),
    http: {
      requisitar: async () => {
        throw new Error("não usado");
      },
      obter: async () => {
        throw new Error("não usado");
      },
      enviar: async () => {
        throw new Error("não usado");
      },
    },
    navegar: (caminho) => destinos.push(caminho),
  };
  return { raiz, contexto, destinos };
}

function opcoesPadrao(parcial: Partial<OpcoesTelaMapa> = {}): OpcoesTelaMapa {
  return {
    obterAmbientes: () => [
      { id: "compartilhado", rotulo: "compartilhado" },
      { id: "usuario2", rotulo: "Usuário 2" },
      { id: "usuario1", rotulo: "Usuário 1" },
    ],
    carregarGrafo: async (ambiente) => filtrarGrafoLocal(GRAFO_EXEMPLO, ambiente),
    ...parcial,
  };
}

describe("criarMontadorTelaMapa", () => {
  beforeEach(() => {
    preparar();
  });

  it("exibe estado carregando, monta filtros dinâmicos, canvas e controles de zoom", async () => {
    const { raiz, contexto } = preparar();
    let resolver!: (g: RespostaGrafoApi) => void;
    const montador = criarMontadorTelaMapa(
      opcoesPadrao({
        carregarGrafo: () => new Promise<RespostaGrafoApi>((resolve) => { resolver = resolve; }),
      }),
    );

    const limpar = montador(raiz, contexto);
    expect(raiz.querySelector(".karu-grafo-stats")?.textContent).toBe(VOZ.mapaCarregando);
    expect(raiz.querySelector<HTMLElement>(".karu-grafo-controles")?.hidden).toBe(true);

    const pilulas = Array.from(raiz.querySelectorAll<HTMLButtonElement>(".karu-mapa-pilula"));
    expect(pilulas.map((p) => p.textContent)).toEqual([
      VOZ.mapaTodos,
      "Usuário 1",
      "Usuário 2",
      VOZ.mapaCompartilhado,
    ]);
    expect(pilulas[0]?.getAttribute("aria-pressed")).toBe("true");

    resolver(GRAFO_EXEMPLO);
    await flush();

    expect(raiz.querySelector("canvas.karu-grafo-canvas")).not.toBeNull();
    expect(raiz.querySelector<HTMLElement>(".karu-grafo-controles")?.hidden).toBe(false);
    expect(raiz.querySelector(".karu-grafo-stats")?.textContent).toContain("13 notas");
    expect(raiz.querySelector(".karu-grafo-stats")?.textContent).toContain("11 conexões");

    // Botões de zoom e centralizar funcionam sem lançar erro.
    raiz.querySelector<HTMLButtonElement>('[data-acao="zoom-in"]')!.click();
    raiz.querySelector<HTMLButtonElement>('[data-acao="zoom-out"]')!.click();
    raiz.querySelector<HTMLButtonElement>('[data-acao="reset"]')!.click();

    if (limpar) limpar();
  });

  it("filtra por ambiente e ignora resposta obsoleta ao trocar rápido", async () => {
    const { raiz, contexto } = preparar();
    const pendentes: Array<(g: RespostaGrafoApi) => void> = [];
    const carregarGrafo = vi.fn(
      () => new Promise<RespostaGrafoApi>((resolve) => { pendentes.push(resolve); }),
    );

    const limpar = criarMontadorTelaMapa(opcoesPadrao({ carregarGrafo }))(raiz, contexto);
    expect(carregarGrafo).toHaveBeenNthCalledWith(1, undefined, undefined);

    raiz.querySelector<HTMLButtonElement>('[data-ambiente="usuario1"]')!.click();
    expect(carregarGrafo).toHaveBeenNthCalledWith(2, "usuario1", undefined);

    // Chega primeiro a resposta antiga (todos): precisa ser ignorada.
    pendentes[0]!(GRAFO_EXEMPLO);
    await flush();
    expect(raiz.querySelector(".karu-grafo-stats")?.textContent).toBe(VOZ.mapaCarregando);

    const soUsuario1 = filtrarGrafoLocal(GRAFO_EXEMPLO, "usuario1");
    pendentes[1]!(soUsuario1);
    await flush();
    expect(raiz.querySelector(".karu-grafo-stats")?.textContent).toContain("Usuário 1");
    expect(raiz.querySelector(".karu-grafo-stats")?.textContent).toContain(
      `${soUsuario1.nos.length} notas`,
    );

    if (limpar) limpar();
  });

  it("mostra estado vazio quando não há notas e cartão de erro com tentar de novo em falha", async () => {
    const { raiz, contexto } = preparar();
    const carregarGrafo = vi
      .fn<OpcoesTelaMapa["carregarGrafo"]>()
      .mockRejectedValueOnce(new Error("falha"))
      .mockResolvedValueOnce({ nos: [], arestas: [], total_nos: 0, truncado: false });

    const limpar = criarMontadorTelaMapa(opcoesPadrao({ carregarGrafo }))(raiz, contexto);
    await flush();
    expect(raiz.querySelector('[data-estado="erro"]')).not.toBeNull();
    expect(raiz.querySelector<HTMLElement>(".karu-grafo-controles")?.hidden).toBe(true);

    raiz.querySelector<HTMLButtonElement>('[data-estado="erro"] .karu-botao--ambar')!.click();
    await flush();
    expect(carregarGrafo).toHaveBeenCalledTimes(2);
    expect(raiz.querySelector('[data-estado="vazio"]')).not.toBeNull();
    expect(raiz.querySelector(".karu-grafo-palco")?.textContent).toContain(VOZ.mapaVazioTitulo);

    if (limpar) limpar();
  });

  it("mostra selo Exemplo no fallback 404 e redesenha com atualizar=1 ao sincronizar", async () => {
    const { raiz, contexto } = preparar();
    let dispararSync: (() => void) | undefined;
    const carregarGrafo = vi
      .fn<OpcoesTelaMapa["carregarGrafo"]>()
      .mockResolvedValueOnce({ grafo: GRAFO_EXEMPLO, exemplo: true })
      .mockResolvedValueOnce({ grafo: filtrarGrafoLocal(GRAFO_EXEMPLO, "usuario1"), exemplo: false });

    const limpar = criarMontadorTelaMapa(
      opcoesPadrao({
        carregarGrafo,
        registrarAtualizacao: (fn) => {
          dispararSync = fn;
          return () => {
            dispararSync = undefined;
          };
        },
      }),
    )(raiz, contexto);
    await flush();

    const selo = raiz.querySelector(".karu-grafo-selo-exemplo");
    expect(selo?.textContent).toBe(VOZ.mapaSeloExemplo);

    dispararSync?.();
    await flush();
    expect(carregarGrafo).toHaveBeenNthCalledWith(2, undefined, { atualizar: true });
    expect(raiz.querySelector(".karu-grafo-selo-exemplo")).toBeNull();

    if (limpar) limpar();
    expect(dispararSync).toBeUndefined();
  });
});
