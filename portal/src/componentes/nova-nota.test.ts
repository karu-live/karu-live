import { beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../voz";
import { montarDialogoNovaNota, type ResultadoCriarNota } from "./nova-nota";

const AMBIENTES = [
  { id: "usuario1", rotulo: "Usuário 1" },
  { id: "compartilhado", rotulo: "compartilhado" },
];

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="raiz"></div>';
  return document.getElementById("raiz") as HTMLElement;
}

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

describe("montarDialogoNovaNota", () => {
  beforeEach(() => {
    preparar();
  });

  it("pede onde, tipo e título, e cria", async () => {
    const raiz = preparar();
    const aoCriar = vi.fn(async (): Promise<ResultadoCriarNota> => ({ ok: true, caminho: "x/Pão.md" }));
    const aoFechar = vi.fn();
    montarDialogoNovaNota(raiz, { ambientes: AMBIENTES, aoCriar, aoFechar });

    expect(raiz.querySelector('[role="dialog"]')).not.toBeNull();
    const onde = raiz.querySelector("#nova-nota-onde") as HTMLSelectElement;
    expect(Array.from(onde.options).map((o) => o.value)).toEqual(["usuario1", "compartilhado"]);
    const tipo = raiz.querySelector("#nova-nota-tipo") as HTMLSelectElement;
    expect(Array.from(tipo.options).map((o) => o.value)).toEqual(["nota", "projeto", "area", "fonte", "registro"]);

    (raiz.querySelector("#nova-nota-titulo") as HTMLInputElement).value = "Pão de queijo";
    (raiz.querySelector(".karu-nova-nota-criar") as HTMLButtonElement).click();
    await flush();

    expect(aoCriar).toHaveBeenCalledWith({
      ambiente: "usuario1",
      tipo: "nota",
      titulo: "Pão de queijo",
    });
    expect(aoFechar).toHaveBeenCalledTimes(1);
  });

  it("pede título e link ou origem para uma fonte", async () => {
    const raiz = preparar();
    const aoCriar = vi.fn(async (): Promise<ResultadoCriarNota> => ({ ok: true, caminho: "fontes/Artigo.md" }));
    montarDialogoNovaNota(raiz, { ambientes: AMBIENTES, aoCriar });

    const tipo = raiz.querySelector<HTMLSelectElement>("#nova-nota-tipo")!;
    const titulo = raiz.querySelector<HTMLInputElement>("#nova-nota-titulo")!;
    const fonte = raiz.querySelector<HTMLInputElement>("#nova-nota-fonte")!;
    const data = raiz.querySelector<HTMLInputElement>("#nova-nota-data")!;
    expect(fonte.parentElement?.classList.contains("karu-oculto")).toBe(true);
    tipo.value = "fonte";
    tipo.dispatchEvent(new Event("change"));
    expect(titulo.parentElement?.classList.contains("karu-oculto")).toBe(false);
    expect(fonte.parentElement?.classList.contains("karu-oculto")).toBe(false);
    expect(data.parentElement?.classList.contains("karu-oculto")).toBe(true);

    titulo.value = "Artigo";
    fonte.value = " https://example.com/artigo ";
    raiz.querySelector<HTMLButtonElement>(".karu-nova-nota-criar")!.click();
    await flush();

    expect(aoCriar).toHaveBeenCalledWith({
      ambiente: "usuario1", tipo: "fonte", titulo: "Artigo", fonte: "https://example.com/artigo",
    });
  });

  it("pede a data do registro e explica quando o diário do dia já existe", async () => {
    const raiz = preparar();
    const aoCriar = vi.fn(async (): Promise<ResultadoCriarNota> => ({ ok: false, falha: "repetida" }));
    const limpar = montarDialogoNovaNota(raiz, { ambientes: AMBIENTES, aoCriar });

    const tipo = raiz.querySelector<HTMLSelectElement>("#nova-nota-tipo")!;
    const onde = raiz.querySelector<HTMLSelectElement>("#nova-nota-onde")!;
    const data = raiz.querySelector<HTMLInputElement>("#nova-nota-data")!;
    const criar = raiz.querySelector<HTMLButtonElement>(".karu-nova-nota-criar")!;
    tipo.value = "registro";
    tipo.dispatchEvent(new Event("change"));
    onde.value = "compartilhado";
    expect(data.type).toBe("date");
    expect(data.parentElement?.classList.contains("karu-oculto")).toBe(false);
    expect(raiz.querySelector("#nova-nota-titulo")?.parentElement?.classList.contains("karu-oculto")).toBe(true);
    expect(raiz.querySelector("#nova-nota-fonte")?.parentElement?.classList.contains("karu-oculto")).toBe(true);
    criar.click();
    expect(aoCriar).not.toHaveBeenCalled();
    expect(raiz.textContent).toContain(VOZ.novaNotaSemData);
    expect(document.activeElement).toBe(data);

    data.value = "2026-11-26";
    criar.click();
    await flush();

    expect(aoCriar).toHaveBeenCalledWith({
      ambiente: "compartilhado", tipo: "registro", data: "2026-11-26",
    });
    expect(raiz.textContent).toContain(VOZ.novaNotaRegistroRepetido.titulo);
    limpar();
  });

  it("sem título, não cria e avisa", async () => {
    const raiz = preparar();
    const aoCriar = vi.fn(async (): Promise<ResultadoCriarNota> => ({ ok: true, caminho: "x" }));
    const limpar = montarDialogoNovaNota(raiz, { ambientes: AMBIENTES, aoCriar });

    (raiz.querySelector(".karu-nova-nota-criar") as HTMLButtonElement).click();
    await flush();

    expect(aoCriar).not.toHaveBeenCalled();
    expect(raiz.querySelector(".karu-aviso")?.classList.contains("karu-oculto")).toBe(false);
    limpar();
  });

  it('na falha (nome repetido), mostra a voz "Já existe uma nota com esse nome"', async () => {
    const raiz = preparar();
    const limpar = montarDialogoNovaNota(raiz, {
      ambientes: AMBIENTES,
      aoCriar: async () => ({ ok: false, falha: "repetida" }),
    });

    (raiz.querySelector("#nova-nota-titulo") as HTMLInputElement).value = "Repetida";
    (raiz.querySelector(".karu-nova-nota-criar") as HTMLButtonElement).click();
    await flush();

    expect(raiz.textContent).toContain(VOZ.erroEscrita.repetida.titulo);
    expect((raiz.querySelector(".karu-nova-nota-criar") as HTMLButtonElement).disabled).toBe(false);
    limpar();
  });

  it("Esc fecha e avisa quem abriu", () => {
    const raiz = preparar();
    const aoFechar = vi.fn();
    const limpar = montarDialogoNovaNota(raiz, {
      ambientes: AMBIENTES,
      aoCriar: async () => ({ ok: true, caminho: "x" }),
      aoFechar,
    });

    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    expect(aoFechar).toHaveBeenCalledTimes(1);
    expect(raiz.querySelector('[role="dialog"]')).toBeNull();
    limpar();
  });
});
