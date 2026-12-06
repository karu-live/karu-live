/**
 * Rodapé da leitura: a barra do Karu. Sem `opcoes.aoEnviar`, mostra o estado "em breve" (como
 * antes). Com a conversa ligada, é a caixa de conversa: manda o texto e mostra "Parar" enquanto o
 * Karu responde. Só o desenho: o envio e o streaming são do Agy.
 */

import { VOZ } from "../voz";
import { criarIcone } from "./icones";

export interface OpcoesBarraKaru {
  readonly aoEnviar?: (texto: string) => void;
  readonly aoParar?: () => void;
  readonly aoMudarRascunho?: (texto: string) => void;
  readonly aoAlternarApoio?: () => void;
  readonly rascunhoInicial?: string;
}

export interface ControleBarraKaru {
  definirPensando(valor: boolean): void;
  definirRascunho(texto: string): void;
  obterRascunho(): string;
  definirDisponivel(valor: boolean): void;
  definirApoioAberto?(valor: boolean): void;
  destruir(): void;
}

function montarEmBreve(container: HTMLElement): void {
  const barra = document.createElement("div");
  barra.className = "karu-barra-karu";
  barra.dataset["estado"] = "em-breve";

  const entrada = document.createElement("div");
  entrada.className = "karu-barra-karu-entrada";

  const campo = document.createElement("textarea");
  campo.rows = 1;
  campo.className = "karu-barra-karu-campo";
  campo.placeholder = VOZ.barraKaruPlaceholder;
  campo.disabled = true;
  campo.setAttribute("aria-label", VOZ.barraKaruPlaceholder);

  const enviar = document.createElement("button");
  enviar.type = "button";
  enviar.className = "karu-botao karu-botao--ambar";
  enviar.title = VOZ.barraKaruEnviar;
  enviar.setAttribute("aria-label", VOZ.barraKaruEnviar);
  enviar.disabled = true;
  enviar.append(criarIcone("enviar"));

  entrada.append(campo, enviar);

  const selo = document.createElement("span");
  selo.className = "karu-selo karu-selo--suave";
  selo.textContent = VOZ.barraKaruSelo;
  selo.title = VOZ.barraKaruAviso;

  barra.append(entrada, selo);
  container.replaceChildren(barra);
}

/** Monta a barra do Karu dentro de `container`. */
export function montarBarraKaru(
  container: HTMLElement,
  opcoes: OpcoesBarraKaru = {},
): ControleBarraKaru {
  if (opcoes.aoEnviar === undefined) {
    montarEmBreve(container);
    return { definirPensando: () => undefined, definirRascunho: () => undefined, obterRascunho: () => "", definirDisponivel: () => undefined, destruir: () => undefined };
  }

  const barra = document.createElement("div");
  barra.className = "karu-barra-karu";
  barra.dataset["estado"] = "pronto";

  const entrada = document.createElement("div");
  entrada.className = "karu-barra-karu-entrada";

  const campo = document.createElement("textarea");
  campo.rows = 1;
  campo.className = "karu-barra-karu-campo";
  campo.placeholder = VOZ.barraKaruPlaceholder;
  campo.setAttribute("aria-label", VOZ.barraKaruPlaceholder);
  campo.value = opcoes.rascunhoInicial ?? "";

  const enviar = document.createElement("button");
  enviar.type = "button";
  enviar.className = "karu-botao karu-botao--ambar karu-barra-karu-enviar";
  enviar.title = VOZ.barraKaruEnviar;
  enviar.setAttribute("aria-label", VOZ.barraKaruEnviar);
  enviar.append(criarIcone("enviar"));

  const parar = document.createElement("button");
  parar.type = "button";
  parar.className = "karu-botao karu-barra-karu-parar karu-oculto";
  parar.textContent = VOZ.barraKaruParar;
  parar.setAttribute("aria-label", VOZ.barraKaruParar);

  const selo = document.createElement("span");
  selo.className = "karu-barra-karu-pensando karu-oculto";
  selo.setAttribute("role", "status");
  const pulso = document.createElement("span");
  pulso.className = "karu-barra-karu-pulso";
  pulso.setAttribute("aria-hidden", "true");
  selo.append(pulso, document.createTextNode(VOZ.barraKaruPensando));

  let pensando = false;
  const manda = (): void => {
    if (pensando || campo.disabled) return;
    const texto = campo.value.trim();
    if (texto === "") return;
    campo.value = "";
    opcoes.aoMudarRascunho?.("");
    opcoes.aoEnviar?.(texto);
  };

  enviar.addEventListener("click", manda);
  parar.addEventListener("click", () => { if (!pensando) return; parar.disabled = true; opcoes.aoParar?.(); });
  campo.addEventListener("input", () => opcoes.aoMudarRascunho?.(campo.value));
  campo.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter" && !evento.shiftKey && !evento.isComposing) {
      evento.preventDefault();
      manda();
    }
  });

  let botaoApoio: HTMLButtonElement | undefined;
  if (opcoes.aoAlternarApoio) {
    botaoApoio = document.createElement("button");
    botaoApoio.type = "button";
    botaoApoio.className = "karu-botao karu-barra-karu-apoio";
    botaoApoio.textContent = "?";
    botaoApoio.title = VOZ.apoioAbrir;
    botaoApoio.setAttribute("aria-label", VOZ.apoioAbrir);
    botaoApoio.setAttribute("aria-expanded", "false");
    botaoApoio.addEventListener("click", opcoes.aoAlternarApoio);
  }

  // Como na v1: o "pensando" fica à esquerda, com um ponto pulsando; o campo não tem ícone.
  entrada.append(campo, enviar, parar);
  if (botaoApoio) {
    entrada.append(botaoApoio);
  }
  barra.append(selo, entrada);
  container.replaceChildren(barra);

  return {
    definirPensando(valor: boolean): void {
      pensando = valor;
      barra.dataset["pensando"] = valor ? "true" : "false";
      parar.classList.toggle("karu-oculto", !valor);
      parar.disabled = opcoes.aoParar === undefined;
      enviar.classList.toggle("karu-oculto", valor);
      selo.classList.toggle("karu-oculto", !valor);
    },
    definirRascunho(texto): void { campo.value = texto; },
    obterRascunho(): string { return campo.value; },
    definirDisponivel(valor): void { campo.disabled = !valor; enviar.disabled = !valor; },
    definirApoioAberto(valor: boolean): void {
      botaoApoio?.setAttribute("aria-expanded", valor ? "true" : "false");
    },
    destruir(): void {
      barra.remove();
    },
  };
}
