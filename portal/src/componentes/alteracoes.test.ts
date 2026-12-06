import { beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../voz";
import {
  formatarQuando,
  montarDialogoAlteracoes,
  rotuloDoTipoAlteracao,
  type AlteracaoApi,
} from "./alteracoes";

const ALTERACOES: readonly AlteracaoApi[] = [
  {
    id: "a",
    quem: "usuario1",
    como: "humano",
    caminho: "usuario1/tarefas.md",
    quando: "2026-11-19T12:00:00+00:00",
    tipo: "marcar",
    desfeito: false,
  },
  {
    id: "b",
    quem: "usuario2",
    como: "humano",
    caminho: "usuario2/notas/Algo.md",
    quando: "2026-11-19T11:00:00+00:00",
    tipo: "editar",
    desfeito: true,
  },
];

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="raiz"></div>';
  return document.getElementById("raiz") as HTMLElement;
}

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

describe("montarDialogoAlteracoes", () => {
  beforeEach(() => {
    preparar();
  });

  it("lista quem, o quê, onde e quando, e desfaz só o que dá", async () => {
    const raiz = preparar();
    const aoDesfazer = vi.fn(async () => ({ ok: true as const }));
    const limpar = montarDialogoAlteracoes(raiz, { alteracoes: ALTERACOES, aoDesfazer });

    expect(raiz.querySelectorAll(".karu-alteracoes-item")).toHaveLength(2);
    expect(raiz.querySelector(".karu-alteracoes-acao")?.textContent).toBe(VOZ.historicoTipoMarcar);
    expect(raiz.textContent).toContain("19/11/2026");
    expect(raiz.textContent).toContain("usuario1/tarefas.md");
    // a já desfeita tem selo, não botão
    expect(raiz.querySelectorAll(".karu-alteracoes-desfazer")).toHaveLength(1);

    (raiz.querySelector(".karu-alteracoes-desfazer") as HTMLButtonElement).click();
    await flush();

    expect(aoDesfazer).toHaveBeenCalledWith("a");
    expect(raiz.querySelector(".karu-alteracoes-selo")?.textContent).toBe(VOZ.historicoJaDesfeito);
    limpar();
  });

  it("na falha do desfazer, avisa e reabilita", async () => {
    const raiz = preparar();
    const limpar = montarDialogoAlteracoes(raiz, {
      alteracoes: ALTERACOES,
      aoDesfazer: async () => ({ ok: false, falha: "mudou" }),
    });

    (raiz.querySelector(".karu-alteracoes-desfazer") as HTMLButtonElement).click();
    await flush();

    expect(raiz.textContent).toContain(VOZ.erroEscrita.mudou.titulo);
    expect((raiz.querySelector(".karu-alteracoes-desfazer") as HTMLButtonElement).disabled).toBe(false);
    limpar();
  });

  it("sem alterações, diz na voz", () => {
    const raiz = preparar();
    const limpar = montarDialogoAlteracoes(raiz, {
      alteracoes: [],
      aoDesfazer: async () => ({ ok: true }),
    });
    expect(raiz.textContent).toContain(VOZ.historicoVazio);
    limpar();
  });

  it("Esc fecha", () => {
    const raiz = preparar();
    const aoFechar = vi.fn();
    const limpar = montarDialogoAlteracoes(raiz, {
      alteracoes: [],
      aoDesfazer: async () => ({ ok: true }),
      aoFechar,
    });
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    expect(aoFechar).toHaveBeenCalledTimes(1);
    limpar();
  });
});

describe("auxiliares das alterações", () => {
  it("traduz o tipo e o formato da data", () => {
    expect(rotuloDoTipoAlteracao("editar")).toBe(VOZ.historicoTipoEditar);
    expect(rotuloDoTipoAlteracao("criar")).toBe(VOZ.historicoTipoCriar);
    expect(rotuloDoTipoAlteracao("marcar")).toBe(VOZ.historicoTipoMarcar);
    expect(rotuloDoTipoAlteracao("desfazer")).toBe(VOZ.historicoTipoDesfazer);
    expect(rotuloDoTipoAlteracao("qualquer")).toBe(VOZ.historicoTipoOutro);
    expect(formatarQuando("2026-11-19T12:00:00+00:00")).toContain("19/11/2026");
    expect(formatarQuando("sem data")).toBe("sem data");
  });
});
