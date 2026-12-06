import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mostrarAvisoAcao } from "./aviso-acao";

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="raiz"></div>';
  return document.getElementById("raiz") as HTMLElement;
}

describe("mostrarAvisoAcao", () => {
  it("toast empilha embaixo, mostra erro literal e limpa animações e grupo", () => {
    const raiz = preparar();
    const limpar = mostrarAvisoAcao(raiz, { texto: "<b>Erro</b>", aparencia: "toast", tipo: "erro" });
    mostrarAvisoAcao(raiz, { texto: "Salvo", aparencia: "toast", tipo: "sucesso" });
    expect(raiz.querySelectorAll(".karu-toast-container")).toHaveLength(1);
    expect(raiz.querySelectorAll(".karu-toast")).toHaveLength(2);
    expect(raiz.querySelector('[role="alert"]')?.textContent).toBe("<b>Erro</b>");
    expect(raiz.querySelector("b")).toBeNull();
    vi.advanceTimersByTime(10); expect(raiz.querySelectorAll(".karu-toast.show")).toHaveLength(2);
    limpar(); limpar(); vi.advanceTimersByTime(2990);
    expect(raiz.querySelector(".karu-toast.show")).toBeNull();
    vi.advanceTimersByTime(300); expect(raiz.querySelector(".karu-toast-container")).toBeNull();
    expect(vi.getTimerCount()).toBe(0);
  });
  beforeEach(() => {
    vi.useFakeTimers();
    preparar();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("mostra o texto e some sozinho", () => {
    const raiz = preparar();
    mostrarAvisoAcao(raiz, { texto: "Tarefa marcada.", duracaoMs: 1000 });
    expect(raiz.querySelector(".karu-aviso-acao-texto")?.textContent).toBe("Tarefa marcada.");

    vi.advanceTimersByTime(1001);
    expect(raiz.querySelector(".karu-aviso-acao")).toBeNull();
  });

  it("com ação, o clique dispara e encerra", () => {
    const raiz = preparar();
    const aoAcao = vi.fn();
    mostrarAvisoAcao(raiz, { texto: "Tarefa marcada.", acao: "Desfazer", aoAcao });

    const botao = raiz.querySelector(".karu-aviso-acao-botao") as HTMLButtonElement;
    expect(botao.textContent).toBe("Desfazer");
    botao.click();

    expect(aoAcao).toHaveBeenCalledTimes(1);
    expect(raiz.querySelector(".karu-aviso-acao")).toBeNull();
  });

  it("a limpeza devolvida encerra o aviso", () => {
    const raiz = preparar();
    const encerrar = mostrarAvisoAcao(raiz, { texto: "oi" });
    encerrar();
    expect(raiz.querySelector(".karu-aviso-acao")).toBeNull();
  });
});
