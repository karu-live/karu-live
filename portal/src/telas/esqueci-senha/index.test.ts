import { beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../../voz";
import { montarTelaEsqueciSenha } from "./index";

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="app"></div>';
  return document.getElementById("app") as HTMLElement;
}

describe("montarTelaEsqueciSenha", () => {
  beforeEach(() => {
    preparar();
  });

  it("explica os dois caminhos sem pedir nada", () => {
    const raiz = preparar();
    const limpar = montarTelaEsqueciSenha(raiz, {});

    // Não pede identificador, senha nem convite: só explica.
    expect(raiz.querySelectorAll("input")).toHaveLength(0);
    expect((raiz.querySelector(".karu-acesso") as HTMLElement).dataset["tela"]).toBe(
      "esqueci-senha",
    );

    const opcoes = raiz.querySelectorAll(".karu-esqueci-opcao");
    expect(opcoes).toHaveLength(2);
    expect(opcoes[0]?.textContent).toContain(VOZ.esqueciSenhaCofreTitulo);
    expect(opcoes[1]?.textContent).toContain(VOZ.esqueciSenhaTerminalTitulo);
    expect(raiz.querySelector(".karu-esqueci-comando")?.textContent).toBe(VOZ.esqueciSenhaComando);

    limpar();
    expect(raiz.textContent).toBe("");
  });

  it("o rodapé volta para a entrada", () => {
    const raiz = preparar();
    const aoVoltar = vi.fn();
    montarTelaEsqueciSenha(raiz, { aoVoltar });

    const link = raiz.querySelector(".karu-acesso-link") as HTMLButtonElement;
    expect(link.textContent).toBe(VOZ.esqueciSenhaVoltar);
    link.click();
    expect(aoVoltar).toHaveBeenCalledTimes(1);
  });
});
