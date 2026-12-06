/**
 * Diálogo "Últimas alterações": quem mexeu no quê, onde e quando, com "Desfazer" onde ainda dá.
 * Fala como a pessoa que usa — "alteração", não "recibo" — e usa "a nota mudou" para o 409 do
 * desfazer. A lista e o desfazer (o 401) ficam com o Agy.
 */

import { VOZ } from "../voz";
import { mostrarAvisoAcao } from "./aviso-acao";
import type { FalhaEscrita } from "./editor-nota";

export interface AlteracaoApi {
  readonly id: string;
  readonly quem: string;
  readonly como: string;
  readonly caminho: string;
  readonly quando: string;
  readonly tipo: string;
  readonly desfeito: boolean;
}

export type ResultadoDesfazer =
  | { readonly ok: true }
  | { readonly ok: false; readonly falha: FalhaEscrita };

export interface OpcoesAlteracoes {
  readonly alteracoes: readonly AlteracaoApi[];
  readonly aoDesfazer: (id: string) => Promise<ResultadoDesfazer>;
  readonly aoAbrirNota?: (caminho: string) => void;
  readonly aoFechar?: () => void;
}

/** Rótulo do tipo de alteração, na voz. */
export function rotuloDoTipoAlteracao(tipo: string): string {
  switch (tipo) {
    case "editar":
      return VOZ.historicoTipoEditar;
    case "criar":
      return VOZ.historicoTipoCriar;
    case "marcar":
      return VOZ.historicoTipoMarcar;
    case "desfazer":
      return VOZ.historicoTipoDesfazer;
    default:
      return VOZ.historicoTipoOutro;
  }
}

/** `2026-11-19T12:00:00+00:00` vira `19/11/2026 12:00`; fora do formato, devolve o que veio. */
export function formatarQuando(iso: string): string {
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return iso;
  const dois = (n: number): string => String(n).padStart(2, "0");
  return `${dois(data.getDate())}/${dois(data.getMonth() + 1)}/${data.getFullYear()} ${dois(
    data.getHours(),
  )}:${dois(data.getMinutes())}`;
}

let contador = 0;

/** Monta o diálogo dentro de `container` e devolve a limpeza. */
export function montarDialogoAlteracoes(
  container: HTMLElement,
  opcoes: OpcoesAlteracoes,
): () => void {
  const documento = container.ownerDocument;
  const focoAnterior = documento.activeElement;

  const fundo = document.createElement("div");
  fundo.className = "karu-dialogo-fundo";

  const dialogo = document.createElement("section");
  dialogo.className = "karu-dialogo";
  dialogo.setAttribute("role", "dialog");
  dialogo.setAttribute("aria-modal", "true");
  const idTitulo = `karu-alteracoes-${(contador += 1)}`;
  dialogo.setAttribute("aria-labelledby", idTitulo);

  const cabecalho = document.createElement("div");
  cabecalho.className = "karu-dialogo-cabecalho";
  const titulo = document.createElement("h2");
  titulo.className = "karu-dialogo-titulo";
  titulo.id = idTitulo;
  titulo.textContent = VOZ.historicoTitulo;
  cabecalho.append(titulo);

  const corpo = document.createElement("div");
  corpo.className = "karu-dialogo-corpo";

  if (opcoes.alteracoes.length === 0) {
    const vazio = document.createElement("p");
    vazio.className = "karu-dialogo-texto";
    vazio.textContent = VOZ.historicoVazio;
    corpo.append(vazio);
  } else {
    const lista = document.createElement("ul");
    lista.className = "karu-alteracoes-lista";

    for (const alteracao of opcoes.alteracoes) {
      const item = document.createElement("li");
      item.className = "karu-alteracoes-item";
      item.dataset["id"] = alteracao.id;

      const texto = document.createElement("div");
      texto.className = "karu-alteracoes-texto";

      const acao = document.createElement("strong");
      acao.className = "karu-alteracoes-acao";
      acao.textContent = rotuloDoTipoAlteracao(alteracao.tipo);

      const detalhe = document.createElement("span");
      detalhe.className = "karu-alteracoes-detalhe";
      detalhe.textContent = `${alteracao.caminho} · ${alteracao.quem} · ${formatarQuando(
        alteracao.quando,
      )}`;

      texto.append(acao, detalhe);

      const fim = document.createElement("div");
      fim.className = "karu-alteracoes-fim";

      if (alteracao.desfeito) {
        const selo = document.createElement("span");
        selo.className = "karu-alteracoes-selo";
        selo.textContent = VOZ.historicoJaDesfeito;
        fim.append(selo);
      } else {
        const desfazer = document.createElement("button");
        desfazer.type = "button";
        desfazer.className = "karu-botao karu-alteracoes-desfazer";
        desfazer.textContent = VOZ.historicoDesfazer;
        desfazer.addEventListener("click", () => {
          desfazer.disabled = true;
          desfazer.textContent = VOZ.historicoDesfazendo;
          void opcoes
            .aoDesfazer(alteracao.id)
            .then((resultado) => {
              if (resultado.ok) {
                const selo = document.createElement("span");
                selo.className = "karu-alteracoes-selo";
                selo.textContent = VOZ.historicoJaDesfeito;
                fim.replaceChildren(selo);
                mostrarAvisoAcao(container, { texto: VOZ.historicoDesfeito });
                return;
              }
              desfazer.disabled = false;
              desfazer.textContent = VOZ.historicoDesfazer;
              const mensagem = VOZ.erroEscrita[resultado.falha];
              mostrarAvisoAcao(container, { texto: `${mensagem.titulo} ${mensagem.descricao}` });
            })
            .catch(() => {
              desfazer.disabled = false;
              desfazer.textContent = VOZ.historicoDesfazer;
              mostrarAvisoAcao(container, {
                texto: `${VOZ.erroEscrita.generica.titulo} ${VOZ.erroEscrita.generica.descricao}`,
              });
            });
        });
        fim.append(desfazer);
      }

      item.append(texto, fim);
      lista.append(item);
    }
    corpo.append(lista);
  }

  const fechar = document.createElement("button");
  fechar.type = "button";
  fechar.className = "karu-botao karu-alteracoes-fechar";
  fechar.textContent = VOZ.historicoFechar;
  const acoes = document.createElement("div");
  acoes.className = "karu-dialogo-acoes";
  acoes.append(fechar);
  corpo.append(acoes);

  dialogo.append(cabecalho, corpo);
  fundo.append(dialogo);

  let cancelado = false;
  const encerrar = (): void => {
    if (cancelado) return;
    cancelado = true;
    documento.removeEventListener("keydown", aoTeclar);
    fundo.remove();
    if (focoAnterior instanceof HTMLElement) {
      focoAnterior.focus();
    }
    opcoes.aoFechar?.();
  };

  const aoTeclar = (evento: KeyboardEvent): void => {
    if (evento.key === "Escape") {
      evento.preventDefault();
      encerrar();
    }
  };

  fechar.addEventListener("click", encerrar);
  fundo.addEventListener("click", (evento) => {
    if (evento.target === fundo) {
      encerrar();
    }
  });
  documento.addEventListener("keydown", aoTeclar);

  container.append(fundo);

  return () => {
    encerrar();
  };
}
