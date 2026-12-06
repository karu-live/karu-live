import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { VOZ } from "../voz";
import { criarAbasApoioPadrao } from "./abas-apoio";
import { montarPainelApoio } from "./painel-apoio";

it("preserva os oito atalhos na ordem, cada tecla antes da sua explicação", () => {
  const raiz = document.createElement("div");
  document.body.append(raiz);
  const painel = montarPainelApoio(raiz, {
    abas: criarAbasApoioPadrao({ obterRecentes: () => [], aoAbrirNota: () => undefined }),
  });
  try {
    painel.abrir("atalhos");
    const lista = raiz.querySelector("dl.karu-painel-apoio-atalhos")!;
    expect(lista.children).toHaveLength(8);
    expect(lista.children).toHaveLength(VOZ.apoioAtalhos.length);
    Array.from(lista.children).forEach((linha, indice) => {
      expect(linha.className).toBe("karu-painel-apoio-atalho");
      expect(Array.from(linha.children, el => el.tagName)).toEqual(["DT", "DD"]);
      expect(linha.firstElementChild?.children).toHaveLength(1);
      expect(linha.querySelector("dt > kbd")?.textContent).toBe(VOZ.apoioAtalhos[indice]!.teclas);
      expect(linha.lastElementChild?.textContent).toBe(VOZ.apoioAtalhos[indice]!.descricao);
    });
  } finally {
    painel.destruir();
    raiz.remove();
  }
});

it("define três colunas, duas até 1200px e uma até 720px, com tecla e descrição alinhadas", () => {
  const estilo = document.createElement("style");
  const arquivo = "../estilo/painel-apoio.css";
  estilo.textContent = readFileSync(new URL(arquivo, import.meta.url), "utf8");
  document.head.append(estilo);
  try {
    const regras = Array.from(estilo.sheet!.cssRules);
    const grade = (regras: CSSRule[]) => regras.find(
      (r): r is CSSStyleRule => "selectorText" in r && r.selectorText === ".karu-painel-apoio-atalhos",
    )!.style;
    expect(grade(regras).getPropertyValue("display")).toBe("grid");
    expect(grade(regras).getPropertyValue("grid-template-columns")).toBe("repeat(3, minmax(0px, 1fr))");
    const medias = regras.filter((r): r is CSSMediaRule => "conditionText" in r);
    const responsivas = medias.filter(r => Array.from(r.cssRules).some(
      s => "selectorText" in s && s.selectorText === ".karu-painel-apoio-atalhos",
    ));
    expect(responsivas.map(r => [r.conditionText, grade(Array.from(r.cssRules)).getPropertyValue("grid-template-columns")])).toEqual([
      ["(max-width: 1200px)", "repeat(2, minmax(0px, 1fr))"],
      ["(max-width: 720px)", "minmax(0px, 1fr)"],
    ]);
    const linha = regras.find((r): r is CSSStyleRule => "selectorText" in r && r.selectorText === ".karu-painel-apoio-atalho")!.style;
    expect(linha.getPropertyValue("display")).toBe("grid");
    expect(linha.getPropertyValue("grid-template-columns")).toBe("minmax(0px, 9rem) minmax(0px, 1fr)");
    expect(linha.getPropertyValue("align-items")).toBe("baseline");
  } finally {
    estilo.remove();
  }
});
