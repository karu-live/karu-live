import { beforeEach, describe, expect, it, vi } from "vitest";
import { criarEstado } from "../../nucleo/estado";
import type { ContextoTela, MontadorTela } from "../../nucleo/roteador";
import { VOZ } from "../../voz";
import {
  AMBIENTE_TODOS,
  criarMontadorTelaTarefas,
  formatarData,
  LIMITE_TAREFAS_POR_PROJETO,
  textoPlano,
  type BlocoAtivoApi,
  type OpcoesTelaTarefas,
  type PainelTarefasApi,
  type TarefaApi,
} from "./index";

function tarefa(parcial: Partial<TarefaApi> & { id: string }): TarefaApi {
  return {
    texto: "Uma tarefa",
    prazo: null,
    horario: null,
    ambiente: "compartilhado",
    caminho: "compartilhado/tarefas-comuns.md",
    titulo: "Tarefas comuns",
    linha: 1,
    origem: "avulsa",
    concluida: false,
    data_conclusao: null,
    ...parcial,
  };
}

function bloco(t: TarefaApi, origem: BlocoAtivoApi["origem"]): BlocoAtivoApi {
  return { ...t, origem, prazo: null, tarefas: [t], abertas: 1 };
}

const PROJETO = tarefa({
  id: "c1",
  texto: "Comprar tênis novo",
  ambiente: "usuario2",
  caminho: "usuario2/projetos/Corrida de 10 km.md",
  titulo: "Corrida de 10 km",
  origem: "projeto",
});

const PAINEL: PainelTarefasApi = {
  atrasadas: [
    tarefa({
      id: "a1",
      texto: "Pagar [[Conta de luz|conta de luz]]",
      prazo: "2026-11-10",
      horario: "09:00",
      ambiente: "usuario1",
      caminho: "usuario1/tarefas.md",
      titulo: "Tarefas",
    }),
  ],
  hoje: [],
  avulsas: [
    tarefa({
      id: "b1",
      texto: "Comprar pão",
      ambiente: "compartilhado",
      caminho: "compartilhado/tarefas-comuns.md",
      titulo: "Tarefas comuns",
    }),
  ],
  projetos: [PROJETO],
  projetos_ativos: [bloco(PROJETO, "projeto")],
  areas_ativas: [],
  projetos_vencidos: [
    {
      ambiente: "compartilhado",
      caminho: "compartilhado/projetos/Viagem de julho.md",
      prazo: "2026-07-01",
      titulo: "Viagem de julho",
    },
  ],
  compras: [],
  cronograma: {},
  contagens: { atrasadas: 1, hoje: 0, avulsas: 1, compras: 0, projetos: 1, projetos_vencidos: 1 },
  data: "2026-11-18",
  total_pendentes: 3,
};

const VAZIO: PainelTarefasApi = {
  atrasadas: [],
  hoje: [],
  avulsas: [],
  projetos: [],
  projetos_ativos: [],
  areas_ativas: [],
  projetos_vencidos: [],
  compras: [],
  cronograma: {},
  contagens: { atrasadas: 0, hoje: 0, avulsas: 0, compras: 0, projetos: 0, projetos_vencidos: 0 },
  data: "2026-11-18",
  total_pendentes: 0,
};

function preparar(): { raiz: HTMLElement; contexto: ContextoTela; destinos: string[] } {
  document.body.innerHTML = '<div id="leitura"></div>';
  const raiz = document.getElementById("leitura") as HTMLElement;
  const destinos: string[] = [];
  const contexto: ContextoTela = {
    caminho: "/tarefas",
    estado: criarEstado(),
    http: {
      requisitar: async () => {
        throw new Error("não usado");
      },
      obter: async () => {
        throw new Error("não usado");
      },
      enviar: async () => {
        throw new Error("não usado");
      },
    },
    navegar: (caminho) => {
      destinos.push(caminho);
    },
  };
  return { raiz, contexto, destinos };
}

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

function opcoes(parcial: Partial<OpcoesTelaTarefas> = {}): OpcoesTelaTarefas {
  return {
    obterAmbiente: () => AMBIENTE_TODOS,
    obterAmbientes: () => [
      { id: "compartilhado", rotulo: "compartilhado" },
      { id: "usuario1", rotulo: "Usuário 1" },
    ],
    aoFiltrar: () => undefined,
    carregarPainel: async () => PAINEL,
    ...parcial,
  };
}

async function montar(
  config: Partial<OpcoesTelaTarefas> = {},
): Promise<{ raiz: HTMLElement; destinos: string[]; montador: MontadorTela }> {
  const { raiz, contexto, destinos } = preparar();
  const montador = criarMontadorTelaTarefas(opcoes(config));
  montador(raiz, contexto);
  await flush();
  return { raiz, destinos, montador };
}

