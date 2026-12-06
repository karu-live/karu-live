import { afterEach, describe, expect, it, vi } from "vitest";
import { criarClienteHttpReal } from "../../nucleo/cliente-http";
import { criarEstado } from "../../nucleo/estado";
import { marcarTarefaEscrita } from "../../nucleo/escrita";
import { VOZ } from "../../voz";
import { criarMontadorTelaNota } from "./index";

const flush = () => new Promise(r => setTimeout(r, 0));
const limpezas: (() => void)[] = [];
afterEach(() => { for (const limpar of limpezas.splice(0)) limpar(); document.body.replaceChildren(); });

async function montar(inicial = false, quebra = "\n") {
  document.body.innerHTML = '<div id="aviso"></div><main id="nota"></main>';
  const raiz = document.getElementById("nota")!;
  const aviso = document.getElementById("aviso")!;
  const caminho = "usuario1/projetos/Exemplo.md";
  const frontmatter = { tipo: "projeto", ambiente: "usuario1", autor: "usuario1", criado: "2026-11-19", origem: "portal" };
  let corpo = `# Exemplo\n\n- [${inicial ? "x" : " "}] Primeira ação${inicial ? " ✅ 2026-11-21" : ""}\n- [ ] Segunda ação`;
  let versao = "a".repeat(64);
  let gets = 0;
  let responder!: (status: number) => void;
  let rejeitar!: () => void;
  const pedidos: Record<string, unknown>[] = [];
  const http = criarClienteHttpReal({ fetchImpl: async (input, init) => {
    if (String(input).startsWith("/api/v1/cofre/nota")) {
      gets++;
      const conteudo = ["---", "tipo: projeto", "ambiente: usuario1", "autor: usuario1", "criado: 2026-11-19", "origem: portal", "---", "", ...corpo.split("\n")].join(quebra);
      return new Response(JSON.stringify({ caminho, frontmatter, corpo: corpo.replaceAll("\n", quebra), conteudo, versao }));
    }
    if (String(input) === "/api/v1/tarefas/marcar") {
      const pedido = JSON.parse(String(init?.body)) as Record<string, unknown>; pedidos.push(pedido);
      return new Promise<Response>((resolve, reject) => {
        rejeitar = () => reject(new TypeError("rede indisponível"));
        responder = status => {
          if (status !== 200) { resolve(new Response("{}", { status })); return; }
          const texto = String(pedido["texto"]);
          corpo = corpo.replace(new RegExp(`- \\[[ x]\\] ${texto}(?: ✅ 2026-11-21)?`), `- [${pedido["concluida"] ? "x" : " "}] ${texto}${pedido["concluida"] ? " ✅ 2026-11-21" : ""}`);
          versao = versao === "a".repeat(64) ? "b".repeat(64) : "c".repeat(64);
          resolve(new Response(JSON.stringify({ caminho, versao, recibo: "r1", alterou: true })));
        };
      });
    }
    throw new Error("Rota fora do teste");
  } });
  const desfazer = vi.fn(async () => ({ ok: true }));
  const limpar = criarMontadorTelaNota({
    aoMarcarTarefa: (caminho, texto, linha, versao, concluida) => marcarTarefaEscrita(http, { caminho, texto, linha, versao, concluida }),
    aoSalvarNota: async () => ({ ok: true, versao }), aoDesfazerTarefa: desfazer, slotAviso: aviso,
  })(raiz, { caminho: `/nota/${caminho}`, estado: criarEstado(), http, navegar: vi.fn() });
  if (limpar) limpezas.push(limpar);
  await flush();
  return { raiz, aviso, pedidos, gets: () => gets, responder: (s: number) => responder(s), rejeitar: () => rejeitar(), limpar, desfazer };
}

const caixas = (raiz: HTMLElement) => raiz.querySelectorAll<HTMLInputElement>(".karu-item-tarefa-caixa");

