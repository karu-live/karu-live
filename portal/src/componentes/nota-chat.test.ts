import { afterEach, describe, expect, it, vi } from "vitest";
import { montarNotaChat, type OpcoesNotaChat } from "./nota-chat";
import { VOZ } from "../voz";
const flush = () => new Promise(resolve => setTimeout(resolve, 0));
function montar(parcial: Partial<OpcoesNotaChat> = {}) {
  const injetar = vi.fn(async () => "nova-id");
  const aoAbrir = vi.fn(); const aoErro = vi.fn();
  const limpar = montarNotaChat({ titulo: "Estudo <img src=x>", injetar, aoAbrir, aoErro, ...parcial });
  return { injetar, aoAbrir, aoErro, limpar };
}
function escolher(valor: string) {
  const radio = document.querySelector<HTMLInputElement>(`input[value='${valor}']`)!;
  radio.checked = true; radio.dispatchEvent(new Event("change"));
}
const confirmar = () => document.querySelector<HTMLButtonElement>("#btn-confirm-inject-modal")!;
afterEach(() => document.body.replaceChildren());
describe("injeção da nota, paridade da v1", () => {
  it("abre compact e nova por padrão, escapa título, injeta e abre sem mandar pergunta", async () => {
    const { injetar, aoAbrir } = montar();
    expect(document.querySelector(".karu-inject-title")?.textContent).toBe(VOZ.notaChatTitulo);
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector("input[value='atual']")).toBeNull();
    expect(document.querySelector<HTMLInputElement>("input[value='compact_generoso']")?.checked).toBe(true);
    confirmar().click();
    expect(confirmar().disabled).toBe(true);
    expect(confirmar().textContent).toBe(VOZ.notaChatDestilando);
    confirmar().click(); await flush();
    expect(injetar).toHaveBeenCalledExactlyOnceWith("compact_generoso", null);
    expect(aoAbrir).toHaveBeenCalledWith("nova-id", "Estudo <img src=x>", "compact_generoso");
    expect(document.getElementById("karu-inject-modal")).toBeNull();
  });
  it("prefere conversa atual e permite trocar modo e destino", async () => {
    const { injetar } = montar({ atual: { id: "atual-id", titulo: "Conversa atual" } });
    expect(document.querySelector<HTMLInputElement>("input[value='atual']")?.checked).toBe(true);
    escolher("completo");
    expect(document.querySelector("#card-opt-mode-full")?.classList.contains("selected")).toBe(true);
    expect(document.querySelector("#card-opt-mode-compact")?.classList.contains("selected")).toBe(false);
    confirmar().click(); await flush();
    expect(injetar).toHaveBeenCalledWith("completo", "atual-id");
    const segunda = montar({ atual: { id: "atual-id", titulo: "Conversa atual" } });
    escolher("nova"); confirmar().click(); await flush();
    expect(segunda.injetar).toHaveBeenCalledWith("compact_generoso", null);
  });
  it("mantém modal e escolhas após erro, reabilita e permite tentar novamente", async () => {
    const injetar = vi.fn().mockRejectedValueOnce(new Error("HTTP 503")).mockResolvedValue("id");
    const { aoErro } = montar({ injetar });
    escolher("completo"); confirmar().click(); await flush();
    expect(aoErro).toHaveBeenCalledWith("Erro ao injetar contexto da nota: HTTP 503");
    expect(confirmar().disabled).toBe(false);
    expect(confirmar().textContent).toBe(VOZ.notaChatConfirmar);
    confirmar().click(); await flush();
    expect(injetar).toHaveBeenLastCalledWith("completo", null);
  });
  it.each(["#btn-close-inject-modal", "#btn-cancel-inject-modal", ".karu-inject-modal-overlay"])("fecha por %s", seletor => {
    const { injetar } = montar(); document.querySelector<HTMLElement>(seletor)!.click();
    expect(document.getElementById("karu-inject-modal")).toBeNull(); expect(injetar).not.toHaveBeenCalled();
  });
  it("limpeza durante envio impede abrir chat tardio", async () => {
    let resolver!: (id: string) => void;
    const { limpar, aoAbrir } = montar({ injetar: () => new Promise(resolve => { resolver = resolve; }) });
    confirmar().click(); limpar(); resolver("id"); await flush(); expect(aoAbrir).not.toHaveBeenCalled();
  });
});
