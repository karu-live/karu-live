import { describe, expect, it } from "vitest";
import { criarRodapeNota } from "./rodape-nota";
import { VOZ } from "../voz";

describe("rodapé da leitura", () => {
  it("preserva autoria e caminho em informações recolhidas, depois da assinatura", () => {
    const rodape = criarRodapeNota({
      caminho: "usuario1/notas/Exemplo.md",
      frontmatter: { tipo: "nota", ambiente: "usuario1", autor: "ia", criado: null, origem: null },
      corpo: "Texto humano.",
    });
    const detalhes = rodape.querySelector("details")!;
    expect(detalhes.open).toBe(false);
    expect(detalhes.querySelector("summary")?.textContent).toBe(VOZ.notaInformacoes);
    expect(detalhes.querySelector('[data-campo="autor"] dd')?.textContent).toBe("ia");
    expect(detalhes.querySelector('[data-campo="ambiente"] dd')?.textContent).toBe("usuario1");
    expect(detalhes.querySelector("code")?.textContent).toBe("usuario1/notas/Exemplo.md");
    expect(rodape.firstElementChild?.className).toBe("karu-nota-assinatura");
    expect(rodape.querySelector(".karu-nota-assinatura")?.textContent).toBe(VOZ.notaRodape);
    expect(rodape.querySelector("img")?.getAttribute("src")).toBe("/marca/simbolo.png");
  });

  it("trata campos nulos e texto parecido com HTML sem criar elementos", () => {
    const rodape = criarRodapeNota({
      caminho: 'usuario1/notas/<script>exemplo</script>.md',
      frontmatter: { tipo: null, ambiente: null, autor: '<img src=x onerror=alert(1)>', criado: null, origem: null },
      corpo: "",
    });
    expect(rodape.querySelector('[data-campo="ambiente"] dd')?.textContent).toBe("—");
    expect(rodape.querySelector('[data-campo="autor"] dd')?.textContent).toContain("<img");
    expect(rodape.querySelector("script, [onerror]")).toBeNull();
    expect(rodape.querySelectorAll("img")).toHaveLength(1);
  });
});
