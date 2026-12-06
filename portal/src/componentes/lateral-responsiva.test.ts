import { afterEach, describe, expect, it, vi } from "vitest";
import { montarLateralResponsiva } from "./lateral-responsiva";

const larguraInicial = window.innerWidth;
function definirLargura(valor: number): void {
  Object.defineProperty(window, "innerWidth", { value: valor, configurable: true, writable: true });
}
const limpezas: (() => void)[] = [];
afterEach(() => {
  for (const limpar of limpezas.splice(0)) limpar();
  vi.restoreAllMocks();
  definirLargura(larguraInicial);
  localStorage.clear();
});

function montar(largura: number) {
  definirLargura(largura);
  const layout = document.createElement("div");
  const lateral = document.createElement("aside");
  const expandir = document.createElement("button");
  expandir.className = "karu-botao-expandir";
  layout.append(lateral, expandir);
  document.body.replaceChildren(layout);
  const controle = montarLateralResponsiva(layout, lateral, window);
  limpezas.push(controle.destruir);
  return { layout, lateral, expandir, controle };
}

describe("lateral do workspace", () => {
  it("arrasta a borda sem escalar fontes, guarda a largura e a restaura", () => {
    const { layout, lateral, controle } = montar(1365);
    const puxador = layout.querySelector(".karu-lateral-puxador") as HTMLButtonElement;
    puxador.dispatchEvent(new MouseEvent("mousedown", { button: 0, clientX: 310 }));
    window.dispatchEvent(new MouseEvent("mousemove", { clientX: 450 }));
    expect(layout.style.getPropertyValue("--karu-largura-barra-lateral")).toBe("450px");
    expect(puxador.getAttribute("aria-valuenow")).toBe("450");
    expect(lateral.style.fontSize).toBe("");
    window.dispatchEvent(new MouseEvent("mouseup"));
    expect(localStorage.getItem("karu-sidebar-width")).toBe("450");
    controle.destruir();
    const restaurado = montar(1365);
    expect(restaurado.layout.style.getPropertyValue("--karu-largura-barra-lateral")).toBe("450px");
  });

  it("limita a largura para a leitura, mantém a preferência no celular e oferece teclado/reset", () => {
    const { layout, controle } = montar(1365);
    const puxador = layout.querySelector(".karu-lateral-puxador") as HTMLButtonElement;
    puxador.dispatchEvent(new KeyboardEvent("keydown", { key: "End" }));
    expect(layout.style.getPropertyValue("--karu-largura-barra-lateral")).toBe("600px");
    definirLargura(800); window.dispatchEvent(new Event("resize"));
    expect(layout.style.getPropertyValue("--karu-largura-barra-lateral")).toBe("480px");
    definirLargura(390); window.dispatchEvent(new Event("resize")); expect(puxador.hidden).toBe(true);
    definirLargura(1365); window.dispatchEvent(new Event("resize"));
    expect(layout.style.getPropertyValue("--karu-largura-barra-lateral")).toBe("600px");
    controle.recolher(); expect(puxador.hidden).toBe(true); controle.expandir(); expect(puxador.hidden).toBe(false);
    puxador.dispatchEvent(new KeyboardEvent("keydown", { key: "Home" }));
    expect(layout.style.getPropertyValue("--karu-largura-barra-lateral")).toBe("220px");
    puxador.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight" }));
    expect(layout.style.getPropertyValue("--karu-largura-barra-lateral")).toBe("236px");
    puxador.dispatchEvent(new MouseEvent("dblclick"));
    expect(layout.style.getPropertyValue("--karu-largura-barra-lateral")).toBe("310px");
  });

  it("remove os eventos de arrasto ao desmontar e ignora preferência inválida", () => {
    localStorage.setItem("karu-sidebar-width", "NaN");
    const { layout, controle } = montar(1365);
    expect(layout.style.getPropertyValue("--karu-largura-barra-lateral")).toBe("310px");
    layout.querySelector(".karu-lateral-puxador")!.dispatchEvent(new MouseEvent("mousedown", { clientX: 310 }));
    controle.destruir(); window.dispatchEvent(new MouseEvent("mousemove", { clientX: 500 }));
    expect(layout.style.getPropertyValue("--karu-largura-barra-lateral")).toBe("");
    expect(layout.querySelector(".karu-lateral-puxador")).toBeNull();
    expect(layout.classList.contains("karu-layout--redimensionando")).toBe(false);
  });
  it("no celular começa recolhida, abre sobre a leitura e fecha ao escolher nota", () => {
    const { layout, controle } = montar(390);
    expect(layout.classList.contains("karu-layout--lateral-recolhida")).toBe(true);
    controle.expandir();
    expect(layout.classList.contains("karu-layout--lateral-recolhida")).toBe(false);
    controle.aposNavegar();
    expect(layout.classList.contains("karu-layout--lateral-recolhida")).toBe(true);
  });

  it("fecha pelo fundo ou Esc e devolve o foco ao controle de abrir", () => {
    const { layout, expandir, controle } = montar(390);
    controle.expandir();
    layout.querySelector<HTMLButtonElement>(".karu-fundo-lateral")!.click();
    expect(layout.classList.contains("karu-layout--lateral-recolhida")).toBe(true);
    controle.expandir();
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    expect(layout.classList.contains("karu-layout--lateral-recolhida")).toBe(true);
    expect(document.activeElement).toBe(expandir);
  });

  it("guarda a preferência do computador e preserva-a ao passar pelo celular", () => {
    const { layout, controle } = montar(1365);
    expect(layout.classList.contains("karu-layout--lateral-recolhida")).toBe(false);
    controle.recolher();
    expect(localStorage.getItem("karu-sidebar-collapsed")).toBe("true");
    definirLargura(390);
    window.dispatchEvent(new Event("resize"));
    controle.expandir();
    controle.aposNavegar();
    definirLargura(1365);
    window.dispatchEvent(new Event("resize"));
    expect(layout.classList.contains("karu-layout--lateral-recolhida")).toBe(true);
    controle.expandir();
    controle.aposNavegar();
    expect(layout.classList.contains("karu-layout--lateral-recolhida")).toBe(false);
  });

  it("restaura a preferência e remove listeners ao desmontar", () => {
    localStorage.setItem("karu-sidebar-collapsed", "true");
    const { layout, controle } = montar(1365);
    expect(layout.classList.contains("karu-layout--lateral-recolhida")).toBe(true);
    controle.destruir();
    expect(layout.querySelector(".karu-fundo-lateral")).toBeNull();
    definirLargura(390);
    window.dispatchEvent(new Event("resize"));
    expect(layout.classList.contains("karu-layout--lateral-recolhida")).toBe(true);
  });

  it("continua funcionando quando o armazenamento local é recusado", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("Sem acesso"); });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("Sem acesso"); });
    const { layout, controle } = montar(1365);
    controle.recolher();
    controle.expandir();
    expect(layout.classList.contains("karu-layout--lateral-recolhida")).toBe(false);
  });
});
