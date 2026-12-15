import { beforeEach, describe, expect, it, vi } from "vitest";
import contratoArvore from "../../../tests/contrato/fixtures/api-arvore.json";
import { ehRespostaArvoreCofre, type RespostaArvoreCofre } from "../nucleo/api";
import { criarNomeDestacado, montarArvoreCofre, nomeNormalizado } from "./arvore";

describe("montarArvoreCofre", () => {
  beforeEach(() => {
    document.body.innerHTML = '<div id="arvore"></div>';
  });

  it("recolhe todos os níveis e expande só o primeiro, preservando a nota ativa", () => {
    const container = document.getElementById("arvore")!;
    const arvore: RespostaArvoreCofre = { ambientes: [{ nome: "compartilhado", estado: "compartilhado", pessoa: null, notas: [], pastas: [{
      nome: "notas", caminho: "compartilhado/notas", notas: [], pastas: [{
        nome: "sub", caminho: "compartilhado/notas/sub", pastas: [], notas: [{ caminho: "compartilhado/notas/sub/X.md", titulo: "X" }],
      }],
    }] }] };
    const ctrl = montarArvoreCofre(container, { arvore, caminhoAtivo: "compartilhado/notas/sub/X.md", aoSelecionarNota: vi.fn(), pastasAbertasInicialmente: true });
    expect(ctrl.temPastasAbertas()).toBe(true); ctrl.alternarPastas();
    expect(container.querySelector('[aria-expanded="true"]')).toBeNull();
    expect(ctrl.temPastasAbertas()).toBe(false); ctrl.alternarPastas();
    expect(container.querySelector('.karu-arvore-ambiente-botao')?.getAttribute("aria-expanded")).toBe("true");
    expect(container.querySelector('[data-pasta="compartilhado/notas"] > button')?.getAttribute("aria-expanded")).toBe("true");
    expect(container.querySelector('[data-pasta="compartilhado/notas/sub"] > button')?.getAttribute("aria-expanded")).toBe("false");
    expect(container.querySelector('[aria-current="page"]')?.textContent).toBe("X");
    ctrl.destruir();
  });

  it("projeto e área inativos ficam com a marca de texto e a classe, e o filtro não apaga a marca", () => {
    const container = document.getElementById("arvore") as HTMLElement;
    const arvore: RespostaArvoreCofre = { ambientes: [{ nome: "usuario1", estado: "pessoa", pessoa: null, notas: [], pastas: [{
      nome: "projetos", caminho: "usuario1/projetos", pastas: [], notas: [
        { caminho: "usuario1/projetos/Ativo.md", titulo: "Ativo", inativo: false },
        { caminho: "usuario1/projetos/Velho.md", titulo: "Velho", inativo: true },
        { caminho: "usuario1/projetos/Sem-campo.md", titulo: "Sem campo" },
      ],
    }] }] };
    expect(ehRespostaArvoreCofre(arvore)).toBe(true);
    const ctrl = montarArvoreCofre(container, { arvore, aoSelecionarNota: vi.fn(), pastasAbertasInicialmente: true });
    const inativos = container.querySelectorAll(".karu-arvore-item--inativo");
    expect(inativos).toHaveLength(1);
    expect(inativos[0]?.querySelector(".karu-arvore-nota")?.textContent).toBe("Velho");
    expect(inativos[0]?.querySelector(".karu-arvore-marca-inativo")?.textContent).toBe("inativo");
    expect(inativos[0]?.querySelector("a")?.title).toBe("Velho (inativo)");
    expect(container.querySelectorAll(".karu-arvore-marca-inativo")).toHaveLength(1);
    ctrl.definirFiltro("vel");
    expect(container.querySelector(".karu-arvore-marca-inativo")?.textContent).toBe("inativo");
    ctrl.destruir();
  });

  it("renderiza árvore com 1 ambiente e permite abrir e fechar pastas", () => {
    const container = document.getElementById("arvore") as HTMLElement;
    const arvore: RespostaArvoreCofre = {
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

    const aoSelecionarNota = vi.fn();
    const ctrl = montarArvoreCofre(container, { arvore, aoSelecionarNota, pastasAbertasInicialmente: true });

    expect(container.querySelectorAll(".karu-arvore-ambiente")).toHaveLength(1);
    const botaoPasta = container.querySelector(".karu-arvore-pasta-botao") as HTMLButtonElement;
    const listaPasta = container.querySelector(".karu-arvore-pasta ul") as HTMLUListElement;

    expect(botaoPasta.getAttribute("aria-expanded")).toBe("true");
    expect(listaPasta.hidden).toBe(false);

    botaoPasta.click();
    expect(botaoPasta.getAttribute("aria-expanded")).toBe("false");
    expect(listaPasta.hidden).toBe(true);

    botaoPasta.click();
    expect(botaoPasta.getAttribute("aria-expanded")).toBe("true");
    expect(listaPasta.hidden).toBe(false);

    const link = container.querySelector("a.karu-arvore-nota") as HTMLAnchorElement;
    link.click();
    expect(aoSelecionarNota).toHaveBeenCalledWith("compartilhado/notas/Casa.md");

    ctrl.destruir();
  });

  it("recolhe o grupo, revela um resultado do filtro e restaura o recolhimento", () => {
    const container = document.getElementById("arvore") as HTMLElement;
    const controle = montarArvoreCofre(container, {
      arvore: contratoArvore as RespostaArvoreCofre,
      aoSelecionarNota: () => undefined, pastasAbertasInicialmente: true,
    });
    const grupo = container.querySelector<HTMLElement>(".karu-arvore-ambiente")!;
    const botao = grupo.querySelector<HTMLButtonElement>(".karu-arvore-ambiente-botao")!;
    const lista = grupo.querySelector<HTMLUListElement>(".karu-arvore-lista")!;
    const link = grupo.querySelector<HTMLAnchorElement>(".karu-arvore-nota")!;
    const titulo = link.textContent!;
    expect(Number(botao.querySelector(".karu-arvore-contagem")!.textContent)).toBeGreaterThan(0);
    botao.click();
    expect(botao.getAttribute("aria-expanded")).toBe("false");
    expect(lista.hidden).toBe(true);
    controle.definirFiltro(titulo);
    expect(grupo.hidden).toBe(false);
    expect(lista.hidden).toBe(false);
    expect(botao.getAttribute("aria-expanded")).toBe("true");
    controle.definirFiltro("");
    expect(lista.hidden).toBe(true);
    expect(botao.getAttribute("aria-expanded")).toBe("false");
    controle.destruir();
  });

  it("renderiza árvore com 6 ambientes sem lista fixa e escapa HTML em títulos", () => {
    const container = document.getElementById("arvore") as HTMLElement;
    const ambientes = Array.from({ length: 6 }, (_, idx) => {
      const nome = idx === 0 ? "compartilhado" : `membro${idx}`;
      return {
        nome,
        estado: (idx === 0 ? "compartilhado" : "pessoa") as "compartilhado" | "pessoa",
        pessoa: idx === 0 ? null : { id: nome, ambiente: nome, nome },
        notas: [],
        pastas: [
          {
            nome: "notas",
            caminho: `${nome}/notas`,
            pastas: [],
            notas: [
              {
                caminho: `${nome}/notas/nota.md`,
                titulo: idx === 5 ? "<img src=x onerror=alert(1)>" : `Nota ${idx}`,
              },
            ],
          },
        ],
      };
    });

    const ctrl = montarArvoreCofre(container, {
      arvore: { ambientes },
      aoSelecionarNota: () => undefined,
    });

    expect(container.querySelectorAll(".karu-arvore-ambiente")).toHaveLength(6);
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("<img src=x onerror=alert(1)>");

    ctrl.destruir();
  });

  it("renderiza a árvore real do fixture de contrato da API", () => {
    expect(ehRespostaArvoreCofre(contratoArvore)).toBe(true);
    const container = document.getElementById("arvore") as HTMLElement;
    const ctrl = montarArvoreCofre(container, {
      arvore: contratoArvore as RespostaArvoreCofre,
      aoSelecionarNota: () => undefined,
    });

    expect(container.querySelectorAll(".karu-arvore-ambiente")).toHaveLength(4);
    expect(container.textContent).toContain("Usuário 1");
    expect(container.textContent).toContain("compartilhado");
    expect(container.textContent).toContain("Fermentação natural");
    ctrl.destruir();
  });
});

describe("nomeNormalizado", () => {
  it("tira acentos e caixa", () => {
    expect(nomeNormalizado("Fermentação")).toBe("fermentacao");
    expect(nomeNormalizado("PÃO")).toBe("pao");
  });
});

describe("criarNomeDestacado", () => {
  it("destaca o pedaço que casou, sem acento", () => {
    const p = document.createElement("p");
    p.append(criarNomeDestacado("Pão de fermentação", "fermentacao"));
    expect(p.querySelector("mark")?.textContent).toBe("fermentação");
    expect(p.textContent).toBe("Pão de fermentação");
  });

  it("sem casar, devolve o nome inteiro como texto", () => {
    const p = document.createElement("p");
    p.append(criarNomeDestacado("Casa", "xyz"));
    expect(p.querySelector("mark")).toBeNull();
    expect(p.textContent).toBe("Casa");
  });

  it("nunca interpreta o nome como HTML", () => {
    const p = document.createElement("p");
    p.append(criarNomeDestacado("<b>perigo</b>", "perigo"));
    expect(p.querySelector("b")).toBeNull();
    expect(p.querySelector("mark")?.textContent).toBe("perigo");
    expect(p.textContent).toBe("<b>perigo</b>");
  });
});

describe("filtro da árvore", () => {
  function arvoreComPastas(): RespostaArvoreCofre {
    return {
      ambientes: [
        {
          nome: "usuario1",
          estado: "pessoa",
          pessoa: { id: "usuario1", ambiente: "usuario1", nome: "Usuário 1" },
          notas: [{ caminho: "usuario1/notas/Solta.md", titulo: "Nota solta" }],
          pastas: [
            {
              nome: "Fermentação",
              caminho: "usuario1/notas",
              pastas: [],
              notas: [
                { caminho: "usuario1/notas/Pão.md", titulo: "Pão de fermentação" },
                { caminho: "usuario1/notas/Casa.md", titulo: "Casa" },
              ],
            },
            {
              nome: "Viagens",
              caminho: "usuario1/projetos",
              pastas: [],
              notas: [{ caminho: "usuario1/projetos/Julho.md", titulo: "Viagem de julho" }],
            },
          ],
        },
      ],
    };
  }

  function montar(abertas = true) {
    const container = document.getElementById("arvore") as HTMLElement;
    const ctrl = montarArvoreCofre(container, {
      arvore: arvoreComPastas(),
      aoSelecionarNota: () => undefined,
      pastasAbertasInicialmente: abertas,
    });
    return { container, ctrl };
  }

  beforeEach(() => {
    document.body.innerHTML = '<div id="arvore"></div>';
  });

  it("mostra só o que casa, abre a pasta e destaca o trecho", () => {
    const { container, ctrl } = montar();
    ctrl.definirFiltro("fermentacao");

    // o filtro esconde o `<li>`; o link (`data-caminho`) continua sem `hidden`.
    const visivel = (seletor: string): boolean => {
      const li = container.querySelector(seletor)?.closest("li");
      return li != null && !(li as HTMLElement).hidden;
    };

    expect(visivel('[data-caminho="usuario1/notas/Pão.md"]')).toBe(true);
    expect(visivel('[data-caminho="usuario1/notas/Casa.md"]')).toBe(false);
    expect(visivel('[data-caminho="usuario1/notas/Solta.md"]')).toBe(false);

    const pastaFermentacao = container.querySelector(
      '[data-pasta="usuario1/notas"]',
    ) as HTMLElement;
    expect(pastaFermentacao.hidden).toBe(false);
    expect(
      (pastaFermentacao.querySelector(".karu-arvore-pasta-botao") as HTMLElement).getAttribute(
        "aria-expanded",
      ),
    ).toBe("true");
    expect(pastaFermentacao.querySelector("mark")?.textContent).toBe("Fermentação");

    expect((container.querySelector('[data-pasta="usuario1/projetos"]') as HTMLElement).hidden).toBe(
      true,
    );

    ctrl.destruir();
  });

  it("acha uma nota dentro da pasta e deixa a pasta aberta", () => {
    const { container, ctrl } = montar(false);
    ctrl.definirFiltro("julho");

    const pasta = container.querySelector('[data-pasta="usuario1/projetos"]') as HTMLElement;
    expect(pasta.hidden).toBe(false);
    expect(
      (pasta.querySelector(".karu-arvore-pasta-botao") as HTMLElement).getAttribute("aria-expanded"),
    ).toBe("true");
    expect((container.querySelector('[data-caminho="usuario1/projetos/Julho.md"]') as HTMLElement).hidden).toBe(
      false,
    );

    ctrl.destruir();
  });

  it("mostra o vazio quando nada casa", () => {
    const { container, ctrl } = montar();
    ctrl.definirFiltro("zzz");

    const vazio = container.querySelector(".karu-arvore-vazio") as HTMLElement;
    expect(vazio.classList.contains("karu-oculto")).toBe(false);
    expect(vazio.textContent).toContain("Nada com esse nome");
    expect((container.querySelector(".karu-arvore-ambiente") as HTMLElement).hidden).toBe(true);

    ctrl.destruir();
  });

  it("limpar restaura tudo, com as pastas que já estavam abertas", () => {
    const { container, ctrl } = montar(false);
    const pasta = container.querySelector('[data-pasta="usuario1/projetos"]') as HTMLElement;
    const botao = pasta.querySelector(".karu-arvore-pasta-botao") as HTMLButtonElement;

    ctrl.definirFiltro("julho");
    expect(botao.getAttribute("aria-expanded")).toBe("true");

    ctrl.definirFiltro("");
    expect(botao.getAttribute("aria-expanded")).toBe("false");
    const casa = container.querySelector('[data-caminho="usuario1/notas/Casa.md"]') as HTMLElement;
    expect((casa.closest("li") as HTMLElement).hidden).toBe(false);
    expect(container.querySelector("mark")).toBeNull();
    expect((container.querySelector(".karu-arvore-vazio") as HTMLElement).classList).toContain(
      "karu-oculto",
    );

    ctrl.destruir();
  });

  it("mantém aberta a pasta que a pessoa já tinha aberto", () => {
    const { container, ctrl } = montar(false);
    const botao = container.querySelector(
      '[data-pasta="usuario1/projetos"] .karu-arvore-pasta-botao',
    ) as HTMLButtonElement;
    botao.click(); // a pessoa abre a pasta

    ctrl.definirFiltro("fermentacao");
    ctrl.definirFiltro("");

    expect(botao.getAttribute("aria-expanded")).toBe("true");
    ctrl.destruir();
  });

  it("casa também pelo nome do arquivo na raiz e em pastas aninhadas quando difere do título", () => {
    const arvoreComH1: RespostaArvoreCofre = {
      ambientes: [
        {
          nome: "usuario1",
          estado: "compartilhado",
          pessoa: null,
          notas: [{ caminho: "usuario1/Fermentação.md", titulo: "Receita de pão" }],
          pastas: [
            {
              nome: "projetos",
              caminho: "usuario1/projetos",
              notas: [],
              pastas: [
                {
                  nome: "2026",
                  caminho: "usuario1/projetos/2026",
                  notas: [
                    {
                      caminho: "usuario1/projetos/2026/Levain-natural.md",
                      titulo: "Caderno de pães",
                    },
                  ],
                  pastas: [],
                },
              ],
            },
          ],
        },
      ],
    };

    const container = document.getElementById("arvore") as HTMLElement;
    const ctrl = montarArvoreCofre(container, {
      arvore: arvoreComH1,
      aoSelecionarNota: () => undefined,
      pastasAbertasInicialmente: false,
    });

    // Casamento pelo nome do arquivo na raiz (sem acento/caixa) quando H1 é diferente
    ctrl.definirFiltro("FERMENTACAO");
    const raizLink = container.querySelector('[data-caminho="usuario1/Fermentação.md"]') as HTMLElement;
    const nestedLink = container.querySelector(
      '[data-caminho="usuario1/projetos/2026/Levain-natural.md"]',
    ) as HTMLElement;
    expect((raizLink.closest("li") as HTMLElement).hidden).toBe(false);
    expect((nestedLink.closest("li") as HTMLElement).hidden).toBe(true);
    expect(raizLink.querySelector("mark")).toBeNull();
    expect(raizLink.textContent).toBe("Receita de pão");

    // Casamento pelo título destacado normalmente
    ctrl.definirFiltro("pao");
    expect((raizLink.closest("li") as HTMLElement).hidden).toBe(false);
    expect(raizLink.querySelector("mark")?.textContent).toBe("pão");
    expect((nestedLink.closest("li") as HTMLElement).hidden).toBe(true);

    // Casamento pelo nome do arquivo em pasta aninhada abre os ancestrais
    ctrl.definirFiltro("levain");
    expect((raizLink.closest("li") as HTMLElement).hidden).toBe(true);
    expect((nestedLink.closest("li") as HTMLElement).hidden).toBe(false);
    const btnProjetos = container.querySelector(
      '[data-pasta="usuario1/projetos"] .karu-arvore-pasta-botao',
    ) as HTMLButtonElement;
    const btn2026 = container.querySelector(
      '[data-pasta="usuario1/projetos/2026"] .karu-arvore-pasta-botao',
    ) as HTMLButtonElement;
    expect(btnProjetos.getAttribute("aria-expanded")).toBe("true");
    expect(btn2026.getAttribute("aria-expanded")).toBe("true");

    // Limpar restaura pastas fechadas e notas visíveis
    ctrl.definirFiltro("");
    expect(btnProjetos.getAttribute("aria-expanded")).toBe("false");
    expect(btn2026.getAttribute("aria-expanded")).toBe("false");
    expect((raizLink.closest("li") as HTMLElement).hidden).toBe(false);
    expect((nestedLink.closest("li") as HTMLElement).hidden).toBe(false);

    ctrl.destruir();
  });
});
