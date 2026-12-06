import { afterEach, describe, expect, it } from "vitest";
import arvore from "../../../tests/contrato/fixtures/api-arvore.json";
import nota from "../../../tests/contrato/fixtures/api-nota.json";
import sessao from "../../../tests/contrato/fixtures/api-sessao.json";
import { iniciarPortal } from "../aplicacao";
import { criarClienteHttpReal } from "./cliente-http";
import { injetarNotaApi, processarBlocoSse } from "./conversa";
import type { EventoConversa } from "../telas/conversa";
const flush = async () => { for (let i = 0; i < 5; i++) await new Promise(resolve => setTimeout(resolve, 0)); };
const json = (dados: unknown, status = 200) => new Response(JSON.stringify(dados), { status });
let limpar: (() => void) | undefined;
afterEach(() => { limpar?.(); limpar = undefined; document.body.replaceChildren(); window.location.hash = ""; });
describe("nota ao chat pelo transporte e Portal reais, sem rede", () => {
  it.each(["nova", "recente", "salva", "aberta"])("abre a nota no chat com destino %s", async (destino) => {
    const atual = destino !== "nova";
    const caminho = "usuario1/notas/Exemplo.md";
    const conversa = { id: "sessao-nota", titulo: atual ? "Conversa em curso" : "Sobre: Exemplo", criada: "", atualizada: "" };
    const posts: unknown[] = [];
    let injetada = false;
    const http = criarClienteHttpReal({ fetchImpl: async (url, init) => {
      const u = String(url);
      if (init?.method === "POST" && u.endsWith("/injetar-nota")) {
        posts.push(JSON.parse(String(init.body))); injetada = true;
        return json({ sessao_id: "sessao-nota" });
      }
      if (u.endsWith("/api/v1/sessao")) return json(sessao);
      if (u.includes("/cofre/arvore")) return json(arvore);
      if (u.includes("/cofre/nota")) return json({ ...nota, caminho, corpo: "# Exemplo\n\nConteúdo da nota" });
      if (u.endsWith("/conversas/sessao-nota")) return json({ ...conversa, mensagens: injetada ? [{ id: 1, papel: "assistant", conteudo: "### Síntese incorporada", acoes: [], quando: "" }] : [] });
      if (u.endsWith("/conversas")) return json({ conversas: destino === "salva" ? [{ ...conversa, id: "outra" }, conversa] : injetada || atual ? [conversa] : [] });
      if (u.endsWith("/propostas")) return json({ propostas: [] });
      return json({});
    } });
    window.localStorage.clear();
    if (destino === "salva") window.localStorage.setItem("karu:conversa-ativa:usuario1", conversa.id);
    window.location.hash = destino === "aberta" ? "#/conversa" : `#/nota/${caminho}`;
    const app = document.createElement("div"); document.body.append(app);
    limpar = iniciarPortal(app, { http }); await flush();
    if (destino === "aberta") {
      expect(app.textContent).toContain("Conversa em curso");
      window.location.hash = `#/nota/${caminho}`;
      await flush();
    }
    app.querySelector<HTMLButtonElement>("#btn-floating-chat-note")!.click(); await flush();
    expect(document.querySelector<HTMLInputElement>("[name=karu_inject_dest]:checked")?.value)
      .toBe(atual ? "atual" : "nova");
    document.querySelector<HTMLButtonElement>("#btn-confirm-inject-modal")!.click(); await flush();
    expect(posts).toEqual([{ caminho_rel: caminho, tipo: "compact_generoso", sessao_id: atual ? conversa.id : null }]);
    expect(window.location.hash).toBe("#/conversa");
    expect(app.textContent).toContain("Síntese incorporada");
    const campo = app.querySelector<HTMLTextAreaElement>(".karu-conversa-campo")!;
    expect(campo.placeholder).toBe("Pergunte algo ao Karu sobre [[Exemplo]]...");
    expect(document.activeElement).toBe(campo);
    expect(app.textContent).toContain("✅ Síntese generosa (/compact) incorporada ao chat!");
    expect(posts).toHaveLength(1);
  });
  it("mantém o erro HTTP da v1", async () => {
    const http = criarClienteHttpReal({ fetchImpl: async () => json({}, 503) });
    await expect(injetarNotaApi(http, "usuario1/notas/X.md", "completo", "id")).rejects.toThrow("HTTP 503");
  });
  it("interpreta o aviso de compactação do histórico", () => {
    const eventos: EventoConversa[] = [];
    processarBlocoSse('event: historico_compactado\ndata: {"mensagens_cobertas":8}', e => eventos.push(e));
    expect(eventos).toEqual([{ tipo: "historico_compactado", mensagensCobertas: 8 }]);
  });
});
