/** Barra vertical da nota, na ordem da v1: áudio, edição e arquivo. */
import { VOZ, type TipoArquivavel } from "../voz";

export function criarAcoesNota(
  aoEditar?: () => void,
  aoArquivar?: () => void,
  aoConversar?: () => void,
  estado?: { readonly inativo: boolean; readonly aoAlternar: () => void },
  tipo: TipoArquivavel = "nota",
): { barra: HTMLElement; audio: HTMLButtonElement } {
  const barra = document.createElement("div");
  barra.className = "karu-nota-acoes";
  barra.setAttribute("role", "toolbar");
  barra.setAttribute("aria-label", VOZ.notaAcoes);
  const acao = (classe: string, titulo: string, icone: string, executar?: () => void): HTMLButtonElement => {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = `karu-nota-acao ${classe}`;
    botao.title = titulo;
    botao.setAttribute("aria-label", titulo);
    const span = document.createElement("span");
    span.setAttribute("aria-hidden", "true");
    span.textContent = icone;
    botao.append(span);
    if (executar) botao.addEventListener("click", executar);
    barra.append(botao);
    return botao;
  };
  const audio = acao("karu-nota-audio", VOZ.audioOuvir, "🔊");
  if (aoConversar) {
    const chat = acao("karu-nota-chat", VOZ.notaChatAcao, VOZ.notaChatIcone, aoConversar);
    chat.id = "btn-floating-chat-note";
  }
  if (aoEditar) acao("karu-nota-editar", VOZ.editarAcao, "✏️", aoEditar);
  if (estado) {
    // Projeto ou área: desativa (sai do "a fazer", continua na lateral) ou reativa.
    const botao = acao(
      "karu-nota-estado",
      estado.inativo ? VOZ.notaReativar : VOZ.notaDesativar,
      estado.inativo ? "▶️" : "⏸️",
      estado.aoAlternar,
    );
    botao.dataset["estado"] = estado.inativo ? "inativo" : "ativo";
  }
  if (aoArquivar) acao("karu-nota-arquivar", VOZ.notaArquivar(tipo), "🗑️", aoArquivar);
  return { barra, audio };
}
