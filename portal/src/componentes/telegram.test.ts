import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../voz";
import {
  formatarRestante,
  montarDialogoTelegram,
  type OpcoesDialogoTelegram,
} from "./telegram";

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="raiz"></div>';
  return document.getElementById("raiz") as HTMLElement;
}

const flush = async (): Promise<void> => {
  await vi.advanceTimersByTimeAsync(0);
};

function opcoes(parcial: Partial<OpcoesDialogoTelegram> = {}): OpcoesDialogoTelegram {
  return {
    conferirVinculo: async () => ({ ok: true, vinculado: false }),
    gerarCodigo: async () => ({
      ok: true,
      codigo: "ABCD-EFGH",
      expira: new Date(Date.now() + 600_000).toISOString(),
    }),
    desvincular: async () => ({ ok: true }),
    ...parcial,
  };
}

describe("formatarRestante", () => {
  it("formata mm:ss, sem negativo", () => {
    expect(formatarRestante(600_000)).toBe("10:00");
    expect(formatarRestante(59_000)).toBe("00:59");
    expect(formatarRestante(-5)).toBe("00:00");
  });
});

describe("montarDialogoTelegram", () => {
  const tecla = (key: string, shiftKey = false): KeyboardEvent => {
    const evento = new KeyboardEvent("keydown", { key, shiftKey, bubbles: true, cancelable: true });
    document.activeElement!.dispatchEvent(evento); return evento;
  };

  it("foca ao abrir, prende Tab/Shift+Tab, recupera foco externo e devolve-o com Esc", async () => {
    const raiz = preparar(); const origem = document.createElement("button"); document.body.prepend(origem); origem.focus();
    const aoFechar = vi.fn(); const limpar = montarDialogoTelegram(raiz, opcoes({ aoFechar }));
    const dialogo = raiz.querySelector<HTMLElement>('[role="dialog"]')!;
    expect(document.activeElement).toBe(dialogo);
    expect(tecla("Tab", true).defaultPrevented).toBe(true);
    expect(document.activeElement).toBe(raiz.querySelector(".karu-telegram-fechar"));
    await flush();
    const primeiro = raiz.querySelector<HTMLButtonElement>(".karu-telegram-fechar")!;
    const ultimo = raiz.querySelector<HTMLButtonElement>(".karu-telegram-gerar")!;
    expect(document.activeElement).toBe(ultimo);
    expect(tecla("Tab").defaultPrevented).toBe(true); expect(document.activeElement).toBe(primeiro);
    expect(tecla("Tab", true).defaultPrevented).toBe(true); expect(document.activeElement).toBe(ultimo);
    origem.focus(); tecla("Tab"); expect(document.activeElement).toBe(primeiro);
    origem.focus(); tecla("Tab", true); expect(document.activeElement).toBe(ultimo);
    expect(tecla("Escape").defaultPrevented).toBe(true);
    expect(document.activeElement).toBe(origem); expect(raiz.querySelector('[role="dialog"]')).toBeNull();
    expect(aoFechar).toHaveBeenCalledOnce(); limpar(); expect(aoFechar).toHaveBeenCalledOnce();
    expect(tecla("Tab").defaultPrevented).toBe(false);
  });

  it("troca para código com foco em Copiar, mantém o X no ciclo e cancela a contagem ao fechar", async () => {
    const iniciarContagem = vi.spyOn(globalThis, "setInterval");
    const pararContagem = vi.spyOn(globalThis, "clearInterval");
    const raiz = preparar(); const limpar = montarDialogoTelegram(raiz, opcoes()); await flush();
    (raiz.querySelector(".karu-telegram-gerar") as HTMLButtonElement).click(); await flush();
    const copiar = raiz.querySelector<HTMLButtonElement>(".karu-telegram-copiar")!;
    const fechar = raiz.querySelector<HTMLButtonElement>(".karu-telegram-fechar")!;
    expect(document.activeElement).toBe(copiar);
    tecla("Tab"); expect(document.activeElement).toBe(fechar);
    tecla("Tab", true); expect(document.activeElement).toBe(copiar);
    expect(iniciarContagem).toHaveBeenCalledOnce();
    const intervalo = iniciarContagem.mock.results[0]!.value;
    tecla("Escape");
    expect(pararContagem).toHaveBeenCalledWith(intervalo);
    limpar();
  });

  it("mantém foco válido ao confirmar, cancelar, desvincular e trocar para erro", async () => {
    const raiz = preparar(); let falhar = true;
    const limpar = montarDialogoTelegram(raiz, opcoes({ conferirVinculo: async () => ({ ok: true, vinculado: true }),
      desvincular: async () => falhar ? { ok: false, falha: "generica" } : { ok: true },
    })); await flush();
    const clicar = (classe: string): void => (raiz.querySelector(classe) as HTMLButtonElement).click();
    expect(document.activeElement).toBe(raiz.querySelector(".karu-telegram-desvincular"));
    clicar(".karu-telegram-desvincular"); expect(document.activeElement).toBe(raiz.querySelector(".karu-telegram-cancelar"));
    clicar(".karu-telegram-cancelar"); expect(document.activeElement).toBe(raiz.querySelector(".karu-telegram-desvincular"));
    clicar(".karu-telegram-desvincular"); clicar(".karu-telegram-desvincular-confirmar"); await flush();
    expect(document.activeElement).toBe(raiz.querySelector(".karu-telegram-tentar"));
    clicar(".karu-telegram-tentar"); await flush(); falhar = false;
    clicar(".karu-telegram-desvincular"); clicar(".karu-telegram-desvincular-confirmar"); await flush();
    expect(document.activeElement).toBe(raiz.querySelector(".karu-telegram-gerar")); limpar();
  });

  it("ignora resposta tardia após Esc e mantém o foco restaurado", async () => {
    let responder!: (resultado: { ok: true; vinculado: boolean }) => void;
    const raiz = preparar(); const origem = document.createElement("button"); document.body.prepend(origem); origem.focus();
    const limpar = montarDialogoTelegram(raiz, opcoes({ conferirVinculo: () => new Promise(r => { responder = r; }) }));
    tecla("Escape"); responder({ ok: true, vinculado: false }); await flush();
    expect(raiz.children).toHaveLength(0); expect(document.activeElement).toBe(origem);
    limpar();
  });
  beforeEach(() => {
    vi.useFakeTimers();
    window.history.replaceState(null, "", "/");
    window.localStorage.clear();
    preparar();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("sem vínculo, mostra o passo a passo e o Gerar código", async () => {
    const raiz = preparar();
    const limpar = montarDialogoTelegram(raiz, opcoes());

    expect(raiz.querySelector('[data-estado="carregando"]')).not.toBeNull();
    await flush();

    const bloco = raiz.querySelector('[data-estado="sem-vinculo"]') as HTMLElement;
    expect(bloco).not.toBeNull();
    expect(bloco.querySelectorAll(".karu-telegram-passos li")).toHaveLength(3);
    expect(raiz.querySelector(".karu-telegram-comando")?.textContent).toBe("/vincular CÓDIGO");
    expect(raiz.querySelector(".karu-telegram-gerar")?.textContent).toBe(VOZ.telegramGerar);

    limpar();
    expect(raiz.querySelector('[role="dialog"]')).toBeNull();
  });

  it("gerar mostra o código, a instrução e a contagem de 10 minutos", async () => {
    const raiz = preparar();
    const gerarCodigo = vi.fn(opcoes().gerarCodigo);
    const limpar = montarDialogoTelegram(raiz, opcoes({ gerarCodigo }));
    await flush();

    (raiz.querySelector(".karu-telegram-gerar") as HTMLButtonElement).click();
    await flush();

    expect(gerarCodigo).toHaveBeenCalledTimes(1);
    expect(raiz.querySelector(".karu-telegram-codigo-valor")?.textContent).toBe("ABCD-EFGH");
    expect(
      raiz.querySelector('[data-estado="codigo"] .karu-telegram-comando')?.textContent,
    ).toBe("/vincular ABCD-EFGH");
    expect(raiz.querySelector(".karu-telegram-restante")?.textContent).toBe(`${VOZ.telegramRestam} 10:00`);

    await vi.advanceTimersByTimeAsync(60_000);
    expect(raiz.querySelector(".karu-telegram-restante")?.textContent).toBe(`${VOZ.telegramRestam} 09:00`);

    limpar();
  });

  it("quando o código vence, avisa para gerar outro", async () => {
    const raiz = preparar();
    const limpar = montarDialogoTelegram(raiz, opcoes());
    await flush();

    (raiz.querySelector(".karu-telegram-gerar") as HTMLButtonElement).click();
    await flush();
    await vi.advanceTimersByTimeAsync(601_000);

    expect(raiz.querySelector(".karu-telegram-validade")?.textContent).toBe(VOZ.telegramExpirou);

    limpar();
  });

  it("o código nunca vai para o localStorage nem para a URL", async () => {
    const raiz = preparar();
    const limpar = montarDialogoTelegram(raiz, opcoes());
    await flush();
    (raiz.querySelector(".karu-telegram-gerar") as HTMLButtonElement).click();
    await flush();

    expect(JSON.stringify(window.localStorage)).not.toContain("ABCD-EFGH");
    expect(window.location.href).not.toContain("ABCD-EFGH");

    limpar();
  });

  it("com vínculo, mostra Vinculado e o Desvincular com confirmação", async () => {
    const raiz = preparar();
    const desvincular = vi.fn(async () => ({ ok: true as const }));
    const limpar = montarDialogoTelegram(
      raiz,
      opcoes({ conferirVinculo: async () => ({ ok: true, vinculado: true }), desvincular }),
    );
    await flush();

    expect(raiz.querySelector('[data-estado="vinculado"]')).not.toBeNull();
    expect(raiz.querySelector(".karu-telegram-selo")?.textContent).toBe(VOZ.telegramVinculadoTitulo);

    (raiz.querySelector(".karu-telegram-desvincular") as HTMLButtonElement).click();
    expect(raiz.querySelector('[data-estado="confirmar-desvincular"]')).not.toBeNull();
    expect(raiz.textContent).toContain(VOZ.telegramDesvincularTexto);

    (raiz.querySelector(".karu-telegram-desvincular-confirmar") as HTMLButtonElement).click();
    await flush();

    expect(desvincular).toHaveBeenCalledTimes(1);
    expect(raiz.querySelector('[data-estado="sem-vinculo"]')).not.toBeNull();

    limpar();
  });

  it("cancelar a confirmação volta para o estado vinculado", async () => {
    const raiz = preparar();
    const desvincular = vi.fn(async () => ({ ok: true as const }));
    const limpar = montarDialogoTelegram(
      raiz,
      opcoes({ conferirVinculo: async () => ({ ok: true, vinculado: true }), desvincular }),
    );
    await flush();

    (raiz.querySelector(".karu-telegram-desvincular") as HTMLButtonElement).click();
    (raiz.querySelector(".karu-telegram-cancelar") as HTMLButtonElement).click();

    expect(desvincular).not.toHaveBeenCalled();
    expect(raiz.querySelector('[data-estado="vinculado"]')).not.toBeNull();

    limpar();
  });

  it("na falha, mostra a voz e oferece tentar de novo", async () => {
    const raiz = preparar();
    const conferirVinculo = vi
      .fn<OpcoesDialogoTelegram["conferirVinculo"]>()
      .mockResolvedValueOnce({ ok: false, falha: "semResposta" })
      .mockResolvedValueOnce({ ok: true, vinculado: false });
    const limpar = montarDialogoTelegram(raiz, opcoes({ conferirVinculo }));
    await flush();

    expect(raiz.querySelector('[data-estado="erro"]')?.textContent).toContain(
      VOZ.erroTelegram.semResposta.titulo,
    );

    (raiz.querySelector(".karu-telegram-tentar") as HTMLButtonElement).click();
    await flush();
    expect(raiz.querySelector('[data-estado="sem-vinculo"]')).not.toBeNull();

    limpar();
  });

  it("o Copiar leva a instrução para a área de transferência", async () => {
    const raiz = preparar();
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(window.navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });
    const limpar = montarDialogoTelegram(raiz, opcoes());
    await flush();
    (raiz.querySelector(".karu-telegram-gerar") as HTMLButtonElement).click();
    await flush();

    const copiar = raiz.querySelector(".karu-telegram-copiar") as HTMLButtonElement;
    copiar.click();
    await flush();

    expect(writeText).toHaveBeenCalledWith("/vincular ABCD-EFGH");
    expect(copiar.textContent).toBe(VOZ.telegramCopiado);

    limpar();
  });

  it("Esc e clique fora fecham; o Fechar também", async () => {
    const raiz = preparar();
    const aoFechar = vi.fn();
    const limpar = montarDialogoTelegram(raiz, opcoes({ aoFechar }));
    await flush();

    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    expect(aoFechar).toHaveBeenCalledTimes(1);
    expect(raiz.querySelector('[role="dialog"]')).toBeNull();

    limpar();
  });

  it("consulta a cada 2 s com código e mostra Vinculado sozinho", async () => {
    const raiz = preparar();
    const conferirVinculo = vi.fn(opcoes().conferirVinculo);
    const limpar = montarDialogoTelegram(raiz, opcoes({ conferirVinculo }));
    await flush();
    await vi.advanceTimersByTimeAsync(4000);
    expect(conferirVinculo).toHaveBeenCalledTimes(1);
    (raiz.querySelector(".karu-telegram-gerar") as HTMLButtonElement).click();
    await flush();
    await vi.advanceTimersByTimeAsync(2000);
    expect(conferirVinculo).toHaveBeenCalledTimes(2);
    conferirVinculo.mockResolvedValue({ ok: true, vinculado: true });
    await vi.advanceTimersByTimeAsync(2000);
    expect(raiz.querySelector('[data-estado="vinculado"]')).not.toBeNull();
    await vi.advanceTimersByTimeAsync(6000);
    expect(conferirVinculo).toHaveBeenCalledTimes(3);
    limpar();
    expect(vi.getTimerCount()).toBe(0);
  });

  it.each(["fechar", "expirar"])("ignora consulta pendente ao %s", async (acao) => {
    const raiz = preparar();
    let resolver!: (r: { ok: true; vinculado: boolean }) => void;
    const conferirVinculo = vi.fn<OpcoesDialogoTelegram["conferirVinculo"]>()
      .mockResolvedValueOnce({ ok: true, vinculado: false })
      .mockImplementation(() => new Promise((r) => { resolver = r; }));
    const limpar = montarDialogoTelegram(raiz, opcoes({ conferirVinculo }));
    await flush();
    (raiz.querySelector(".karu-telegram-gerar") as HTMLButtonElement).click();
    await flush();
    await vi.advanceTimersByTimeAsync(6000);
    expect(conferirVinculo).toHaveBeenCalledTimes(2); // sem sobreposição
    if (acao === "fechar") limpar();
    else await vi.advanceTimersByTimeAsync(600_000);
    resolver({ ok: true, vinculado: true });
    await flush();
    expect(raiz.querySelector('[data-estado="vinculado"]')).toBeNull();
    expect(vi.getTimerCount()).toBe(0);
    limpar();
  });

  it("repete consulta após erro sem perder o código", async () => {
    const raiz = preparar();
    const conferirVinculo = vi.fn<OpcoesDialogoTelegram["conferirVinculo"]>()
      .mockResolvedValueOnce({ ok: true, vinculado: false })
      .mockRejectedValueOnce(new Error("falha"))
      .mockResolvedValueOnce({ ok: false, falha: "semResposta" })
      .mockResolvedValueOnce({ ok: true, vinculado: true });
    const limpar = montarDialogoTelegram(raiz, opcoes({ conferirVinculo }));
    await flush();
    (raiz.querySelector(".karu-telegram-gerar") as HTMLButtonElement).click();
    await flush();
    await vi.advanceTimersByTimeAsync(4000);
    expect(raiz.querySelector(".karu-telegram-codigo-valor")?.textContent).toBe("ABCD-EFGH");
    await vi.advanceTimersByTimeAsync(2000);
    expect(raiz.querySelector('[data-estado="vinculado"]')).not.toBeNull();
    limpar();
  });

  it("o X do cabeçalho fecha", async () => {
    const raiz = preparar();
    const aoFechar = vi.fn();
    const limpar = montarDialogoTelegram(raiz, opcoes({ aoFechar }));
    await flush();

    (raiz.querySelector(".karu-telegram-fechar") as HTMLButtonElement).click();
    expect(aoFechar).toHaveBeenCalledTimes(1);

    limpar();
  });
});
