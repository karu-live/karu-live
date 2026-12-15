import type {
  AmbienteArvoreApi,
  NotaResumoApi,
  PastaArvoreApi,
  RespostaArvoreCofre,
} from "../nucleo/api";
import { codificarCaminhoRotaNota } from "../nucleo/markdown";
import { VOZ } from "../voz";
import { criarEsqueleto } from "./estados";
import { criarIcone } from "./icones";

export interface OpcoesArvore {
  readonly arvore: RespostaArvoreCofre;
  readonly caminhoAtivo?: string;
  readonly aoSelecionarNota: (caminho: string) => void;
  readonly pastasAbertasInicialmente?: boolean;
}

export interface ControleArvore {
  atualizarNotaAtiva(caminho: string | undefined): void;
  temPastasAbertas(): boolean;
  alternarPastas(): void;
  /** Filtra a árvore pelo nome (arquivo e pasta), sem ir ao servidor. Vazio limpa o filtro. */
  definirFiltro(termo: string): void;
  destruir(): void;
}

interface NoNota {
  readonly li: HTMLLIElement;
  readonly link: HTMLAnchorElement;
  readonly titulo: string;
  readonly arquivo: string;
  visivel?: boolean;
}

/** Extrai o nome do arquivo (último segmento) de um caminho da árvore. */
function nomeArquivoDoCaminho(caminho: string): string {
  const normalizado = caminho.replace(/\\/g, "/");
  const ultimaBarra = normalizado.lastIndexOf("/");
  return ultimaBarra >= 0 ? normalizado.slice(ultimaBarra + 1) : normalizado;
}

/** Verifica se o termo normalizado casa com o título exibido ou com o nome do arquivo. */
function notaCasaFiltro(nota: NoNota, alvo: string): boolean {
  return (
    nomeNormalizado(nota.titulo).includes(alvo) ||
    nomeNormalizado(nota.arquivo).includes(alvo)
  );
}

interface NoPasta {
  readonly li: HTMLLIElement;
  readonly botao: HTMLButtonElement;
  readonly lista: HTMLUListElement;
  readonly nomeEl: HTMLElement;
  readonly nome: string;
  readonly notas: NoNota[];
  readonly pastas: NoPasta[];
  aberta: boolean;
  visivel?: boolean;
  casaNome?: boolean;
}

interface NoAmbiente {
  readonly secao: HTMLElement;
  readonly botao: HTMLButtonElement;
  readonly lista: HTMLUListElement;
  aberta: boolean;
  readonly notas: NoNota[];
  readonly pastas: NoPasta[];
  visivel?: boolean;
}

