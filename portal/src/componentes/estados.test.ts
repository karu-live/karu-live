import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  criarBlocoCarregando,
  criarCartaoEmBreve,
  criarCartaoErro,
  criarCartaoVazio,
  criarEsqueleto,
} from "./estados";

describe("estados do Portal", () => {
  beforeEach(() => {
    document.body.innerHTML = "";
  });

  it("o estado vazio convida a continuar e traz o mascote", () => {
    const cartao = criarCartaoVazio();
    expect(cartao.dataset["estado"]).toBe("vazio");
    expect(cartao.querySelector(".karu-estado-mascote")).not.toBeNull();
    const titulo = cartao.querySelector(".karu-estado-titulo")?.textContent ?? "";
    expect(titulo.length).toBeGreaterThan(0);
    // voz: nunca derrotista
    expect(titulo).not.toMatch(/desista|não dá|difícil demais/i);
  });

  it("o estado em breve diz que está chegando, com selo", () => {
    const cartao = criarCartaoEmBreve({ titulo: "Mapa de Conexões", texto: "Chega logo." });
    expect(cartao.dataset["estado"]).toBe("em-breve");
    expect(cartao.querySelector(".karu-selo")?.textContent).toBe("Em breve");
    expect(cartao.querySelector(".karu-estado-titulo")?.textContent).toBe("Mapa de Conexões");
    expect(cartao.querySelector(".karu-estado-texto")?.textContent).toBe("Chega logo.");
  });

  it("o estado de erro mostra o caminho e uma ação de volta", () => {
    const voltar = vi.fn();
    const cartao = criarCartaoErro({
      titulo: "Não achei essa nota",
      texto: "Talvez ela tenha mudado de lugar.",
      detalhe: "usuario1/notas/Sumiu.md",
      aoVoltar: voltar,
      rotuloVoltar: "Voltar ao início",
    });

    expect(cartao.dataset["estado"]).toBe("erro");
    expect(cartao.querySelector("code")?.textContent).toBe("usuario1/notas/Sumiu.md");
    const botao = cartao.querySelector("button") as HTMLButtonElement;
    expect(botao.textContent).toBe("Voltar ao início");
    botao.click();
    expect(voltar).toHaveBeenCalledTimes(1);
  });

  it("o bloco de carregando anuncia o estado e pode trazer esqueleto", () => {
    const bloco = criarBlocoCarregando("Buscando a nota…", { esqueleto: true });
    expect(bloco.dataset["estado"]).toBe("carregando");
    expect(bloco.getAttribute("role")).toBe("status");
    expect(bloco.getAttribute("aria-live")).toBe("polite");
    expect(bloco.querySelector(".karu-pulso")).not.toBeNull();
    expect(bloco.querySelectorAll(".karu-esqueleto-linha").length).toBe(3);
  });

  it("o esqueleto simples nasce com o número de linhas pedido", () => {
    expect(criarEsqueleto(5).querySelectorAll(".karu-esqueleto-linha")).toHaveLength(5);
    expect(criarEsqueleto(5).getAttribute("aria-label")).toContain("cofre");
  });
});