describe("checkbox da nota com confirmação de salvamento", () => {
  it.each(["\n", "\r\n"])("salva com linha/versão reais e só risca após OK (%j)", async quebra => {
    const c = await montar(false, quebra);
    const primeira = caixas(c.raiz)[0]!; primeira.click();
    expect(primeira.disabled).toBe(true); expect(primeira.indeterminate).toBe(true); expect(primeira.checked).toBe(false);
    expect(primeira.closest("li")?.getAttribute("aria-busy")).toBe("true");
    expect(primeira.closest("li")?.classList.contains("karu-item-tarefa--concluida")).toBe(false);
    expect(c.raiz.textContent).toContain(VOZ.tarefaSalvando); expect(c.aviso.querySelector(".karu-toast")).toBeNull();
    expect(c.raiz.querySelector('[data-tela="nota-carregando"]')).toBeNull();
    expect((c.raiz.querySelector(".karu-nota-editar") as HTMLButtonElement).disabled).toBe(true);
    caixas(c.raiz)[1]!.click(); primeira.click(); expect(c.pedidos).toHaveLength(1);
    expect(c.pedidos[0]).toMatchObject({ linha: 11, versao: "a".repeat(64), texto: "Primeira ação", concluida: true });
    c.responder(200); await flush(); await flush();
    expect(caixas(c.raiz)[0]!.checked).toBe(true);
    expect(caixas(c.raiz)[0]!.closest("li")?.classList.contains("karu-item-tarefa--concluida")).toBe(true);
    expect(c.aviso.querySelector(".karu-toast-success")?.textContent).toContain(VOZ.tarefaConcluidaNota);
    expect(c.gets()).toBe(2);
    caixas(c.raiz)[1]!.click(); expect(c.pedidos[1]?.["versao"]).toBe("b".repeat(64));
    c.responder(200); await flush(); await flush();
    expect(caixas(c.raiz)[1]!.checked).toBe(true);
  });

  it.each([409, 500, 0])("se falhar (%i), desmarca, mantém a linha e mostra erro sem recarregar", async status => {
    const c = await montar(); const primeira = caixas(c.raiz)[0]!; primeira.click();
    if (status === 0) c.rejeitar(); else c.responder(status);
    await flush(); await flush();
    expect(caixas(c.raiz)[0]).toBe(primeira); expect(primeira.checked).toBe(false); expect(primeira.disabled).toBe(false);
    expect(primeira.indeterminate).toBe(false); expect(c.raiz.querySelector("[aria-busy]")).toBeNull();
    expect(c.raiz.querySelector(".karu-item-tarefa--concluida")).toBeNull();
    expect(c.aviso.querySelector(".karu-toast-error[role=alert]")).not.toBeNull(); expect(c.gets()).toBe(1);
  });

  it("reabre depois do OK e conserva a conclusão anterior se a reabertura falhar", async () => {
    const c = await montar(true); const primeira = caixas(c.raiz)[0]!; primeira.click();
    expect(c.pedidos[0]).toMatchObject({ texto: "Primeira ação", concluida: false });
    expect(primeira.closest("li")?.classList.contains("karu-item-tarefa--concluida")).toBe(true);
    c.responder(500); await flush(); await flush(); expect(primeira.checked).toBe(true);
    primeira.click(); c.responder(200); await flush(); await flush();
    expect(caixas(c.raiz)[0]!.checked).toBe(false);
    expect(caixas(c.raiz)[0]!.closest("li")?.classList.contains("karu-item-tarefa--concluida")).toBe(false);
    expect(c.raiz.querySelector(".karu-nota-corpo")?.textContent).not.toContain("✅ 2026-11-21");
    expect(c.aviso.textContent).toContain(VOZ.tarefaReabertaNota);
  });

  it("ignora a resposta depois de sair da nota", async () => {
    const c = await montar(); caixas(c.raiz)[0]!.click(); c.limpar?.(); c.raiz.textContent = "Outra tela";
    c.responder(200); await flush(); await flush();
    expect(c.raiz.textContent).toBe("Outra tela"); expect(c.aviso.children).toHaveLength(0); expect(c.gets()).toBe(1);
  });

  it("conserva Desfazer e encerra toasts ao desmontar", async () => {
    const c = await montar(); caixas(c.raiz)[0]!.click(); c.responder(200); await flush(); await flush();
    (c.aviso.querySelector(".karu-aviso-acao-botao") as HTMLButtonElement).click(); await flush();
    expect(c.desfazer).toHaveBeenCalledWith("r1");
    c.limpar?.(); expect(c.aviso.querySelector(".karu-toast-container")).toBeNull();
  });
});
