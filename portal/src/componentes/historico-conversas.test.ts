import { afterEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../voz";
import { montarHistoricoConversas, type OpcoesHistoricoConversas } from "./historico-conversas";

const conversa = { id: "c1", titulo: "Fermentação <b>caseira</b>", criada: "2026-11-19T12:00:00Z", atualizada: "2026-11-19T12:00:00Z", mensagens: [] };
const flush = () => new Promise(resolve => setTimeout(resolve, 0));
const limpezas: (() => void)[] = [];
afterEach(() => { for (const limpar of limpezas.splice(0)) limpar(); document.body.replaceChildren(); });

function montar(parcial: Partial<OpcoesHistoricoConversas> = {}) {
  const raiz = document.createElement("aside");
  const botao = document.createElement("button"); document.body.append(botao, raiz);
  const opcoes: OpcoesHistoricoConversas = {
    popup: true, botao, listar: async () => ({ ok: true, conversas: [conversa] }),
    restaurar: async () => ({ ok: true }), renomear: async (_id, titulo) => titulo,
    criar: async () => ({ ok: true, conversa }), arquivar: async () => ({ ok: true }),
    obterAtiva: () => "c1", aoSelecionar: vi.fn(), aoArquivarAtiva: vi.fn(), ...parcial,
  };
  const controle = montarHistoricoConversas(raiz, opcoes); limpezas.push(controle.destruir);
  return { raiz, botao, opcoes, controle };
}

describe("histórico sobre a lateral", () => {
  it("busca no servidor e trata títulos como texto; Escape devolve o foco", async () => {
    const listar = vi.fn(async (_arquivo: boolean, termo: string) => ({
      ok: true as const, conversas: termo === "ausente" ? [] : [conversa],
    }));
    const { raiz, botao, controle, opcoes } = montar({ listar });
    const painel = raiz.querySelector("section")!;
    expect(painel.hidden).toBe(true);
    controle.abrir(); await flush();
    const busca = raiz.querySelector("input")!;
    expect(document.activeElement).toBe(busca);
    expect(botao.getAttribute("aria-expanded")).toBe("true");
    busca.value = "  texto só na mensagem  "; busca.dispatchEvent(new Event("input"));
    await vi.waitFor(() => expect(listar).toHaveBeenLastCalledWith(false, "texto só na mensagem"));
    expect(raiz.querySelectorAll("[data-id]")).toHaveLength(1);
    expect(raiz.querySelector("b")).toBeNull();
    expect(raiz.querySelector("time")?.textContent).toBe("19/11/2026");
    expect(raiz.querySelector("[data-id]")?.getAttribute("aria-current")).toBe("true");
    busca.value = "ausente"; busca.dispatchEvent(new Event("input"));
    await vi.waitFor(() => expect(raiz.querySelectorAll("[data-id]")).toHaveLength(0));
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    expect(painel.hidden).toBe(true); expect(document.activeElement).toBe(botao);
    expect(opcoes.aoSelecionar).not.toHaveBeenCalled();
  });

  it("seleciona explicitamente e fecha ao clicar fora", async () => {
    const { raiz, controle, opcoes } = montar(); controle.abrir(); await flush();
    (raiz.querySelector(".karu-conversa-item-abrir") as HTMLButtonElement).click();
    expect(opcoes.aoSelecionar).toHaveBeenCalledWith("c1");
    expect(raiz.querySelector("section")?.hidden).toBe(true);
    controle.abrir(); await flush(); document.body.click();
    expect(raiz.querySelector("section")?.hidden).toBe(true);
  });

  it("só arquiva após confirmar e mantém a conversa se a API recusar", async () => {
    const arquivar = vi.fn().mockResolvedValueOnce({ ok: false }).mockResolvedValueOnce({ ok: true });
    const listar = async () => ({ ok: true as const, conversas: arquivar.mock.calls.length < 2 ? [conversa] : [] });
    const { raiz, controle, opcoes } = montar({ arquivar, listar }); controle.abrir(); await flush();
    (raiz.querySelector(".karu-conversa-item-arquivar") as HTMLButtonElement).click();
    expect(arquivar).not.toHaveBeenCalled();
    const confirmar = raiz.querySelector(".karu-conversa-arquivar-confirmar") as HTMLButtonElement;
    confirmar.click(); await flush();
    expect(raiz.querySelectorAll("[data-id]")).toHaveLength(1);
    expect(raiz.querySelector<HTMLElement>("[role=alert]")?.hidden).toBe(false);
    expect(opcoes.aoArquivarAtiva).not.toHaveBeenCalled();
    confirmar.click(); await flush();
    expect(opcoes.aoArquivarAtiva).toHaveBeenCalledOnce();
    expect(raiz.querySelectorAll("[data-id]")).toHaveLength(0);
  });

  it("mostra as arquivadas e restaura para a lista ativa", async () => {
    let arquivada = true;
    const listar = vi.fn(async (arquivo: boolean) => ({
      ok: true as const, conversas: arquivo === arquivada ? [conversa] : [],
    }));
    const restaurar = vi.fn(async () => { arquivada = false; return { ok: true }; });
    const { raiz, controle } = montar({ listar, restaurar });
    const botao = (rotulo: string) => [...raiz.querySelectorAll("button")].find(b => b.textContent === rotulo)!;
    controle.abrir(); await flush();
    botao(VOZ.conversaArquivadas).click(); await flush();
    expect(listar).toHaveBeenLastCalledWith(true, "");
    botao(VOZ.conversaRestaurar).click(); await flush();
    expect(restaurar).toHaveBeenCalledWith("c1");
    expect(raiz.querySelectorAll("[data-id]")).toHaveLength(0);
    botao(VOZ.conversaAtivas).click(); await flush();
    expect(raiz.querySelectorAll("[data-id]")).toHaveLength(1);
  });

  it("renomeia sem abrir a conversa", async () => {
    const renomear = vi.fn(async (_id: string, titulo: string) => titulo);
    const aoRenomear = vi.fn();
    const { raiz, controle, opcoes } = montar({ renomear, aoRenomear });
    controle.abrir(); await flush();
    [...raiz.querySelectorAll("button")].find(b => b.textContent === VOZ.conversaRenomear)?.click();
    const formulario = raiz.querySelector("form")!;
    formulario.querySelector("input")!.value = "Panificação";
    formulario.querySelector<HTMLButtonElement>("[type=submit]")!.click();
    await flush();
    expect(renomear).toHaveBeenCalledWith("c1", "Panificação");
    expect(aoRenomear).toHaveBeenCalledWith("c1", "Panificação");
    expect(opcoes.aoSelecionar).not.toHaveBeenCalled();
  });

  it("um duplo clique em Nova cria apenas uma conversa e ignora a lista antiga", async () => {
    let resolver!: (valor: { ok: true; conversas: [] }) => void;
    let criar!: (valor: { ok: true; conversa: typeof conversa }) => void;
    const listar = () => new Promise<{ ok: true; conversas: [] }>(r => { resolver = r; });
    const criacao = vi.fn(() => new Promise<{ ok: true; conversa: typeof conversa }>(r => { criar = r; }));
    const { raiz, controle, opcoes } = montar({ listar, criar: criacao });
    controle.abrir(); const primeira = controle.nova(); await controle.nova();
    expect(criacao).toHaveBeenCalledOnce();
    criar({ ok: true, conversa }); await primeira;
    resolver({ ok: true, conversas: [] }); await flush();
    expect(raiz.querySelectorAll("[data-id]")).toHaveLength(1);
    expect(opcoes.aoSelecionar).toHaveBeenCalledExactlyOnceWith("c1");
  });

  it("falha ao criar mantém o histórico aberto e não troca a conversa", async () => {
    const { raiz, botao, controle, opcoes } = montar({ criar: async () => ({ ok: false, falha: "generica" }) });
    await controle.nova();
    expect(raiz.querySelector("section")?.hidden).toBe(false);
    expect(botao.getAttribute("aria-expanded")).toBe("true");
    expect(opcoes.aoSelecionar).not.toHaveBeenCalled();
  });
});
