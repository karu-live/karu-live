import { VOZ } from "../voz";

export type ModoTarefas = "tarefas" | "compras" | "projetos" | "areas";

/** Abas com teclado e sem recarregar os dados ao alternar a apresentação. */
export function criarAbasTarefas(inicial: ModoTarefas, aoMudar: (modo: ModoTarefas) => void) {
  const elemento = document.createElement("div");
  elemento.className = "karu-tarefas-abas";
  elemento.setAttribute("role", "tablist");
  elemento.setAttribute("aria-label", VOZ.tarefasModos);
  const botoes: HTMLButtonElement[] = [];
  const modos: readonly ModoTarefas[] = ["tarefas", "compras", "projetos", "areas"];
  const selecionar = (modo: ModoTarefas): void => {
    botoes.forEach((b, i) => {
      b.setAttribute("aria-selected", String(modos[i] === modo));
      b.tabIndex = modos[i] === modo ? 0 : -1;
    });
  };
  modos.forEach((modo) => {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.id = `karu-aba-${modo}`;
    botao.className = "karu-tarefas-aba";
    botao.setAttribute("role", "tab");
    botao.setAttribute("aria-controls", `karu-painel-${modo}`);
    botao.textContent = modo === "tarefas" ? VOZ.tarefasModoTitulo
      : modo === "compras" ? VOZ.tarefasComprasTitulo
      : modo === "projetos" ? VOZ.tarefasProjetosTitulo : VOZ.tarefasAreasTitulo;
    botao.addEventListener("click", () => { selecionar(modo); aoMudar(modo); });
    botao.addEventListener("keydown", (evento) => {
      const indice = botoes.indexOf(botao);
      let proximo: number;
      if (evento.key === "ArrowRight") proximo = (indice + 1) % modos.length;
      else if (evento.key === "ArrowLeft") proximo = (indice + modos.length - 1) % modos.length;
      else if (evento.key === "Home") proximo = 0;
      else if (evento.key === "End") proximo = modos.length - 1;
      else return;
      evento.preventDefault();
      botoes[proximo]?.focus();
      botoes[proximo]?.click();
    });
    botoes.push(botao);
    elemento.append(botao);
  });
  selecionar(inicial);
  return { elemento };
}
