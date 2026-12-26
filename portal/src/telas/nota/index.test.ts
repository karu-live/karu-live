import { beforeEach, describe, expect, it, vi } from "vitest";
import contratoArvore from "../../../../tests/contrato/fixtures/api-arvore.json";
import contratoNota from "../../../../tests/contrato/fixtures/api-nota.json";
import type { RespostaArvoreCofre, RespostaNotaCofre } from "../../nucleo/api";
import { criarClienteHttpCofreFalso } from "../../nucleo/cliente-falso-cofre";
import { criarClienteHttpReal } from "../../nucleo/cliente-http";
import { criarEstado } from "../../nucleo/estado";
import { criarIndiceNotasCofre } from "../../nucleo/indice-cofre";
import { criarRoteadorHash } from "../../nucleo/roteador";
import { COFRE_EXEMPLO } from "../../dados/cofre-exemplo";
import { montarTelaNaoEncontrada } from "../nao-encontrada";
import { criarMontadorTelaNota, extrairCaminhoNotaDaRota, separarTituloECorpo } from "./index";

async function aguardarMicrotarefas(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 0));
}

describe("separarTituloECorpo", () => {
  const base = {
    caminho: "usuario1/notas/Exemplo.md",
    frontmatter: { tipo: "nota", ambiente: "usuario1", autor: "usuario1", criado: null, origem: null },
  };

  it("tira o `# Título` do começo e devolve como título", () => {
    const { titulo, corpo } = separarTituloECorpo({ ...base, corpo: "# Exemplo\n\nTexto." });
    expect(titulo).toBe("Exemplo");
    expect(corpo).toBe("Texto.");
  });

  it("usa o nome do arquivo quando a nota não começa com um título", () => {
    const { titulo, corpo } = separarTituloECorpo({ ...base, corpo: "Só texto, sem título." });
    expect(titulo).toBe("Exemplo");
    expect(corpo).toBe("Só texto, sem título.");
  });

  it("não confunde um subtítulo (`##`) com o título", () => {
    const { titulo } = separarTituloECorpo({ ...base, corpo: "## Seção\n\nTexto." });
    expect(titulo).toBe("Exemplo");
  });
});

