import { beforeEach, describe, expect, it, vi } from "vitest";
import { criarClienteHttpDesconectado } from "./cliente-http";
import { criarEstado } from "./estado";
import { criarRoteadorHash, normalizarCaminhoHash } from "./roteador";
import { montarTelaInicio } from "../telas/inicio";
import { montarTelaNaoEncontrada } from "../telas/nao-encontrada";

describe("normalizarCaminhoHash", () => {
  it("converte hash vazio ou raiz para a rota padrão", () => {
    expect(normalizarCaminhoHash("")).toBe("/inicio");
    expect(normalizarCaminhoHash("#")).toBe("/inicio");
    expect(normalizarCaminhoHash("#/")).toBe("/inicio");
    expect(normalizarCaminhoHash("#/inicio/")).toBe("/inicio");
  });
});

describe("criarRoteadorHash", () => {
  beforeEach(() => {
    window.location.hash = "";
    document.body.innerHTML = '<div id="raiz"></div>';
  });

  it("monta a tela inicial e troca para outra rota registrada", () => {
    const raiz = document.getElementById("raiz") as HTMLElement;
    const estado = criarEstado();
    const limpezaInicio = vi.fn();

    const roteador = criarRoteadorHash({
      alvo: raiz,
      estado,
      http: criarClienteHttpDesconectado(),
      rotas: [
        {
          caminho: "/inicio",
          titulo: "Início",
          montar: (el, ctx) => {
            const ret = montarTelaInicio(el, ctx);
            return () => {
              if (typeof ret === "function") ret();
              limpezaInicio();
            };
          },
        },
        {
          caminho: "/notas",
          titulo: "Notas",
          montar: (el) => {
            const h1 = document.createElement("h1");
            h1.textContent = "Notas";
            el.append(h1);
          },
        },
      ],
      naoEncontrada: montarTelaNaoEncontrada,
    });

    roteador.iniciar();
    expect(raiz.querySelector('[data-tela="inicio"]')).not.toBeNull();
    expect(estado.obter().rotaAtual).toBe("/inicio");

    roteador.navegar("/notas");
    window.dispatchEvent(new HashChangeEvent("hashchange"));

    expect(limpezaInicio).toHaveBeenCalledTimes(1);
    expect(raiz.querySelector("h1")?.textContent).toBe("Notas");
    expect(estado.obter().rotaAtual).toBe("/notas");
    expect(document.title).toBe("Notas · Karu");

    roteador.destruir();
  });

  it("direciona rota desconhecida para a tela de não encontrada", () => {
    const raiz = document.getElementById("raiz") as HTMLElement;
    const estado = criarEstado();

    window.location.hash = "#/nao-existe-aqui";

    const roteador = criarRoteadorHash({
      alvo: raiz,
      estado,
      http: criarClienteHttpDesconectado(),
      rotas: [
        {
          caminho: "/inicio",
          titulo: "Início",
          montar: montarTelaInicio,
        },
      ],
      naoEncontrada: montarTelaNaoEncontrada,
    });

    roteador.iniciar();

    const tela = raiz.querySelector('[data-tela="nao-encontrada"]');
    expect(tela).not.toBeNull();
    expect(tela?.textContent).toContain("Não achei essa página");
    expect(estado.obter().rotaAtual).toBe("/nao-existe-aqui");
    expect(document.title).toBe("Não encontrada · Karu");

    roteador.destruir();
  });
});
