import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../voz";
import { montarEditorNota, type OpcoesEditorNota, type ResultadoSalvarNota } from "./editor-nota";

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="raiz"></div>';
  return document.getElementById("raiz") as HTMLElement;
}

function opcoes(parcial: Partial<OpcoesEditorNota> = {}): OpcoesEditorNota {
  return {
    conteudo: "# Título\n\n## Nas minhas palavras\n\nMeu texto.",
    versao: "v1",
    aoSalvar: async () => ({ ok: true }),
    aoCancelar: () => undefined,
    ...parcial,
  };
}

describe("montarEditorNota", () => {
  afterEach(() => {
    Object.defineProperty(window.navigator, "clipboard", { value: undefined, configurable: true });
  });
  beforeEach(() => {
    preparar();
  });

  it("usa Tab para inserir a sugestão e repassa a mudança ao rascunho", async () => {
    const raiz = preparar();
    const guardar = vi.fn();
    const limpar = montarEditorNota(raiz, opcoes({
      conteudo: "",
      aoMudarRascunho: guardar,
      obterNotasWikilink: () => [{ caminho: "usuario1/areas/Ciência.md", titulo: "Ciência" }],
    }));
    try {
      const area = raiz.querySelector("textarea")!;
      area.value = "Veja [[ciencia";
      area.setSelectionRange(area.value.length, area.value.length);
      area.dispatchEvent(new Event("input", { bubbles: true }));
      await Promise.resolve();
      expect(document.querySelector(".karu-ac-item.ativo .karu-ac-titulo")?.textContent).toBe("Ciência");
      area.dispatchEvent(new KeyboardEvent("keydown", { key: "Tab", bubbles: true, cancelable: true }));
      expect(area.value).toBe("Veja [[usuario1/areas/Ciência|Ciência]]");
      expect(guardar).toHaveBeenLastCalledWith(area.value, "v1");
      area.dispatchEvent(new KeyboardEvent("keydown", { key: "Tab", bubbles: true, cancelable: true }));
      expect(area.value).toBe("Veja [[usuario1/areas/Ciência|Ciência]]  ");
    } finally {
      limpar();
    }
  });

  it("abre o Markdown no textarea e salva com a versão", async () => {
    const raiz = preparar();
    const aoSalvar = vi.fn(async (): Promise<ResultadoSalvarNota> => ({ ok: true }));
    const limpar = montarEditorNota(raiz, opcoes({ aoSalvar }));

    const area = raiz.querySelector(".karu-editor-area") as HTMLTextAreaElement;
    expect(area.value).toContain("## Nas minhas palavras");

    area.value = "# Título\n\n## Nas minhas palavras\n\nOutro texto.";
    (raiz.querySelector(".karu-editor-salvar") as HTMLButtonElement).click();
    await Promise.resolve();

    expect(aoSalvar).toHaveBeenCalledWith("# Título\n\n## Nas minhas palavras\n\nOutro texto.", "v1");
    limpar();
  });

  it("avisa a cada mudança do rascunho e cancela", () => {
    const raiz = preparar();
    const aoMudarRascunho = vi.fn();
    const aoCancelar = vi.fn();
    const limpar = montarEditorNota(raiz, opcoes({ aoMudarRascunho, aoCancelar }));

    const area = raiz.querySelector(".karu-editor-area") as HTMLTextAreaElement;
    area.value = "mudou";
    area.dispatchEvent(new Event("input", { bubbles: true }));
    expect(aoMudarRascunho).toHaveBeenCalledWith("mudou", "v1");

    (raiz.querySelector(".karu-editor-cancelar") as HTMLButtonElement).click();
    expect(aoCancelar).toHaveBeenCalledTimes(1);
    limpar();
  });

  it("coloca identidade e ações antes do texto e só salva uma vez enquanto ocupado", async () => {
    const raiz = preparar();
    let resolver!: (res: ResultadoSalvarNota) => void;
    const aoSalvar = vi.fn(() => new Promise<ResultadoSalvarNota>((r) => { resolver = r; }));
    const limpar = montarEditorNota(raiz, opcoes({ aoSalvar, titulo: "Exemplo <script>", caminho: "usuario1/notas/Exemplo.md" }));
    expect(raiz.querySelector('.karu-editor-titulo')?.textContent).toBe("Exemplo <script>");
    expect(raiz.querySelector('.karu-editor-caminho')?.textContent).toContain("usuario1/notas/Exemplo.md");
    expect(raiz.querySelector('script')).toBeNull();
    expect(raiz.querySelector('.karu-editor-cabecalho .karu-editor-salvar')).not.toBeNull();
    const area = raiz.querySelector<HTMLTextAreaElement>('textarea')!;
    area.dispatchEvent(new KeyboardEvent('keydown', { key: 's', ctrlKey: true, bubbles: true, cancelable: true }));
    expect(raiz.querySelector('[aria-busy="true"]')).not.toBeNull();
    expect(area.disabled).toBe(true);
    expect(raiz.querySelector('.karu-editor-status')?.textContent).toBe(VOZ.editarSalvando);
    area.dispatchEvent(new KeyboardEvent('keydown', { key: 's', metaKey: true, bubbles: true, cancelable: true }));
    expect(aoSalvar).toHaveBeenCalledTimes(1);
    resolver({ ok: true, versao: "v2" }); await Promise.resolve();
    expect(area.disabled).toBe(false);
    limpar();
  });

  it.each(["\n", "\r\n"])("inicia pronto com quebras %j e anuncia mudanças reais", (quebra) => {
    const raiz = preparar();
    const limpar = montarEditorNota(raiz, opcoes({ conteudo: ['# Título', '', 'Texto.'].join(quebra) }));
    const area = raiz.querySelector<HTMLTextAreaElement>('textarea')!;
    expect(raiz.querySelector('.karu-editor-status')?.textContent).toBe(VOZ.editarPronto);
    area.value += " Mudou."; area.dispatchEvent(new Event('input', { bubbles: true }));
    expect(raiz.querySelector('.karu-editor-status')?.textContent).toBe(VOZ.editarAlterado);
    limpar();
  });

  it("depois de salvar usa a versão devolvida para continuar editando", async () => {
    const raiz = preparar();
    const aoSalvar = vi.fn<OpcoesEditorNota["aoSalvar"]>()
      .mockResolvedValueOnce({ ok: true, versao: "v2" })
      .mockResolvedValueOnce({ ok: true, versao: "v3" });
    const guardar = vi.fn();
    const limpar = montarEditorNota(raiz, opcoes({ aoSalvar, aoMudarRascunho: guardar }));
    const area = raiz.querySelector<HTMLTextAreaElement>('textarea')!;
    area.value = "Primeira edição"; area.dispatchEvent(new Event('input', { bubbles: true }));
    raiz.querySelector<HTMLButtonElement>('.karu-editor-salvar')!.click(); await Promise.resolve();
    expect(raiz.querySelector('.karu-editor-status')?.textContent).toBe(VOZ.editarSalvo);
    expect(area.value).toBe("Primeira edição");
    area.value = "Segunda edição"; area.dispatchEvent(new Event('input', { bubbles: true }));
    area.dispatchEvent(new KeyboardEvent('keydown', { key: 'S', metaKey: true, bubbles: true, cancelable: true }));
    await Promise.resolve();
    expect(aoSalvar.mock.calls).toEqual([["Primeira edição", "v1"], ["Segunda edição", "v2"]]);
    expect(guardar).toHaveBeenCalledWith("Segunda edição", "v2");
    limpar();
  });

  it("Tab insere dois espaços e Shift+Tab continua disponível para sair do campo", () => {
    const raiz = preparar(); const guardar = vi.fn();
    const limpar = montarEditorNota(raiz, opcoes({ conteudo: "abc", aoMudarRascunho: guardar }));
    const area = raiz.querySelector<HTMLTextAreaElement>('textarea')!;
    area.setSelectionRange(1, 2);
    const tab = new KeyboardEvent('keydown', { key: 'Tab', bubbles: true, cancelable: true });
    area.dispatchEvent(tab);
    expect(tab.defaultPrevented).toBe(true);
    expect(area.value).toBe("a  c");
    expect(area.selectionStart).toBe(3);
    expect(guardar).toHaveBeenCalledWith("a  c", "v1");
    const voltar = new KeyboardEvent('keydown', { key: 'Tab', shiftKey: true, bubbles: true, cancelable: true });
    area.dispatchEvent(voltar); expect(voltar.defaultPrevented).toBe(false);
    limpar();
  });

  it.each(["ausente", "rejeita", "lança"])("conflito mantém rascunho visível e seleção manual se clipboard %s", async (modo) => {
    const raiz = preparar();
    Object.defineProperty(window.navigator, "clipboard", { value: modo === "ausente" ? undefined : {
      writeText: () => { if (modo === "lança") throw new Error("Bloqueado"); return Promise.reject(new Error("Bloqueado")); },
    }, configurable: true });
    const aoSalvar = vi.fn<OpcoesEditorNota["aoSalvar"]>().mockResolvedValue({ ok: false, conflito: { conteudoAtual: "de outra pessoa", versaoAtual: "v2" } });
    const limpar = montarEditorNota(raiz, opcoes({ aoSalvar }));
    raiz.querySelector<HTMLButtonElement>('.karu-editor-salvar')!.click(); await Promise.resolve();
    const area = raiz.querySelector<HTMLTextAreaElement>('textarea')!;
    expect(area.readOnly).toBe(true); expect(area.disabled).toBe(false);
    expect(area.value).toBe(opcoes().conteudo);
    expect(raiz.querySelector<HTMLButtonElement>('.karu-editor-salvar')?.disabled).toBe(true);
    area.dispatchEvent(new KeyboardEvent('keydown', { key: 's', ctrlKey: true, bubbles: true, cancelable: true }));
    expect(aoSalvar).toHaveBeenCalledTimes(1);
    raiz.querySelector<HTMLButtonElement>('.karu-editor-copiar')!.click();
    await Promise.resolve(); await Promise.resolve();
    expect(area.selectionStart).toBe(0); expect(area.selectionEnd).toBe(area.value.length);
    expect(raiz.querySelector('.karu-editor-status')?.textContent).toBe(VOZ.conflitoCopiarManual);
    expect(raiz.querySelector('.karu-editor-copiar')?.textContent).toBe(VOZ.conflitoCopiar);
    limpar();
  });

  it("conflito inicial nunca adota a versão nova para salvar o rascunho antigo", () => {
    const raiz = preparar(); const aoSalvar = vi.fn<OpcoesEditorNota["aoSalvar"]>();
    const limpar = montarEditorNota(raiz, opcoes({ aoSalvar, conflitoInicial: { conteudoAtual: "Outra pessoa", versaoAtual: "v2" } }));
    expect(raiz.querySelector('[data-estado="conflito"]')).not.toBeNull();
    raiz.querySelector<HTMLTextAreaElement>('textarea')!.dispatchEvent(new KeyboardEvent('keydown', { key: 's', metaKey: true, bubbles: true, cancelable: true }));
    expect(aoSalvar).not.toHaveBeenCalled(); limpar();
  });

  it("no conflito, não salva por cima: oferece ver a versão nova ou copiar", async () => {
    const raiz = preparar();
    const aoVerVersaoNova = vi.fn();
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(window.navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    const limpar = montarEditorNota(
      raiz,
      opcoes({
        aoSalvar: async () => ({
          ok: false,
          conflito: { conteudoAtual: "nova", versaoAtual: "v2" },
        }),
        aoVerVersaoNova,
      }),
    );

    (raiz.querySelector(".karu-editor-salvar") as HTMLButtonElement).click();
    await Promise.resolve();
    await Promise.resolve();

    const bloco = raiz.querySelector('[data-estado="conflito"]') as HTMLElement;
    expect(bloco).not.toBeNull();
    expect(raiz.textContent).toContain(VOZ.conflitoTitulo);

    (raiz.querySelector(".karu-editor-ver-nova") as HTMLButtonElement).click();
    expect(aoVerVersaoNova).toHaveBeenCalledWith("nova", "v2");

    const copiar = raiz.querySelector(".karu-editor-copiar") as HTMLButtonElement;
    copiar.click();
    await Promise.resolve();
    expect(writeText).toHaveBeenCalledWith("# Título\n\n## Nas minhas palavras\n\nMeu texto.");
    expect(copiar.textContent).toBe(VOZ.conflitoCopiado);

    limpar();
  });

  it("na falha, mostra a voz e deixa tentar de novo", async () => {
    const raiz = preparar();
    const limpar = montarEditorNota(
      raiz,
      opcoes({ aoSalvar: async () => ({ ok: false, falha: "semResposta" }) }),
    );
    (raiz.querySelector(".karu-editor-salvar") as HTMLButtonElement).click();
    await Promise.resolve();
    await Promise.resolve();

    expect(raiz.querySelector(".karu-editor-erro")?.textContent).toContain(
      VOZ.erroEscrita.semResposta.titulo,
    );
    expect((raiz.querySelector(".karu-editor-salvar") as HTMLButtonElement).disabled).toBe(false);
    limpar();
  });
});
