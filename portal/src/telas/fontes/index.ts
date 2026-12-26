/** Fontes: as fichas de documentos, links e arquivos guardados, da mais nova para a mais antiga. */
import { criarIcone } from "../../componentes/icones";
import { ehRespostaRecentesApi, ROTA_API_RECENTES, type RecenteApi } from "../../nucleo/api";
import { codificarCaminhoRotaNota } from "../../nucleo/markdown";
import type { MontadorTela } from "../../nucleo/roteador";
import { VOZ } from "../../voz";

/** Quantas fichas a tela pede. O servidor aceita até 100. */
export const LIMITE_FONTES = 100;

function elemento<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  classe: string,
  texto?: string,
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  el.className = classe;
  if (texto !== undefined) el.textContent = texto;
  return el;
}

/** `2026-12-14T13:39` vira "14 de dez. de 2026 13:39"; só a data fica sem hora. */
export function dataDaFicha(criado: string | null): string {
  if (!criado) return VOZ.fontesSemData;
  const partes = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?$/.exec(criado);
  if (!partes) return criado;
  const [, ano, mes, dia, hora, minuto] = partes;
  const data = new Date(Number(ano), Number(mes) - 1, Number(dia), Number(hora ?? 0), Number(minuto ?? 0));
  if (Number.isNaN(data.valueOf())) return criado;
  return new Intl.DateTimeFormat("pt-BR", hora ? { dateStyle: "medium", timeStyle: "short" } : { dateStyle: "medium" }).format(data);
}

export const montarTelaFontes: MontadorTela = (raiz, contexto) => {
  let cancelado = false;
  let geracao = 0;

  const artigo = elemento("article", "karu-artigo karu-inbox karu-fontes");
  artigo.dataset["tela"] = "fontes";
  const cabecalho = elemento("header", "karu-inbox-header");
  const chamada = elemento("div", "karu-inbox-header-title");
  chamada.append(
    elemento("h2", "karu-inbox-titulo", VOZ.fontesTitulo),
    elemento("p", "karu-inbox-subtitle", VOZ.fontesDescricao),
  );
  const atualizarBotao = elemento("button", "karu-botao karu-inbox-botao");
  atualizarBotao.type = "button";
  atualizarBotao.append(criarIcone("atualizar"), document.createTextNode(VOZ.fontesAtualizar));
  cabecalho.append(chamada, atualizarBotao);

  const status = elemento("p", "karu-inbox-status");
  status.setAttribute("role", "status");
  const lista = elemento("div", "karu-inbox-lista");
  lista.setAttribute("aria-busy", "true");
  lista.append(elemento("p", "", VOZ.fontesCarregando));
  artigo.append(cabecalho, status, lista);
  raiz.replaceChildren(artigo);

  const cartao = (ficha: RecenteApi): HTMLElement => {
    const item = elemento("article", "karu-inbox-card karu-cartao");
    item.dataset["fonte"] = ficha.caminho;
    const topo = elemento("div", "karu-inbox-card-header");
    const titulo = elemento("h3", "karu-inbox-card-title");
    const link = elemento("a", "karu-fonte-link", ficha.titulo);
    link.href = `#/nota/${codificarCaminhoRotaNota(ficha.caminho)}`;
    titulo.append(link);
    const meta = elemento("div", "karu-inbox-card-meta");
    meta.append(elemento("span", "", dataDaFicha(ficha.criado)));
    if (ficha.origem) meta.append(elemento("span", "", ficha.origem));
    topo.append(titulo, meta);
    item.append(topo);
    return item;
  };

  const atualizar = async (): Promise<void> => {
    const minha = ++geracao;
    atualizarBotao.disabled = true;
    lista.setAttribute("aria-busy", "true");
    status.textContent = "";
    const params = new URLSearchParams({ tipo: "fonte", limite: String(LIMITE_FONTES) });
    const resposta = await contexto.http
      .obter<unknown>(`${ROTA_API_RECENTES}?${params.toString()}`)
      .catch(() => null);
    if (cancelado || minha !== geracao) return;
    atualizarBotao.disabled = false;
    lista.removeAttribute("aria-busy");
    if (!resposta || !ehRespostaRecentesApi(resposta.dados)) {
      lista.replaceChildren(elemento("p", "", VOZ.fontesFalha));
      return;
    }
    const fichas = resposta.dados.resultados;
    if (fichas.length === 0) {
      const vazio = elemento("div", "karu-cartao karu-inbox-vazio");
      vazio.append(elemento("h3", "", VOZ.fontesVazioTitulo), elemento("p", "", VOZ.fontesVazioTexto));
      lista.replaceChildren(vazio);
      return;
    }
    lista.replaceChildren(...fichas.map(cartao));
    if (fichas.length >= LIMITE_FONTES) status.textContent = VOZ.fontesLimite;
  };

  atualizarBotao.addEventListener("click", () => void atualizar());
  void atualizar();
  return () => {
    cancelado = true;
  };
};
