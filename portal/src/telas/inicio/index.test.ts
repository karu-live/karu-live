import { describe, expect, it } from "vitest";
import { criarEstado } from "../../nucleo/estado";
import type { ContextoTela } from "../../nucleo/roteador";
import { montarTelaInicio } from "./index";

describe("montarTelaInicio", () => {
  it("usa o nome da pessoa logada na saudação e atualiza quando a sessão muda", () => {
    document.body.innerHTML = '<div id="leitura"></div>';
    const raiz = document.getElementById("leitura") as HTMLElement;
    const estado = criarEstado({
      pessoa: { id: "usuario1", nome: "Usuário 1", ambiente: "usuario1" },
    });
    const contexto: ContextoTela = {
      caminho: "/inicio",
      estado,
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
      navegar: () => undefined,
    };

    const limpar = montarTelaInicio(raiz, contexto);
    expect(raiz.querySelector(".karu-boas-vindas-titulo")?.textContent).toBe("Olá, Usuário 1! 🦜");

    estado.atualizar({ pessoa: { id: "usuario2", nome: "Usuário 2", ambiente: "usuario2" } });
    expect(raiz.querySelector(".karu-boas-vindas-titulo")?.textContent).toBe("Olá, Usuário 2! 🦜");

    estado.atualizar({ pessoa: null });
    expect(raiz.querySelector(".karu-boas-vindas-titulo")?.textContent).toBe("Olá, Karu! 🦜");

    if (limpar) limpar();
  });
});
