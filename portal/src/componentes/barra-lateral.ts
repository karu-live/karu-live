/** Barra lateral do Portal: busca, ferramentas, árvore do cofre e o pé com a marca. */

import { ehUrlSite, type RespostaArvoreCofre } from "../nucleo/api";
import type { ArmazemEstado } from "../nucleo/estado";
import { VOZ } from "../voz";
import { montarArvoreCarregando, montarArvoreCofre, type ControleArvore } from "./arvore";
import { criarCartaoErro } from "./estados";
import { criarBotaoIcone, criarIcone } from "./icones";

export interface OpcoesBarraLateral {
  readonly estado: ArmazemEstado;
  readonly aoSelecionarNota: (caminho: string) => void;
  readonly aoNavegar: (caminho: string) => void;
  readonly aoSincronizar?: () => void;
  readonly aoRecolher?: () => void;
  /** Abre o diálogo "Nova nota" (só aparece quando ligado). */
  readonly aoCriarNota?: () => void;
  readonly aoAbrirConversas?: () => void;
  readonly aoNovaConversa?: () => void;
  readonly aoSair?: () => void;
  readonly site?: string;
}

export interface ControleBarraLateral {
  mostrarTotalTarefas(total: number): void;
  mostrarTotalInbox(total: number): void;
  mostrarArvore(arvore: RespostaArvoreCofre, caminhoAtivo?: string): void;
  mostrarErro(titulo: string, texto: string): void;
  atualizarNotaAtiva(caminho: string | undefined): void;
  /** Filtra a árvore pelo nome. Vazio limpa o filtro. */
  definirFiltroArvore(termo: string): void;
  destruir(): void;
}

const ROTA_FERRAMENTAS: ReadonlyMap<string, string> = new Map([
  [VOZ.ferramentaTarefas, "/tarefas"],
  [VOZ.ferramentaMapa, "/mapa"],
]);

function criarPainelInboxVinculos(opcoes: OpcoesBarraLateral): HTMLElement {
  const painel = document.createElement("div");
  painel.className = "ws-inbox-section karu-lateral-paineis";
  for (const [id, rota, rotulo, icone] of [
    ["btn-sidebar-inbox", "/inbox", "Caixa de Entrada", "nota"],
    ["btn-sidebar-fontes", "/fontes", VOZ.ferramentaFontes, "pasta"],
    ["btn-sidebar-reconciliacao", "/vinculos", VOZ.ferramentaVinculos, "folha"],
  ] as const) {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.id = id;
    botao.className = "ws-inbox-header karu-ferramenta";
    botao.dataset["rota"] = rota;
    botao.append(criarIcone(icone), document.createTextNode(rotulo));
    if (rota === "/inbox") {
      const total = document.createElement("span");
      total.className = "ws-inbox-badge karu-selo karu-inbox-total";
      total.textContent = "0";
      botao.append(total);
    }
    botao.addEventListener("click", () => opcoes.aoNavegar(rota));
    painel.append(botao);
  }
  return painel;
}