describe("tela de nota (#/nota/<caminho>)", () => {
  it("abre uma fonte da raiz sem oferecer edição ou arquivamento", async () => {
    const caminho = "fontes/Artigo.md";
    const nota = {
      ...contratoNota,
      caminho,
      frontmatter: { ...contratoNota.frontmatter, tipo: "fonte" },
      corpo: "# Artigo\n\n## Nas minhas palavras",
    };
    const http = criarClienteHttpReal({
      fetchImpl: async () => new Response(JSON.stringify(nota), { status: 200 }),
    });
    const raiz = document.getElementById("raiz")!;
    window.location.hash = "#/nota/fontes/Artigo.md";
    const roteador = criarRoteadorHash({
      alvo: raiz, estado: criarEstado(), http,
      rotas: [{
        caminho: "/nota", titulo: "Nota", aceitaSubrotas: true,
        montar: criarMontadorTelaNota({ aoSalvarNota: vi.fn(), aoArquivarNota: vi.fn() }),
      }],
      naoEncontrada: montarTelaNaoEncontrada,
    });
    roteador.iniciar();
    await aguardarMicrotarefas();

    expect(raiz.querySelector("[data-tela=nota]")?.getAttribute("data-caminho")).toBe(caminho);
    expect(raiz.querySelector(".karu-nota-editar")).toBeNull();
    expect(raiz.querySelector(".karu-nota-arquivar")).toBeNull();
    roteador.destruir();
  });

  it("abre a ficha de um documento do Telegram com o link do anexo, só para leitura", async () => {
    const sha = "b".repeat(64);
    const caminho = "fontes/Relatório do mês.md";
    const nota = {
      ...contratoNota,
      caminho,
      frontmatter: { ...contratoNota.frontmatter, tipo: "fonte", origem: "telegram" },
      corpo:
        "# Relatório do mês\n\n## Nas minhas palavras\n\nrelatorio.pdf\n\n## Complemento da IA\n\n" +
        `- **Tamanho:** 1024 bytes\n- **SHA-256:** \`${sha}\`\n- **Anexo:** [Abrir arquivo](/api/v1/anexos/${sha}.pdf)\n`,
    };
    const http = criarClienteHttpReal({
      fetchImpl: async () => new Response(JSON.stringify(nota), { status: 200 }),
    });
    const raiz = document.getElementById("raiz")!;
    window.location.hash = "#/nota/fontes/Relat%C3%B3rio%20do%20m%C3%AAs.md";
    const roteador = criarRoteadorHash({
      alvo: raiz, estado: criarEstado(), http,
      rotas: [{
        caminho: "/nota", titulo: "Nota", aceitaSubrotas: true,
        montar: criarMontadorTelaNota({ aoSalvarNota: vi.fn(), aoArquivarNota: vi.fn() }),
      }],
      naoEncontrada: montarTelaNaoEncontrada,
    });
    roteador.iniciar();
    await aguardarMicrotarefas();

    expect(raiz.querySelector("[data-tela=nota]")?.getAttribute("data-caminho")).toBe(caminho);
    const anexo = Array.from(raiz.querySelectorAll("a")).find((a) => a.textContent === "Abrir arquivo");
    expect(anexo?.getAttribute("href")).toBe(`/api/v1/anexos/${sha}.pdf`);
    expect(raiz.querySelector(".karu-nota-editar")).toBeNull();
    expect(raiz.querySelector(".karu-nota-arquivar")).toBeNull();
    roteador.destruir();
  });

  it("abre pelo wikilink e usa o caminho real da árvore e da nota para editar e marcar tarefa", async () => {
    const origem = "usuario1/notas/Origem.md";
    const destino = "usuario1/notas/Café — verão.md";
    const arvore: RespostaArvoreCofre = {
      ambientes: [{
        nome: "usuario1", estado: "pessoa", pessoa: null, notas: [],
        pastas: [{
          nome: "notas", caminho: "usuario1/notas", pastas: [],
          notas: [{ caminho: origem, titulo: "Origem" }, { caminho: destino, titulo: "Café — verão" }],
        }],
      }],
    };
    const indice = criarIndiceNotasCofre(arvore);
    const frontmatter = { tipo: "nota", ambiente: "usuario1", autor: "usuario1", criado: null, origem: null };
    const notas: Record<string, RespostaNotaCofre> = {
      [origem]: { caminho: origem, frontmatter, corpo: "# Origem\n\n[[Café — verão]]" },
      [destino]: {
        caminho: destino, frontmatter, corpo: "# Café — verão\n\n- [ ] Revisar",
        conteudo: "---\ntipo: nota\nambiente: usuario1\nautor: usuario1\ncriado: 2026-11-19\norigem: portal\n---\n\n# Café — verão\n\n- [ ] Revisar",
        versao: "versao-1",
      },
    };
    const lidos: string[] = [];
    const http = criarClienteHttpReal({ fetchImpl: async (input) => {
      const url = new URL(String(input), "http://karu.local");
      const caminho = url.searchParams.get("caminho") ?? "";
      lidos.push(caminho);
      const nota = notas[caminho];
      return new Response(JSON.stringify(nota ?? { detail: "Não encontrada" }), { status: nota ? 200 : 404 });
    } });
    const salvar = vi.fn(async (_caminho: string, _conteudo: string, _versao: string) =>
      ({ ok: true as const, versao: "versao-2" }));
    const marcar = vi.fn(async (
      _caminho: string, _texto: string, _linha: number, _versao: string, _concluida: boolean,
    ) => ({ ok: true as const, recibo: "" }));
    const raiz = document.getElementById("raiz")!;
    window.location.hash = "#/nota/usuario1/notas/Origem.md";
    const roteador = criarRoteadorHash({
      alvo: raiz, estado: criarEstado(), http,
      rotas: [{ caminho: "/nota", titulo: "Nota", aceitaSubrotas: true,
        montar: criarMontadorTelaNota({
          obterIndice: () => indice, aoSalvarNota: salvar, aoMarcarTarefa: marcar,
        }) }],
      naoEncontrada: montarTelaNaoEncontrada,
    });
    roteador.iniciar();
    await aguardarMicrotarefas();
    const link = raiz.querySelector<HTMLAnchorElement>("a.karu-wikilink")!;
    expect(link.dataset["caminhoNota"]).toBe(destino);
    expect(link.getAttribute("href")).toContain("Caf%C3%A9%20%E2%80%94%20ver%C3%A3o.md");
    link.click();
    await aguardarMicrotarefas();
    expect(lidos.at(-1)).toBe(destino);
    expect(lidos.every((caminho) => caminho === origem || caminho === destino)).toBe(true);
    expect(raiz.querySelector('[data-tela="nota"]')?.getAttribute("data-caminho")).toBe(destino);
    raiz.querySelector<HTMLInputElement>(".karu-item-tarefa-caixa")!.click();
    expect(marcar.mock.calls[0]?.[0]).toBe(destino);
    await aguardarMicrotarefas();
    raiz.querySelector<HTMLButtonElement>(".karu-nota-editar")!.click();
    const area = raiz.querySelector<HTMLTextAreaElement>("textarea")!;
    area.value += "\nTexto novo.";
    area.dispatchEvent(new Event("input", { bubbles: true }));
    raiz.querySelector<HTMLButtonElement>(".karu-editor-salvar")!.click();
    await aguardarMicrotarefas();
    expect(salvar.mock.calls[0]?.[0]).toBe(destino);
    roteador.destruir();
  });

  it("resolve uma hash com escape duplo pela árvore e rejeita escape inválido", async () => {
    const caminho = "usuario1/notas/Café — verão.md";
    const indice = criarIndiceNotasCofre({
      ambientes: [{ nome: "usuario1", estado: "pessoa", pessoa: null, notas: [{ caminho, titulo: "Café — verão" }], pastas: [] }],
    });
    const lidos: string[] = [];
    const http = criarClienteHttpReal({ fetchImpl: async (input) => {
      lidos.push(String(input));
      return new Response(JSON.stringify({
        caminho, frontmatter: { tipo: "nota", ambiente: "usuario1", autor: "usuario1", criado: null, origem: null },
        corpo: "# Café — verão",
      }));
    } });
    const raiz = document.getElementById("raiz")!;
    const montar = criarMontadorTelaNota({ obterIndice: () => indice });
    const contexto = { caminho: "/nota/usuario1/notas/Caf%25C3%25A9%20%25E2%2580%2594%20ver%25C3%25A3o.md",
      estado: criarEstado(), http, navegar: vi.fn() };
    const limpar = montar(raiz, contexto);
    await aguardarMicrotarefas();
    expect(lidos).toEqual([`/api/v1/cofre/nota?caminho=${encodeURIComponent(caminho)}`]);
    if (limpar) limpar();
    expect(extrairCaminhoNotaDaRota("/nota/usuario1/notas/Caf%C3%A9%ZZ.md")).toBe("");
    const limparInvalida = montar(raiz, { ...contexto, caminho: "/nota/usuario1/notas/Caf%C3%A9%ZZ.md" });
    await aguardarMicrotarefas();
    expect(lidos).toHaveLength(1);
    if (limparInvalida) limparInvalida();
  });

  it("inicia no título, mantém informações no rodapé e abre a edição pela barra lateral", async () => {
    const raiz = document.createElement("div");
    const nota = { ...contratoNota, versao: "versao-teste", conteudo: "# Fermentação natural\n\nTexto." };
    const limpar = criarMontadorTelaNota({
      aoSalvarNota: async () => ({ ok: false, falha: "generica" }),
    })(raiz, {
      caminho: "/nota/usuario1/notas/Fermenta%C3%A7%C3%A3o%20natural.md",
      estado: criarEstado(),
      http: criarClienteHttpReal({ fetchImpl: async () => new Response(JSON.stringify(nota), { status: 200 }) }),
      navegar: () => undefined,
    });
    await aguardarMicrotarefas();
    const cabecalho = raiz.querySelector(".karu-nota-cabecalho")!;
    expect(cabecalho.children).toHaveLength(1);
    expect(cabecalho.querySelector("h1")?.textContent).toBe("Fermentação natural");
    expect(cabecalho.querySelector("dl, .karu-nota-selo, code")).toBeNull();
    expect(raiz.querySelector<HTMLDetailsElement>("footer details")?.open).toBe(false);
    const editar = raiz.querySelector<HTMLButtonElement>('[role="toolbar"] .karu-nota-editar')!;
    expect(editar.getAttribute("aria-label")).toBe("Editar");
    editar.click();
    expect(raiz.querySelector<HTMLTextAreaElement>("textarea")?.value).toBe(nota.conteudo);
    if (limpar) limpar();
  });

  beforeEach(() => {
    window.location.hash = "";
    document.body.innerHTML = '<div id="raiz"></div>';
  });

  it("restaura o rascunho com sua versão base e mostra conflito se o arquivo mudou", async () => {
    const raiz = document.getElementById("raiz")!;
    let rascunho: { conteudo: string; versao: string } | undefined = { conteudo: "Meu rascunho", versao: "antiga" };
    const aoSalvarNota = vi.fn(async () => ({ ok: true as const, versao: "depois" }));
    const limpar = criarMontadorTelaNota({ obterRascunho: () => rascunho, aoLimparRascunho: () => { rascunho = undefined; }, aoSalvarNota })(raiz, {
      caminho: "/nota/usuario1/notas/Exemplo.md", estado: criarEstado(), navegar: () => undefined,
      http: criarClienteHttpReal({ fetchImpl: async () => new Response(JSON.stringify({ ...contratoNota, caminho: "usuario1/notas/Exemplo.md", conteudo: "Texto remoto", versao: "nova" }), { status: 200 }) }),
    });
    await aguardarMicrotarefas();
    expect(raiz.querySelector('[data-estado="conflito"]')).not.toBeNull();
    expect(raiz.querySelector<HTMLTextAreaElement>('textarea')?.value).toBe("Meu rascunho");
    expect(aoSalvarNota).not.toHaveBeenCalled();
    raiz.querySelector<HTMLButtonElement>('.karu-editor-ver-nova')!.click();
    await aguardarMicrotarefas();
    expect(raiz.querySelector('[data-tela="nota"]')).not.toBeNull();
    expect(raiz.querySelector('textarea')).toBeNull();
    if (limpar) limpar();
  });

  it("um salvamento que termina após sair da nota não substitui a tela atual", async () => {
    const raiz = document.getElementById("raiz")!;
    let resolver!: (resultado: { ok: true }) => void;
    const limpar = criarMontadorTelaNota({ aoSalvarNota: () => new Promise((r) => { resolver = r; }) })(raiz, {
      caminho: "/nota/usuario1/notas/Exemplo.md", estado: criarEstado(), navegar: () => undefined,
      http: criarClienteHttpReal({ fetchImpl: async () => new Response(JSON.stringify({ ...contratoNota, conteudo: "texto", versao: "v1" }), { status: 200 }) }),
    });
    await aguardarMicrotarefas();
    raiz.querySelector<HTMLButtonElement>('.karu-nota-editar')!.click();
    raiz.querySelector<HTMLButtonElement>('.karu-editor-salvar')!.click();
    if (limpar) limpar();
    raiz.textContent = "Outra tela";
    resolver({ ok: true }); await aguardarMicrotarefas();
    expect(raiz.textContent).toBe("Outra tela");
  });

  it("abre uma nota do cofre de exemplo mostrando ambiente, autor, markdown e wikilinks", async () => {
    const raiz = document.getElementById("raiz") as HTMLElement;
    const indice = criarIndiceNotasCofre(COFRE_EXEMPLO.arvore);
    const http = criarClienteHttpCofreFalso();

    window.location.hash = "#/nota/usuario1/notas/Fermenta%C3%A7%C3%A3o%20natural.md";

    const roteador = criarRoteadorHash({
      alvo: raiz,
      estado: criarEstado(),
      http,
      rotas: [
        {
          caminho: "/nota",
          titulo: "Nota",
          aceitaSubrotas: true,
          montar: criarMontadorTelaNota({ obterIndice: () => indice }),
        },
      ],
      naoEncontrada: montarTelaNaoEncontrada,
    });

    roteador.iniciar();
    await aguardarMicrotarefas();

    const notaEl = raiz.querySelector('[data-tela="nota"]');
    expect(notaEl).not.toBeNull();
    expect(notaEl?.querySelector('[data-campo="ambiente"] dd')?.textContent).toBe("usuario1");
    expect(notaEl?.querySelector('[data-campo="autor"] dd')?.textContent).toBe("usuario1");
    expect(notaEl?.textContent).toContain("Meu primeiro fermento ficou ativo em cinco dias.");

    const linkFarinhas = Array.from(notaEl?.querySelectorAll("a.karu-wikilink") ?? []).find(
      (a) => a.textContent === "Farinhas",
    );
    expect(linkFarinhas?.getAttribute("href")).toBe("#/nota/usuario1/notas/Farinhas.md");
    expect(linkFarinhas?.getAttribute("data-wikilink-existe")).toBe("true");

    roteador.destruir();
  });

  it("mostra tela de erro quando a nota não existe", async () => {
    const raiz = document.getElementById("raiz") as HTMLElement;
    const http = criarClienteHttpCofreFalso();

    window.location.hash = "#/nota/usuario1/notas/NaoExiste.md";

    const roteador = criarRoteadorHash({
      alvo: raiz,
      estado: criarEstado(),
      http,
      rotas: [
        {
          caminho: "/nota",
          titulo: "Nota",
          aceitaSubrotas: true,
          montar: criarMontadorTelaNota(),
        },
      ],
      naoEncontrada: montarTelaNaoEncontrada,
    });

    roteador.iniciar();
    await aguardarMicrotarefas();

    const erroEl = raiz.querySelector('[data-tela="nota-erro"]');
    expect(erroEl).not.toBeNull();
    expect(erroEl?.textContent).toContain("usuario1/notas/NaoExiste.md");

    roteador.destruir();
  });

  it("sinaliza wikilink para nota inexistente e abre tela de erro ao navegar por ele", async () => {
    const raiz = document.getElementById("raiz") as HTMLElement;
    const indice = criarIndiceNotasCofre(COFRE_EXEMPLO.arvore);
    const http = criarClienteHttpCofreFalso({
      arvore: COFRE_EXEMPLO.arvore,
      notas: {
        ...COFRE_EXEMPLO.notas,
        "usuario1/notas/TesteLinkQuebrado.md": {
          caminho: "usuario1/notas/TesteLinkQuebrado.md",
          frontmatter: {
            tipo: "nota",
            ambiente: "usuario1",
            autor: "usuario1",
            criado: "2026-11-17T21:00",
            origem: "portal",
          },
          corpo: "Link quebrado: [[Nota Fantasma]].",
        },
      },
    });

    window.location.hash = "#/nota/usuario1/notas/TesteLinkQuebrado.md";

    const roteador = criarRoteadorHash({
      alvo: raiz,
      estado: criarEstado(),
      http,
      rotas: [
        {
          caminho: "/nota",
          titulo: "Nota",
          aceitaSubrotas: true,
          montar: criarMontadorTelaNota({ obterIndice: () => indice }),
        },
      ],
      naoEncontrada: montarTelaNaoEncontrada,
    });

    roteador.iniciar();
    await aguardarMicrotarefas();

    const linkQuebrado = raiz.querySelector(
      'a.karu-wikilink[data-wikilink-existe="false"]',
    ) as HTMLAnchorElement;
    expect(linkQuebrado).not.toBeNull();
    expect(linkQuebrado.textContent).toBe("Nota Fantasma");

    linkQuebrado.click();
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    await aguardarMicrotarefas();

    const erroEl = raiz.querySelector('[data-tela="nota-erro"]');
    expect(erroEl).not.toBeNull();
    expect(erroEl?.textContent).toContain("Nota Fantasma.md");

    roteador.destruir();
  });

  it("renderiza nota do fixture de contrato da API com índice do contrato", async () => {
    const raiz = document.getElementById("raiz") as HTMLElement;
    const indice = criarIndiceNotasCofre(contratoArvore as RespostaArvoreCofre);
    const http = criarClienteHttpReal({
      fetchImpl: async () =>
        new Response(JSON.stringify(contratoNota), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
    });

    window.location.hash = "#/nota/usuario1/notas/Fermenta%C3%A7%C3%A3o%20natural.md";

    const roteador = criarRoteadorHash({
      alvo: raiz,
      estado: criarEstado(),
      http,
      rotas: [
        {
          caminho: "/nota",
          titulo: "Nota",
          aceitaSubrotas: true,
          montar: criarMontadorTelaNota({ obterIndice: () => indice }),
        },
      ],
      naoEncontrada: montarTelaNaoEncontrada,
    });

    roteador.iniciar();
    await aguardarMicrotarefas();

    const notaEl = raiz.querySelector('[data-tela="nota"]');
    expect(notaEl).not.toBeNull();
    expect(notaEl?.querySelector("h1")?.textContent).toBe("Fermentação natural");
    expect(notaEl?.querySelector('[data-campo="ambiente"] dd')?.textContent).toBe("usuario1");
    expect(notaEl?.querySelectorAll('a.karu-wikilink[data-wikilink-existe="true"]')).toHaveLength(2);

    roteador.destruir();
  });

  it("aceita nota com campos de frontmatter nulos", async () => {
    const raiz = document.getElementById("raiz") as HTMLElement;
    const http = criarClienteHttpReal({
      fetchImpl: async () =>
        new Response(
          JSON.stringify({
            caminho: "usuario1/notas/SemFrontmatter.md",
            frontmatter: {
              tipo: null,
              ambiente: null,
              autor: null,
              criado: null,
              origem: null,
            },
            corpo: "# Sem frontmatter\n\nTexto simples.",
          }),
          { status: 200 },
        ),
    });

    window.location.hash = "#/nota/usuario1/notas/SemFrontmatter.md";

    const roteador = criarRoteadorHash({
      alvo: raiz,
      estado: criarEstado(),
      http,
      rotas: [
        {
          caminho: "/nota",
          titulo: "Nota",
          aceitaSubrotas: true,
          montar: criarMontadorTelaNota(),
        },
      ],
      naoEncontrada: montarTelaNaoEncontrada,
    });

    roteador.iniciar();
    await aguardarMicrotarefas();

    const notaEl = raiz.querySelector('[data-tela="nota"]');
    expect(notaEl).not.toBeNull();
    expect(notaEl?.querySelector('[data-campo="ambiente"] dd')?.textContent).toBe("—");
    expect(notaEl?.querySelector('[data-campo="autor"] dd')?.textContent).toBe("—");
    expect(notaEl?.textContent).toContain("Texto simples.");

    roteador.destruir();
  });

  it("mostra tela de erro amigável para resposta fora do contrato", async () => {
    const raiz = document.getElementById("raiz") as HTMLElement;
    const http = criarClienteHttpReal({
      fetchImpl: async () =>
        new Response(JSON.stringify({ caminho: "x.md", corpo: 123, inesperado: true }), {
          status: 200,
        }),
    });

    window.location.hash = "#/nota/usuario1/notas/Quebrada.md";

    const roteador = criarRoteadorHash({
      alvo: raiz,
      estado: criarEstado(),
      http,
      rotas: [
        {
          caminho: "/nota",
          titulo: "Nota",
          aceitaSubrotas: true,
          montar: criarMontadorTelaNota(),
        },
      ],
      naoEncontrada: montarTelaNaoEncontrada,
    });

    roteador.iniciar();
    await aguardarMicrotarefas();

    expect(raiz.querySelector('[data-tela="nota"]')).toBeNull();
    const erroEl = raiz.querySelector('[data-tela="nota-erro"]');
    expect(erroEl).not.toBeNull();
    expect(erroEl?.textContent).toContain("Algo veio diferente do que eu esperava");

    roteador.destruir();
  });

  it.each([
    { status: 400, detalheTecnico: "Traceback interno 400", esperado: "Esse caminho não funcionou" },
    { status: 404, detalheTecnico: "Arquivo /cofre/x ausente", esperado: "Não achei essa nota" },
    { status: 500, detalheTecnico: "OSError errno 13", esperado: "Não consegui falar com o seu cofre agora" },
  ])("mostra tela de erro amigável sem detalhe técnico para HTTP $status", async ({ status, detalheTecnico, esperado }) => {
    const raiz = document.getElementById("raiz") as HTMLElement;
    const http = criarClienteHttpReal({
      fetchImpl: async () => new Response(JSON.stringify({ detail: detalheTecnico }), { status }),
    });

    window.location.hash = "#/nota/usuario1/notas/Teste.md";

    const roteador = criarRoteadorHash({
      alvo: raiz,
      estado: criarEstado(),
      http,
      rotas: [
        {
          caminho: "/nota",
          titulo: "Nota",
          aceitaSubrotas: true,
          montar: criarMontadorTelaNota(),
        },
      ],
      naoEncontrada: montarTelaNaoEncontrada,
    });

    roteador.iniciar();
    await aguardarMicrotarefas();

    const erroEl = raiz.querySelector('[data-tela="nota-erro"]');
    expect(erroEl).not.toBeNull();
    expect(erroEl?.textContent).toContain(esperado);
    expect(erroEl?.textContent).not.toContain(detalheTecnico);

    roteador.destruir();
  });
});
