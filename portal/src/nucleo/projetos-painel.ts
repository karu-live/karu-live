import type { BlocoAtivoApi } from "../telas/tarefas";

export function ordenarBlocosAtivos(blocos: readonly BlocoAtivoApi[], hoje: string): BlocoAtivoApi[] {
  return blocos.map((bloco) => ({
    bloco,
    atrasado: bloco.tarefas.some((tarefa) => tarefa.prazo !== null && tarefa.prazo < hoje),
  })).sort((a, b) =>
    Number(b.atrasado) - Number(a.atrasado)
    || (a.bloco.prazo ?? "9999-99-99").localeCompare(b.bloco.prazo ?? "9999-99-99")
    || a.bloco.titulo.localeCompare(b.bloco.titulo, "pt-BR")
    || a.bloco.caminho.localeCompare(b.bloco.caminho),
  ).map(({ bloco }) => bloco);
}