/** minúsculas e sem acentos, para casar "fermentacao" com "Fermentação". */
export function nomeNormalizado(valor: string): string {
  return valor
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

/**
 * Monta o nome com o pedaço que casou destacado, com nós DOM (`<mark>`), sem `innerHTML`.
 * Casa sem acento e sem caixa; se não achar, devolve o nome inteiro como texto.
 */
export function criarNomeDestacado(nome: string, termo: string): DocumentFragment {
  const fragmento = document.createDocumentFragment();
  const alvo = nomeNormalizado(termo.trim());
  const chars = Array.from(nome);

  if (alvo === "") {
    fragmento.append(document.createTextNode(nome));
    return fragmento;
  }

  const normPorChar = chars.map((c) => nomeNormalizado(c));
  const normNome = normPorChar.join("");
  const inicio = normNome.indexOf(alvo);

  if (inicio === -1) {
    fragmento.append(document.createTextNode(nome));
    return fragmento;
  }

  const fim = inicio + alvo.length;
  let posicao = 0;
  let primeiro = -1;
  let ultimo = -1;
  for (let i = 0; i < chars.length; i += 1) {
    const largura = normPorChar[i]?.length ?? 0;
    if (largura > 0) {
      if (primeiro === -1 && posicao + largura > inicio) primeiro = i;
      if (posicao < fim) ultimo = i + 1;
    }
    posicao += largura;
  }

  if (primeiro === -1) {
    fragmento.append(document.createTextNode(nome));
    return fragmento;
  }

  if (primeiro > 0) {
    fragmento.append(document.createTextNode(chars.slice(0, primeiro).join("")));
  }
  const marca = document.createElement("mark");
  marca.className = "karu-arvore-destaque";
  marca.textContent = chars.slice(primeiro, ultimo).join("");
  fragmento.append(marca);
  if (ultimo < chars.length) {
    fragmento.append(document.createTextNode(chars.slice(ultimo).join("")));
  }
  return fragmento;
}

function contarNotasPasta(pasta: PastaArvoreApi): number {
  let total = pasta.notas.length;
  for (const sub of pasta.pastas) {
    total += contarNotasPasta(sub);
  }
  return total;
}

function criarLinkNota(
  nota: NotaResumoApi,
  linksPorCaminho: Map<string, HTMLAnchorElement>,
  aoSelecionarNota: (caminho: string) => void,
  coletor: NoNota[],
): NoNota {
  const li = document.createElement("li");
  li.className = "karu-arvore-item";

  const a = document.createElement("a");
  a.className = "karu-arvore-nota";
  a.href = `#/nota/${codificarCaminhoRotaNota(nota.caminho)}`;
  a.textContent = nota.titulo;
  a.title = nota.inativo === true ? `${nota.titulo} (${VOZ.arvoreInativo})` : nota.titulo;
  a.dataset["caminho"] = nota.caminho;
  a.addEventListener("click", (ev) => {
    ev.preventDefault();
    aoSelecionarNota(nota.caminho);
  });

  linksPorCaminho.set(nota.caminho, a);
  const no: NoNota = {
    li,
    link: a,
    titulo: nota.titulo,
    arquivo: nomeArquivoDoCaminho(nota.caminho),
  };
  coletor.push(no);
  li.append(a);
  if (nota.inativo === true) {
    // A marca fica fora do link: o filtro reescreve o texto do link e não pode apagá-la.
    li.classList.add("karu-arvore-item--inativo");
    const marca = document.createElement("span");
    marca.className = "karu-arvore-marca-inativo";
    marca.textContent = VOZ.arvoreInativo;
    li.append(marca);
  }
  return no;
}

function criarPastaNo(
  pasta: PastaArvoreApi,
  linksPorCaminho: Map<string, HTMLAnchorElement>,
  aoSelecionarNota: (caminho: string) => void,
  abertaInicialmente: boolean,
  todasNotas: NoNota[],
): NoPasta {
  const li = document.createElement("li");
  li.className = "karu-arvore-pasta";
  li.dataset["pasta"] = pasta.caminho;

  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = "karu-arvore-pasta-botao";
  botao.setAttribute("aria-expanded", abertaInicialmente ? "true" : "false");

  const icone = document.createElement("span");
  icone.className = "karu-arvore-seta";
  icone.setAttribute("aria-hidden", "true");
  icone.append(criarIcone("chevron-direita"));

  const nomeEl = document.createElement("span");
  nomeEl.textContent = pasta.nome;

  const contagem = document.createElement("span");
  contagem.className = "karu-arvore-contagem";
  contagem.textContent = String(contarNotasPasta(pasta));

  botao.append(icone, nomeEl, contagem);

  const lista = document.createElement("ul");
  lista.className = "karu-arvore-lista";
  lista.hidden = !abertaInicialmente;

  const no: NoPasta = {
    li,
    botao,
    lista,
    nomeEl,
    nome: pasta.nome,
    notas: [],
    pastas: [],
    aberta: abertaInicialmente,
  };

  for (const nota of pasta.notas) {
    const noNota = criarLinkNota(nota, linksPorCaminho, aoSelecionarNota, todasNotas);
    no.notas.push(noNota);
    lista.append(noNota.li);
  }
  for (const sub of pasta.pastas) {
    const subNo = criarPastaNo(sub, linksPorCaminho, aoSelecionarNota, abertaInicialmente, todasNotas);
    no.pastas.push(subNo);
    lista.append(subNo.li);
  }

  botao.addEventListener("click", () => {
    const proximaAberta = botao.getAttribute("aria-expanded") !== "true";
    no.aberta = proximaAberta;
    botao.setAttribute("aria-expanded", proximaAberta ? "true" : "false");
    lista.hidden = !proximaAberta;
  });

  li.append(botao, lista);
  return no;
}

function criarGrupoAmbiente(
  ambiente: AmbienteArvoreApi,
  linksPorCaminho: Map<string, HTMLAnchorElement>,
  aoSelecionarNota: (caminho: string) => void,
  abertaInicialmente: boolean,
  todasNotas: NoNota[],
): NoAmbiente {
  const secao = document.createElement("section");
  secao.className = "karu-arvore-ambiente";
  secao.dataset["ambiente"] = ambiente.nome;

  const titulo = document.createElement("h2");
  titulo.className = "karu-arvore-ambiente-titulo";
  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = "karu-arvore-ambiente-botao";
  botao.setAttribute("aria-expanded", abertaInicialmente ? "true" : "false");
  const seta = document.createElement("span");
  seta.className = "karu-arvore-seta";
  seta.append(criarIcone("chevron-direita"));
  const nome = document.createElement("span");
  nome.textContent = ambiente.pessoa?.nome ?? ambiente.nome;
  const contagem = document.createElement("span");
  contagem.className = "karu-arvore-contagem";
  contagem.textContent = String(ambiente.notas.length + ambiente.pastas.reduce(
    (total, pasta) => total + contarNotasPasta(pasta), 0,
  ));
  botao.append(seta, nome, contagem);
  titulo.append(botao);
  secao.append(titulo);

  const lista = document.createElement("ul");
  lista.className = "karu-arvore-lista";

  const notas: NoNota[] = [];
  const pastas: NoPasta[] = [];

  for (const nota of ambiente.notas) {
    const no = criarLinkNota(nota, linksPorCaminho, aoSelecionarNota, todasNotas);
    notas.push(no);
    lista.append(no.li);
  }
  for (const pasta of ambiente.pastas) {
    const no = criarPastaNo(pasta, linksPorCaminho, aoSelecionarNota, abertaInicialmente, todasNotas);
    pastas.push(no);
    lista.append(no.li);
  }

  const grupo: NoAmbiente = { secao, botao, lista, aberta: abertaInicialmente, notas, pastas };
  lista.hidden = !abertaInicialmente;
  botao.addEventListener("click", () => {
    grupo.aberta = botao.getAttribute("aria-expanded") !== "true";
    botao.setAttribute("aria-expanded", String(grupo.aberta));
    lista.hidden = !grupo.aberta;
  });
  secao.append(lista);
  return grupo;
}

function todasAsPastas(ambientes: readonly NoAmbiente[]): NoPasta[] {
  const todas: NoPasta[] = [];
  const visitar = (pastas: readonly NoPasta[]): void => {
    for (const pasta of pastas) {
      todas.push(pasta);
      visitar(pasta.pastas);
    }
  };
  for (const amb of ambientes) {
    visitar(amb.pastas);
  }
  return todas;
}

/**
 * Monta a árvore de pastas e notas agrupada por ambiente, sem lista fixa de ambientes.
 */
export function montarArvoreCofre(container: HTMLElement, opcoes: OpcoesArvore): ControleArvore {
  const nav = document.createElement("nav");
  nav.className = "karu-arvore";
  nav.setAttribute("aria-label", VOZ.arvoreRotulo);

  const linksPorCaminho = new Map<string, HTMLAnchorElement>();
  const abertaInicialmente = opcoes.pastasAbertasInicialmente ?? false;
  const todasNotas: NoNota[] = [];

  const vazio = document.createElement("div");
  vazio.className = "karu-arvore-vazio karu-oculto";
  const vazioTitulo = document.createElement("strong");
  vazioTitulo.textContent = VOZ.filtroArvoreVazioTitulo;
  const vazioTexto = document.createElement("span");
  vazioTexto.textContent = VOZ.filtroArvoreVazioTexto;
  vazio.append(vazioTitulo, vazioTexto);

  const ambientes: NoAmbiente[] = [];

  if (opcoes.arvore.ambientes.length === 0) {
    const semAmbientes = document.createElement("p");
    semAmbientes.className = "karu-texto-suave";
    semAmbientes.textContent = VOZ.vazioTexto;
    nav.append(semAmbientes);
  } else {
    for (const amb of opcoes.arvore.ambientes) {
      const no = criarGrupoAmbiente(
        amb,
        linksPorCaminho,
        opcoes.aoSelecionarNota,
        abertaInicialmente,
        todasNotas,
      );
      ambientes.push(no);
      nav.append(no.secao);
    }
    nav.append(vazio);
  }

  const todasPastas = todasAsPastas(ambientes);

  const restaurar = (): void => {
    for (const nota of todasNotas) {
      nota.li.hidden = false;
      nota.link.replaceChildren(document.createTextNode(nota.titulo));
    }
    for (const pasta of todasPastas) {
      pasta.li.hidden = false;
      pasta.nomeEl.replaceChildren(document.createTextNode(pasta.nome));
      pasta.botao.setAttribute("aria-expanded", pasta.aberta ? "true" : "false");
      pasta.lista.hidden = !pasta.aberta;
    }
    for (const amb of ambientes) {
      amb.secao.hidden = false;
      amb.botao.setAttribute("aria-expanded", String(amb.aberta));
      amb.lista.hidden = !amb.aberta;
    }
    vazio.classList.add("karu-oculto");
  };

  /** Marca a visibilidade de uma pasta (e das filhas). Devolve se a pasta fica visível. */
  const avaliarPasta = (alvo: string, pasta: NoPasta): boolean => {
    const casaNome = nomeNormalizado(pasta.nome).includes(alvo);
    let visivel = casaNome;
    for (const nota of pasta.notas) {
      nota.visivel = notaCasaFiltro(nota, alvo);
      if (nota.visivel) visivel = true;
    }
    for (const sub of pasta.pastas) {
      if (avaliarPasta(alvo, sub)) visivel = true;
    }
    pasta.visivel = visivel;
    pasta.casaNome = casaNome;
    return visivel;
  };

  const definirFiltro = (termo: string): void => {
    const alvo = nomeNormalizado(termo.trim());
    if (alvo === "") {
      restaurar();
      return;
    }
    vazio.classList.add("karu-oculto");

    for (const amb of ambientes) {
      let algoVisivel = false;
      for (const nota of amb.notas) {
        nota.visivel = notaCasaFiltro(nota, alvo);
        if (nota.visivel) algoVisivel = true;
      }
      for (const pasta of amb.pastas) {
        if (avaliarPasta(alvo, pasta)) algoVisivel = true;
      }
      amb.visivel = algoVisivel;
      amb.secao.hidden = !algoVisivel;
      if (algoVisivel) {
        amb.botao.setAttribute("aria-expanded", "true");
        amb.lista.hidden = false;
      }
    }

    for (const nota of todasNotas) {
      const visivel = nota.visivel === true;
      nota.li.hidden = !visivel;
      nota.link.replaceChildren(
        visivel ? criarNomeDestacado(nota.titulo, termo) : document.createTextNode(nota.titulo),
      );
    }

    for (const pasta of todasPastas) {
      const visivel = pasta.visivel === true;
      pasta.li.hidden = !visivel;
      pasta.nomeEl.replaceChildren(
        pasta.casaNome === true
          ? criarNomeDestacado(pasta.nome, termo)
          : document.createTextNode(pasta.nome),
      );
      if (visivel) {
        pasta.botao.setAttribute("aria-expanded", "true");
        pasta.lista.hidden = false;
      }
    }

    const nada = !ambientes.some((amb) => amb.visivel === true);
    vazio.classList.toggle("karu-oculto", !nada);
  };

  const atualizarNotaAtiva = (caminho: string | undefined): void => {
    for (const [cam, el] of linksPorCaminho) {
      if (caminho !== undefined && cam === caminho) {
        el.setAttribute("aria-current", "page");
      } else {
        el.removeAttribute("aria-current");
      }
    }
  };

  atualizarNotaAtiva(opcoes.caminhoAtivo);
  container.replaceChildren(nav);

  return {
    atualizarNotaAtiva,
    definirFiltro,
    temPastasAbertas: () => ambientes.some(amb => amb.botao.getAttribute("aria-expanded") === "true"),
    alternarPastas(): void {
      const abrir = !ambientes.some(amb => amb.botao.getAttribute("aria-expanded") === "true");
      const primeiroNivel = new Set(ambientes.flatMap(amb => amb.pastas));
      for (const amb of ambientes) amb.aberta = abrir;
      for (const pasta of todasPastas) pasta.aberta = abrir && primeiroNivel.has(pasta);
      restaurar();
    },
    destruir(): void {
      nav.remove();
      linksPorCaminho.clear();
    },
  };
}

/** Monta o estado de carregando da árvore (esqueleto de linhas). */
export function montarArvoreCarregando(container: HTMLElement): void {
  container.replaceChildren(criarEsqueleto(5));
}
