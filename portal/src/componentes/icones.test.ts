import { describe, expect, it, vi } from "vitest";
import { criarBotaoIcone, criarIcone, type NomeIcone } from "./icones";

const TODOS: NomeIcone[] = [
  "busca",
  "atualizar",
  "chevron-esquerda",
  "chevron-direita",
  "seta-esquerda",
  "seta-direita",
  "sol",
  "lua",
  "conversas",
  "enviar",
  "aviao",
  "pasta",
  "nota",
  "pessoa",
  "sair",
  "convite",
  "fechar",
];

describe("ícones", () => {
  it("todo ícone é um SVG acessível, sem texto e sem HTML injetado", () => {
    for (const nome of TODOS) {
      const svg = criarIcone(nome);
      expect(svg.tagName.toLowerCase()).toBe("svg");
      expect(svg.getAttribute("viewBox")).toBe("0 0 24 24");
      expect(svg.getAttribute("aria-hidden")).toBe("true");
      expect(svg.getAttribute("focusable")).toBe("false");
      expect(svg.getAttribute("class")).toBe("karu-icone");
      expect(svg.getAttribute("stroke")).toBe("currentColor");
      expect(svg.childElementCount).toBeGreaterThan(0);
      expect(svg.textContent).toBe("");
    }
  });

  it("o botão de ícone tem rótulo acessível e dispara o clique", () => {
    const clique = vi.fn();
    const botao = criarBotaoIcone("lua", "Usar o tema escuro", { aoClicar: clique });

    expect(botao.type).toBe("button");
    expect(botao.title).toBe("Usar o tema escuro");
    expect(botao.getAttribute("aria-label")).toBe("Usar o tema escuro");
    expect(botao.querySelector("svg")).not.toBeNull();

    botao.click();
    expect(clique).toHaveBeenCalledTimes(1);
  });

  it("aceita classe extra sem perder a classe base", () => {
    const botao = criarBotaoIcone("chevron-direita", "Mostrar", { classe: "karu-botao-expandir" });
    expect(botao.classList.contains("karu-icone-botao")).toBe(true);
    expect(botao.classList.contains("karu-botao-expandir")).toBe(true);
  });
});
