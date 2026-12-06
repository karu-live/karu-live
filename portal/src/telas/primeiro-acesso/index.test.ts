import { beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../../voz";
import { montarTelaPrimeiroAcesso } from "./index";

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="app"></div>';
  return document.getElementById("app") as HTMLElement;
}

function enviar(raiz: HTMLElement): void {
  raiz
    .querySelector("form")
    ?.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
}

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

function preencher(
  raiz: HTMLElement,
  valores: { pessoa?: string; convite?: string; senha?: string; confirmar?: string },
): void {
  if (valores.pessoa !== undefined) {
    (raiz.querySelector("#primeiro-pessoa") as HTMLInputElement).value = valores.pessoa;
  }
  if (valores.convite !== undefined) {
    (raiz.querySelector("#primeiro-convite") as HTMLInputElement).value = valores.convite;
  }
  if (valores.senha !== undefined) {
    (raiz.querySelector("#primeiro-senha") as HTMLInputElement).value = valores.senha;
  }
  if (valores.confirmar !== undefined) {
    (raiz.querySelector("#primeiro-confirmar") as HTMLInputElement).value = valores.confirmar;
  }
}

describe("montarTelaPrimeiroAcesso", () => {
  beforeEach(() => {
    preparar();
  });

  it("pede o código do convite e a nova senha, com confirmação", () => {
    const raiz = preparar();
    const limpar = montarTelaPrimeiroAcesso(raiz, {});

    expect(raiz.querySelector("#primeiro-convite")).not.toBeNull();
    expect((raiz.querySelector("#primeiro-senha") as HTMLInputElement).type).toBe("password");
    expect(raiz.querySelector("#primeiro-confirmar")).not.toBeNull();
    expect(raiz.querySelector(".karu-acesso-titulo")?.textContent).toBe(VOZ.primeiroAcessoTitulo);

    limpar();
  });

  it("não deixa passar senha curta", async () => {
    const raiz = preparar();
    const aoEnviar = vi.fn(async () => undefined);
    montarTelaPrimeiroAcesso(raiz, { aoEnviar });

    preencher(raiz, { pessoa: "usuario1", convite: "ABCD", senha: "curta", confirmar: "curta" });
    enviar(raiz);
    await flush();

    expect(aoEnviar).not.toHaveBeenCalled();
    expect(raiz.querySelector(".karu-aviso-titulo")?.textContent).toBe(
      VOZ.erroPrimeiroAcesso.senhaCurta.titulo,
    );
  });

  it("não deixa passar senhas diferentes", async () => {
    const raiz = preparar();
    const aoEnviar = vi.fn(async () => undefined);
    montarTelaPrimeiroAcesso(raiz, { aoEnviar });

    preencher(raiz, {
      pessoa: "usuario1",
      convite: "ABCD",
      senha: "uma senha bem longa",
      confirmar: "outra senha bem longa",
    });
    enviar(raiz);
    await flush();

    expect(aoEnviar).not.toHaveBeenCalled();
    expect(raiz.querySelector(".karu-aviso-titulo")?.textContent).toBe(
      VOZ.erroPrimeiroAcesso.senhasDiferentes.titulo,
    );
  });

  it("envia pessoa, convite, senha e lembrar quando tudo confere", async () => {
    const raiz = preparar();
    const aoEnviar = vi.fn(async () => undefined);
    montarTelaPrimeiroAcesso(raiz, { aoEnviar });

    preencher(raiz, {
      pessoa: "usuario1",
      convite: "K7QP2M9X4A",
      senha: "uma senha bem longa",
      confirmar: "uma senha bem longa",
    });
    (raiz.querySelector("#primeiro-lembrar") as HTMLInputElement).checked = true;
    enviar(raiz);
    await flush();

    expect(aoEnviar).toHaveBeenCalledWith({
      pessoa: "usuario1",
      convite: "K7QP2M9X4A",
      senha: "uma senha bem longa",
      lembrar: true,
    });
  });

  it("mostra a falha do convite vinda do servidor", async () => {
    const raiz = preparar();
    montarTelaPrimeiroAcesso(raiz, { aoEnviar: async () => "convite" });

    preencher(raiz, {
      pessoa: "usuario1",
      convite: "EXPIROU",
      senha: "uma senha bem longa",
      confirmar: "uma senha bem longa",
    });
    enviar(raiz);
    await flush();

    expect(raiz.querySelector(".karu-aviso-titulo")?.textContent).toBe(
      VOZ.erroPrimeiroAcesso.convite.titulo,
    );
  });

  it("o rodapé volta para a entrada", () => {
    const raiz = preparar();
    const aoVoltarParaEntrar = vi.fn();
    montarTelaPrimeiroAcesso(raiz, { aoVoltarParaEntrar });

    const link = raiz.querySelector(".karu-acesso-link") as HTMLButtonElement;
    expect(link.textContent).toBe(VOZ.voltarAoEntrar);
    link.click();
    expect(aoVoltarParaEntrar).toHaveBeenCalledTimes(1);
  });
});
