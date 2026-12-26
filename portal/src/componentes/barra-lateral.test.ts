import { beforeEach, describe, expect, it, vi } from "vitest";
import type { RespostaArvoreCofre } from "../nucleo/api";
import { criarEstado } from "../nucleo/estado";
import { VOZ } from "../voz";
import { montarBarraLateral } from "./barra-lateral";

const ARVORE: RespostaArvoreCofre = {
  ambientes: [
    {
      nome: "compartilhado",
      estado: "compartilhado",
      pessoa: null,
      notas: [],
      pastas: [
        {
          nome: "notas",
          caminho: "compartilhado/notas",
          pastas: [],
          notas: [{ caminho: "compartilhado/notas/Casa.md", titulo: "Casa" }],
        },
      ],
    },
  ],
};

describe("montarBarraLateral", () => {
  it.each([undefined, "https://karu.example"])("Voltar ao site é opcional e Sair fica no painel de apoio (%s)", site => {
    const lateral = document.createElement("aside");
    const controle = montarBarraLateral(lateral, { estado: criarEstado(), aoSelecionarNota: vi.fn(), aoNavegar: vi.fn(), site });
    expect(lateral.querySelector(".karu-lateral-sair")).toBeNull();
    expect(lateral.querySelector(".karu-voltar-site")?.getAttribute("href")).toBe(site);
    controle.destruir();
  });

  it.each(["javascript:alert(1)", "//karu.example", "https://usuario:senha@karu.example"])("não mostra link inseguro: %s", site => {
    const lateral = document.createElement("aside");
    const controle = montarBarraLateral(lateral, { estado: criarEstado(), aoSelecionarNota: vi.fn(), aoNavegar: vi.fn(), site });
    expect(lateral.querySelector(".karu-voltar-site")).toBeNull();
    expect(lateral.querySelector(".karu-lateral-acesso")).toBeNull(); controle.destruir();
  });
  it("recolhe/expande pelo topo, limpa o filtro e acompanha cliques nas pastas", () => {
    const lateral = document.createElement("aside"); document.body.append(lateral);
    const controle = montarBarraLateral(lateral, { estado: criarEstado(), aoSelecionarNota: vi.fn(), aoNavegar: vi.fn() });
    const botao = lateral.querySelector(".karu-pastas-todas") as HTMLButtonElement;
    expect(botao.disabled).toBe(true); controle.mostrarArvore(ARVORE);
    expect(botao.disabled).toBe(false); expect(botao.title).toBe(VOZ.expandirPastas);
    expect(lateral.querySelector('[aria-expanded="true"]')).toBeNull();
    const busca = lateral.querySelector('input[type="search"]') as HTMLInputElement;
    busca.value = "Casa"; busca.dispatchEvent(new Event("input")); botao.click();
    expect(busca.value).toBe("");
    expect(botao.title).toBe(VOZ.recolherPastas); botao.click();
    expect(lateral.querySelector('[aria-expanded="true"]')).toBeNull();
    expect(botao.title).toBe(VOZ.expandirPastas);
    (lateral.querySelector(".karu-arvore-ambiente-botao") as HTMLButtonElement).click();
    expect(botao.title).toBe(VOZ.recolherPastas);
    controle.mostrarErro("Erro", "Tente de novo"); expect(botao.disabled).toBe(true);
    controle.destruir();
  });
  beforeEach(() => {
    document.body.innerHTML = '<div id="lateral"></div>';
  });

  it("monta cabeçalho com busca, ferramentas, árvore e o pé com a marca", () => {
    const lateral = document.getElementById("lateral") as HTMLElement;
    const controle = montarBarraLateral(lateral, {
      estado: criarEstado(),
      aoSelecionarNota: () => undefined,
      aoNavegar: () => undefined,
      aoSincronizar: () => undefined,
      aoRecolher: () => undefined,
    });

    expect(lateral.querySelector(".karu-barra-lateral-cabecalho")).not.toBeNull();
    expect(lateral.querySelector(".karu-busca-entrada")).not.toBeNull();
    expect(lateral.querySelectorAll(".karu-ferramenta")).toHaveLength(5);
    const inbox = lateral.querySelector<HTMLButtonElement>('[data-rota="/inbox"]');
    expect(inbox?.textContent).toContain(VOZ.inboxTitulo);
    expect(lateral.querySelector(".karu-lateral-paineis")?.firstElementChild).toBe(inbox);
    const fontes = inbox?.nextElementSibling;
    expect(fontes?.getAttribute("data-rota")).toBe("/fontes");
    expect(fontes?.textContent).toContain(VOZ.ferramentaFontes);
    expect(fontes?.nextElementSibling?.getAttribute("data-rota")).toBe("/vinculos");
    const paineis = lateral.querySelector(".karu-lateral-paineis")!;
    const rolagem = lateral.querySelector(".karu-arvore-rolagem")!;
    expect(rolagem.compareDocumentPosition(paineis) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    controle.mostrarTotalInbox(3);
    expect(inbox?.querySelector(".karu-inbox-total")?.textContent).toBe("3");
    expect(lateral.querySelector(".karu-barra-lateral-rodape .karu-marca-rodape")).not.toBeNull();
    expect(lateral.querySelector(".karu-arvore-rolagem")).not.toBeNull();

    // começa carregando, com esqueleto (nunca texto cru de sistema)
    expect(lateral.querySelector('[data-estado="carregando"]')).not.toBeNull();

    controle.mostrarArvore(ARVORE, "compartilhado/notas/Casa.md");
    expect(lateral.querySelectorAll(".karu-arvore-ambiente")).toHaveLength(1);
    expect(lateral.querySelector('.karu-arvore-nota[aria-current="page"]')?.textContent).toBe("Casa");

    controle.atualizarNotaAtiva(undefined);
    expect(lateral.querySelector('.karu-arvore-nota[aria-current="page"]')).toBeNull();

    controle.destruir();
  });

  it("mantém nova nota e conversas disponíveis na mesma lateral", () => {
    const lateral = document.getElementById("lateral") as HTMLElement;
    const aoCriarNota = vi.fn();
    const aoAbrirConversas = vi.fn();
    const controle = montarBarraLateral(lateral, {
      estado: criarEstado(),
      aoSelecionarNota: () => undefined,
      aoNavegar: () => undefined,
      aoCriarNota,
      aoAbrirConversas,
    });
    const nova = lateral.querySelector<HTMLButtonElement>(".karu-ferramentas .karu-nova-nota")!;
    const conversas = lateral.querySelector<HTMLButtonElement>(
      `[aria-label="${VOZ.conversasRotulo}"]`,
    )!;
    expect(nova.textContent).toBe("Criar");
    expect(nova.classList.contains("karu-oculto")).toBe(false);
    expect(conversas.disabled).toBe(false);
    nova.click();
    conversas.click();
    expect(aoCriarNota).toHaveBeenCalledOnce();
    expect(aoAbrirConversas).toHaveBeenCalledOnce();
    controle.destruir();
  });

  it("mostra a contagem recebida do painel, inclusive zero", () => {
    const lateral = document.getElementById("lateral") as HTMLElement;
    const controle = montarBarraLateral(lateral, { estado: criarEstado(), aoSelecionarNota: () => undefined, aoNavegar: () => undefined });
    const selo = lateral.querySelector<HTMLElement>(".karu-tarefas-total")!;
    expect(selo.hidden).toBe(true);
    controle.mostrarTotalTarefas(15);
    expect(selo.textContent).toBe("15");
    expect(selo.hidden).toBe(false);
    controle.mostrarTotalTarefas(0);
    expect(selo.textContent).toBe("0");
    controle.destruir();
  });

  it("a caixa da lateral filtra a árvore pelo nome, com limpar", () => {
    const lateral = document.getElementById("lateral") as HTMLElement;
    const controle = montarBarraLateral(lateral, {
      estado: criarEstado(),
      aoSelecionarNota: () => undefined,
      aoNavegar: () => undefined,
    });
    controle.mostrarArvore(ARVORE, "compartilhado/notas/Casa.md");

    const entrada = lateral.querySelector(".karu-busca-filtro .karu-busca-entrada") as HTMLInputElement;
    expect(entrada.disabled).toBe(false);
    expect(entrada.placeholder).toBe("Arquivo");
    expect(entrada.getAttribute("aria-label")).toBe(VOZ.filtroArvoreRotulo);
    expect(entrada.placeholder).not.toBe(VOZ.buscaGlobalPlaceholder);

    entrada.value = "casa";
    entrada.dispatchEvent(new Event("input", { bubbles: true }));
    const casa = lateral.querySelector('[data-caminho="compartilhado/notas/Casa.md"]') as HTMLElement;
    expect((casa.closest("li") as HTMLElement).hidden).toBe(false);
    expect(lateral.querySelector("mark")?.textContent).toBe("Casa");

    entrada.value = "zzz";
    entrada.dispatchEvent(new Event("input", { bubbles: true }));
    expect(
      (lateral.querySelector(".karu-arvore-vazio") as HTMLElement).classList.contains("karu-oculto"),
    ).toBe(false);

    const limpar = lateral.querySelector(".karu-filtro-limpar") as HTMLButtonElement;
    expect(limpar.classList.contains("karu-oculto")).toBe(false);
    limpar.click();
    expect(entrada.value).toBe("");
    expect(
      (lateral.querySelector(".karu-arvore-vazio") as HTMLElement).classList.contains("karu-oculto"),
    ).toBe(true);

    controle.destruir();
  });

  it("avisa o recolhimento e navega pelas ferramentas", () => {
    const lateral = document.getElementById("lateral") as HTMLElement;
    const recolher = vi.fn();
    const destinos: string[] = [];
    const notasAbertas: string[] = [];

    const controle = montarBarraLateral(lateral, {
      estado: criarEstado(),
      aoSelecionarNota: (caminho) => notasAbertas.push(caminho),
      aoNavegar: (caminho) => destinos.push(caminho),
      aoRecolher: recolher,
    });

    const botoes = Array.from(lateral.querySelectorAll<HTMLButtonElement>(".karu-barra-lateral-cabecalho button"));
    const botaoRecolher = botoes.find((b) => b.title === VOZ.recolherLateral);
    botaoRecolher?.click();
    expect(recolher).toHaveBeenCalledTimes(1);

    const ferramentas = lateral.querySelectorAll<HTMLButtonElement>(".karu-ferramenta");
    ferramentas[0]?.click();
    ferramentas[1]?.click();
    ferramentas[2]?.click();
    const marca = lateral.querySelector<HTMLAnchorElement>(".karu-marca-rodape")!;
    expect(marca.getAttribute("href")).toBe("#/sobre-o-karu");
    marca.click();
    expect(destinos).toEqual(["/tarefas", "/mapa", "/inbox", "/sobre-o-karu"]);
    expect(notasAbertas).toEqual([]);

    controle.destruir();
  });

  it("marca a ferramenta da rota ativa e mostra erro no lugar da árvore", () => {
    const lateral = document.getElementById("lateral") as HTMLElement;
    const estado = criarEstado({ rotaAtual: "/tarefas" });

    const controle = montarBarraLateral(lateral, {
      estado,
      aoSelecionarNota: () => undefined,
      aoNavegar: () => undefined,
    });

    const ativa = lateral.querySelector('.karu-ferramentas .karu-ferramenta[aria-current="page"]');
    expect(ativa?.querySelector(".karu-ferramenta-rotulo")?.textContent).toBe("A Fazer");

    estado.atualizar({ rotaAtual: "/mapa" });
    expect(lateral.querySelector('.karu-ferramentas .karu-ferramenta[aria-current="page"] .karu-ferramenta-rotulo')?.textContent).toBe(
      "Mapa de Conexões",
    );

    controle.mostrarErro("Não achei o seu cofre", "O índice de notas não apareceu.");
    expect(lateral.querySelector('[data-estado="erro"]')).not.toBeNull();

    controle.destruir();
    expect(lateral.textContent).toBe("");
  });

  it("seta para baixo entra na lista visível, navega sem chamar HTTP e Esc retorna ao filtro", () => {
    const fetchEspiao = vi.spyOn(globalThis, "fetch");
    const lateral = document.getElementById("lateral") as HTMLElement;
    const arvoreMultipla: RespostaArvoreCofre = {
      ambientes: [
        {
          nome: "usuario1",
          estado: "pessoa",
          pessoa: { id: "usuario1", ambiente: "usuario1", nome: "Usuário 1" },
          notas: [],
          pastas: [
            {
              nome: "notas",
              caminho: "usuario1/notas",
              pastas: [],
              notas: [
                { caminho: "usuario1/notas/Fermentação.md", titulo: "Fermentação" },
                { caminho: "usuario1/notas/Farinhas.md", titulo: "Farinhas" },
              ],
            },
          ],
        },
      ],
    };

    const controle = montarBarraLateral(lateral, {
      estado: criarEstado(),
      aoSelecionarNota: () => undefined,
      aoNavegar: () => undefined,
    });
    controle.mostrarArvore(arvoreMultipla);

    const entrada = lateral.querySelector(".karu-busca-filtro .karu-busca-entrada") as HTMLInputElement;
    // Ignora acentos e caixa sem disparar nenhuma chamada HTTP
    entrada.value = "fermentacao";
    entrada.dispatchEvent(new Event("input", { bubbles: true }));
    expect(fetchEspiao).not.toHaveBeenCalled();

    const visivel = lateral.querySelector('[data-caminho="usuario1/notas/Fermentação.md"]') as HTMLAnchorElement;
    const oculta = lateral.querySelector('[data-caminho="usuario1/notas/Farinhas.md"]') as HTMLAnchorElement;
    expect((oculta.closest("li") as HTMLElement).hidden).toBe(true);
    expect((visivel.closest("li") as HTMLElement).hidden).toBe(false);

    // Seta para baixo na caixa entra na lista focando o primeiro item visível
    entrada.focus();
    entrada.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }));
    expect(document.activeElement).toBe(visivel);

    // Esc na lista devolve foco ao filtro; Esc no filtro limpa
    visivel.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    expect(document.activeElement).toBe(entrada);

    entrada.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    expect(entrada.value).toBe("");
    expect((oculta.closest("li") as HTMLElement).hidden).toBe(false);
    expect(fetchEspiao).not.toHaveBeenCalled();

    fetchEspiao.mockRestore();
    controle.destruir();
  });
});

it("Reconciliar Vínculos fica abaixo da árvore e responde a clique e teclado, sem duplicar ferramenta", () => {
  const lateral = document.createElement("aside");
  const estado = criarEstado({ rotaAtual: "/vinculos" });
  const navegar = vi.fn();
  const controle = montarBarraLateral(lateral, { estado, aoSelecionarNota: vi.fn(), aoNavegar: navegar });
  const entrada = lateral.querySelector<HTMLElement>("#btn-sidebar-reconciliacao")!;
  expect(lateral.querySelector(".karu-arvore-rolagem")!.compareDocumentPosition(entrada) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(entrada.textContent).toBe("Reconciliar Vínculos");
  expect(entrada.getAttribute("aria-current")).toBe("page");
  expect(lateral.querySelector('.karu-ferramentas [data-rota="/vinculos"]')).toBeNull();
  entrada.click();
  expect(navegar.mock.calls).toEqual([["/vinculos"]]);
  estado.atualizar({ rotaAtual: "/tarefas" });
  expect(entrada.classList.contains("active")).toBe(false);
  controle.destruir();
});
