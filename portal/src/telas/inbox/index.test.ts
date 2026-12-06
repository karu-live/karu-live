import { describe, expect, it, vi } from "vitest";
import { criarEstado } from "../../nucleo/estado";
import { criarClienteHttpReal } from "../../nucleo/cliente-http";
import { aprovarPropostaApi, recusarPropostaApi } from "../../nucleo/conversa";
import { desfazerEscrita } from "../../nucleo/escrita";
import { VOZ } from "../../voz";
import { criarMontadorTelaInbox } from ".";

const proposta = (id: string) => ({
  id, caminho: `usuario1/notas/${id}.md`, pediu_por: "usuario1", quando: "2026-11-22T10:00:00",
  pode_aprovar: true, origem_inbox: "inbox/captura.md", justificativa: "É conhecimento.",
  diff: ["--- antes", "+++ depois", "@@ -0,0 +1,2 @@", "+# Nova nota", "+Texto novo"],
});

async function aguardar(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
}

describe("Caixa de entrada", () => {
  it("mostra o histórico de propostas decididas, recolhido e com filtro por estado", async () => {
    const pedidos: string[] = [];
    const http = criarClienteHttpReal({ fetchImpl: async (input) => {
      const rota = String(input);
      pedidos.push(rota);
      if (rota === "/api/v1/inbox/itens") return new Response(JSON.stringify({ total: 0, itens: [] }));
      if (rota === "/api/v1/propostas") return new Response(JSON.stringify({ propostas: [] }));
      if (rota.startsWith("/api/v1/propostas/historico")) {
        return new Response(JSON.stringify({ propostas: [
          { id: "h1", caminho: "usuario1/notas/velha.md", estado: "aplicada", quando: "x", pediu_por: "usuario1", diff: ["+Arquivo aplicado"] },
        ] }));
      }
      throw new Error(rota);
    } });
    const raiz = document.createElement("div");
    document.body.append(raiz);
    const limpar = criarMontadorTelaInbox({
      aoAprovar: vi.fn(), aoRecusar: vi.fn(), aoDesfazer: vi.fn(), aoAtualizarContagem: vi.fn(),
    })(raiz, { caminho: "/inbox", estado: criarEstado(), http, navegar: vi.fn() });
    try {
      await aguardar();
      const historico = raiz.querySelector<HTMLDetailsElement>(".karu-propostas-historico")!;
      expect(historico.open).toBe(false);
      expect(pedidos.some((p) => p.includes("/historico"))).toBe(false);
      historico.open = true;
      historico.dispatchEvent(new Event("toggle"));
      await aguardar();
      expect(historico.textContent).toContain("velha");
      expect(historico.textContent).toContain(VOZ.propostaEstados["aplicada"]);
      historico.querySelector<HTMLButtonElement>(".karu-proposta-ver")!.click();
      expect(historico.querySelector<HTMLElement>(".karu-proposta-diff-container")?.hidden).toBe(false);
      expect(historico.querySelector(".diff-line-add")?.textContent).toBe("+Arquivo aplicado");
      expect(historico.querySelector(".karu-proposta-aprovar")).toBeNull();
      const filtro = historico.querySelector<HTMLSelectElement>("select")!;
      filtro.value = "recusada";
      filtro.dispatchEvent(new Event("change"));
      await aguardar();
      expect(pedidos.at(-1)).toBe("/api/v1/propostas/historico?estado=recusada");
    } finally {
      if (typeof limpar === "function") limpar();
      raiz.remove();
    }
  });

  it("reúne propostas de triagem e avulsas no topo, com permissão por pessoa", async () => {
    const aprovar = vi.fn(async () => ({ ok: true as const }));
    const avulsa = { ...proposta("c"), pediu_por: null, origem_inbox: null, justificativa: null };
    const deOutraPessoa = { ...proposta("a"), pediu_por: "usuario2", pode_aprovar: false };
    const http = criarClienteHttpReal({ fetchImpl: async (input) => {
      const rota = String(input);
      if (rota === "/api/v1/inbox/itens") return new Response(JSON.stringify({ total: 1, itens: [{
        caminho: "inbox/captura.md", titulo: "Ideia", texto: "Texto da captura",
        origem: "telegram", criado: "2026-11-22T20:10:00", em_proposta: true,
      }] }));
      if (rota === "/api/v1/propostas") return new Response(JSON.stringify({ propostas: [avulsa, deOutraPessoa] }));
      throw new Error(rota);
    } });
    const raiz = document.createElement("div");
    document.body.append(raiz);
    const limpar = criarMontadorTelaInbox({
      aoAprovar: aprovar, aoRecusar: vi.fn(), aoDesfazer: vi.fn(), aoAtualizarContagem: vi.fn(),
    })(raiz, { caminho: "/inbox", estado: criarEstado(), http, navegar: vi.fn() });
    try {
      await aguardar();
      const lista = raiz.querySelector(".karu-propostas-pendentes-lista")!;
      const [cartao, deOutra] = lista.querySelectorAll(".karu-proposta");
      expect(lista.querySelectorAll("[data-proposta]")).toHaveLength(2);
      expect(lista.closest("#karu-propostas-projeto")?.nextElementSibling?.id).toBe("karu-inbox-view-body");
      expect(raiz.querySelector<HTMLElement>("#karu-inbox-view-body")?.hidden).toBe(false);
      expect(deOutra!.querySelector<HTMLButtonElement>(".karu-proposta-aprovar")!.disabled).toBe(true);
      expect(deOutra!.querySelector<HTMLButtonElement>(".karu-proposta-recusar")!.disabled).toBe(true);
      deOutra!.querySelector<HTMLButtonElement>(".karu-proposta-ver")!.click();
      expect(deOutra!.querySelector(".diff-line-add")?.textContent).toBe("+# Nova nota");
      expect(raiz.textContent).not.toContain("Aprovar todas");
      expect(raiz.querySelector(".card-prop-refino")).toBeNull();
      expect(cartao!.querySelector(".karu-proposta-tag")?.textContent).toBe(VOZ.propostaTag);
      cartao!.querySelector<HTMLButtonElement>(".karu-proposta-aprovar")!.click();
      await aguardar();
      expect(aprovar).toHaveBeenCalledWith("c");
    } finally {
      if (typeof limpar === "function") limpar();
      raiz.remove();
    }
  });

  it("mostra estado vazio sóbrio e não oferece organização quando não há capturas", async () => {
    const http = criarClienteHttpReal({ fetchImpl: async (input) => new Response(JSON.stringify(
      String(input).endsWith("/itens") ? { total: 0, itens: [] } : { propostas: [] },
    )) });
    const raiz = document.createElement("div");
    criarMontadorTelaInbox({
      aoAprovar: vi.fn(), aoRecusar: vi.fn(), aoDesfazer: vi.fn(), aoAtualizarContagem: vi.fn(),
    })(raiz, { caminho: "/inbox", estado: criarEstado(), http, navegar: vi.fn() });
    await aguardar();
    expect(raiz.textContent).toContain(VOZ.inboxVazioTitulo);
    expect((raiz.querySelector("#btn-executar-destilacao-ia") as HTMLButtonElement).disabled).toBe(true);
    expect(raiz.textContent).not.toMatch(/[🎉🥳]/u);
  });

  it("não anuncia sucesso quando a IA não cria proposta e permite tentar de novo", async () => {
    let rodadas = 0;
    const http = criarClienteHttpReal({ fetchImpl: async (input, init) => {
      const rota = String(input);
      if (rota.endsWith("/itens")) return new Response(JSON.stringify({ total: 1, itens: [{
        caminho: "inbox/compras.md", titulo: "Compras", texto: "Comprar leite",
        origem: "telegram", criado: "2026-11-22T20:10:00", autor: "usuario1", em_proposta: false,
      }] }));
      if (rota.endsWith("/propostas")) return new Response(JSON.stringify({ propostas: [] }));
      if (rota.endsWith("/curar") && init?.method === "POST") {
        rodadas += 1;
        return new Response(JSON.stringify({ itens_processados: 1, propostas_criadas: 0, propostas: [], tokens_total: 5,
          falhas: [{ caminho: "inbox/compras.md", motivo: "A triagem não devolveu saídas" }] }));
      }
      throw new Error(rota);
    } });
    const raiz = document.createElement("div");
    criarMontadorTelaInbox({
      aoAprovar: vi.fn(), aoRecusar: vi.fn(), aoDesfazer: vi.fn(), aoAtualizarContagem: vi.fn(),
    })(raiz, { caminho: "/inbox", estado: criarEstado(), http, navegar: vi.fn() });
    await aguardar();
    const organizar = (): HTMLButtonElement => raiz.querySelector("#btn-executar-destilacao-ia") as HTMLButtonElement;
    organizar().click();
    await aguardar();
    expect(rodadas).toBe(1);
    expect(raiz.querySelector("[role=status]")?.textContent).toContain("A triagem não devolveu saídas");
    expect(raiz.querySelector("[role=status]")?.textContent).not.toContain(VOZ.inboxOrganizada);
    expect(organizar().disabled).toBe(false);
    organizar().click();
    await aguardar();
    expect(rodadas).toBe(2);
  });

  it("mostra a falha de transporte do modelo e permite repetir na hora", async () => {
    let chamadas = 0;
    const http = criarClienteHttpReal({ fetchImpl: async (input, init) => {
      const rota = String(input);
      if (rota.endsWith("/itens")) return new Response(JSON.stringify({ total: 1, itens: [{
        caminho: "inbox/captura.md", titulo: "Captura", texto: "Comprar arroz",
        origem: "telegram", criado: "2026-11-22T10:00:00", autor: "usuario1", em_proposta: false,
        versao: "a".repeat(64),
      }] }));
      if (rota.endsWith("/propostas")) return new Response(JSON.stringify({ propostas: [] }));
      if (rota.endsWith("/curar") && init?.method === "POST") {
        chamadas += 1;
        return new Response(JSON.stringify({ itens_processados: 1, propostas_criadas: 0,
          falhas: [{ caminho: "inbox/captura.md", codigo: "modelo_indisponivel", motivo: VOZ.inboxModeloIndisponivel }],
        }));
      }
      throw new Error(rota);
    } });
    const raiz = document.createElement("div");
    criarMontadorTelaInbox({ aoAprovar: vi.fn(), aoRecusar: vi.fn(), aoDesfazer: vi.fn(), aoAtualizarContagem: vi.fn() })(
      raiz, { caminho: "/inbox", estado: criarEstado(), http, navegar: vi.fn() });
    await aguardar();
    const organizar = (): HTMLButtonElement => raiz.querySelector("#btn-executar-destilacao-ia") as HTMLButtonElement;
    organizar().click();
    await aguardar();
    expect(raiz.querySelector(".karu-inbox-status")?.textContent).toBe(VOZ.inboxModeloIndisponivel);
    organizar().click();
    await aguardar();
    expect(chamadas).toBe(2);
  });

  it("mantém as capturas visíveis se a consulta auxiliar de propostas falha", async () => {
    const http = criarClienteHttpReal({ fetchImpl: async (input) => {
      if (String(input).endsWith("/itens")) return new Response(JSON.stringify({ total: 1, itens: [{
        caminho: "inbox/captura.md", titulo: "Ideia", texto: "Texto humano",
        origem: "telegram", criado: "2026-11-22T10:00:00", autor: "usuario1", em_proposta: false,
        versao: "a".repeat(64),
      }] }));
      return new Response(JSON.stringify({ detail: "Falha" }), { status: 500 });
    } });
    const raiz = document.createElement("div");
    criarMontadorTelaInbox({
      aoAprovar: vi.fn(), aoRecusar: vi.fn(), aoDesfazer: vi.fn(), aoAtualizarContagem: vi.fn(),
    })(raiz, { caminho: "/inbox", estado: criarEstado(), http, navegar: vi.fn() });
    await aguardar();
    expect(raiz.querySelector("[data-captura]")?.textContent).toContain("Texto humano");
    expect(raiz.querySelector(".karu-propostas-pendentes-lista")?.textContent).toBe(VOZ.inboxFalhaPropostas);
  });

  it("mostra o resultado de uma aprovação antiga arquivada na retomada", async () => {
    let existe = true;
    const http = criarClienteHttpReal({ fetchImpl: async (input, init) => {
      const rota = String(input);
      if (rota.endsWith("/itens")) return new Response(JSON.stringify({ total: existe ? 1 : 0, itens: existe ? [{
        caminho: "inbox/legado.md", titulo: "Legado", texto: "Texto",
        origem: "telegram", criado: "2026-11-22T10:00:00", autor: "usuario1", em_proposta: false,
        versao: "a".repeat(64),
      }] : [] }));
      if (rota.endsWith("/propostas")) return new Response(JSON.stringify({ propostas: [] }));
      if (rota.endsWith("/curar") && init?.method === "POST") {
        existe = false;
        return new Response(JSON.stringify({ itens_processados: 0, propostas_criadas: 0,
          falhas: [], arquivadas: ["arquivo/usuario1/inbox-processado/legado.md"] }));
      }
      throw new Error(rota);
    } });
    const raiz = document.createElement("div");
    criarMontadorTelaInbox({
      aoAprovar: vi.fn(), aoRecusar: vi.fn(), aoDesfazer: vi.fn(), aoAtualizarContagem: vi.fn(),
    })(raiz, { caminho: "/inbox", estado: criarEstado(), http, navegar: vi.fn() });
    await aguardar();
    (raiz.querySelector("#btn-executar-destilacao-ia") as HTMLButtonElement).click();
    await aguardar();
    expect(raiz.querySelector("[role=status]")?.textContent).toBe(VOZ.inboxArquivada);
    expect(raiz.textContent).toContain(VOZ.inboxVazioTitulo);
  });

  it("Visualizar mostra a captura, Editar salva o texto humano e Descartar arquiva", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const navegar = vi.fn();
    let capturas = 1;
    let texto = "Pão com queijo";
    const chamadas: string[] = [];
    const http = criarClienteHttpReal({ fetchImpl: async (input, init) => {
      const rota = String(input);
      chamadas.push(`${init?.method ?? "GET"} ${rota}`);
      if (rota.endsWith("/itens")) return new Response(JSON.stringify({ total: capturas, itens: capturas ? [{
        caminho: "inbox/receita-pão.md", titulo: "Receita", texto,
        origem: "telegram", criado: "2026-11-22T20:10:00", autor: "usuario1", em_proposta: false,
        versao: "a".repeat(64),
      }] : [] }));
      if (rota.endsWith("/propostas")) return new Response(JSON.stringify({ propostas: [] }));
      if (rota.endsWith("/item") && init?.method === "PUT") {
        const corpo = JSON.parse(String(init.body)) as { caminho: string; texto: string; versao: string };
        expect(corpo.caminho).toBe("inbox/receita-pão.md");
        expect(corpo.versao).toBe("a".repeat(64));
        texto = corpo.texto;
        return new Response(JSON.stringify({ versao: "b".repeat(64) }));
      }
      if (rota.endsWith("/descartar") && init?.method === "POST") {
        expect(JSON.parse(String(init.body))).toEqual({ caminho: "inbox/receita-pão.md" });
        capturas = 0;
        return new Response(JSON.stringify({ arquivado: "arquivo/usuario1/inbox-processado/receita-pão.md" }));
      }
      throw new Error(rota);
    } });
    const raiz = document.createElement("div");
    criarMontadorTelaInbox({
      aoAprovar: vi.fn(), aoRecusar: vi.fn(), aoDesfazer: vi.fn(), aoAtualizarContagem: vi.fn(),
    })(raiz, { caminho: "/inbox", estado: criarEstado(), http, navegar });
    await aguardar();
    (raiz.querySelector(".btn-inbox-ver") as HTMLButtonElement).click();
    expect((raiz.querySelector(".karu-inbox-texto") as HTMLElement).hidden).toBe(false);
    (raiz.querySelector(".btn-inbox-editar") as HTMLButtonElement).click();
    const entrada = raiz.querySelector(".karu-inbox-editor-entrada") as HTMLTextAreaElement;
    entrada.value = "Pão de queijo";
    (raiz.querySelector(".karu-inbox-editor button") as HTMLButtonElement).click();
    await aguardar();
    expect(texto).toBe("Pão de queijo");
    expect(raiz.querySelector("[data-captura]")?.textContent).toContain("Pão de queijo");
    expect(navegar).not.toHaveBeenCalled();
    (raiz.querySelector(".btn-inbox-descartar") as HTMLButtonElement).click();
    await aguardar();
    expect(chamadas).toContain("PUT /api/v1/inbox/item");
    expect(chamadas).toContain("POST /api/v1/inbox/descartar");
    expect(raiz.textContent).toContain(VOZ.inboxVazioTitulo);
    vi.restoreAllMocks();
  });

  it("Recusar, Aprovar e Desfazer usam os recibos e recarregam os cartões", async () => {
    let pendentes = [proposta("a"), proposta("b")];
    let arquivada = false;
    const chamadas: string[] = [];
    const http = criarClienteHttpReal({ fetchImpl: async (input, init) => {
      const rota = String(input);
      chamadas.push(`${init?.method ?? "GET"} ${rota}`);
      if (rota.endsWith("/itens")) return new Response(JSON.stringify({ total: arquivada ? 0 : 1, itens: arquivada ? [] : [{
        caminho: "inbox/captura.md", titulo: "Ideia", texto: "Uma ideia importante.",
        origem: "telegram", criado: "2026-11-22T10:00:00", autor: "usuario1", em_proposta: pendentes.length > 0,
        versao: "a".repeat(64),
      }] }));
      if (rota.endsWith("/propostas") && init?.method === "GET") return new Response(JSON.stringify({ propostas: pendentes }));
      if (rota.endsWith("/recusar")) {
        pendentes = pendentes.filter(p => p.id !== "a");
        return new Response(JSON.stringify({ recibo: "recusa" }));
      }
      if (rota.endsWith("/aprovar")) {
        pendentes = [];
        arquivada = true;
        return new Response(JSON.stringify({ recibo: "aprovacao" }));
      }
      if (rota.endsWith("/desfazer")) return new Response(JSON.stringify({
        caminho: "usuario1/notas/a.md", versao: "v2", recibo: null, alterou: true,
      }));
      throw new Error(rota);
    } });
    const raiz = document.createElement("div");
    criarMontadorTelaInbox({
      aoAprovar: (id) => aprovarPropostaApi(http, id),
      aoRecusar: (id) => recusarPropostaApi(http, id),
      aoDesfazer: (recibo) => desfazerEscrita(http, recibo),
      aoAtualizarContagem: vi.fn(),
    })(raiz, { caminho: "/inbox", estado: criarEstado(), http, navegar: vi.fn() });
    await aguardar();
    const acao = (rotulo: string): HTMLButtonElement => {
      const botao = Array.from(raiz.querySelectorAll<HTMLButtonElement>("[data-proposta] button"))
        .find((b) => b.textContent?.includes(rotulo));
      if (!botao) throw new Error(rotulo);
      return botao;
    };
    acao(VOZ.propostaRecusar).click();
    await aguardar();
    expect(raiz.querySelector("[data-proposta='a']")).toBeNull();
    expect(chamadas).toContain("POST /api/v1/propostas/a/recusar");
    acao(VOZ.propostaAprovar).click();
    await aguardar();
    expect(arquivada).toBe(true);
    expect(raiz.querySelectorAll("[data-proposta]")).toHaveLength(0);
    const desfazer = Array.from(raiz.querySelectorAll<HTMLButtonElement>(".karu-inbox-recibo button"))
      .find((b) => b.textContent?.includes(VOZ.inboxDesfazer));
    desfazer?.click();
    await aguardar();
    expect(chamadas).toContain("POST /api/v1/escrita/desfazer");
  });

  it("mantém a lista e os botões operantes após aprovar, desfazer, recusar, descartar e organizar", async () => {
    let capturas = ["compras", "torneira"];
    let pendentes: ReturnType<typeof proposta>[] = [];
    const chamadas: string[] = [];
    const http = criarClienteHttpReal({ fetchImpl: async (input, init) => {
      const rota = String(input);
      const metodo = init?.method ?? "GET";
      chamadas.push(`${metodo} ${rota}`);
      const corpo = init?.body ? JSON.parse(String(init.body)) as { caminho?: string } : {};
      if (rota.endsWith("/itens")) return new Response(JSON.stringify({ total: capturas.length, itens: capturas.map((nome) => ({
        caminho: `inbox/${nome}.md`, titulo: nome, texto: `Texto ${nome}`,
        origem: "telegram", criado: "2026-11-22T10:00:00", autor: "usuario1",
        em_proposta: pendentes.some((p) => p.origem_inbox === `inbox/${nome}.md`), versao: "a".repeat(64),
      })) }));
      if (rota.endsWith("/propostas") && metodo === "GET") return new Response(JSON.stringify({ propostas: pendentes }));
      if (rota.endsWith("/curar")) {
        if (pendentes.length) return new Response(JSON.stringify({ itens_processados: 0, propostas_criadas: 0 }));
        const nome = capturas[0]!;
        pendentes = [{ ...proposta(nome), origem_inbox: `inbox/${nome}.md` }];
        return new Response(JSON.stringify({ itens_processados: 1, propostas_criadas: 1, falhas: [] }));
      }
      if (rota.endsWith("/aprovar")) {
        capturas = capturas.filter((nome) => !pendentes.some((p) => p.origem_inbox === `inbox/${nome}.md`));
        pendentes = [];
        return new Response(JSON.stringify({ recibo: "recibo", inbox_arquivada: "arquivo/usuario1/inbox-processado/compras.md" }));
      }
      if (rota.endsWith("/recusar")) { pendentes = []; return new Response(JSON.stringify({ recibo: "recusa" })); }
      if (rota.endsWith("/desfazer")) {
        capturas.unshift("compras");
        return new Response(JSON.stringify({ caminho: "compartilhado/Lista de compras.md", versao: "b".repeat(64), recibo: "desfeito", alterou: true }));
      }
      if (rota.endsWith("/descartar")) {
        capturas = capturas.filter((nome) => `inbox/${nome}.md` !== corpo.caminho);
        return new Response(JSON.stringify({ arquivado: "arquivo/usuario1/inbox-processado/compras.md" }));
      }
      throw new Error(rota);
    } });
    const raiz = document.createElement("div");
    const confirmar = vi.spyOn(window, "confirm").mockReturnValue(true);
    criarMontadorTelaInbox({
      aoAprovar: (id) => aprovarPropostaApi(http, id),
      aoRecusar: (id) => recusarPropostaApi(http, id),
      aoDesfazer: (recibo) => desfazerEscrita(http, recibo),
      aoAtualizarContagem: vi.fn(),
    })(raiz, { caminho: "/inbox", estado: criarEstado(), http, navegar: vi.fn() });
    await aguardar();
    const cartao = (nome: string): HTMLElement => raiz.querySelector(`[data-captura='inbox/${nome}.md']`) as HTMLElement;
    const clicar = (nome: string, seletor: string): void => (cartao(nome).querySelector(seletor) as HTMLButtonElement).click();
    raiz.querySelector<HTMLButtonElement>("#btn-executar-destilacao-ia")!.click();
    await aguardar();
    (raiz.querySelector("[data-proposta] .karu-proposta-aprovar") as HTMLButtonElement).click();
    await aguardar();
    expect(cartao("compras")).toBeNull();
    expect(cartao("torneira")).not.toBeNull();
    expect(raiz.querySelectorAll("[data-captura]")).toHaveLength(1);
    clicar("torneira", ".btn-inbox-ver");
    expect((cartao("torneira").querySelector(".karu-inbox-texto") as HTMLElement).hidden).toBe(false);
    clicar("torneira", ".btn-inbox-editar");
    expect((cartao("torneira").querySelector(".karu-inbox-editor") as HTMLElement).hidden).toBe(false);
    (raiz.querySelector(".karu-inbox-recibo button") as HTMLButtonElement).click();
    await aguardar();
    expect(cartao("compras")).not.toBeNull();
    clicar("compras", ".btn-inbox-descartar");
    await aguardar();
    expect(cartao("compras")).toBeNull();
    raiz.querySelector<HTMLButtonElement>("#btn-executar-destilacao-ia")!.click();
    await aguardar();
    (raiz.querySelector("[data-proposta] .karu-proposta-recusar") as HTMLButtonElement).click();
    await aguardar();
    expect(cartao("torneira")).not.toBeNull();
    raiz.querySelector<HTMLButtonElement>("#btn-executar-destilacao-ia")!.click();
    await aguardar();
    expect(raiz.querySelectorAll("[data-proposta]")).toHaveLength(1);
    expect(chamadas.filter((c) => c === "POST /api/v1/inbox/curar")).toHaveLength(6);
    confirmar.mockRestore();
  });
  it("edita proposta, protege a voz humana e mantém cada saída no mesmo painel", async () => {
    const versao = "a".repeat(64);
    let pendentes = [
      { ...proposta("conhecimento"), caminho: "usuario1/notas/ideia.md", origem_inbox: "inbox/mista.md", id_captura: "grupo1", grupo_total: 2, classe_inbox: "conhecimento", depois: "# Ideia\n\n## Nas minhas palavras\n\nTexto humano\n\n## Complemento da IA\n\nIdeia", versao },
      { ...proposta("outra"), origem_inbox: "inbox/outra.md", id_captura: "grupo2", grupo_total: 1, classe_inbox: "acao", depois: "Outra", versao },
      { ...proposta("acao"), caminho: "usuario1/tarefas.md", origem_inbox: "inbox/mista.md", id_captura: "grupo1", grupo_total: 2, classe_inbox: "acao", depois: "# Tarefas\n- [ ] Fazer", versao },
    ];
    const chamadas: string[] = [];
    const http = criarClienteHttpReal({ fetchImpl: async (input, init) => {
      const rota = String(input);
      chamadas.push(`${init?.method ?? "GET"} ${rota}`);
      if (rota.endsWith("/itens")) return new Response(JSON.stringify({ total: 0, itens: [] }));
      if (rota.endsWith("/propostas") && (init?.method ?? "GET") === "GET") return new Response(JSON.stringify({ propostas: pendentes }));
      if (rota.endsWith("/editar")) {
        const corpo = JSON.parse(String(init?.body)) as { caminho: string; conteudo: string; versao: string };
        if (corpo.conteudo.includes("Texto adulterado")) return new Response(JSON.stringify({ detail: "A voz humana da captura precisa ser copiada sem alteração" }), { status: 400 });
        expect(corpo.caminho).toBe("usuario1/notas/ideia-revista.md");
        expect(corpo.versao).toBe(versao);
        const antiga = pendentes.find((p) => p.id === "conhecimento")!;
        pendentes = pendentes.filter((p) => p.id !== "conhecimento");
        pendentes.push({ ...antiga, id: "nova", caminho: corpo.caminho, depois: corpo.conteudo });
        return new Response(JSON.stringify({ id: "nova", recibo: "recusa" }));
      }
      throw new Error(rota);
    } });
    const raiz = document.createElement("div");
    criarMontadorTelaInbox({
      aoAprovar: vi.fn(async (id: string) => { pendentes = pendentes.filter((p) => p.id !== id); return { ok: true as const, recibo: "aprovado" }; }),
      aoRecusar: vi.fn(), aoDesfazer: vi.fn(), aoAtualizarContagem: vi.fn(),
    })(raiz, { caminho: "/inbox", estado: criarEstado(), http, navegar: vi.fn() });
    await aguardar();
    expect(Array.from(raiz.querySelectorAll<HTMLElement>("[data-proposta]")).map((e) => e.dataset["proposta"])).toEqual(["conhecimento", "outra", "acao"]);
    (raiz.querySelector("[data-proposta='conhecimento'] .karu-proposta-editar") as HTMLButtonElement).click();
    const editor = raiz.querySelector("[data-proposta='conhecimento'] .karu-inbox-proposta-editor") as HTMLElement;
    expect(editor.hidden).toBe(false);
    const caminho = editor.querySelector("input") as HTMLInputElement;
    const texto = editor.querySelector("textarea") as HTMLTextAreaElement;
    caminho.value = "usuario1/notas/ideia-revista.md";
    texto.value = texto.value.replace("Texto humano", "Texto adulterado");
    (editor.querySelector("button") as HTMLButtonElement).click();
    await aguardar();
    expect(raiz.querySelector("[role=status]")?.textContent).toBe(VOZ.inboxVozHumanaIntocavel);
    texto.value = texto.value.replace("Texto adulterado", "Texto humano").replace("Ideia", "Ideia revista");
    (editor.querySelector("button") as HTMLButtonElement).click();
    await aguardar();
    expect(chamadas).toContain("POST /api/v1/propostas/conhecimento/editar");
    expect(raiz.querySelector("[data-proposta='conhecimento']")).toBeNull();
    (raiz.querySelector("[data-proposta='acao'] .karu-proposta-aprovar") as HTMLButtonElement).click();
    await aguardar();
    expect(raiz.querySelectorAll(".karu-inbox-recibo")).toHaveLength(1);
    expect(raiz.querySelector(".karu-inbox-status")?.textContent).toBe(VOZ.propostaAprovada);
    expect(raiz.querySelector("[data-proposta='nova']")).not.toBeNull();
  });
});
