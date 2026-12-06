/**
 * A caixa de busca do Portal (UX-1): a entrada na barra superior e o painel de resultados.
 *
 * O trecho do resultado vem com os delimitadores `\u0002` (início) e `\u0003` (fim) do motor de
 * busca; o destaque é montado **com nós DOM**, nunca com HTML — um `<script>` no trecho aparece
 * como texto. Só o desenho e a interação: a chamada validada e o 401 ficam com o Agy.
 */

import { criarIcone } from "./icones";
import type { DescricaoAmbiente } from "../nucleo/estado";
import { VOZ } from "../voz";

export interface ResultadoBuscaApi {
  readonly caminho: string;
  readonly titulo: string;
  readonly ambiente: string;
  readonly tipo: string;
  readonly trecho: string;
  readonly pontuacao: number;
}

export interface ConsultaBusca {
  readonly q: string;
  readonly ambiente?: string;
  readonly tipo?: string;
}

/** Falhas possíveis da busca (mesmas chaves de `VOZ.erroBusca`). */
export type FalhaBusca =
  | "consultaVazia"
  | "consultaLonga"
  | "ambiente"
  | "limite"
  | "demorou"
  | "semResposta"
  | "generica";

export type ResultadoDaBusca =
  | { readonly ok: true; readonly resultados: readonly ResultadoBuscaApi[] }
  | { readonly ok: false; readonly falha: FalhaBusca };

export interface OpcoesBusca {
  /** A busca validada (o Agy liga na `GET /api/v1/busca`); o `sinal` cancela o pedido anterior. */
  readonly buscar: (consulta: ConsultaBusca, sinal: AbortSignal) => Promise<ResultadoDaBusca>;
  readonly obterAmbientes: () => readonly DescricaoAmbiente[];
  readonly aoAbrirNota: (caminho: string) => void;
  /** A consulta que veio da hash, para sobreviver ao recarregar. */
  readonly consultaInicial?: string;
  /** Avisa a consulta a cada rodada (o Agy grava na hash `#/busca?q=`). */
  readonly aoMudarConsulta?: (q: string) => void;
  readonly esperaMs?: number;
}

export interface ControleBusca {
  focar(): void;
  definirConsulta(q: string): void;
  obterConsulta(): string;
  atualizarAmbientes(): void;
  destruir(): void;
}

const TIPOS = ["nota", "projeto", "area", "fonte", "tarefas_avulsas"] as const;
const CONSULTA_MAXIMA = 200;
const ESPERA_PADRAO_MS = 250;

/** Rótulo de exibição de um tipo da busca. */
export function rotuloDoTipo(tipo: string): string {
  switch (tipo) {
    case "nota":
      return VOZ.tipoBusca.nota;
    case "projeto":
      return VOZ.tipoBusca.projeto;
    case "area":
      return VOZ.tipoBusca.area;
    case "fonte":
      return VOZ.tipoBusca.fonte;
    case "tarefas_avulsas":
      return VOZ.tipoBusca.tarefas;
    default:
      return tipo;
  }
}

/**
 * Monta o trecho destacado a partir dos delimitadores `\u0002`/`\u0003`, com nós DOM. Delimitador
 * malformado (início sem fim, ou fim solto) vira texto normal; o conteúdo nunca é interpretado.
 */
export function criarTrechoDestacado(trecho: string): DocumentFragment {
  const fragmento = document.createDocumentFragment();
  let buffer = "";
  let dentro = false;

  const soltar = (): void => {
    if (buffer !== "") {
      fragmento.append(document.createTextNode(buffer));
      buffer = "";
    }
  };

  for (const caractere of trecho) {
    if (caractere === "\u0002") {
      soltar();
      dentro = true;
      continue;
    }
    if (caractere === "\u0003") {
      if (dentro) {
        if (buffer !== "") {
          const marca = document.createElement("mark");
          marca.className = "karu-busca-destaque";
          marca.textContent = buffer;
          fragmento.append(marca);
          buffer = "";
        }
        dentro = false;
      } else {
        buffer += caractere; // delimitador de fim solto: texto normal
      }
      continue;
    }
    buffer += caractere;
  }

  // Início sem fim: o resto vira texto normal, sem marcação.
  soltar();
  return fragmento;
}

