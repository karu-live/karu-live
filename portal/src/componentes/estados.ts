/** Cartões e blocos dos estados do Portal (vazio, "em breve", erro e carregando), na voz do Karu. */

import { VOZ } from "../voz";

export interface OpcoesEstado {
  readonly titulo?: string;
  readonly texto?: string;
  readonly comMascote?: boolean;
  readonly acao?: { readonly rotulo: string; readonly aoClicar: () => void };
}

function criarMascote(): HTMLImageElement {
  const imagem = document.createElement("img");
  imagem.className = "karu-estado-mascote";
  imagem.src = "/marca/mascote.png";
  imagem.alt = "";
  imagem.setAttribute("aria-hidden", "true");
  return imagem;
}

function criarAcao(acao: { readonly rotulo: string; readonly aoClicar: () => void }): HTMLElement {
  const caixa = document.createElement("div");
  caixa.className = "karu-cartao-acoes";

  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = "karu-botao karu-botao--ambar";
  botao.textContent = acao.rotulo;
  botao.addEventListener("click", acao.aoClicar);
  caixa.append(botao);
  return caixa;
}

function criarCartao(
  estado: string,
  titulo: string,
  texto: string,
  opcoes: OpcoesEstado,
): HTMLElement {
  const cartao = document.createElement("section");
  cartao.className = "karu-cartao karu-estado";
  cartao.dataset["estado"] = estado;

  if (opcoes.comMascote) {
    cartao.append(criarMascote());
  }

  const corpo = document.createElement("div");
  corpo.className = "karu-estado-corpo";

  const h = document.createElement("h2");
  h.className = "karu-estado-titulo";
  h.textContent = titulo;

  const p = document.createElement("p");
  p.className = "karu-estado-texto";
  p.textContent = texto;

  corpo.append(h, p);
  cartao.append(corpo);

  if (opcoes.acao) {
    corpo.append(criarAcao(opcoes.acao));
  }

  return cartao;
}

/** Estado vazio: aparece quando não há nada para mostrar ainda. */
export function criarCartaoVazio(opcoes: OpcoesEstado = {}): HTMLElement {
  return criarCartao(
    "vazio",
    opcoes.titulo ?? VOZ.vazioTitulo,
    opcoes.texto ?? VOZ.vazioTexto,
    { comMascote: true, ...opcoes },
  );
}

/** Estado "em breve": funcionalidade que ainda não chegou. */
export function criarCartaoEmBreve(opcoes: OpcoesEstado = {}): HTMLElement {
  const cartao = criarCartao(
    "em-breve",
    opcoes.titulo ?? VOZ.emBreveTitulo,
    opcoes.texto ?? VOZ.emBreveTexto,
    opcoes,
  );

  const selo = document.createElement("span");
  selo.className = "karu-selo karu-selo--suave";
  selo.textContent = VOZ.emBreveSelo;
  const corpo = cartao.querySelector(".karu-estado-corpo");
  corpo?.prepend(selo);
  return cartao;
}

/** Estado de erro: sempre com um caminho de volta, nunca derrotista. */
export function criarCartaoErro(opcoes: {
  readonly titulo: string;
  readonly texto: string;
  readonly detalhe?: string;
  readonly aoVoltar?: () => void;
  readonly rotuloVoltar?: string;
}): HTMLElement {
  const cartao = criarCartao("erro", opcoes.titulo, opcoes.texto, { comMascote: true });

  if (opcoes.detalhe) {
    const caminho = document.createElement("p");
    caminho.className = "karu-nota-caminho";
    const codigo = document.createElement("code");
    codigo.className = "karu-codigo";
    codigo.textContent = opcoes.detalhe;
    caminho.append(codigo);
    cartao.querySelector(".karu-estado-corpo")?.append(caminho);
  }

  if (opcoes.aoVoltar) {
    cartao
      .querySelector(".karu-estado-corpo")
      ?.append(criarAcao({ rotulo: opcoes.rotuloVoltar ?? VOZ.voltarAoInicio, aoClicar: opcoes.aoVoltar }));
  }

  return cartao;
}

/** Bloco de carregando: pulso da marca e, se pedido, um esqueleto de linhas. */
export function criarBlocoCarregando(
  texto: string,
  opcoes: { readonly esqueleto?: boolean } = {},
): HTMLElement {
  const bloco = document.createElement("div");
  bloco.className = "karu-cartao karu-estado karu-estado--carregando";
  bloco.dataset["estado"] = "carregando";
  bloco.setAttribute("role", "status");
  bloco.setAttribute("aria-live", "polite");

  const pulso = document.createElement("span");
  pulso.className = "karu-pulso";
  pulso.setAttribute("aria-hidden", "true");

  const corpo = document.createElement("div");
  corpo.className = "karu-estado-corpo";

  const p = document.createElement("p");
  p.className = "karu-estado-texto";
  p.append(pulso, document.createTextNode(texto));
  corpo.append(p);

  if (opcoes.esqueleto) {
    const esqueleto = document.createElement("div");
    esqueleto.className = "karu-esqueleto";
    for (const classe of ["", "karu-esqueleto-linha--media", "karu-esqueleto-linha--curta"]) {
      const linha = document.createElement("span");
      linha.className = classe ? `karu-esqueleto-linha ${classe}` : "karu-esqueleto-linha";
      esqueleto.append(linha);
    }
    corpo.append(esqueleto);
  }

  bloco.append(corpo);
  return bloco;
}

/** Bloco simples de esqueleto, sem texto, para a barra lateral. */
export function criarEsqueleto(linhas = 4): HTMLElement {
  const esqueleto = document.createElement("div");
  esqueleto.className = "karu-esqueleto";
  esqueleto.dataset["estado"] = "carregando";
  esqueleto.setAttribute("role", "status");
  esqueleto.setAttribute("aria-live", "polite");
  esqueleto.setAttribute("aria-label", VOZ.carregandoCofre);

  for (let i = 0; i < linhas; i += 1) {
    const linha = document.createElement("span");
    const variacao = i % 3 === 1 ? "karu-esqueleto-linha--media" : i % 3 === 2 ? "karu-esqueleto-linha--curta" : "";
    linha.className = variacao ? `karu-esqueleto-linha ${variacao}` : "karu-esqueleto-linha";
    esqueleto.append(linha);
  }
  return esqueleto;
}
