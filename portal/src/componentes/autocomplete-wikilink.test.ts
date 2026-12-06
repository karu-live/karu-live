import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { anexarAutocompleteWikilink } from "./autocomplete-wikilink";

const NOTAS = [
  { caminho: "usuario1/projetos/Prática e ciência.md", titulo: "Prática e ciência" },
  { caminho: "usuario1/notas/Ciência aplicada.md", titulo: "Ciência aplicada" },
  { caminho: "usuario1/areas/Ciência.md", titulo: "Ciência" },
  { caminho: "usuario1/notas/MOC de ciências.md", titulo: "MOC de ciências" },
  { caminho: "usuario1/ciencia/aplicada/Referência.md", titulo: "Referência" },
  { caminho: "usuario1/notas/index.md", titulo: "Ciência geral" },
  { caminho: "usuario1/diario/Ciência de hoje.md", titulo: "Ciência de hoje" },
  { caminho: "usuario1/notas/Ciência.sync-conflict-copia.md", titulo: "Ciência (cópia)" },
  { caminho: "usuario1/notas/dados.json", titulo: "Ciência dos dados" },
];

function menu(): HTMLElement {
  return document.getElementById("karu-ac-menu")!;
}

function titulos(): (string | null)[] {
  return Array.from(menu().querySelectorAll(".karu-ac-titulo"), (item) => item.textContent);
}

function digitar(area: HTMLTextAreaElement, texto: string, cursor = texto.length): void {
  area.value = texto;
  area.setSelectionRange(cursor, cursor);
  area.dispatchEvent(new Event("input", { bubbles: true }));
}

function tecla(area: HTMLTextAreaElement, key: string): KeyboardEvent {
  const evento = new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true });
  area.dispatchEvent(evento);
  return evento;
}

describe("autocomplete de wikilink", () => {
  let area: HTMLTextAreaElement;
  let limpar: () => void;

  beforeEach(() => {
    area = document.createElement("textarea");
    document.body.replaceChildren(area);
    limpar = anexarAutocompleteWikilink(area, () => NOTAS);
    area.focus();
  });

  afterEach(() => {
    limpar();
    document.body.replaceChildren();
    vi.useRealTimers();
  });

  it("busca sem acento, prioriza prefixo, trecho e caminho e exclui páginas de índice", async () => {
    digitar(area, "ver [[CIENCIA");
    await Promise.resolve();
    expect(menu().getAttribute("role")).toBe("listbox");
    expect(titulos()).toEqual(["Ciência", "Ciência aplicada", "MOC de ciências", "Prática e ciência", "Referência"]);
    expect(menu().querySelector(".ativo .karu-ac-caminho")?.textContent).toBe("usuario1/areas/Ciência");
    digitar(area, "[[ciencia aplicada");
    await Promise.resolve();
    expect(titulos()).toEqual(["Ciência aplicada", "Referência"]);
  });

  it("mostra até oito títulos em ordem alfabética para uma consulta vazia", async () => {
    limpar();
    const notas = Array.from({ length: 10 }, (_, i) => {
      const titulo = `Nota ${9 - i}`;
      return { titulo, caminho: `usuario1/notas/${titulo}.md` };
    });
    limpar = anexarAutocompleteWikilink(area, () => notas);
    digitar(area, "[[");
    await Promise.resolve();
    expect(titulos()).toEqual(notas.slice(2).reverse().map((nota) => nota.titulo));
  });

  it.each(["Enter", "Tab"])("navega em ciclo e insere com %s entre os trechos originais", async (aceitar) => {
    const aoMudar = vi.fn();
    area.addEventListener("input", aoMudar);
    digitar(area, "Veja [[ciencia]] depois.", "Veja [[ciencia".length);
    await Promise.resolve();
    expect(tecla(area, "ArrowUp").defaultPrevented).toBe(true);
    expect(menu().querySelector(".ativo")?.textContent).toContain("Referência");
    tecla(area, "ArrowDown");
    tecla(area, "ArrowDown");
    expect(menu().querySelector(".ativo")?.textContent).toContain("Ciência aplicada");
    expect(tecla(area, aceitar).defaultPrevented).toBe(true);
    const inserido = "Veja [[usuario1/notas/Ciência aplicada|Ciência aplicada]]";
    expect(area.value).toBe(`${inserido} depois.`);
    expect(area.selectionStart).toBe(inserido.length);
    expect(area.selectionEnd).toBe(inserido.length);
    expect(aoMudar).toHaveBeenCalledTimes(2);
    expect(document.activeElement).toBe(area);
    expect(menu().style.display).toBe("none");
  });

  it("abre no clique do textarea e aceita o item pelo mousedown", async () => {
    area.value = "[[pratica";
    area.setSelectionRange(area.value.length, area.value.length);
    area.click();
    await Promise.resolve();
    menu().querySelector(".karu-ac-titulo")!.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true }));
    expect(area.value).toBe("[[usuario1/projetos/Prática e ciência|Prática e ciência]]");
    expect(menu().style.display).toBe("none");
  });

  it("fecha com Escape, sem resultados, após fechar o link, em apelido, em nova linha ou com seleção", async () => {
    const abrir = async (): Promise<void> => {
      digitar(area, "[[ciencia");
      await Promise.resolve();
      expect(menu().style.display).toBe("block");
    };
    await abrir();
    expect(tecla(area, "Escape").defaultPrevented).toBe(true);
    expect(menu().style.display).toBe("none");
    expect(tecla(area, "Tab").defaultPrevented).toBe(false);
    for (const texto of ["[[sem resultado", "[[ciencia]]", "[[ciencia|apelido", "[[ciencia\n"]) {
      await abrir();
      digitar(area, texto);
      await Promise.resolve();
      expect(menu().style.display).toBe("none");
    }
    await abrir();
    area.setSelectionRange(2, area.value.length);
    area.click();
    expect(menu().style.display).toBe("none");
    expect(area.value).toBe("[[ciencia");
  });

  it("um campo antigo não fecha o menu do campo atual e a limpeza encerra a anexação", async () => {
    vi.useFakeTimers();
    digitar(area, "[[moc");
    await Promise.resolve();
    area.blur();
    expect(menu().style.display).toBe("block");
    const outra = document.createElement("textarea");
    document.body.append(outra);
    const limparOutra = anexarAutocompleteWikilink(outra, () => NOTAS);
    outra.focus();
    digitar(outra, "[[pratica");
    await Promise.resolve();
    vi.advanceTimersByTime(150);
    expect(titulos()).toEqual(["Prática e ciência"]);
    limparOutra();
    expect(menu().style.display).toBe("none");
    digitar(outra, "[[");
    await Promise.resolve();
    expect(menu().style.display).toBe("none");
  });

  it("uma consulta em trânsito não reabre o menu depois de sair do campo", async () => {
    limpar();
    let responder!: (notas: typeof NOTAS) => void;
    limpar = anexarAutocompleteWikilink(area, () => new Promise((resolve) => { responder = resolve; }));
    digitar(area, "[[ciencia");
    area.blur();
    responder(NOTAS);
    await Promise.resolve();
    expect(menu().style.display).toBe("none");
  });
});
