/**
 * Peças compartilhadas das telas de acesso (entrar e primeiro acesso): cartão da marca, campos e
 * aviso de erro. Sem `innerHTML` e sem `style=` — tudo por `createElement` e classes do CSS.
 */

import { VOZ } from "../voz";

/** Aviso de erro acessível (role=alert), no formato `{ titulo, descricao }` da voz. */
export interface Aviso {
  readonly raiz: HTMLElement;
  mostrar(titulo: string, descricao: string): void;
  limpar(): void;
}

export function criarAviso(): Aviso {
  const raiz = document.createElement("div");
  raiz.className = "karu-aviso karu-oculto";
  raiz.setAttribute("role", "alert");
  raiz.setAttribute("aria-live", "assertive");

  const titulo = document.createElement("strong");
  titulo.className = "karu-aviso-titulo";

  const descricao = document.createElement("span");
  descricao.className = "karu-aviso-texto";

  raiz.append(titulo, descricao);

  return {
    raiz,
    mostrar(textoTitulo: string, textoDescricao: string): void {
      titulo.textContent = textoTitulo;
      descricao.textContent = textoDescricao;
      raiz.classList.remove("karu-oculto");
    },
    limpar(): void {
      titulo.textContent = "";
      descricao.textContent = "";
      raiz.classList.add("karu-oculto");
    },
  };
}

export interface CampoTexto {
  readonly raiz: HTMLElement;
  readonly entrada: HTMLInputElement;
}

/** Campo rotulado, com ajuda opcional ligada por `aria-describedby`. */
export function criarCampoTexto(
  id: string,
  rotulo: string,
  opcoes: {
    readonly tipo?: "text" | "password";
    readonly autocomplete?: string;
    readonly ajuda?: string;
  } = {},
): CampoTexto {
  const raiz = document.createElement("div");
  raiz.className = "karu-campo";

  const label = document.createElement("label");
  label.className = "karu-campo-rotulo";
  label.htmlFor = id;
  label.textContent = rotulo;

  const entrada = document.createElement("input");
  entrada.type = opcoes.tipo ?? "text";
  entrada.id = id;
  entrada.className = "karu-campo-entrada";
  if (opcoes.autocomplete) {
    entrada.setAttribute("autocomplete", opcoes.autocomplete);
  }

  raiz.append(label, entrada);

  if (opcoes.ajuda) {
    const ajuda = document.createElement("p");
    ajuda.className = "karu-campo-ajuda";
    ajuda.id = `${id}-ajuda`;
    ajuda.textContent = opcoes.ajuda;
    entrada.setAttribute("aria-describedby", ajuda.id);
    raiz.append(ajuda);
  }

  return { raiz, entrada };
}

export interface CampoLembrar {
  readonly raiz: HTMLElement;
  readonly caixa: HTMLInputElement;
}

/** Caixa "lembrar este aparelho". */
export function criarCampoLembrar(id: string, rotulo: string): CampoLembrar {
  const raiz = document.createElement("label");
  raiz.className = "karu-campo-lembrar";

  const caixa = document.createElement("input");
  caixa.type = "checkbox";
  caixa.id = id;
  caixa.className = "karu-campo-lembrar-caixa";

  const texto = document.createElement("span");
  texto.textContent = rotulo;

  raiz.append(caixa, texto);
  return { raiz, caixa };
}

export interface CartaoAcesso {
  readonly raiz: HTMLElement;
  readonly formulario: HTMLFormElement;
  readonly rodape: HTMLElement;
}

/** Cartão central das telas de acesso: marca, título, texto, formulário e rodapé. */
export function criarCartaoAcesso(titulo: string, texto: string): CartaoAcesso {
  const pagina = document.createElement("div");
  pagina.className = "karu-acesso";

  const cartao = document.createElement("section");
  cartao.className = "karu-acesso-cartao";

  const marca = document.createElement("div");
  marca.className = "karu-acesso-marca";

  const mascote = document.createElement("img");
  mascote.className = "karu-acesso-mascote";
  mascote.src = "/marca/mascote.png";
  mascote.alt = "";
  mascote.setAttribute("aria-hidden", "true");

  const nome = document.createElement("span");
  nome.className = "karu-acesso-nome";
  nome.textContent = VOZ.nome;

  marca.append(mascote, nome);

  const h1 = document.createElement("h1");
  h1.className = "karu-acesso-titulo";
  h1.textContent = titulo;

  const p = document.createElement("p");
  p.className = "karu-acesso-texto";
  p.textContent = texto;

  const formulario = document.createElement("form");
  formulario.className = "karu-acesso-form";

  const rodape = document.createElement("div");
  rodape.className = "karu-acesso-rodape";

  cartao.append(marca, h1, p, formulario, rodape);
  pagina.append(cartao);

  return { raiz: pagina, formulario, rodape };
}

/** `2026-11-26T12:00:00Z` vira `26/11/2026`; fora do formato, devolve o que veio. */
export function formatarDataIso(iso: string): string {
  const partes = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  return partes ? `${partes[3]}/${partes[2]}/${partes[1]}` : iso;
}

/** Botão de envio do formulário, no âmbar da marca. */
export function criarBotaoEnviar(rotulo: string): HTMLButtonElement {
  const botao = document.createElement("button");
  botao.type = "submit";
  botao.className = "karu-botao karu-botao--ambar karu-acesso-enviar";
  botao.textContent = rotulo;
  return botao;
}

/** Botão de texto (link de navegação entre as telas de acesso). */
export function criarBotaoLink(rotulo: string, aoClicar: () => void): HTMLButtonElement {
  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = "karu-acesso-link";
  botao.textContent = rotulo;
  botao.addEventListener("click", aoClicar);
  return botao;
}

/** Desabilita (ou reabilita) campos e botão durante o envio. */
export function definirEnviando(
  campos: readonly HTMLInputElement[],
  botao: HTMLButtonElement,
  rotuloNormal: string,
  rotuloEnviando: string,
  enviando: boolean,
): void {
  for (const campo of campos) {
    campo.disabled = enviando;
  }
  botao.disabled = enviando;
  botao.textContent = enviando ? rotuloEnviando : rotuloNormal;
  botao.setAttribute("aria-busy", enviando ? "true" : "false");
}
