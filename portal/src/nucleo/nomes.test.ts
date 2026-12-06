import { describe, expect, it } from "vitest";
import { criarIndiceNotasCofre } from "./indice-cofre";

const indice = (notas: { caminho: string; titulo: string }[]) => criarIndiceNotasCofre({
  ambientes: [{ nome: "usuario1", estado: "pessoa", pessoa: null, pastas: [], notas }],
});

describe("nomes portáveis e notas existentes", () => {
  it("acha o nome ASCII e o título bonito NFC/NFD, com âncora e sem duplicar", () => {
    const caminho = "usuario1/notas/cafe-da-manha.md";
    const i = indice([{ caminho, titulo: "Café da Manhã" }]);
    for (const alvo of ["cafe-da-manha", "Café da Manhã", "Café da Manhã".normalize("NFD"), "cafe-da-manha#Tarefas"]) {
      expect(i.resolverWikilink(alvo)).toEqual({ existe: true, caminho });
    }
    expect(i.listarCaminhos()).toEqual([caminho]);
  });

  it("preserva nomes literais com # antes de interpretar uma âncora", () => {
    const i = indice([
      { caminho: "usuario1/notas/Plano.md", titulo: "Plano" },
      { caminho: "usuario1/notas/Plano #1.md", titulo: "Plano #1" },
    ]);
    expect(i.resolverWikilink("Plano #1").caminho).toBe("usuario1/notas/Plano #1.md");
    expect(i.resolverWikilink("Plano#seção").caminho).toBe("usuario1/notas/Plano.md");
  });

  it("não escolhe silenciosamente entre arquivos de título ou caixa iguais", () => {
    const maiusculo = "usuario1/notas/Café.md";
    const minusculo = "usuario1/notas/café.md";
    const i = indice([{ caminho: maiusculo, titulo: "Ideia" }, { caminho: minusculo, titulo: "Ideia" }]);
    expect(i.caminhoReal(maiusculo.normalize("NFD"))).toBe(maiusculo);
    expect(i.caminhoReal(minusculo.normalize("NFD"))).toBe(minusculo);
    expect(i.resolverWikilink("Ideia").existe).toBe(false);
    expect(i.resolverWikilink("usuario1/notas/Café").caminho).toBe(maiusculo);
  });

  it("se NFC e NFD já são dois arquivos distintos, preserva cada nome exato", () => {
    const nfc = "usuario1/notas/Café.md", nfd = nfc.normalize("NFD");
    const i = indice([{ caminho: nfc, titulo: "Primeira" }, { caminho: nfd, titulo: "Segunda" }]);
    expect(i.caminhoReal(nfc)).toBe(nfc); expect(i.caminhoReal(nfd)).toBe(nfd);
  });
});
