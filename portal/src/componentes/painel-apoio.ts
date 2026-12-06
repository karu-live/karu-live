/**
 * Painel de apoio reutilizável (UX-5): abre abaixo da conversa com o Karu sem tirar o documento
 * atual da tela, com conteúdo plugável trocável pelos botões no rodapé.
 *
 * Padrão de foco e teclado alinhado ao painel do Telegram:
 * - `Esc` fecha e devolve o foco ao controle anterior;
 * - `Tab` / `Shift+Tab` mantém o ciclo de foco dentro do painel enquanto aberto.
 */

import { criarBotaoIcone } from "./icones";
import { VOZ } from "../voz";

export interface ContextoAbaApoio {
  readonly fechar: () => void;
}

export interface AbaPainelApoio {
  readonly id: string;
  readonly rotulo: string;
  readonly titulo: string;
  readonly desabilitada?: boolean;
  readonly selo?: string;
  readonly dica?: string;
  readonly montar: (corpo: HTMLElement, contexto: ContextoAbaApoio) => (() => void) | void;
}

export interface AcaoDireitaPainelApoio {
  readonly rotulo: string;
  readonly aoClicar: () => void;
  readonly desabilitada?: boolean;
}

export interface OpcoesPainelApoio {
  readonly abas: readonly AbaPainelApoio[];
  readonly acaoDireita?: AcaoDireitaPainelApoio;
  readonly aoMudarAbertura?: (aberta: boolean, abaId: string | null) => void;
}

export interface ControlePainelApoio {
  abrir(abaId?: string): void;
  fechar(): void;
  alternar(abaId: string): void;
  atualizar(): void;
  estaAberto(): boolean;
  obterAbaAtiva(): string | null;
  destruir(): void;
}

const SELETOR_FOCAVEIS =
  "button:not([disabled]), [href], input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex='-1'])";

let contadorPaineis = 0;