function criarCabecalho(
  opcoes: OpcoesBarraLateral,
  aoFiltrar: (termo: string) => void,
  aoDescerLista: () => void,
  aoAlternarPastas: () => void,
): { readonly elemento: HTMLElement; readonly focarFiltro: () => void; readonly atualizarPastas: (abertas: boolean, disponivel: boolean) => void } {
  const cabecalho = document.createElement("div");
  cabecalho.className = "karu-barra-lateral-cabecalho";

  // A caixa da lateral FILTRA a árvore pelo nome (funil). É diferente da busca de cima, que
  // procura DENTRO das notas (lupa).
  const filtro = document.createElement("div");
  filtro.className = "karu-busca karu-busca-filtro";

  const icone = document.createElement("span");
  icone.className = "karu-busca-icone";
  icone.setAttribute("aria-hidden", "true");
  icone.append(criarIcone("funil"));

  const entrada = document.createElement("input");
  entrada.type = "search";
  entrada.className = "karu-busca-entrada";
  entrada.placeholder = VOZ.filtroArvorePlaceholder;
  entrada.setAttribute("aria-label", VOZ.filtroArvoreRotulo);
  entrada.title = VOZ.filtroArvoreRotulo;

  const limpar = document.createElement("button");
  limpar.type = "button";
  limpar.className = "karu-filtro-limpar karu-oculto";
  limpar.setAttribute("aria-label", VOZ.filtroArvoreLimpar);
  limpar.title = VOZ.filtroArvoreLimpar;
  limpar.append(criarIcone("limpar"));

  entrada.addEventListener("input", () => {
    const termo = entrada.value;
    limpar.classList.toggle("karu-oculto", termo === "");
    aoFiltrar(termo);
  });
  entrada.addEventListener("keydown", (evento) => {
    if (evento.key === "ArrowDown") {
      evento.preventDefault();
      aoDescerLista();
      return;
    }
    if (evento.key === "Escape" && entrada.value !== "") {
      evento.preventDefault();
      entrada.value = "";
      limpar.classList.add("karu-oculto");
      aoFiltrar("");
    }
  });
  limpar.addEventListener("click", () => {
    entrada.value = "";
    limpar.classList.add("karu-oculto");
    aoFiltrar("");
    entrada.focus();
  });

  filtro.append(icone, entrada, limpar);

  const sincronizar = criarBotaoIcone("atualizar", VOZ.sincronizarRotulo, {
    aoClicar: opcoes.aoSincronizar,
  });
  sincronizar.disabled = opcoes.aoSincronizar === undefined;

  const recolher = criarBotaoIcone("chevron-esquerda", VOZ.recolherLateral, {
    classe: "karu-icone-botao--quadrado",
    aoClicar: opcoes.aoRecolher,
  });

  const pastas = criarBotaoIcone("recolher-pastas", VOZ.recolherPastas, {
    classe: "karu-pastas-todas", aoClicar: () => {
      if (entrada.value !== "") limpar.click();
      aoAlternarPastas();
    },
  });
  pastas.disabled = true;
  cabecalho.append(filtro, pastas, sincronizar, recolher);
  return {
    elemento: cabecalho,
    focarFiltro: () => entrada.focus(),
    atualizarPastas: (abertas, disponivel) => {
      pastas.disabled = !disponivel;
      pastas.title = abertas ? VOZ.recolherPastas : VOZ.expandirPastas;
      pastas.setAttribute("aria-label", pastas.title);
      pastas.replaceChildren(criarIcone(abertas ? "recolher-pastas" : "expandir-pastas"));
    },
  };
}

function criarFerramentas(opcoes: OpcoesBarraLateral): HTMLElement {
  const nav = document.createElement("nav");
  nav.className = "karu-ferramentas";
  nav.setAttribute("aria-label", VOZ.ferramentasRotulo);

  for (const [rotulo, caminho] of ROTA_FERRAMENTAS) {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "karu-ferramenta";
    botao.dataset["rota"] = caminho;
    const texto = document.createElement("span");
    texto.className = "karu-ferramenta-rotulo";
    texto.textContent = rotulo;
    botao.append(texto);
    if (caminho === "/tarefas") {
      const total = document.createElement("span");
      total.className = "karu-selo karu-tarefas-total";
      total.hidden = true;
      botao.append(total);
    }
    botao.addEventListener("click", () => {
      opcoes.aoNavegar(caminho);
    });
    nav.append(botao);
  }

  const criarNota = document.createElement("button");
  criarNota.type = "button";
  criarNota.className = "karu-nova-nota";
  criarNota.append(criarIcone("mais"), document.createTextNode(VOZ.novaNotaAcao));
  criarNota.addEventListener("click", () => opcoes.aoCriarNota?.());
  if (opcoes.aoCriarNota === undefined) {
    criarNota.classList.add("karu-oculto");
  }
  nav.append(criarNota);

  return nav;
}