describe("montador da tela de Tarefas", () => {
  beforeEach(() => {
    preparar();
  });

  it("avisa quantas propostas esperam a pessoa e leva à Caixa de Entrada, como na v1", async () => {
    const { raiz, contexto, destinos } = preparar();
    const proposta = (id: string, pode: boolean) => ({
      id, caminho: "usuario1/notas/a.md", diff: [], pediu_por: "usuario1", quando: "x", pode_aprovar: pode,
    });
    const http = {
      ...contexto.http,
      obter: async () => ({ dados: { propostas: [proposta("a", true), proposta("b", true), proposta("c", false)] } }),
    } as unknown as ContextoTela["http"];
    criarMontadorTelaTarefas(opcoes())(raiz, { ...contexto, http });
    await flush();
    expect(raiz.querySelector(".org-propostas-banner")?.textContent).toContain(VOZ.propostaEsperando(2));
    raiz.querySelector<HTMLButtonElement>(".org-propostas-banner-link")!.click();
    expect(destinos).toEqual(["/inbox"]);
  });

  it("abre carregando antes de o painel chegar", () => {
    const { raiz, contexto } = preparar();
    const montador = criarMontadorTelaTarefas(opcoes({ carregarPainel: () => new Promise(() => {}) }));
    montador(raiz, contexto);
    expect(raiz.querySelector('[data-estado="carregando"]')).not.toBeNull();
  });

  it("mostra Hoje primeiro e alterna abas com teclado sem repetir a consulta", async () => {
    const carregarPainel = vi.fn(async () => PAINEL);
    const aoMudarModo = vi.fn();
    const { raiz } = await montar({ carregarPainel, aoMudarModo });
    const hoje = raiz.querySelector('[data-modo-painel="tarefas"] [data-grupo]');
    expect(hoje?.getAttribute("data-grupo")).toBe("hoje");
    expect(raiz.querySelector(".karu-tarefas-descricao")?.textContent).toBe(VOZ.tarefasDescricao);
    const abas = raiz.querySelectorAll<HTMLButtonElement>('[role="tab"]');
    abas[0]!.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
    expect(abas[1]?.getAttribute("aria-selected")).toBe("true");
    expect(abas[1]?.tabIndex).toBe(0);
    expect(raiz.querySelector<HTMLElement>('#karu-painel-tarefas')?.hidden).toBe(true);
    expect(raiz.querySelector<HTMLElement>('#karu-painel-compras')?.hidden).toBe(false);
    abas[1]!.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
    expect(raiz.querySelector<HTMLElement>('#karu-painel-projetos')?.hidden).toBe(false);
    expect(raiz.querySelector('.karu-tarefas-projeto summary a')?.textContent).toBe("Corrida de 10 km");
    expect(aoMudarModo).toHaveBeenCalledWith("projetos", expect.any(String));
    expect(carregarPainel).toHaveBeenCalledTimes(1);
    abas[2]!.dispatchEvent(new KeyboardEvent("keydown", { key: "Home", bubbles: true }));
    expect(abas[0]?.getAttribute("aria-selected")).toBe("true");
  });

  it("começa na aba guardada pela rota", async () => {
    const { raiz } = await montar({ obterModo: () => "projetos" });
    expect(raiz.querySelector<HTMLElement>('#karu-painel-tarefas')?.hidden).toBe(true);
    expect(raiz.querySelector<HTMLElement>('#karu-painel-projetos')?.hidden).toBe(false);
  });

  it("separa Compras, Projetos e Áreas e explica cada modo", async () => {
    const compra = tarefa({ id: "compra1", texto: "Aveia", caminho: "compartilhado/compras.md",
      titulo: "Compras", origem: "compra" });
    const area = tarefa({ id: "area1", texto: "Cuidar das plantas", caminho: "usuario1/areas/Jardim.md",
      titulo: "Jardim", origem: "area", ambiente: "usuario1" });
    const dados: PainelTarefasApi = {
      ...PAINEL,
      avulsas: [...PAINEL.avulsas, area],
      areas_ativas: [bloco(area, "area")],
      compras: [compra],
      contagens: { ...PAINEL.contagens, compras: 1 },
      total_pendentes: PAINEL.total_pendentes + 2,
    };
    const aoMarcar = vi.fn(async (_tarefa: TarefaApi, _concluida: boolean) =>
      ({ ok: true as const, recibo: "" }));
    const { raiz } = await montar({ carregarPainel: async () => dados, aoMarcar });
    const abas = raiz.querySelectorAll<HTMLButtonElement>('[role="tab"]');
    expect(Array.from(abas, (aba) => aba.textContent)).toEqual(["Tarefas", "Compras", "Projetos", "Áreas"]);
    expect(raiz.querySelector("h1")?.textContent).toBe("A Fazer");
    expect(raiz.querySelector(".karu-tarefas-descricao")?.textContent).toBe(VOZ.tarefasDescricao);
    expect(raiz.querySelector('[data-grupo="avulsas"]')?.textContent).not.toContain("Cuidar das plantas");
    expect(raiz.querySelector('#karu-painel-tarefas')?.textContent).not.toContain("Aveia");
    expect(raiz.querySelector('[data-grupo="compras-compartilhado"]')?.textContent).toContain("Aveia");
    abas[1]!.click();
    expect(raiz.querySelector(".karu-tarefas-descricao")?.textContent).toBe(VOZ.tarefasComprasDescricao);
    expect(raiz.querySelector<HTMLElement>('#karu-painel-compras')?.hidden).toBe(false);
    raiz.querySelector<HTMLInputElement>('[data-id="compra1"] input')!.click();
    await flush();
    expect(aoMarcar.mock.calls[0]?.[0].caminho).toBe("compartilhado/compras.md");
    abas[2]!.click();
    expect(raiz.querySelector(".karu-tarefas-descricao")?.textContent).toBe(VOZ.tarefasProjetosDescricao);
    expect(raiz.querySelector('#karu-painel-projetos')?.textContent).toContain("Corrida de 10 km");
    expect(raiz.querySelector('#karu-painel-projetos')?.textContent).not.toContain("Jardim");
    abas[3]!.click();
    expect(raiz.querySelector(".karu-tarefas-descricao")?.textContent).toBe(VOZ.tarefasAreasDescricao);
    expect(raiz.querySelector('#karu-painel-areas')?.textContent).toContain("Jardim");
    expect(raiz.querySelector('#karu-painel-areas')?.textContent).not.toContain("Corrida de 10 km");
  });

  it("abre os blocos ativos mesmo com as contagens antigas zeradas e usa texto literal", async () => {
    const titulo = "<img src=x>";
    const futuro = { ...PROJETO, prazo: "2027-02-01" };
    const ativo = bloco(futuro, "projeto");
    const dados: PainelTarefasApi = {
      ...VAZIO,
      projetos_ativos: [
        { ...ativo, titulo, caminho: "usuario2/projetos/Área de teste.md", tarefas: [], abertas: 0 },
        { ...ativo, prazo: "2027-03-01" },
      ],
      areas_ativas: [
        { ...ativo, origem: "area", titulo: "Jardim", caminho: "usuario2/areas/jardim.md",
          tarefas: [], abertas: 0 },
      ],
    };
    const { raiz } = await montar({ carregarPainel: async () => dados });
    const projetos = raiz.querySelectorAll("#karu-painel-projetos details");
    expect(projetos).toHaveLength(2);
    expect(projetos[0]?.querySelector("li time, .karu-tarefas-item-prazo")?.textContent)
      .toContain("01/02/2027");
    const link = projetos[1]?.querySelector("summary a");
    expect(link?.textContent).toBe(titulo);
    expect(link?.getAttribute("href")).toBe("#/nota/usuario2/projetos/%C3%81rea%20de%20teste.md");
    expect(projetos[1]?.querySelector("img")).toBeNull();
    expect(projetos[1]?.textContent).toContain(VOZ.tarefasBlocoAtivoVazio);
    expect(raiz.querySelector("#karu-painel-areas details")?.textContent)
      .toContain(VOZ.tarefasBlocoAtivoVazio);
  });

  it("mostra no máximo 5 tarefas por projeto e leva ao projeto para ver o resto", async () => {
    const itens = Array.from({ length: 7 }, (_, i) =>
      tarefa({ id: `t${i}`, texto: `Ação ${i + 1}`, ambiente: "usuario2", origem: "projeto",
        caminho: "usuario2/projetos/Reforma.md", titulo: "Reforma", linha: i + 1 }));
    const exato = itens.slice(0, 5).map((t) => ({ ...t, id: `e${t.id}`, caminho: "usuario2/projetos/Exato.md", titulo: "Exato" }));
    const base = bloco(itens[0] as TarefaApi, "projeto");
    const dados: PainelTarefasApi = {
      ...VAZIO,
      projetos_ativos: [
        { ...base, titulo: "Reforma", caminho: "usuario2/projetos/Reforma.md", tarefas: itens, abertas: 7 },
        { ...base, titulo: "Exato", caminho: "usuario2/projetos/Exato.md", tarefas: exato, abertas: 5 },
      ],
    };
    const { raiz } = await montar({ carregarPainel: async () => dados });
    const blocos = Array.from(raiz.querySelectorAll("#karu-painel-projetos details"));
    const reforma = blocos.find((b) => b.querySelector("summary a")?.textContent === "Reforma");
    const completo = blocos.find((b) => b.querySelector("summary a")?.textContent === "Exato");
    expect(reforma?.querySelectorAll(".karu-tarefas-lista li")).toHaveLength(LIMITE_TAREFAS_POR_PROJETO);
    expect(reforma?.textContent).toContain("Ação 5");
    expect(reforma?.textContent).not.toContain("Ação 6");
    expect(reforma?.querySelector("summary")?.textContent).toContain("7 pendentes");
    const resto = reforma?.querySelector<HTMLAnchorElement>(".karu-tarefas-ver-resto");
    expect(resto?.textContent).toBe(VOZ.tarefasVerResto(2));
    expect(resto?.getAttribute("href")).toBe("#/nota/usuario2/projetos/Reforma.md");
    expect(completo?.querySelectorAll(".karu-tarefas-lista li")).toHaveLength(5);
    expect(completo?.querySelector(".karu-tarefas-ver-resto")).toBeNull();
  });

  it("mostra o cronograma em todos os modos, em ordem e com os itens do modo", async () => {
    const dados: PainelTarefasApi = {
      ...VAZIO,
      cronograma: {
        "2026-11-20": [
          tarefa({ id: "area-futura", texto: "Área futura", origem: "area", prazo: "2026-11-20" }),
          tarefa({ id: "compra-futura", texto: "Compra futura", origem: "compra", prazo: "2026-11-20" }),
        ],
        "2026-11-19": [
          tarefa({ id: "projeto-futuro", texto: "Projeto futuro", origem: "projeto", prazo: "2026-11-19" }),
          tarefa({ id: "tarefa-futura", texto: "Tarefa futura", origem: "avulsa", prazo: "2026-11-19" }),
        ],
      },
    };
    const { raiz } = await montar({ carregarPainel: async () => dados });
    const dias = (modo: string) => Array.from(
      raiz.querySelectorAll(`#karu-painel-${modo} [data-grupo="cronograma"] [data-dia]`),
      (dia) => dia.getAttribute("data-dia"),
    );
    expect(dias("tarefas")).toEqual(["2026-11-19", "2026-11-20"]);
    expect(dias("compras")).toEqual(["2026-11-20"]);
    expect(dias("projetos")).toEqual(["2026-11-19"]);
    expect(dias("areas")).toEqual(["2026-11-20"]);
    for (const modo of ["tarefas", "compras", "projetos", "areas"]) {
      expect(raiz.querySelector(`#karu-painel-${modo} [data-grupo="cronograma"]`)?.textContent)
        .toContain(VOZ.tarefasGrupoCronograma);
    }
    expect(raiz.querySelector('#karu-painel-tarefas [data-grupo="cronograma"]')?.textContent)
      .not.toContain("Compra futura");
    expect(raiz.querySelector('#karu-painel-compras [data-grupo="cronograma"]')?.textContent)
      .toContain("Compra futura");
    expect(raiz.querySelector('#karu-painel-compras [data-grupo="cronograma"]')?.textContent)
      .not.toContain("Área futura");
  });

  it("atualiza o painel depois de concluir e desfazer, mas não em falha", async () => {
    const aoMarcar = vi.fn<NonNullable<OpcoesTelaTarefas["aoMarcar"]>>()
      .mockResolvedValueOnce({ ok: false, falha: "mudou" })
      .mockResolvedValueOnce({ ok: true, recibo: "r1" });
    const aoAtualizar = vi.fn();
    const aoDesfazer = vi.fn(async () => ({ ok: true }));
    const { raiz } = await montar({ aoMarcar, aoAtualizar, aoDesfazer });
    const caixa = raiz.querySelector<HTMLInputElement>('[data-id="a1"] input')!;
    caixa.click(); await flush();
    expect(caixa.checked).toBe(false);
    expect(aoAtualizar).not.toHaveBeenCalled();
    caixa.click(); await flush();
    expect(aoAtualizar).toHaveBeenCalledTimes(1);
    expect(caixa.closest("li")?.classList.contains("karu-tarefas-item--concluido")).toBe(true);
    document.querySelector<HTMLButtonElement>('.karu-aviso-acao-botao')!.click(); await flush();
    expect(aoDesfazer).toHaveBeenCalledWith("r1");
    expect(aoAtualizar).toHaveBeenCalledTimes(2);
    expect(caixa.checked).toBe(false);
  });

  it("não oferece Desfazer sem recibo ou sem a operação ligada", async () => {
    const { raiz } = await montar({ aoMarcar: async () => ({ ok: true, recibo: "" }) });
    raiz.querySelector<HTMLInputElement>('[data-id="a1"] input')!.click(); await flush();
    expect(document.querySelector('.karu-aviso-acao-botao')).toBeNull();
  });

  it("ignora resposta de uma tela desmontada antes de atualizar a contagem", async () => {
    const { raiz, contexto } = preparar();
    let resolver!: (painel: PainelTarefasApi) => void;
    const aoReceberPainel = vi.fn();
    const limpar = criarMontadorTelaTarefas(opcoes({
      aoReceberPainel,
      carregarPainel: () => new Promise((resolve) => { resolver = resolve; }),
    }))(raiz, contexto);
    if (limpar) limpar();
    expect(raiz.classList.contains("karu-leitura--tarefas")).toBe(false);
    resolver(PAINEL); await flush();
    expect(aoReceberPainel).not.toHaveBeenCalled();
  });

  it("mostra a barra de tarefa rápida no topo, com destino Auto, e recarrega a lista ao gravar", async () => {
    const carregarPainel = vi.fn(async () => PAINEL);
    const aoAdicionarTarefa = vi.fn(async () => ({ ok: true as const, caminho: "usuario1/tarefas.md" }));
    const { raiz } = await montar({
      carregarPainel,
      aoAdicionarTarefa,
      obterAmbienteProprio: () => "usuario1",
    });
    const barra = raiz.querySelector(".karu-tarefas-barra-rapida")!;
    expect(raiz.querySelector("article")!.children[1]).toBe(barra);
    expect(barra.querySelector("select")).toBeNull();
    const campo = barra.querySelector<HTMLInputElement>("input")!;
    campo.value = "Ligar para a oficina amanhã";
    barra.querySelector("form")!.dispatchEvent(new Event("submit", { cancelable: true }));
    await flush();
    expect(aoAdicionarTarefa).toHaveBeenCalledWith({
      texto: "Ligar para a oficina amanhã",
      ambiente: "usuario1",
    });
    expect(carregarPainel).toHaveBeenCalledTimes(2);
  });

  it("sem aoAdicionarTarefa não mostra a barra", async () => {
    const { raiz } = await montar();
    expect(raiz.querySelector(".karu-tarefas-barra-rapida")).toBeNull();
  });

  it("as abas também controlam um painel acessível no vazio", async () => {
    const { raiz } = await montar({ carregarPainel: async () => VAZIO });
    const aba = raiz.querySelector<HTMLButtonElement>('#karu-aba-projetos')!;
    aba.click();
    const painel = raiz.querySelector(`#${aba.getAttribute("aria-controls")}`)!;
    expect(painel.getAttribute("role")).toBe("tabpanel");
    expect(painel.getAttribute("aria-labelledby")).toBe(aba.id);
    expect(painel.querySelector('[data-estado="vazio"]')).not.toBeNull();
  });

  it("desenha os grupos e o cronograma dos quatro modos com as contagens", async () => {
    const { raiz } = await montar();
    expect(raiz.querySelectorAll(".karu-tarefas-grupo")).toHaveLength(10);
    expect(
      raiz.querySelector('[data-grupo="atrasadas"] .karu-tarefas-grupo-titulo')?.textContent,
    ).toBe(VOZ.tarefasGrupoAtrasadas);
    expect(
      raiz.querySelector('[data-grupo="atrasadas"] .karu-tarefas-grupo-contagem')?.textContent,
    ).toBe("1");
    expect(
      raiz.querySelector('[data-grupo="hoje"] .karu-tarefas-grupo-contagem')?.textContent,
    ).toBe("0");
    expect(
      raiz.querySelector('[data-grupo="projetos"] .karu-tarefas-grupo-titulo')?.textContent,
    ).toBe(VOZ.tarefasGrupoProjetos);
    expect(raiz.querySelector(".karu-tarefas-resumo")?.textContent).toContain("3");
  });

  it("mostra texto, ambiente, prazo, horário e checkbox desabilitada em cada tarefa", async () => {
    const { raiz } = await montar();
    const item = raiz.querySelector('.karu-tarefas-item[data-id="a1"]') as HTMLElement;
    expect(item).not.toBeNull();

    expect(item.querySelector(".karu-tarefas-item-texto")?.textContent).toContain("conta de luz");
    expect(item.querySelector(".karu-tarefas-item-ambiente")?.textContent).toContain("Usuário 1");
    expect(item.querySelector(".karu-tarefas-item-prazo")?.textContent).toContain("10/11/2026");
    expect(item.querySelector(".karu-tarefas-item-horario")?.textContent).toContain("09:00");

    const caixa = item.querySelector(".karu-tarefas-item-caixa") as HTMLInputElement;
    expect(caixa.disabled).toBe(true);
    expect(caixa.title).toBe(VOZ.tarefasEmBreve);
  });

  it("com o marcar ligado, a checkbox marca e oferece Desfazer", async () => {
    const aoMarcar = vi.fn(async () => ({ ok: true as const, recibo: "r1" }));
    const aoDesfazer = vi.fn(async () => ({ ok: true }));
    const { raiz } = await montar({ aoMarcar, aoDesfazer });

    const caixa = raiz.querySelector(
      '.karu-tarefas-item[data-id="a1"] .karu-tarefas-item-caixa',
    ) as HTMLInputElement;
    expect(caixa.disabled).toBe(false);

    caixa.checked = true;
    caixa.dispatchEvent(new Event("change", { bubbles: true }));
    await flush();

    expect(aoMarcar).toHaveBeenCalledTimes(1);
    const aviso = document.body.querySelector(".karu-toast-container > .karu-toast-success") as HTMLElement;
    expect(aviso).not.toBeNull();
    expect(aviso.textContent).toContain(VOZ.marcarFeito);

    (aviso.querySelector(".karu-aviso-acao-botao") as HTMLButtonElement).click();
    await flush();
    expect(aoDesfazer).toHaveBeenCalledWith("r1");
    expect(document.body.querySelector(".karu-toast-container > .karu-toast-success")?.textContent)
      .toBe(VOZ.marcarDesfeito);
  });

  it.each([false, true])("concluir e reabrir usam o mesmo toast da nota (concluída: %s)", async concluida => {
    const aoMarcar = vi.fn(async () => ({ ok: true as const, recibo: "" }));
    const painel = {
      ...VAZIO,
      avulsas: [tarefa({ id: "aviso", concluida })],
      contagens: { ...VAZIO.contagens, avulsas: 1 },
      total_pendentes: 1,
    };
    const { raiz } = await montar({ aoMarcar, carregarPainel: async () => painel });
    const caixa = raiz.querySelector<HTMLInputElement>(".karu-tarefas-item-caixa")!;
    caixa.checked = !concluida;
    caixa.dispatchEvent(new Event("change", { bubbles: true }));
    await flush();

    const aviso = document.body.querySelector(".karu-toast-container > .karu-toast-success")!;
    expect(aviso?.textContent).toBe(concluida ? VOZ.marcarReaberta : VOZ.marcarFeito);
    expect(document.body.querySelector(".karu-aviso-acao:not(.karu-toast)")).toBeNull();
    expect(aoMarcar).toHaveBeenCalledWith(expect.objectContaining({ id: "aviso" }), !concluida);
  });

  it("mostra a falha da marcação no mesmo canto, preservando a mensagem e a caixa desmarcada", async () => {
    const { raiz } = await montar({ aoMarcar: async () => ({ ok: false, falha: "mudou" }) });
    const caixa = raiz.querySelector<HTMLInputElement>(".karu-tarefas-item-caixa")!;
    caixa.checked = true;
    caixa.dispatchEvent(new Event("change", { bubbles: true }));
    await flush();

    expect(caixa.checked).toBe(false);
    expect(document.body.querySelector(".karu-toast-container > .karu-toast-error[role=alert]")?.textContent)
      .toBe(VOZ.erroEscrita.mudou.titulo);
  });

  it("renderiza o wikilink do texto como link de nota", async () => {
    const { raiz } = await montar();
    const wikilink = raiz.querySelector(
      '.karu-tarefas-item[data-id="a1"] .karu-tarefas-item-texto .karu-wikilink',
    );
    expect(wikilink).not.toBeNull();
    expect(wikilink?.textContent).toBe("conta de luz");
  });

  it("liga o botão da nota de origem ao Portal", async () => {
    const { raiz, destinos } = await montar();
    const botao = raiz.querySelector(
      '.karu-tarefas-item[data-id="a1"] .karu-tarefas-item-nota',
    ) as HTMLButtonElement;
    expect(botao.textContent).toContain(VOZ.tarefasAbrirNota);
    botao.click();
    expect(destinos).toEqual(["/nota/usuario1/tarefas.md"]);
  });

  it("traz o filtro com Todos e os ambientes, marcando o ativo", async () => {
    const { raiz } = await montar();
    const filtros = raiz.querySelectorAll(".karu-tarefas-filtro");
    expect(Array.from(filtros).map((f) => f.textContent)).toEqual([
      "Usuário 1",
      VOZ.tarefasCompartilhado,
      VOZ.tarefasTodos,
    ]);
    expect(
      raiz.querySelector(`.karu-tarefas-filtro[data-ambiente="${AMBIENTE_TODOS}"]`)?.getAttribute(
        "aria-pressed",
      ),
    ).toBe("true");
    expect(
      raiz.querySelector('.karu-tarefas-filtro[data-ambiente="usuario1"]')?.getAttribute(
        "aria-pressed",
      ),
    ).toBe("false");
  });

  it("ordena próprio, demais pessoas, compartilhado e todos, sem filtros em Compras", async () => {
    const { raiz } = await montar({
      obterAmbienteProprio: () => "usuario2",
      obterAmbientes: () => [
        { id: "compartilhado", rotulo: "Compartilhado" },
        { id: "usuario3", rotulo: "Usuário Z" },
        { id: "usuario1", rotulo: "Usuário A" },
        { id: "usuario2", rotulo: "Usuário B" },
      ],
    });
    const rotulos = () => Array.from(raiz.querySelectorAll(".karu-tarefas-filtro"), (botao) => botao.textContent);
    expect(rotulos()).toEqual(["Usuário B", "Usuário A", "Usuário Z", "Compartilhado", "Todos"]);
    raiz.querySelector<HTMLButtonElement>("#karu-aba-compras")!.click();
    expect(raiz.querySelector(".karu-tarefas-filtros")).toBeNull();
    expect(rotulos()).toEqual([]);
    raiz.querySelector<HTMLButtonElement>("#karu-aba-projetos")!.click();
    expect(rotulos()).toEqual(["Usuário B", "Usuário A", "Usuário Z", "Compartilhado", "Todos"]);
    raiz.querySelector<HTMLButtonElement>("#karu-aba-areas")!.click();
    expect(rotulos()).toEqual(["Usuário B", "Usuário A", "Usuário Z", "Compartilhado", "Todos"]);
  });

  it("em Compras, abre direto com todas as compras do cofre e sem botões de filtro", async () => {
    const carregarPainel = vi.fn(async () => PAINEL);
    const { raiz } = await montar({
      obterModo: () => "compras",
      obterAmbiente: () => "usuario1",
      carregarPainel,
    });
    expect(carregarPainel).toHaveBeenCalledWith(AMBIENTE_TODOS);
    expect(raiz.querySelector(".karu-tarefas-filtros")).toBeNull();
    expect(raiz.querySelectorAll(".karu-tarefas-filtro")).toHaveLength(0);
  });

  it("organiza o cabeçalho em duas linhas com rótulos Atividade e Ambiente", async () => {
    const { raiz } = await montar();
    expect(raiz.classList.contains("karu-leitura--tarefas")).toBe(true);
    const cabecalho = raiz.querySelector(".karu-tarefas-cabecalho") as HTMLElement;
    expect(Array.from(cabecalho.children, (el) => el.className)).toEqual([
      "karu-tarefas-controles",
      "karu-tarefas-explicacao",
    ]);
    const rotulosBlocos = () =>
      Array.from(raiz.querySelectorAll(".karu-tarefas-controle-rotulo"), (el) => el.textContent);
    expect(rotulosBlocos()).toEqual(["Atividade", "Ambiente"]);
    const controles = cabecalho.children[0] as HTMLElement;
    expect(Array.from(controles.children, (el) => el.className)).toEqual([
      "karu-tarefas-bloco-controle",
      "karu-tarefas-bloco-controle",
    ]);
    expect(controles.children[0]?.querySelector(".karu-tarefas-abas")).not.toBeNull();
    expect(controles.children[1]?.querySelector(".karu-tarefas-filtros")).not.toBeNull();
    const explicacao = cabecalho.children[1] as HTMLElement;
    expect(Array.from(explicacao.children, (el) => el.className)).toEqual([
      "karu-tarefas-titulo",
      "karu-tarefas-descricao",
    ]);

    raiz.querySelector<HTMLButtonElement>("#karu-aba-compras")!.click();
    expect(rotulosBlocos()).toEqual(["Atividade"]);
    expect(controles.children).toHaveLength(1);

    raiz.querySelector<HTMLButtonElement>("#karu-aba-projetos")!.click();
    expect(rotulosBlocos()).toEqual(["Atividade", "Ambiente"]);
    expect(controles.children).toHaveLength(2);
  });

  it("ao entrar em Compras com filtro de pessoa ativo, consulta todo o cofre e restaura ao sair", async () => {
    const carregarPainel = vi.fn(async () => PAINEL);
    const { raiz } = await montar({
      obterAmbiente: () => "usuario1",
      carregarPainel,
    });
    expect(carregarPainel).toHaveBeenNthCalledWith(1, "usuario1");
    expect(raiz.querySelectorAll(".karu-tarefas-filtro").length).toBeGreaterThan(0);

    raiz.querySelector<HTMLButtonElement>("#karu-aba-compras")!.click();
    await flush();
    expect(carregarPainel).toHaveBeenNthCalledWith(2, AMBIENTE_TODOS);
    expect(raiz.querySelector(".karu-tarefas-filtros")).toBeNull();

    raiz.querySelector<HTMLButtonElement>("#karu-aba-tarefas")!.click();
    await flush();
    expect(carregarPainel).toHaveBeenNthCalledWith(3, "usuario1");
    expect(
      raiz.querySelector('.karu-tarefas-filtro[data-ambiente="usuario1"]')?.getAttribute("aria-pressed"),
    ).toBe("true");
  });

  it("ignora resposta obsoleta ao alternar rapidamente entre Compras e Tarefas", async () => {
    const pendentes: Array<(painel: PainelTarefasApi) => void> = [];
    const aoReceberPainel = vi.fn();
    const carregarPainel = vi.fn(
      () => new Promise<PainelTarefasApi>((resolve) => { pendentes.push(resolve); }),
    );
    const { raiz, contexto } = preparar();
    criarMontadorTelaTarefas(
      opcoes({ obterAmbiente: () => "usuario1", carregarPainel, aoReceberPainel }),
    )(raiz, contexto);
    expect(pendentes).toHaveLength(1);

    raiz.querySelector<HTMLButtonElement>("#karu-aba-compras")!.click();
    expect(pendentes).toHaveLength(2);

    const painelAntigo: PainelTarefasApi = { ...PAINEL, total_pendentes: 99 };
    pendentes[0]!(painelAntigo);
    await flush();
    expect(aoReceberPainel).not.toHaveBeenCalled();

    pendentes[1]!(PAINEL);
    await flush();
    expect(aoReceberPainel).toHaveBeenCalledTimes(1);
    expect(aoReceberPainel).toHaveBeenCalledWith(PAINEL);
  });

  it("avisa o filtro escolhido", async () => {
    const aoFiltrar = vi.fn();
    const { raiz } = await montar({ aoFiltrar });
    (raiz.querySelector('.karu-tarefas-filtro[data-ambiente="usuario1"]') as HTMLButtonElement).click();
    expect(aoFiltrar).toHaveBeenCalledWith("usuario1");
  });

  it("mostra o aviso de projetos com prazo vencido", async () => {
    const { raiz } = await montar();
    const aviso = raiz.querySelector(".karu-tarefas-aviso") as HTMLElement;
    expect(aviso).not.toBeNull();
    expect(aviso.textContent).toContain("Viagem de julho");
    expect(aviso.textContent).toContain("01/07/2026");
  });

  it("no vazio, convida sem culpa", async () => {
    const { raiz } = await montar({ carregarPainel: async () => VAZIO });
    expect(raiz.querySelector('[data-estado="vazio"]')).not.toBeNull();
    expect(raiz.textContent).toContain(VOZ.tarefasVazioTitulo);
    expect(raiz.querySelectorAll(".karu-tarefas-grupo")).toHaveLength(0);
  });

  it("no erro, mostra o cartão e oferece tentar de novo", async () => {
    const carregarPainel = vi
      .fn<OpcoesTelaTarefas["carregarPainel"]>()
      .mockRejectedValueOnce(new Error("caiu"))
      .mockResolvedValueOnce(PAINEL);

    const { raiz } = await montar({ carregarPainel });
    expect(raiz.querySelector('[data-estado="erro"]')).not.toBeNull();
    expect(raiz.textContent).toContain(VOZ.erroTarefas.titulo);

    const tentar = raiz.querySelector('[data-estado="erro"] .karu-botao--ambar') as HTMLButtonElement;
    tentar.click();
    await flush();

    expect(carregarPainel).toHaveBeenCalledTimes(2);
    expect(raiz.querySelector('[data-estado="erro"]')).toBeNull();
    expect(raiz.querySelectorAll(".karu-tarefas-grupo")).toHaveLength(10);
  });
});

describe("auxiliares da tela de Tarefas", () => {
  it("formata a data AAA-MM-DD", () => {
    expect(formatarData("2026-11-18")).toBe("18/11/2026");
    expect(formatarData("sem data")).toBe("sem data");
  });

  it("tira a marcação inline para o rótulo acessível", () => {
    expect(textoPlano("Pagar [[Conta de luz|conta de luz]]")).toBe("Pagar conta de luz");
    expect(textoPlano("Ver [[Viagem]] e `código` e **forte**")).toBe("Ver Viagem e código e forte");
  });
});