/** Monta o painel de apoio reutilizável dentro de `container`. */
export function montarPainelApoio(
  container: HTMLElement,
  opcoes: OpcoesPainelApoio,
): ControlePainelApoio {
  const documento = container.ownerDocument;
  const idBase = `karu-painel-apoio-${(contadorPaineis += 1)}`;
  const idTitulo = `${idBase}-titulo`;
  const idCorpo = `${idBase}-corpo`;

  const envoltorio = document.createElement("div");
  envoltorio.className = "karu-painel-apoio-envoltorio";
  envoltorio.dataset["estado"] = "fechado";
  envoltorio.hidden = true;

  const painel = document.createElement("section");
  painel.className = "karu-painel-apoio";
  painel.id = idBase;
  painel.setAttribute("role", "region");
  painel.setAttribute("aria-labelledby", idTitulo);
  painel.setAttribute("aria-describedby", idCorpo);
  painel.tabIndex = -1;
  painel.hidden = true;

  const cabecalho = document.createElement("div");
  cabecalho.className = "karu-painel-apoio-cabecalho";

  const titulo = document.createElement("h2");
  titulo.className = "karu-painel-apoio-titulo";
  titulo.id = idTitulo;
  titulo.textContent = VOZ.apoioRotulo;

  const botaoFechar = criarBotaoIcone("fechar", VOZ.apoioFechar, {
    classe: "karu-icone-botao--quadrado karu-painel-apoio-fechar",
    aoClicar: () => fechar(),
  });
  cabecalho.append(titulo, botaoFechar);

  const corpo = document.createElement("div");
  corpo.className = "karu-painel-apoio-corpo";
  corpo.id = idCorpo;

  painel.append(cabecalho, corpo);

  const barra = document.createElement("div");
  barra.className = "karu-painel-apoio-barra";
  barra.setAttribute("role", "toolbar");
  barra.setAttribute("aria-label", VOZ.apoioBarraRotulo);

  const botoesPorId = new Map<string, HTMLButtonElement>();
  const abasPorId = new Map<string, AbaPainelApoio>();

  let destruido = false;
  let aberta = false;
  let abaAtivaId: string | null = null;
  let focoAnterior: Element | null = null;
  let limpezaAba: (() => void) | undefined;

  const limparConteudoAba = (): void => {
    if (limpezaAba) {
      limpezaAba();
      limpezaAba = undefined;
    }
    corpo.replaceChildren();
  };

  const atualizarBotoes = (): void => {
    for (const [id, botao] of botoesPorId) {
      const ativo = aberta && abaAtivaId === id;
      botao.setAttribute("aria-pressed", ativo ? "true" : "false");
      botao.setAttribute("aria-expanded", ativo ? "true" : "false");
    }
  };

  const focarConteudo = (): void => {
    if (destruido || !aberta || !painel.isConnected) return;
    const controle = corpo.querySelector<HTMLElement>(SELETOR_FOCAVEIS);
    (controle ?? botaoFechar).focus();
  };

  const renderizarAba = (aba: AbaPainelApoio, moverFoco: boolean): void => {
    limparConteudoAba();
    titulo.textContent = aba.titulo;
    corpo.dataset["aba"] = aba.id;
    const limpeza = aba.montar(corpo, { fechar });
    if (typeof limpeza === "function") {
      limpezaAba = limpeza;
    }
    if (moverFoco) {
      focarConteudo();
    }
  };

  const prenderFoco = (evento: KeyboardEvent): void => {
    const focaveis = Array.from(envoltorio.querySelectorAll<HTMLElement>(SELETOR_FOCAVEIS));
    const primeiro = focaveis[0];
    const ultimo = focaveis[focaveis.length - 1];
    if (primeiro === undefined || ultimo === undefined) return;
    const atual = documento.activeElement;
    const foraDosControles = !focaveis.includes(atual as HTMLElement);
    if (evento.shiftKey && (atual === primeiro || foraDosControles)) {
      evento.preventDefault();
      ultimo.focus();
    } else if (!evento.shiftKey && (atual === ultimo || foraDosControles)) {
      evento.preventDefault();
      primeiro.focus();
    }
  };

  const aoTeclar = (evento: KeyboardEvent): void => {
    if (!aberta || destruido) return;
    if (evento.key === "Escape") {
      evento.preventDefault();
      fechar();
      return;
    }
    if (evento.key === "Tab") {
      prenderFoco(evento);
    }
  };

  const primeiraAbaHabilitada = (): AbaPainelApoio | undefined =>
    opcoes.abas.find((aba) => !aba.desabilitada);

  const abrir = (abaId?: string): void => {
    if (destruido) return;
    const escolhida =
      (abaId !== undefined ? abasPorId.get(abaId) : undefined) ??
      (abaAtivaId !== null ? abasPorId.get(abaAtivaId) : undefined) ??
      primeiraAbaHabilitada();
    if (!escolhida || escolhida.desabilitada) return;

    const jaEstavaAberta = aberta;
    if (!jaEstavaAberta) {
      focoAnterior = documento.activeElement;
      documento.addEventListener("keydown", aoTeclar);
    }
    aberta = true;
    abaAtivaId = escolhida.id;
    envoltorio.hidden = false;
    painel.hidden = false;
    envoltorio.dataset["estado"] = "aberto";
    atualizarBotoes();
    renderizarAba(escolhida, true);
    opcoes.aoMudarAbertura?.(true, abaAtivaId);
  };

  const fechar = (): void => {
    if (!aberta) return;
    aberta = false;
    abaAtivaId = null;
    documento.removeEventListener("keydown", aoTeclar);
    limparConteudoAba();
    painel.hidden = true;
    envoltorio.hidden = true;
    envoltorio.dataset["estado"] = "fechado";
    atualizarBotoes();
    const destinoFoco = focoAnterior;
    focoAnterior = null;
    if (destinoFoco instanceof HTMLElement && destinoFoco.isConnected) {
      destinoFoco.focus();
    }
    opcoes.aoMudarAbertura?.(false, null);
  };

  const alternar = (abaId: string): void => {
    if (aberta && abaAtivaId === abaId) {
      fechar();
      return;
    }
    abrir(abaId);
  };

  const atualizar = (): void => {
    if (!aberta || abaAtivaId === null || destruido) return;
    const aba = abasPorId.get(abaAtivaId);
    if (aba && !aba.desabilitada) {
      renderizarAba(aba, false);
    }
  };

  for (const aba of opcoes.abas) {
    abasPorId.set(aba.id, aba);
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "karu-painel-apoio-aba";
    botao.dataset["abaId"] = aba.id;
    botao.setAttribute("aria-controls", idBase);
    botao.setAttribute("aria-pressed", "false");
    botao.setAttribute("aria-expanded", "false");

    const texto = document.createElement("span");
    texto.className = "karu-painel-apoio-aba-texto";
    texto.textContent = aba.rotulo;
    botao.append(texto);

    if (aba.selo) {
      const selo = document.createElement("span");
      selo.className = "karu-selo karu-selo--suave karu-painel-apoio-selo";
      selo.textContent = aba.selo;
      botao.append(selo);
    }

    if (aba.dica) {
      botao.title = aba.dica;
    }

    if (aba.desabilitada) {
      botao.disabled = true;
    } else {
      botao.addEventListener("click", () => alternar(aba.id));
    }

    botoesPorId.set(aba.id, botao);
    barra.append(botao);
  }

  if (opcoes.acaoDireita) {
    const acao = opcoes.acaoDireita;
    const divisor = document.createElement("span");
    divisor.className = "karu-painel-apoio-divisor";
    divisor.setAttribute("aria-hidden", "true");
    const botaoDireita = document.createElement("button");
    botaoDireita.type = "button";
    botaoDireita.className = "karu-painel-apoio-sair";
    botaoDireita.textContent = acao.rotulo;
    botaoDireita.disabled = acao.desabilitada ?? false;
    botaoDireita.addEventListener("click", () => {
      fechar();
      acao.aoClicar();
    });
    barra.append(divisor, botaoDireita);
  }

  envoltorio.append(barra, painel);
  container.replaceChildren(envoltorio);

  return {
    abrir,
    fechar,
    alternar,
    atualizar,
    estaAberto: () => aberta,
    obterAbaAtiva: () => abaAtivaId,
    destruir(): void {
      if (destruido) return;
      destruido = true;
      documento.removeEventListener("keydown", aoTeclar);
      limparConteudoAba();
      aberta = false;
      abaAtivaId = null;
      focoAnterior = null;
      envoltorio.remove();
    },
  };
}
