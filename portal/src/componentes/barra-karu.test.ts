import { beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../voz";
import { montarBarraKaru } from "./barra-karu";

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="raiz"></div>';
  return document.getElementById("raiz") as HTMLElement;
}

describe("montarBarraKaru", () => {
  beforeEach(() => {
    preparar();
  });

  it("sem a conversa ligada, fica em breve e desabilitada", () => {
    const raiz = preparar();
    montarBarraKaru(raiz);

    expect(raiz.querySelector(".karu-barra-karu")?.getAttribute("data-estado")).toBe("em-breve");
    expect((raiz.querySelector(".karu-barra-karu-campo") as HTMLInputElement).disabled).toBe(true);
  });

  it("com a conversa, manda a mensagem e mostra Parar", () => {
    const raiz = preparar();
    const aoEnviar = vi.fn();
    const aoParar = vi.fn();
    const controle = montarBarraKaru(raiz, { aoEnviar, aoParar });

    const campo = raiz.querySelector(".karu-barra-karu-campo") as HTMLInputElement;
    expect(campo.disabled).toBe(false);
    // Lista 1, item 6: como na v1, o campo não tem o ícone de nuvem com reticências.
    expect(raiz.querySelector(".karu-barra-karu-icone")).toBeNull();
    expect(campo.placeholder).toBe(VOZ.barraKaruPlaceholder);
    campo.value = "Oi, Karu";
    (raiz.querySelector(".karu-barra-karu-enviar") as HTMLButtonElement).click();
    expect(aoEnviar).toHaveBeenCalledWith("Oi, Karu");
    expect(campo.value).toBe("");

    const parar = raiz.querySelector(".karu-barra-karu-parar") as HTMLButtonElement;
    expect(parar.classList.contains("karu-oculto")).toBe(true);
    controle.definirPensando(true);
    expect(parar.classList.contains("karu-oculto")).toBe(false);
    expect(raiz.querySelector(".karu-barra-karu-pensando")?.textContent).toBe(VOZ.barraKaruPensando);
    parar.click();
    expect(aoParar).toHaveBeenCalledTimes(1);
  });

  it("Shift+Enter e composição não enviam; Enter envia o texto com várias linhas", () => {
    const raiz = preparar(); const aoEnviar = vi.fn();
    montarBarraKaru(raiz, { aoEnviar });
    const campo = raiz.querySelector("textarea")!;
    campo.value = "Linha um\nLinha dois";
    campo.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", shiftKey: true }));
    campo.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", isComposing: true }));
    expect(aoEnviar).not.toHaveBeenCalled();
    campo.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
    expect(aoEnviar).toHaveBeenCalledExactlyOnceWith("Linha um\nLinha dois");
  });

  it("durante a resposta conserva a próxima pergunta e só permite parar uma vez", () => {
    const raiz = preparar(); const aoEnviar = vi.fn(); const aoParar = vi.fn(); const aoMudarRascunho = vi.fn();
    const controle = montarBarraKaru(raiz, { aoEnviar, aoParar, aoMudarRascunho });
    controle.definirPensando(true); controle.definirRascunho("Próxima pergunta");
    const campo = raiz.querySelector("textarea")!;
    campo.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
    expect(aoEnviar).not.toHaveBeenCalled(); expect(campo.value).toBe("Próxima pergunta");
    expect(aoMudarRascunho).not.toHaveBeenCalled();
    const parar = raiz.querySelector(".karu-barra-karu-parar") as HTMLButtonElement;
    parar.click(); parar.click(); expect(aoParar).toHaveBeenCalledOnce();
    controle.definirPensando(false); campo.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
    expect(aoEnviar).toHaveBeenCalledExactlyOnceWith("Próxima pergunta");
  });

  it("mostra botão redondo ? ao lado do enviar quando aoAlternarApoio está ligado", () => {
    const raiz = preparar();
    const aoAlternarApoio = vi.fn();
    const controle = montarBarraKaru(raiz, { aoEnviar: vi.fn(), aoAlternarApoio });
    const botao = raiz.querySelector<HTMLButtonElement>(".karu-barra-karu-apoio")!;
    expect(botao).not.toBeNull();
    expect(botao.textContent).toBe("?");
    expect(botao.getAttribute("aria-label")).toBe(VOZ.apoioAbrir);
    expect(botao.getAttribute("aria-expanded")).toBe("false");
    botao.click();
    expect(aoAlternarApoio).toHaveBeenCalledOnce();
    controle.definirApoioAberto?.(true);
    expect(botao.getAttribute("aria-expanded")).toBe("true");
  });
});
