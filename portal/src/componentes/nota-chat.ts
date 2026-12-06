/** Modal de injeção da v1, montado por DOM para a CSP do Portal. */
import { VOZ } from "../voz";
export type ModoInjecao = "compact_generoso" | "completo";
export interface DestinoNotaChat { readonly id: string; readonly titulo: string | null; }
export interface OpcoesNotaChat {
  readonly titulo: string;
  readonly atual?: DestinoNotaChat;
  readonly injetar: (modo: ModoInjecao, sessao: string | null) => Promise<string>;
  readonly aoAbrir: (id: string, titulo: string, modo: ModoInjecao) => void;
  readonly aoErro: (texto: string) => void;
}
export function montarNotaChat(opcoes: OpcoesNotaChat): () => void {
  document.getElementById("karu-inject-modal")?.remove();
  let encerrado = false;
  const el = <K extends keyof HTMLElementTagNameMap>(tag: K, classe: string, texto?: string): HTMLElementTagNameMap[K] => {
    const no = document.createElement(tag); no.className = classe;
    if (texto !== undefined) no.textContent = texto;
    return no;
  };
  const overlay = el("div", "karu-inject-modal-overlay"); overlay.id = "karu-inject-modal";
  const card = el("div", "karu-inject-modal-card");
  const header = el("div", "karu-inject-modal-header");
  const titulos = el("div", "karu-inject-heading");
  titulos.append(el("h3", "karu-inject-title", VOZ.notaChatTitulo), el("p", "karu-inject-subtitle", opcoes.titulo));
  const fechar = (): void => { overlay.remove(); };
  const close = el("button", "karu-inject-close", VOZ.notaChatFecharIcone); close.title = VOZ.notaChatFechar;
  close.id = "btn-close-inject-modal"; close.onclick = fechar;
  header.append(el("span", "karu-inject-icon", VOZ.notaChatModalIcone), titulos, close);
  const body = el("div", "karu-inject-modal-body");
  function grupo(rotulo: string, nome: string, opcoesGrupo: readonly { valor: string; titulo: string; descricao: string; id: string }[]): void {
    body.append(el("label", "karu-inject-section-label", rotulo));
    const grid = el("div", "karu-inject-options-grid");
    opcoesGrupo.forEach((opcao, i) => {
      const label = el("label", "karu-inject-option-card" + (i === 0 ? " selected" : "")); label.id = opcao.id;
      const radio = document.createElement("input"); radio.type = "radio"; radio.name = nome; radio.value = opcao.valor; radio.checked = i === 0;
      radio.onchange = () => {
        for (const r of grid.querySelectorAll<HTMLInputElement>("input")) r.closest("label")?.classList.toggle("selected", r.checked);
      };
      const conteudo = el("div", "karu-inject-option-content");
      conteudo.append(el("div", "karu-inject-option-title", opcao.titulo), el("div", "karu-inject-option-desc", opcao.descricao));
      label.append(radio, conteudo); grid.append(label);
    });
    body.append(grid);
  }
  grupo(VOZ.notaChatModo, "karu_inject_mode", [
    { valor: "compact_generoso", titulo: VOZ.notaChatCompact, descricao: VOZ.notaChatCompactDescricao, id: "card-opt-mode-compact" },
    { valor: "completo", titulo: VOZ.notaChatIntegral, descricao: VOZ.notaChatIntegralDescricao, id: "card-opt-mode-full" },
  ]);
  grupo(VOZ.notaChatDestino, "karu_inject_dest", [
    ...(opcoes.atual ? [{ valor: "atual", titulo: VOZ.notaChatAtual, descricao: VOZ.notaChatAtualDescricao(opcoes.atual.titulo || VOZ.notaChatConversaEmAndamento), id: "card-opt-dest-current" }] : []),
    { valor: "nova", titulo: VOZ.notaChatNova, descricao: VOZ.notaChatNovaDescricao(opcoes.titulo), id: "card-opt-dest-new" },
  ]);
  const footer = el("div", "karu-inject-modal-footer");
  const cancelar = el("button", "karu-inject-btn-cancel", VOZ.notaChatCancelar); cancelar.id = "btn-cancel-inject-modal"; cancelar.onclick = fechar;
  const confirmar = el("button", "karu-inject-btn-confirm", VOZ.notaChatConfirmar); confirmar.id = "btn-confirm-inject-modal";
  confirmar.onclick = () => {
    if (confirmar.disabled) return;
    const modo = overlay.querySelector<HTMLInputElement>("input[name='karu_inject_mode']:checked")?.value === "completo" ? "completo" : "compact_generoso";
    const atual = overlay.querySelector<HTMLInputElement>("input[name='karu_inject_dest']:checked")?.value === "atual";
    confirmar.disabled = true; confirmar.textContent = VOZ.notaChatDestilando;
    void opcoes.injetar(modo, atual ? opcoes.atual?.id ?? null : null).then(id => {
      if (encerrado) return;
      fechar(); opcoes.aoAbrir(id, opcoes.titulo, modo);
    }).catch((erro: unknown) => {
      if (encerrado) return;
      confirmar.disabled = false; confirmar.textContent = VOZ.notaChatConfirmar;
      opcoes.aoErro(VOZ.notaChatErro(erro instanceof Error ? erro.message : String(erro)));
    });
  };
  footer.append(cancelar, confirmar); card.append(header, body, footer); overlay.append(card);
  overlay.onclick = e => { if (e.target === overlay) fechar(); };
  document.body.append(overlay);
  return () => { encerrado = true; fechar(); };
}