function criarRodape(opcoes: OpcoesBarraLateral): HTMLElement {
  const rodape = document.createElement("div");
  rodape.className = "karu-barra-lateral-rodape";

  const marca = document.createElement("a");
  marca.className = "karu-marca-rodape";
  const rota = "/sobre-o-karu";
  marca.href = `#${rota}`;
  marca.dataset.rota = rota;
  marca.title = VOZ.sobreEntrada;
  marca.setAttribute("aria-label", VOZ.sobreTitulo);
  marca.addEventListener("click", (ev) => {
    if (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
    ev.preventDefault();
    opcoes.aoNavegar(rota);
  });

  const simbolo = document.createElement("img");
  simbolo.className = "karu-marca-simbolo";
  simbolo.src = "/marca/mascote.png";
  simbolo.alt = "";
  simbolo.setAttribute("aria-hidden", "true");

  const nome = document.createElement("span");
  nome.className = "karu-marca-nome";
  nome.textContent = VOZ.nome;

  marca.append(simbolo, nome);

  // Como na v1 (`ws-chat-sessions-btn`): "💬 Conversas ▲", que abre o histórico para cima.
  const conversas = document.createElement("button");
  conversas.type = "button";
  conversas.className = "karu-conversas-rodape";
  conversas.title = VOZ.conversasRotulo;
  conversas.setAttribute("aria-label", VOZ.conversasRotulo);
  const iconeConversas = document.createElement("span");
  iconeConversas.setAttribute("aria-hidden", "true");
  iconeConversas.textContent = "💬";
  const rotuloConversas = document.createElement("span");
  rotuloConversas.textContent = VOZ.conversasBotao;
  const setaConversas = document.createElement("span");
  setaConversas.className = "karu-conversas-rodape-seta";
  setaConversas.setAttribute("aria-hidden", "true");
  setaConversas.textContent = "▲";
  conversas.append(iconeConversas, rotuloConversas, setaConversas);
  conversas.disabled = opcoes.aoAbrirConversas === undefined;
  if (opcoes.aoAbrirConversas) {
    conversas.addEventListener("click", opcoes.aoAbrirConversas);
  }

  const nova = criarBotaoIcone("mais", VOZ.conversaNova, { classe: "karu-nova-conversa-rodape", aoClicar: opcoes.aoNovaConversa });
  nova.hidden = opcoes.aoNovaConversa === undefined;
  rodape.append(marca, conversas, nova);
  return rodape;
}

function criarAcesso(opcoes: OpcoesBarraLateral): HTMLElement | null {
  if (!ehUrlSite(opcoes.site)) return null;
  const acesso = document.createElement("div"); acesso.className = "karu-lateral-acesso";
  const site = document.createElement("a"); site.href = opcoes.site;
  site.className = "karu-voltar-site"; site.textContent = VOZ.voltarSite;
  acesso.append(site); return acesso;
}

/**
 * Monta a barra lateral inteira e devolve o controle da parte que muda (a árvore).
 */
export function montarBarraLateral(
  container: HTMLElement,
  opcoes: OpcoesBarraLateral,
): ControleBarraLateral {
  let controleArvore: ControleArvore | undefined;
  let termoAtual = "";

  const definirFiltroArvore = (termo: string): void => {
    termoAtual = termo;
    controleArvore?.definirFiltro(termo);
    atualizarPastas();
  };

  const rolagem = document.createElement("div");
  rolagem.className = "karu-arvore-rolagem";

  const linksVisiveis = (): HTMLAnchorElement[] =>
    Array.from(rolagem.querySelectorAll<HTMLAnchorElement>("a.karu-arvore-nota")).filter(
      (link) => !link.closest("[hidden]"),
    );

  const cabecalho = criarCabecalho(opcoes, definirFiltroArvore, () => {
    const primeiro = linksVisiveis()[0];
    primeiro?.focus();
  }, () => {
    controleArvore?.alternarPastas();
    atualizarPastas();
  });
  const atualizarPastas = (): void => cabecalho.atualizarPastas(
    controleArvore?.temPastasAbertas() ?? false,
    rolagem.querySelector(".karu-arvore-ambiente-botao") !== null,
  );
  rolagem.addEventListener("click", atualizarPastas);

  rolagem.addEventListener("keydown", (evento) => {
    if (evento.key !== "ArrowDown" && evento.key !== "ArrowUp" && evento.key !== "Escape") {
      return;
    }
    const atual = rolagem.ownerDocument.activeElement;
    if (!(atual instanceof HTMLAnchorElement) || !atual.classList.contains("karu-arvore-nota")) {
      return;
    }
    if (evento.key === "Escape") {
      evento.preventDefault();
      cabecalho.focarFiltro();
      return;
    }
    const visiveis = linksVisiveis();
    const idx = visiveis.indexOf(atual);
    if (idx === -1) return;
    evento.preventDefault();
    if (evento.key === "ArrowDown") {
      visiveis[idx + 1]?.focus();
    } else if (idx === 0) {
      cabecalho.focarFiltro();
    } else {
      visiveis[idx - 1]?.focus();
    }
  });

  const paineis = criarPainelInboxVinculos(opcoes);
  const ferramentas = criarFerramentas(opcoes);
  const rodape = criarRodape(opcoes);

  const destruirArvore = (): void => {
    controleArvore?.destruir();
    controleArvore = undefined;
    atualizarPastas();
  };

  const marcarFerramenta = (rota: string): void => {
    const rotaBase = rota.split("?")[0] ?? rota;
    const controles = [
      ...paineis.querySelectorAll<HTMLElement>(".karu-ferramenta"),
      ...ferramentas.querySelectorAll<HTMLElement>(".karu-ferramenta"),
      ...rodape.querySelectorAll<HTMLElement>("a[data-rota]"),
    ];
    for (const botao of controles) {
      if (botao.dataset["rota"] === rotaBase) {
        botao.setAttribute("aria-current", "page");
        botao.classList.add("active");
      } else {
        botao.removeAttribute("aria-current");
        botao.classList.remove("active");
      }
    }
  };

  const cancelarAssinatura = opcoes.estado.assinar((est) => {
    marcarFerramenta(est.rotaAtual);
  });

  const acesso = criarAcesso(opcoes);
  container.replaceChildren(
    cabecalho.elemento,
    ferramentas,
    rolagem,
    paineis,
    ...(acesso ? [acesso] : []),
    rodape,
  );
  marcarFerramenta(opcoes.estado.obter().rotaAtual);
  montarArvoreCarregando(rolagem);

  return {
    mostrarTotalTarefas(total: number): void {
      const selo = ferramentas.querySelector<HTMLElement>(".karu-tarefas-total");
      if (selo) { selo.textContent = String(total); selo.hidden = false; }
    },
    mostrarTotalInbox(total: number): void {
      const selo = paineis.querySelector<HTMLElement>(".karu-inbox-total");
      if (selo) { selo.textContent = String(total); }
    },
    mostrarArvore(arvore: RespostaArvoreCofre, caminhoAtivo?: string): void {
      destruirArvore();
      controleArvore = montarArvoreCofre(rolagem, {
        arvore,
        caminhoAtivo,
        aoSelecionarNota: opcoes.aoSelecionarNota,
      });
      // Se já havia um filtro, ele continua valendo na árvore recém-montada.
      if (termoAtual !== "") {
        controleArvore.definirFiltro(termoAtual);
      }
      atualizarPastas();
    },
    mostrarErro(titulo: string, texto: string): void {
      destruirArvore();
      rolagem.replaceChildren(criarCartaoErro({ titulo, texto }));
    },
    atualizarNotaAtiva(caminho: string | undefined): void {
      controleArvore?.atualizarNotaAtiva(caminho);
    },
    definirFiltroArvore,
    destruir(): void {
      destruirArvore();
      cancelarAssinatura();
      container.replaceChildren();
    },
  };
}