function ehFonte(resultado: ResultadoBuscaApi): boolean {
  return resultado.tipo === "fonte" || resultado.ambiente === "fontes";
}

interface Referencias {
  readonly entrada: HTMLInputElement;
  readonly painel: HTMLElement;
  readonly corpo: HTMLElement;
  readonly filtroAmbiente: HTMLSelectElement;
  readonly filtroTipo: HTMLSelectElement;
  readonly pai: HTMLElement;
}

function preencherSeletor(
  seletor: HTMLSelectElement,
  todos: string,
  opcoes: readonly { readonly id: string; readonly rotulo: string }[],
): void {
  const fragmento = document.createDocumentFragment();
  const inicial = document.createElement("option");
  inicial.value = "";
  inicial.textContent = todos;
  fragmento.append(inicial);
  for (const item of opcoes) {
    const opcao = document.createElement("option");
    opcao.value = item.id;
    opcao.textContent = item.rotulo;
    fragmento.append(opcao);
  }
  seletor.replaceChildren(fragmento);
}

function mostrarDica(corpo: HTMLElement): void {
  const p = document.createElement("p");
  p.className = "karu-busca-estado";
  p.dataset["estado"] = "dica";
  p.textContent = VOZ.buscaDica;
  corpo.replaceChildren(p);
}

function mostrarCarregando(corpo: HTMLElement): void {
  const p = document.createElement("p");
  p.className = "karu-busca-estado";
  p.dataset["estado"] = "carregando";
  p.setAttribute("role", "status");
  p.textContent = VOZ.buscaProcurando;
  corpo.replaceChildren(p);
}

function mostrarFalha(corpo: HTMLElement, falha: FalhaBusca): void {
  const mensagem = VOZ.erroBusca[falha];
  const caixa = document.createElement("div");
  caixa.className = "karu-busca-estado karu-busca-estado--erro";
  caixa.dataset["estado"] = "erro";
  caixa.setAttribute("role", "alert");
  const titulo = document.createElement("strong");
  titulo.textContent = mensagem.titulo;
  const texto = document.createElement("span");
  texto.textContent = mensagem.descricao;
  caixa.append(titulo, texto);
  corpo.replaceChildren(caixa);
}

function mostrarVazio(corpo: HTMLElement): void {
  const caixa = document.createElement("div");
  caixa.className = "karu-busca-estado";
  caixa.dataset["estado"] = "vazio";
  const titulo = document.createElement("strong");
  titulo.textContent = VOZ.buscaVazioTitulo;
  const texto = document.createElement("span");
  texto.textContent = VOZ.buscaVazioTexto;
  caixa.append(titulo, texto);
  corpo.replaceChildren(caixa);
}

function criarItemResultado(
  resultado: ResultadoBuscaApi,
  indice: number,
  idBase: string,
  rotuloAmbiente: string,
): HTMLElement {
  const fonte = ehFonte(resultado);
  const item = document.createElement("li");
  item.className = fonte ? "karu-busca-item karu-busca-item--fonte" : "karu-busca-item";
  item.id = `${idBase}-item-${indice}`;
  item.setAttribute("role", "option");
  item.setAttribute("aria-selected", "false");
  if (fonte) {
    item.setAttribute("aria-disabled", "true");
  }
  item.dataset["caminho"] = resultado.caminho;
  item.dataset["indice"] = String(indice);
  if (fonte) {
    item.dataset["fonte"] = "true";
  }

  const titulo = document.createElement("span");
  titulo.className = "karu-busca-item-titulo";
  titulo.textContent = resultado.titulo;

  const meta = document.createElement("span");
  meta.className = "karu-busca-item-meta";

  const ambiente = document.createElement("span");
  ambiente.className = "karu-busca-item-ambiente";
  ambiente.textContent = rotuloAmbiente;

  const tipo = document.createElement("span");
  tipo.className = "karu-busca-item-tipo";
  tipo.textContent = rotuloDoTipo(resultado.tipo);

  meta.append(ambiente, tipo);

  if (fonte) {
    const selo = document.createElement("span");
    selo.className = "karu-selo karu-selo--suave karu-busca-item-selo";
    selo.textContent = VOZ.buscaFonteEmBreve;
    meta.append(selo);
  }

  const trecho = document.createElement("p");
  trecho.className = "karu-busca-item-trecho";
  trecho.append(criarTrechoDestacado(resultado.trecho));

  item.append(titulo, meta, trecho);
  return item;
}

