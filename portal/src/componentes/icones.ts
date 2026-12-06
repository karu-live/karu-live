/**
 * Ícones do Portal em SVG inline.
 *
 * Sem CDN e sem `innerHTML`: cada ícone é montado com `createElementNS`. O traço segue o padrão da
 * marca (traço arredondado, 2px, `currentColor`), então o ícone herda a cor do texto do botão.
 */

const NS_SVG = "http://www.w3.org/2000/svg";

export type NomeIcone =
  | "busca"
  | "atualizar"
  | "chevron-esquerda"
  | "chevron-direita"
  | "seta-esquerda"
  | "seta-direita"
  | "sol"
  | "lua"
  | "conversas"
  | "enviar"
  | "aviao"
  | "pasta"
  | "folha"
  | "nota"
  | "pessoa"
  | "sair"
  | "convite"
  | "fechar"
  | "funil"
  | "limpar"
  | "mais"
  | "recolher-pastas"
  | "expandir-pastas"
  | "conversa-reticencias";

interface EspecificacaoIcone {
  readonly caminhos: readonly string[];
  readonly circulos?: readonly (readonly [number, number, number])[];
}

const ICONES: Record<NomeIcone, EspecificacaoIcone> = {
  busca: {
    circulos: [[11, 11, 7]],
    caminhos: ["M21 21l-4.3-4.3"],
  },
  atualizar: {
    caminhos: ["M21 12a9 9 0 1 1-2.6-6.4", "M21 3v6h-6"],
  },
  "chevron-esquerda": { caminhos: ["M15 18l-6-6 6-6"] },
  "chevron-direita": { caminhos: ["M9 18l6-6-6-6"] },
  "seta-esquerda": { caminhos: ["M19 12H5", "M12 19l-7-7 7-7"] },
  "seta-direita": { caminhos: ["M5 12h14", "M12 5l7 7-7 7"] },
  sol: {
    circulos: [[12, 12, 4]],
    caminhos: [
      "M12 2v2",
      "M12 20v2",
      "M4.9 4.9l1.4 1.4",
      "M17.7 17.7l1.4 1.4",
      "M2 12h2",
      "M20 12h2",
      "M4.9 19.1l1.4-1.4",
      "M17.7 6.3l1.4-1.4",
    ],
  },
  lua: { caminhos: ["M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"] },
  conversas: {
    caminhos: [
      "M21 11.5a8.4 8.4 0 0 1-4.5 7.5L21 21l-5.7-1.9a8.4 8.4 0 0 1-3.8.9A8.5 8.5 0 0 1 3 11.5 8.5 8.5 0 0 1 11.5 3h1A8.5 8.5 0 0 1 21 11.5z",
    ],
  },
  "conversa-reticencias": {
    caminhos: ["M21 11.5a8.4 8.4 0 0 1-4.5 7.5L21 21l-5.7-1.9a8.4 8.4 0 0 1-3.8.9A8.5 8.5 0 0 1 3 11.5 8.5 8.5 0 0 1 11.5 3h1A8.5 8.5 0 0 1 21 11.5z"],
    circulos: [[8, 12, 0.6], [12, 12, 0.6], [16, 12, 0.6]],
  },
  enviar: { caminhos: ["M12 19V5", "M5 12l7-7 7 7"] },
  aviao: { caminhos: ["M22 2L11 13", "M22 2l-7 20-4-9-9-4z"] },
  folha: {
    caminhos: [
      "M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10z",
      "M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12",
    ],
  },
  pasta: { caminhos: ["M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"] },
  nota: { caminhos: ["M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z", "M14 3v6h6"] },
  pessoa: {
    circulos: [[12, 8, 4]],
    caminhos: ["M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1"],
  },
  sair: {
    caminhos: ["M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4", "M16 17l5-5-5-5", "M21 12H9"],
  },
  convite: {
    circulos: [[9, 7, 4]],
    caminhos: ["M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2", "M19 8v6", "M22 11h-6"],
  },
  fechar: { caminhos: ["M18 6L6 18", "M6 6l12 12"] },
  funil: { caminhos: ["M3 4h18l-7 8.5V20l-4-2v-5.5z"] },
  limpar: { caminhos: ["M18 6L6 18", "M6 6l12 12"] },
  "recolher-pastas": { caminhos: ["M7 4l5 5 5-5", "M7 20l5-5 5 5"] },
  "expandir-pastas": { caminhos: ["M7 9l5-5 5 5", "M7 15l5 5 5-5"] },
  mais: { caminhos: ["M12 5v14", "M5 12h14"] },
};

/** Cria um ícone SVG pronto para entrar no DOM. */
export function criarIcone(nome: NomeIcone): SVGSVGElement {
  const espec = ICONES[nome];
  const svg = document.createElementNS(NS_SVG, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  svg.setAttribute("class", "karu-icone");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");

  for (const [cx, cy, r] of espec.circulos ?? []) {
    const circulo = document.createElementNS(NS_SVG, "circle");
    circulo.setAttribute("cx", String(cx));
    circulo.setAttribute("cy", String(cy));
    circulo.setAttribute("r", String(r));
    svg.append(circulo);
  }

  for (const d of espec.caminhos) {
    const caminho = document.createElementNS(NS_SVG, "path");
    caminho.setAttribute("d", d);
    svg.append(caminho);
  }

  return svg;
}

/** Cria um botão de ícone acessível (ícone + rótulo, sem texto visível). */
export function criarBotaoIcone(
  nome: NomeIcone,
  rotulo: string,
  opcoes: { readonly classe?: string; readonly aoClicar?: () => void } = {},
): HTMLButtonElement {
  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = opcoes.classe ? `karu-icone-botao ${opcoes.classe}` : "karu-icone-botao";
  botao.title = rotulo;
  botao.setAttribute("aria-label", rotulo);
  botao.append(criarIcone(nome));
  if (opcoes.aoClicar) {
    botao.addEventListener("click", opcoes.aoClicar);
  }
  return botao;
}
