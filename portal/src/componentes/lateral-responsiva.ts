/** Recolhimento da lateral: sobreposta no celular e preferência persistida no computador. */
import { VOZ } from "../voz";

export function montarLateralResponsiva(
  layout: HTMLElement,
  lateral: HTMLElement,
  janela: Window,
): { recolher(): void; expandir(): void; aposNavegar(): void; destruir(): void } {
  const CHAVE = "karu-sidebar-collapsed";
  const CHAVE_LARGURA = "karu-sidebar-width";
  const MINIMA = 220;
  const PADRAO = 310;
  const celular = (): boolean => janela.innerWidth <= 768;
  let preferencia = false;
  let larguraPreferida = PADRAO;
  try {
    preferencia = janela.localStorage.getItem(CHAVE) === "true";
    const salva = janela.localStorage.getItem(CHAVE_LARGURA);
    if (salva !== null && /^\d+$/u.test(salva) && Number.isFinite(Number(salva))) larguraPreferida = Number(salva);
  } catch { /* A lateral funciona mesmo sem armazenamento local. */ }
  let estavaNoCelular = celular();
  lateral.id = "karu-lateral";

  const puxador = layout.ownerDocument.createElement("button");
  puxador.type = "button"; puxador.className = "karu-lateral-puxador";
  puxador.title = VOZ.ajustarLateral;
  puxador.setAttribute("role", "separator"); puxador.setAttribute("aria-orientation", "vertical");
  puxador.setAttribute("aria-label", VOZ.ajustarLateral); puxador.setAttribute("aria-controls", lateral.id);
  layout.append(puxador);
  let arrastando = false;
  let inicioX = 0;
  let inicioLargura = PADRAO;
  const maxima = (): number => Math.max(MINIMA, Math.min(600, janela.innerWidth - 320));
  const larguraAtual = (): number => Math.max(MINIMA, Math.min(maxima(), larguraPreferida));
  const aplicarLargura = (): void => {
    if (celular()) layout.style.removeProperty("--karu-largura-barra-lateral");
    else layout.style.setProperty("--karu-largura-barra-lateral", `${larguraAtual()}px`);
    puxador.hidden = celular() || layout.classList.contains("karu-layout--lateral-recolhida");
    puxador.setAttribute("aria-valuemin", String(MINIMA));
    puxador.setAttribute("aria-valuemax", String(maxima()));
    puxador.setAttribute("aria-valuenow", String(larguraAtual()));
  };
  const lembrarLargura = (): void => {
    try { janela.localStorage.setItem(CHAVE_LARGURA, String(larguraPreferida)); } catch { /* opcional */ }
  };
  const terminarArrasto = (): void => {
    if (!arrastando) return;
    arrastando = false; layout.classList.remove("karu-layout--redimensionando"); lembrarLargura();
  };
  puxador.addEventListener("mousedown", evento => {
    if (evento.button !== 0 || puxador.hidden) return;
    evento.preventDefault(); inicioX = evento.clientX; inicioLargura = larguraAtual(); arrastando = true;
    layout.classList.add("karu-layout--redimensionando");
  });
  const aoMover = (evento: MouseEvent): void => {
    if (!arrastando) return;
    larguraPreferida = Math.max(MINIMA, Math.min(maxima(), inicioLargura + evento.clientX - inicioX));
    aplicarLargura();
  };
  puxador.addEventListener("keydown", evento => {
    if (puxador.hidden) return;
    let proxima: number;
    if (evento.key === "ArrowLeft") proxima = larguraAtual() - 16;
    else if (evento.key === "ArrowRight") proxima = larguraAtual() + 16;
    else if (evento.key === "Home") proxima = MINIMA;
    else if (evento.key === "End") proxima = maxima();
    else return;
    evento.preventDefault(); larguraPreferida = Math.max(MINIMA, Math.min(maxima(), proxima));
    aplicarLargura(); lembrarLargura();
  });
  puxador.addEventListener("dblclick", () => {
    if (puxador.hidden) return;
    larguraPreferida = PADRAO; aplicarLargura(); lembrarLargura();
  });

  const fundo = layout.ownerDocument.createElement("button");
  fundo.type = "button";
  fundo.className = "karu-fundo-lateral";
  // A ação já tem nome no botão de recolher; o fundo é só uma área de clique.
  fundo.tabIndex = -1;
  fundo.setAttribute("aria-hidden", "true");
  layout.append(fundo);

  const aplicar = (recolhida: boolean): void => {
    layout.classList.toggle("karu-layout--lateral-recolhida", recolhida);
    fundo.hidden = recolhida;
    aplicarLargura();
  };
  const mudar = (recolhida: boolean): void => {
    aplicar(recolhida);
    if (!celular()) {
      preferencia = recolhida;
      try { janela.localStorage.setItem(CHAVE, String(recolhida)); } catch { /* opcional */ }
    }
  };
  const recolher = (): void => mudar(true);
  fundo.addEventListener("click", recolher);
  const aoTeclar = (evento: KeyboardEvent): void => {
    if (evento.key === "Escape" && celular() && !fundo.hidden) {
      recolher();
      layout.querySelector<HTMLButtonElement>(".karu-botao-expandir")?.focus();
    }
  };
  const aoRedimensionar = (): void => {
    if (celular()) terminarArrasto();
    if (estavaNoCelular !== celular()) {
      estavaNoCelular = celular();
      aplicar(celular() || preferencia);
    }
    aplicarLargura();
  };
  aplicar(celular() || preferencia);
  janela.addEventListener("resize", aoRedimensionar);
  janela.addEventListener("mousemove", aoMover);
  janela.addEventListener("mouseup", terminarArrasto);
  janela.addEventListener("blur", terminarArrasto);
  layout.ownerDocument.addEventListener("keydown", aoTeclar);
  return {
    recolher,
    expandir: () => mudar(false),
    aposNavegar: () => { if (celular()) recolher(); },
    destruir: () => {
      janela.removeEventListener("resize", aoRedimensionar);
      janela.removeEventListener("mousemove", aoMover);
      janela.removeEventListener("mouseup", terminarArrasto);
      janela.removeEventListener("blur", terminarArrasto);
      layout.ownerDocument.removeEventListener("keydown", aoTeclar);
      fundo.remove();
      puxador.remove(); layout.classList.remove("karu-layout--redimensionando");
      layout.style.removeProperty("--karu-largura-barra-lateral");
    },
  };
}
