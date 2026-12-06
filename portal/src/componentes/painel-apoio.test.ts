import { beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../voz";
import { criarAbasApoioPadrao, criarHistoricoDocumentosRecentes } from "./abas-apoio";
import { montarPainelApoio, type AbaPainelApoio } from "./painel-apoio";

function preparar(): { container: HTMLElement; fora: HTMLButtonElement } {
  document.body.innerHTML = '<button id="fora" type="button">Fora</button><div id="apoio"></div>';
  return {
    container: document.getElementById("apoio") as HTMLElement,
    fora: document.getElementById("fora") as HTMLButtonElement,
  };
}

describe("montarPainelApoio", () => {
  beforeEach(() => {
    preparar();
  });

  it("começa fechado, abre ao clicar numa aba, troca conteúdo e limpa a aba anterior", () => {
    const { container } = preparar();
    const limpouA = vi.fn();
    const aoMudarAbertura = vi.fn();
    const abas: AbaPainelApoio[] = [
      {
        id: "primeira",
        rotulo: "Primeira",
        titulo: "Título A",
        montar(corpo) {
          const p = document.createElement("p");
          p.textContent = "Conteúdo A";
          corpo.append(p);
          return limpouA;
        },
      },
      {
        id: "segunda",
        rotulo: "Segunda",
        titulo: "Título B",
        montar(corpo) {
          const p = document.createElement("p");
          p.textContent = "Conteúdo B";
          corpo.append(p);
        },
      },
    ];

    const controle = montarPainelApoio(container, { abas, aoMudarAbertura });
    const envoltorio = container.querySelector<HTMLElement>(".karu-painel-apoio-envoltorio")!;
    const painel = container.querySelector<HTMLElement>(".karu-painel-apoio")!;
    expect(envoltorio.hidden).toBe(true);
    expect(painel.hidden).toBe(true);
    expect(controle.estaAberto()).toBe(false);

    const btnA = container.querySelector<HTMLButtonElement>('[data-aba-id="primeira"]')!;
    const btnB = container.querySelector<HTMLButtonElement>('[data-aba-id="segunda"]')!;

    controle.abrir("primeira");
    expect(envoltorio.hidden).toBe(false);
    expect(painel.hidden).toBe(false);
    expect(controle.obterAbaAtiva()).toBe("primeira");
    expect(container.querySelector(".karu-painel-apoio-titulo")?.textContent).toBe("Título A");
    expect(container.querySelector(".karu-painel-apoio-corpo")?.textContent).toBe("Conteúdo A");
    expect(btnA.getAttribute("aria-pressed")).toBe("true");
    expect(aoMudarAbertura).toHaveBeenLastCalledWith(true, "primeira");

    btnB.click();
    expect(limpouA).toHaveBeenCalledTimes(1);
    expect(controle.obterAbaAtiva()).toBe("segunda");
    expect(container.querySelector(".karu-painel-apoio-titulo")?.textContent).toBe("Título B");
    expect(container.querySelector(".karu-painel-apoio-corpo")?.textContent).toBe("Conteúdo B");
    expect(btnA.getAttribute("aria-pressed")).toBe("false");
    expect(btnB.getAttribute("aria-pressed")).toBe("true");

    // Clicar de novo na aba ativa fecha o painel e oculta tudo.
    btnB.click();
    expect(envoltorio.hidden).toBe(true);
    expect(painel.hidden).toBe(true);
    expect(controle.estaAberto()).toBe(false);
    expect(aoMudarAbertura).toHaveBeenLastCalledWith(false, null);

    controle.destruir();
  });

  it("fecha com Esc, devolve o foco ao elemento anterior e prende o Tab enquanto aberto", () => {
    const { container, fora } = preparar();
    const abas: AbaPainelApoio[] = [
      {
        id: "acao",
        rotulo: "Ação",
        titulo: "Com botão",
        montar(corpo) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.id = "interno";
          btn.textContent = "Interno";
          corpo.append(btn);
        },
      },
    ];

    const controle = montarPainelApoio(container, { abas });
    fora.focus();
    expect(document.activeElement).toBe(fora);

    controle.abrir("acao");
    const interno = container.querySelector<HTMLButtonElement>("#interno")!;
    const fechar = container.querySelector<HTMLButtonElement>(".karu-painel-apoio-fechar")!;
    const botaoAba = container.querySelector<HTMLButtonElement>('[data-aba-id="acao"]')!;

    // Ao abrir, o foco vai para o primeiro controle focável do conteúdo.
    expect(document.activeElement).toBe(interno);

    // Shift+Tab no primeiro focável (botão da aba, acima do painel) circula para o último (botão interno).
    botaoAba.focus();
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Tab", shiftKey: true, bubbles: true, cancelable: true }));
    expect(document.activeElement).toBe(interno);

    // Tab no último focável circula de volta para o primeiro (botão da aba).
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Tab", bubbles: true, cancelable: true }));
    expect(document.activeElement).toBe(botaoAba);
    expect(fechar.isConnected).toBe(true);

    // Esc fecha e devolve o foco ao botão que estava focado antes.
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
    expect(controle.estaAberto()).toBe(false);
    expect(document.activeElement).toBe(fora);

    controle.destruir();
  });

  it("quando a aba não tem controles focáveis, move o foco para o botão de fechar", () => {
    const { container } = preparar();
    const controle = montarPainelApoio(container, {
      abas: criarAbasApoioPadrao({ obterRecentes: () => [], aoAbrirNota: () => undefined }),
    });

    controle.abrir("ajuda");
    const fechar = container.querySelector<HTMLButtonElement>(".karu-painel-apoio-fechar")!;
    expect(document.activeElement).toBe(fechar);

    controle.destruir();
  });

  it("monta as quatro abas padrão: Atalhos, Ajuda, Recentes e Tarefa rápida desabilitada (Em breve)", () => {
    const { container } = preparar();
    const recentes = criarHistoricoDocumentosRecentes(3);
    const aoAbrirNota = vi.fn();

    const controle = montarPainelApoio(container, {
      abas: criarAbasApoioPadrao({
        obterRecentes: () => recentes.listar(),
        aoAbrirNota,
      }),
    });

    const botoes = Array.from(
      container.querySelectorAll<HTMLButtonElement>(".karu-painel-apoio-aba"),
    );
    expect(botoes.map((b) => b.dataset["abaId"])).toEqual([
      "ajuda",
      "atalhos",
      "recentes",
      "tarefa-rapida",
    ]);

    // Barra de abas fica acima do bloco de informação.
    const envoltorio = container.querySelector<HTMLElement>(".karu-painel-apoio-envoltorio")!;
    expect(Array.from(envoltorio.children, (el) => el.className)).toEqual([
      "karu-painel-apoio-barra",
      "karu-painel-apoio",
    ]);

    // Aba Tarefa rápida fica desabilitada com o selo Em breve e não abre.
    const btnTarefa = botoes[3]!;
    expect(btnTarefa.disabled).toBe(true);
    expect(btnTarefa.textContent).toContain(VOZ.emBreveSelo);
    controle.abrir("tarefa-rapida");
    expect(controle.estaAberto()).toBe(false);

    // Abrir sem argumento abre em Ajuda (padrão) com seções reais.
    controle.abrir();
    expect(controle.obterAbaAtiva()).toBe("ajuda");
    expect(container.querySelectorAll(".karu-painel-apoio-ajuda li")).toHaveLength(
      VOZ.apoioAjudaSecoes.length,
    );
    expect(container.querySelector(".karu-painel-apoio-ajuda")?.textContent).toContain("A Fazer");
    expect(container.querySelector(".karu-painel-apoio-ajuda")?.textContent).toContain("Mapa de Conexões");

    // Atalhos lista todos os atalhos reais do Portal.
    botoes[1]!.click();
    const textoAtalhos = container.querySelector(".karu-painel-apoio-corpo")?.textContent ?? "";
    expect(textoAtalhos).toContain("/ ou Ctrl+K");
    expect(textoAtalhos).toContain("Ctrl+S");
    expect(textoAtalhos).toContain("Tab");
    expect(textoAtalhos).toContain("Esc");
    expect(container.querySelectorAll(".karu-painel-apoio-atalho")).toHaveLength(
      VOZ.apoioAtalhos.length,
    );

    // Recentes vazio -> depois populado em memória -> clique abre a nota.
    botoes[2]!.click();
    expect(container.querySelector(".karu-painel-apoio-vazio")?.textContent).toBe(
      VOZ.apoioRecentesVazio,
    );

    recentes.registrar({ caminho: "usuario1/notas/Farinhas.md", titulo: "Farinhas" });
    recentes.registrar({ caminho: "usuario2/notas/Hábitos pequenos.md", titulo: "Hábitos pequenos" });
    recentes.registrar({ caminho: "usuario1/notas/Farinhas.md", titulo: "Farinhas" });
    controle.atualizar();

    const itensRecentes = Array.from(
      container.querySelectorAll<HTMLButtonElement>(".karu-painel-apoio-recente"),
    );
    expect(itensRecentes.map((b) => b.dataset["caminho"])).toEqual([
      "usuario1/notas/Farinhas.md",
      "usuario2/notas/Hábitos pequenos.md",
    ]);

    itensRecentes[1]!.click();
    expect(aoAbrirNota).toHaveBeenCalledWith("usuario2/notas/Hábitos pequenos.md");

    // Limite e limpeza em memória.
    recentes.registrar({ caminho: "a.md", titulo: "A" });
    recentes.registrar({ caminho: "b.md", titulo: "B" });
    expect(recentes.listar()).toHaveLength(3);
    recentes.limpar();
    expect(recentes.listar()).toEqual([]);

    controle.destruir();
  });

  it("exibe Sair como último item à direita separado por divisor e aciona aoSair", () => {
    const { container } = preparar();
    const aoSair = vi.fn();
    const controle = montarPainelApoio(container, {
      abas: criarAbasApoioPadrao({ obterRecentes: () => [], aoAbrirNota: () => undefined }),
      acaoDireita: { rotulo: VOZ.sair, aoClicar: aoSair },
    });

    controle.abrir();
    const barra = container.querySelector<HTMLElement>(".karu-painel-apoio-barra")!;
    const filhos = Array.from(barra.children) as HTMLElement[];
    expect(filhos[0]?.dataset["abaId"]).toBe("ajuda");
    expect(filhos[1]?.dataset["abaId"]).toBe("atalhos");
    expect(filhos[2]?.dataset["abaId"]).toBe("recentes");
    expect(filhos[3]?.dataset["abaId"]).toBe("tarefa-rapida");
    expect(filhos[4]?.className).toBe("karu-painel-apoio-divisor");
    expect(filhos[5]?.className).toBe("karu-painel-apoio-sair");
    expect(filhos[5]?.textContent).toBe(VOZ.sair);

    (filhos[5] as HTMLButtonElement).click();
    expect(controle.estaAberto()).toBe(false);
    expect(aoSair).toHaveBeenCalledOnce();

    controle.destruir();
  });

  it("quando aoAdicionarTarefa está ligado, envia Tarefa Rápida com data natural e trata sucesso/erro", async () => {
    const { container } = preparar();
    const aoAdicionarTarefa = vi
      .fn()
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce({ ok: false });

    const controle = montarPainelApoio(container, {
      abas: criarAbasApoioPadrao({
        obterRecentes: () => [],
        aoAbrirNota: () => undefined,
        obterAmbientes: () => [
          { id: "usuario1", rotulo: "Usuário 1" },
          { id: "compartilhado", rotulo: "Compartilhado" },
        ],
        obterAmbientePadrao: () => "usuario1",
        aoAdicionarTarefa,
      }),
    });

    const btnTarefa = container.querySelector<HTMLButtonElement>('[data-aba-id="tarefa-rapida"]')!;
    expect(btnTarefa.disabled).toBe(false);

    controle.abrir("tarefa-rapida");
    const form = container.querySelector<HTMLFormElement>(".karu-painel-apoio-tarefa-form")!;
    const campo = container.querySelector<HTMLInputElement>(".karu-painel-apoio-tarefa-campo")!;
    campo.value = "Comprar aveia amanhã";
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    await new Promise((r) => setTimeout(r, 0));

    expect(aoAdicionarTarefa).toHaveBeenCalledWith({
      texto: "Comprar aveia amanhã",
      ambiente: "usuario1",
    });
    expect(campo.value).toBe("");
    expect(container.querySelector(".karu-painel-apoio-tarefa-status")?.textContent).toBe(
      VOZ.apoioTarefaRapidaSalva,
    );

    // Erro mantém o texto digitado e mostra aviso de erro.
    campo.value = "Ligar sexta";
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    await new Promise((r) => setTimeout(r, 0));
    expect(campo.value).toBe("Ligar sexta");
    expect(container.querySelector(".karu-painel-apoio-tarefa-status")?.textContent).toBe(
      VOZ.apoioTarefaRapidaErro,
    );

    controle.destruir();
  });

  it("sugere tags ao digitar @ e insere a escolhida", async () => {
    const container = document.createElement("div");
    document.body.append(container);
    const obterDestinosTarefa = vi.fn().mockResolvedValue([
      { tag: "casa", titulo: "Casa e família" },
      { tag: "rafa", titulo: "Rafa Desenvolve" },
      { tag: "karu", titulo: "Karu" },
    ]);
    const controle = montarPainelApoio(container, {
      abas: criarAbasApoioPadrao({
        obterRecentes: () => [],
        aoAbrirNota: () => undefined,
        obterDestinosTarefa,
        aoAdicionarTarefa: vi.fn(),
      }),
    });
    controle.abrir("tarefa-rapida");
    const campo = container.querySelector<HTMLInputElement>(".karu-painel-apoio-tarefa-campo")!;
    campo.value = "Ligar sexta @RA";
    campo.setSelectionRange(campo.value.length, campo.value.length);
    campo.dispatchEvent(new Event("input"));
    await new Promise((r) => setTimeout(r, 0));
    const itens = container.querySelectorAll(".karu-painel-apoio-tarefa-sugestao");
    expect([...itens].map((i) => i.querySelector("strong")?.textContent)).toEqual(["@rafa"]);
    campo.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", cancelable: true }));
    expect(campo.value).toBe("Ligar sexta @rafa ");
    expect(container.querySelector<HTMLElement>(".karu-painel-apoio-tarefa-sugestoes")!.hidden).toBe(true);
  });
});
