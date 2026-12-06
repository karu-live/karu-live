/**
 * Aviso discreto com uma ação ("Desfazer"), que aparece por alguns segundos e some sozinho.
 * Usado por marcar, criar e desfazer. Sem `innerHTML`: tudo por nós de texto.
 */

export interface OpcoesAvisoAcao {
  readonly texto: string;
  readonly acao?: string;
  readonly aoAcao?: () => void;
  readonly duracaoMs?: number;
  readonly aparencia?: "toast";
  readonly tipo?: "sucesso" | "erro" | "info";
}

/** Mostra o aviso dentro de `container` e devolve a função que o encerra. */
export function mostrarAvisoAcao(container: HTMLElement, opcoes: OpcoesAvisoAcao): () => void {
  const aviso = document.createElement("div");
  aviso.className = "karu-aviso-acao";
  const toast = opcoes.aparencia === "toast";
  if (toast) aviso.classList.add("karu-toast", { sucesso: "karu-toast-success", erro: "karu-toast-error", info: "karu-toast-info" }[opcoes.tipo ?? "sucesso"]);
  aviso.setAttribute("role", opcoes.tipo === "erro" ? "alert" : "status");
  aviso.setAttribute("aria-live", opcoes.tipo === "erro" ? "assertive" : "polite");

  const texto = document.createElement("span");
  texto.className = "karu-aviso-acao-texto";
  texto.textContent = opcoes.texto;
  aviso.append(texto);

  let encerrado = false;
  let temporizador: ReturnType<typeof setTimeout> | undefined;
  let entrada: ReturnType<typeof setTimeout> | undefined;
  let saida: ReturnType<typeof setTimeout> | undefined;
  let grupo: HTMLElement | null = null;
  const encerrar = (): void => {
    if (encerrado) return;
    encerrado = true;
    if (temporizador !== undefined) clearTimeout(temporizador);
    if (entrada !== undefined) clearTimeout(entrada);
    if (saida !== undefined) clearTimeout(saida);
    aviso.remove();
    if (grupo?.children.length === 0) grupo.remove();
  };

  if (opcoes.acao !== undefined) {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "karu-aviso-acao-botao";
    botao.textContent = opcoes.acao;
    botao.addEventListener("click", () => {
      encerrar();
      opcoes.aoAcao?.();
    });
    aviso.append(botao);
  }

  if (toast) {
    grupo = container.querySelector<HTMLElement>(":scope > .karu-toast-container");
    if (!grupo) { grupo = document.createElement("div"); grupo.className = "karu-toast-container"; container.append(grupo); }
    grupo.append(aviso);
    entrada = setTimeout(() => aviso.classList.add("show"), 10);
    temporizador = setTimeout(() => {
      aviso.classList.remove("show"); saida = setTimeout(encerrar, 300);
    }, opcoes.duracaoMs ?? 3000);
  } else {
    container.append(aviso);
    temporizador = setTimeout(encerrar, opcoes.duracaoMs ?? 6000);
  }
  return encerrar;
}