/** Monta a caixa de busca dentro de `container` e devolve o controle. */
export function montarBuscaTopo(container: HTMLElement, opcoes: OpcoesBusca): ControleBusca {
  const documento = container.ownerDocument;
  const esperaMs = opcoes.esperaMs ?? ESPERA_PADRAO_MS;
  const idBase = `karu-busca-${Math.random().toString(36).slice(2, 8)}`;

  const caixa = document.createElement("div");
  caixa.className = "karu-busca karu-busca-topo";

  const entrada = document.createElement("input");
  entrada.type = "search";
  entrada.className = "karu-busca-entrada";
  entrada.placeholder = VOZ.buscaGlobalPlaceholder;
  entrada.setAttribute("aria-label", VOZ.buscaGlobalRotulo);
  entrada.setAttribute("role", "combobox");
  entrada.setAttribute("aria-expanded", "false");
  entrada.setAttribute("aria-controls", `${idBase}-painel`);
  entrada.setAttribute("aria-autocomplete", "list");
  entrada.value = opcoes.consultaInicial ?? "";

  const icone = document.createElement("span");
  icone.className = "karu-busca-icone";
  icone.setAttribute("aria-hidden", "true");
  icone.append(criarIcone("busca"));

  // No celular a caixa vira uma tela cheia: o botão abre e o "voltou" fecha.
  const abrirBotao = document.createElement("button");
  abrirBotao.type = "button";
  abrirBotao.className = "karu-busca-abrir";
  abrirBotao.setAttribute("aria-label", VOZ.buscaGlobalRotulo);
  abrirBotao.append(criarIcone("busca"));

  const voltar = document.createElement("button");
  voltar.type = "button";
  voltar.className = "karu-busca-voltar";
  voltar.setAttribute("aria-label", VOZ.buscaVoltar);
  voltar.append(criarIcone("chevron-esquerda"));

  const painel = document.createElement("div");
  painel.className = "karu-busca-painel karu-oculto";
  painel.id = `${idBase}-painel`;

  const filtros = document.createElement("div");
  filtros.className = "karu-busca-filtros";

  const filtroAmbiente = document.createElement("select");
  filtroAmbiente.className = "karu-seletor karu-busca-filtro";
  filtroAmbiente.setAttribute("aria-label", VOZ.buscaAmbienteRotulo);
  const filtroTipo = document.createElement("select");
  filtroTipo.className = "karu-seletor karu-busca-filtro";
  filtroTipo.setAttribute("aria-label", VOZ.buscaTipoRotulo);
  filtros.append(filtroAmbiente, filtroTipo);

  const corpo = document.createElement("div");
  corpo.className = "karu-busca-resultados";
  corpo.id = `${idBase}-resultados`;
  corpo.setAttribute("role", "listbox");
  corpo.setAttribute("aria-label", VOZ.buscaResultadosRotulo);

  painel.append(filtros, corpo);
  caixa.append(voltar, entrada, icone, abrirBotao, painel);
  container.replaceChildren(caixa);

  const atualizarAmbientes = (): void => {
    const valorAnterior = filtroAmbiente.value;
    const lista = opcoes.obterAmbientes().map((amb) => ({ id: amb.id, rotulo: amb.rotulo }));
    preencherSeletor(filtroAmbiente, VOZ.buscaTodos, lista);
    if (valorAnterior !== "" && lista.some((amb) => amb.id === valorAnterior)) {
      filtroAmbiente.value = valorAnterior;
    } else {
      filtroAmbiente.value = "";
    }
  };

  atualizarAmbientes();
  preencherSeletor(
    filtroTipo,
    VOZ.buscaTodos,
    TIPOS.map((tipo) => ({ id: tipo, rotulo: rotuloDoTipo(tipo) })),
  );

  const rotuloDoAmbiente = (ambiente: string): string =>
    opcoes.obterAmbientes().find((amb) => amb.id === ambiente)?.rotulo ?? ambiente;

  let temporizador: ReturnType<typeof setTimeout> | undefined;
  let controlador: AbortController | undefined;
  let sequencia = 0;
  let indiceAtivo = -1;
  let itens: HTMLElement[] = [];
  let cancelado = false;
  let sincronizando = false;

  const aberto = (): boolean => !painel.classList.contains("karu-oculto");
  const abrir = (): void => {
    atualizarAmbientes();
    painel.classList.remove("karu-oculto");
    caixa.classList.add("karu-busca--aberta");
    entrada.setAttribute("aria-expanded", "true");
  };
  const fechar = (): void => {
    painel.classList.add("karu-oculto");
    caixa.classList.remove("karu-busca--aberta");
    entrada.setAttribute("aria-expanded", "false");
    definirAtivo(-1);
  };

  const destacar = (): void => {
    itens.forEach((item, indice) => {
      const ativo = indice === indiceAtivo;
      item.classList.toggle("karu-busca-item--ativo", ativo);
      item.setAttribute("aria-selected", ativo ? "true" : "false");
    });
    if (indiceAtivo >= 0 && itens[indiceAtivo]) {
      entrada.setAttribute("aria-activedescendant", itens[indiceAtivo]!.id);
    } else {
      entrada.removeAttribute("aria-activedescendant");
    }
  };

  function definirAtivo(indice: number): void {
    indiceAtivo = indice;
    destacar();
  }

  const clicaveis = (): HTMLElement[] => itens.filter((item) => item.dataset["fonte"] !== "true");

  const mover = (passo: number): void => {
    const lista = clicaveis();
    if (lista.length === 0) return;
    const itemAtual = indiceAtivo >= 0 ? itens[indiceAtivo] : undefined;
    const atual = itemAtual ? lista.indexOf(itemAtual) : -1;
    let proximo = atual + passo;
    if (proximo < 0) proximo = lista.length - 1;
    if (proximo >= lista.length) proximo = 0;
    const alvo = lista[proximo];
    if (alvo) definirAtivo(itens.indexOf(alvo));
  };

  const abrirItem = (item: HTMLElement | undefined): void => {
    if (!item || item.dataset["fonte"] === "true") return;
    const caminho = item.dataset["caminho"];
    if (caminho) {
      fechar();
      opcoes.aoAbrirNota(caminho);
    }
  };

  const montarLista = (resultados: readonly ResultadoBuscaApi[]): void => {
    const lista = document.createElement("ul");
    lista.className = "karu-busca-lista";
    itens = [];
    resultados.forEach((resultado, indice) => {
      const item = criarItemResultado(
        resultado,
        indice,
        idBase,
        rotuloDoAmbiente(resultado.ambiente),
      );
      lista.append(item);
      itens.push(item);
    });
    corpo.replaceChildren(lista);
    definirAtivo(-1);
  };

  const executar = async (): Promise<void> => {
    if (cancelado) return;
    const minha = ++sequencia;
    controlador?.abort();
    controlador = undefined;

    const q = entrada.value.trim();
    sincronizando = true;
    opcoes.aoMudarConsulta?.(entrada.value);
    sincronizando = false;

    if (q === "") {
      mostrarDica(corpo);
      itens = [];
      entrada.removeAttribute("aria-activedescendant");
      return;
    }
    if (q.length > CONSULTA_MAXIMA) {
      mostrarFalha(corpo, "consultaLonga");
      itens = [];
      entrada.removeAttribute("aria-activedescendant");
      return;
    }

    controlador = new AbortController();
    mostrarCarregando(corpo);
    itens = [];
    definirAtivo(-1);

    let resultado: ResultadoDaBusca;
    try {
      resultado = await opcoes.buscar(
        {
          q,
          ambiente: filtroAmbiente.value === "" ? undefined : filtroAmbiente.value,
          tipo: filtroTipo.value === "" ? undefined : filtroTipo.value,
        },
        controlador.signal,
      );
    } catch {
      if (minha === sequencia && !cancelado) mostrarFalha(corpo, "generica");
      return;
    }
    if (minha !== sequencia || cancelado) return;

    if (!resultado.ok) {
      mostrarFalha(corpo, resultado.falha);
      return;
    }
    if (resultado.resultados.length === 0) {
      mostrarVazio(corpo);
      return;
    }
    montarLista(resultado.resultados);
  };

  const agendar = (): void => {
    abrir();
    if (temporizador !== undefined) clearTimeout(temporizador);
    temporizador = setTimeout(() => {
      void executar();
    }, esperaMs);
  };

  entrada.addEventListener("input", agendar);
  entrada.addEventListener("focus", () => {
    abrir();
    if (entrada.value.trim() === "" && itens.length === 0) mostrarDica(corpo);
  });

  abrirBotao.addEventListener("click", () => {
    focar();
  });
  voltar.addEventListener("click", () => {
    fechar();
    entrada.blur();
  });

  filtroAmbiente.addEventListener("change", () => {
    if (entrada.value.trim() !== "") void executar();
  });
  filtroTipo.addEventListener("change", () => {
    if (entrada.value.trim() !== "") void executar();
  });

  entrada.addEventListener("keydown", (evento) => {
    if (evento.key === "ArrowDown") {
      evento.preventDefault();
      abrir();
      mover(1);
    } else if (evento.key === "ArrowUp") {
      evento.preventDefault();
      mover(-1);
    } else if (evento.key === "Enter") {
      if (indiceAtivo >= 0) {
        evento.preventDefault();
        abrirItem(itens[indiceAtivo]);
      }
    } else if (evento.key === "Escape") {
      fechar();
    }
  });

  painel.addEventListener("click", (evento) => {
    const alvo = evento.target as HTMLElement | null;
    const item = alvo?.closest<HTMLElement>(".karu-busca-item");
    if (item) abrirItem(item);
  });

  const aoClicarFora = (evento: Event): void => {
    if (aberto() && !caixa.contains(evento.target as Node)) fechar();
  };
  documento.addEventListener("click", aoClicarFora);

  const aoAtalho = (evento: KeyboardEvent): void => {
    const alvo = evento.target as HTMLElement | null;
    const digitando =
      alvo !== null &&
      (alvo.tagName === "INPUT" || alvo.tagName === "TEXTAREA" || alvo.isContentEditable);
    if ((evento.key === "k" || evento.key === "K") && (evento.ctrlKey || evento.metaKey)) {
      evento.preventDefault();
      focar();
      return;
    }
    if (evento.key === "/" && !digitando && !evento.ctrlKey && !evento.metaKey && !evento.altKey) {
      evento.preventDefault();
      focar();
    }
  };
  documento.addEventListener("keydown", aoAtalho);

  function focar(): void {
    abrir();
    entrada.focus();
    entrada.select();
  }

  const controle: ControleBusca = {
    focar,
    definirConsulta(q: string): void {
      entrada.value = q;
      if (sincronizando) return;
      if (q.trim() === "") {
        if (temporizador !== undefined) clearTimeout(temporizador);
        void executar();
        return;
      }
      agendar();
    },
    obterConsulta(): string {
      return entrada.value;
    },
    atualizarAmbientes,
    destruir(): void {
      cancelado = true;
      sequencia += 1;
      if (temporizador !== undefined) clearTimeout(temporizador);
      controlador?.abort();
      controlador = undefined;
      documento.removeEventListener("click", aoClicarFora);
      documento.removeEventListener("keydown", aoAtalho);
      caixa.remove();
    },
  };

  if ((opcoes.consultaInicial ?? "").trim() !== "") {
    abrir();
    void executar();
  } else {
    mostrarDica(corpo);
  }
  return controle;
}
