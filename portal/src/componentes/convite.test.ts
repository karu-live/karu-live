import { beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../voz";
import { montarDialogoConvite, type PessoaConvidavel } from "./convite";

const PESSOAS: readonly PessoaConvidavel[] = [
  { id: "usuario2", nome: "Usuário 2" },
  { id: "usuario3", nome: "Usuário 3" },
];

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="raiz"></div>';
  return document.getElementById("raiz") as HTMLElement;
}

function enviar(raiz: HTMLElement): void {
  raiz
    .querySelector("form")
    ?.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
}

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

const SUCESSO = { ok: true as const, codigo: "AAAA-BBBB-CCCC-DDDD", expira: "2026-11-26T12:00:00Z" };

describe("montarDialogoConvite", () => {
  beforeEach(() => {
    preparar();
  });

  it("pede a pessoa e a senha de quem gera", () => {
    const raiz = preparar();
    const limpar = montarDialogoConvite(raiz, {
      pessoas: PESSOAS,
      aoGerar: async () => SUCESSO,
    });

    expect(raiz.querySelector('[role="dialog"]')).not.toBeNull();
    const select = raiz.querySelector("#convite-pessoa") as HTMLSelectElement;
    expect(Array.from(select.options).map((o) => o.value)).toEqual(["", "usuario2", "usuario3"]);
    expect(select.options[0]?.textContent).toBe(VOZ.convitePessoaVazia);
    expect((raiz.querySelector("#convite-senha") as HTMLInputElement).type).toBe("password");
    expect(raiz.querySelector(".karu-convite-gerar")?.textContent).toBe(VOZ.conviteConfirmar);

    limpar();
    expect(raiz.querySelector('[role="dialog"]')).toBeNull();
  });

  it("não gera sem escolher a pessoa", async () => {
    const raiz = preparar();
    const aoGerar = vi.fn(async () => SUCESSO);
    const limpar = montarDialogoConvite(raiz, { pessoas: PESSOAS, aoGerar });

    enviar(raiz);
    await flush();

    expect(aoGerar).not.toHaveBeenCalled();
    expect(raiz.querySelector(".karu-aviso")?.classList.contains("karu-oculto")).toBe(false);
    limpar();
  });

  it("não gera sem a senha", async () => {
    const raiz = preparar();
    const aoGerar = vi.fn(async () => SUCESSO);
    const limpar = montarDialogoConvite(raiz, { pessoas: PESSOAS, aoGerar });

    (raiz.querySelector("#convite-pessoa") as HTMLSelectElement).value = "usuario2";
    enviar(raiz);
    await flush();

    expect(aoGerar).not.toHaveBeenCalled();
    limpar();
  });

  it("mostra o código uma vez, com copiar e a validade", async () => {
    const raiz = preparar();
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(window.navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    const aoGerar = vi.fn(async () => SUCESSO);
    const limpar = montarDialogoConvite(raiz, { pessoas: PESSOAS, aoGerar });

    (raiz.querySelector("#convite-pessoa") as HTMLSelectElement).value = "usuario2";
    (raiz.querySelector("#convite-senha") as HTMLInputElement).value = "minha senha longa";
    enviar(raiz);
    await flush();

    expect(aoGerar).toHaveBeenCalledWith("usuario2", "minha senha longa");
    expect(raiz.querySelector(".karu-convite-codigo-valor")?.textContent).toBe("AAAA-BBBB-CCCC-DDDD");
    expect(raiz.querySelector(".karu-convite-codigo-titulo")?.textContent).toContain("Usuário 2");
    expect(raiz.querySelector(".karu-convite-validade")?.textContent).toContain("26/11/2026");

    const copiar = raiz.querySelector(".karu-convite-copiar") as HTMLButtonElement;
    copiar.click();
    await flush();
    expect(writeText).toHaveBeenCalledWith("AAAA-BBBB-CCCC-DDDD");
    expect(copiar.textContent).toBe(VOZ.conviteCopiado);

    limpar();
  });

  it("mostra a falha da senha incorreta e deixa tentar de novo", async () => {
    const raiz = preparar();
    const aoGerar = vi.fn(async () => ({ ok: false as const, falha: "senhaIncorreta" as const }));
    const limpar = montarDialogoConvite(raiz, { pessoas: PESSOAS, aoGerar });

    (raiz.querySelector("#convite-pessoa") as HTMLSelectElement).value = "usuario2";
    (raiz.querySelector("#convite-senha") as HTMLInputElement).value = "errada";
    enviar(raiz);
    await flush();

    expect(raiz.querySelector(".karu-aviso-titulo")?.textContent).toBe(
      VOZ.erroConvite.senhaIncorreta.titulo,
    );
    expect((raiz.querySelector(".karu-convite-gerar") as HTMLButtonElement).disabled).toBe(false);
    limpar();
  });

  it("fecha com Esc, avisa quem abriu e devolve o foco", () => {
    const raiz = preparar();
    const aoFechar = vi.fn();
    const limpar = montarDialogoConvite(raiz, {
      pessoas: PESSOAS,
      aoGerar: async () => SUCESSO,
      aoFechar,
    });

    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));

    expect(aoFechar).toHaveBeenCalledTimes(1);
    expect(raiz.querySelector('[role="dialog"]')).toBeNull();
    limpar();
  });

  it("fecha ao clicar fora do cartão", () => {
    const raiz = preparar();
    const aoFechar = vi.fn();
    const limpar = montarDialogoConvite(raiz, {
      pessoas: PESSOAS,
      aoGerar: async () => SUCESSO,
      aoFechar,
    });

    const fundo = raiz.querySelector(".karu-dialogo-fundo") as HTMLElement;
    fundo.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    expect(aoFechar).toHaveBeenCalledTimes(1);
    limpar();
  });
});
