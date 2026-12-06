/**
 * Tela Mapa de Conexões (`/mapa`): clone da v1 com filtros dinâmicos por ambiente,
 * Canvas 2D interativo, controles de zoom/centralizar e cliente pronto para `GET /api/v1/grafo`.
 */

import { criarCartaoErro, criarCartaoVazio } from "../../componentes/estados";
import type { DescricaoAmbiente } from "../../nucleo/estado";
import type { RespostaGrafoApi, ResultadoGrafoCache } from "../../nucleo/grafo";
import { codificarCaminhoRotaNota } from "../../nucleo/markdown";
import type { MontadorTela } from "../../nucleo/roteador";
import { VOZ } from "../../voz";
import { iniciarSimulacaoMapa, type ControleSimulacaoMapa } from "./simulacao";

export const FILTRO_MAPA_TODOS = "todos";

export type ResultadoGrafoTela = RespostaGrafoApi | ResultadoGrafoCache;

export interface OpcoesTelaMapa {
  readonly obterAmbientes: () => readonly DescricaoAmbiente[];
  readonly carregarGrafo: (
    ambiente?: string,
    opcoes?: { readonly atualizar?: boolean },
  ) => Promise<ResultadoGrafoTela>;
  /** Permite à moldura disparar um recarregamento forçado quando o mapa estiver aberto. */
  readonly registrarAtualizacao?: (aoAtualizar: () => void) => () => void;
}

function normalizarResultado(res: ResultadoGrafoTela): ResultadoGrafoCache {
  if ("grafo" in res) {
    return res;
  }
  return { grafo: res, exemplo: false };
}

function formatarResumo(rotuloFiltro: string, grafo: RespostaGrafoApi): string {
  const nNos = grafo.nos.length;
  const nArestas = grafo.arestas.length;
  const palavraNotas = nNos === 1 ? VOZ.mapaNota : VOZ.mapaNotas;
  const palavraConexoes = nArestas === 1 ? VOZ.mapaConexao : VOZ.mapaConexoes;
  const base = `${rotuloFiltro}: ${nNos} ${palavraNotas} • ${nArestas} ${palavraConexoes}`;
  return grafo.truncado ? `${base} (${VOZ.mapaTruncado})` : base;
}

/** Cria o montador da rota `/mapa`. */
export function criarMontadorTelaMapa(opcoes: OpcoesTelaMapa): MontadorTela {
  return (raiz, contexto) => {
    let cancelado = false;
    let geracao = 0;
    let ambienteAtivo = FILTRO_MAPA_TODOS;
    let simulacao: ControleSimulacaoMapa | undefined;

    const destruirSimulacao = (): void => {
      simulacao?.destruir();
      simulacao = undefined;
    };

    const artigo = document.createElement("article");
    artigo.className = "karu-artigo karu-mapa";
    artigo.dataset["tela"] = "mapa";

    const cabecalho = document.createElement("header");
    cabecalho.className = "karu-mapa-cabecalho";

    const titulo = document.createElement("h1");
    titulo.className = "karu-mapa-titulo";
    titulo.textContent = VOZ.mapaTitulo;

    const descricao = document.createElement("p");
    descricao.className = "karu-mapa-descricao";
    descricao.textContent = VOZ.mapaDescricao;

    cabecalho.append(titulo, descricao);

    const barraFiltros = document.createElement("div");
    barraFiltros.className = "karu-mapa-filtros";
    barraFiltros.setAttribute("role", "group");
    barraFiltros.setAttribute("aria-label", VOZ.mapaFiltroRotulo);

    const container = document.createElement("div");
    container.className = "karu-grafo-container";

    const stats = document.createElement("div");
    stats.className = "karu-grafo-stats";
    stats.setAttribute("role", "status");
    stats.textContent = VOZ.mapaCarregando;

    const palco = document.createElement("div");
    palco.className = "karu-grafo-palco";

    const controles = document.createElement("div");
    controles.className = "karu-grafo-controles";

    const criarBotaoControle = (
      texto: string,
      rotulo: string,
      acao: () => void,
      papel: string,
    ): HTMLButtonElement => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "karu-grafo-btn";
      btn.dataset["acao"] = papel;
      btn.textContent = texto;
      btn.title = rotulo;
      btn.setAttribute("aria-label", rotulo);
      btn.addEventListener("click", acao);
      return btn;
    };

    const btnMais = criarBotaoControle("+", VOZ.mapaZoomMais, () => simulacao?.zoomIn(), "zoom-in");
    const btnMenos = criarBotaoControle(
      "−",
      VOZ.mapaZoomMenos,
      () => simulacao?.zoomOut(),
      "zoom-out",
    );
    const btnReset = criarBotaoControle(
      "⟲",
      VOZ.mapaCentralizar,
      () => simulacao?.centralizar(),
      "reset",
    );
    controles.append(btnMais, btnMenos, btnReset);

    container.append(stats, palco, controles);
    artigo.append(cabecalho, barraFiltros, container);
    raiz.replaceChildren(artigo);

    const obterOpcoesFiltro = (): readonly { id: string; rotulo: string }[] => {
      const ambientes = opcoes.obterAmbientes();
      const pessoas = ambientes
        .filter((a) => a.id !== "compartilhado")
        .sort((a, b) => a.rotulo.localeCompare(b.rotulo, "pt-BR"));
      const compartilhado = ambientes.find((a) => a.id === "compartilhado");
      return [
        { id: FILTRO_MAPA_TODOS, rotulo: VOZ.mapaTodos },
        ...pessoas,
        ...(compartilhado ? [{ id: compartilhado.id, rotulo: VOZ.mapaCompartilhado }] : []),
      ];
    };

    const rotuloDoFiltro = (id: string): string =>
      obterOpcoesFiltro().find((item) => item.id === id)?.rotulo ?? id;

    const montarFiltros = (): void => {
      const botoes: HTMLButtonElement[] = [];
      for (const filtro of obterOpcoesFiltro()) {
        const botao = document.createElement("button");
        botao.type = "button";
        botao.className = "karu-mapa-pilula";
        botao.dataset["ambiente"] = filtro.id;
        botao.textContent = filtro.rotulo;
        botao.setAttribute("aria-pressed", filtro.id === ambienteAtivo ? "true" : "false");
        botao.addEventListener("click", () => {
          if (ambienteAtivo === filtro.id) return;
          ambienteAtivo = filtro.id;
          montarFiltros();
          carregar();
        });
        botoes.push(botao);
      }
      barraFiltros.replaceChildren(...botoes);
    };

    const mostrarStats = (texto: string, exemplo = false): void => {
      const nosStats: (Node | string)[] = [document.createTextNode(texto)];
      if (exemplo) {
        const selo = document.createElement("span");
        selo.className = "karu-selo karu-selo--suave karu-grafo-selo-exemplo";
        selo.textContent = VOZ.mapaSeloExemplo;
        selo.title = VOZ.mapaSeloExemploAviso;
        nosStats.push(selo);
      }
      stats.replaceChildren(...nosStats);
    };

    const carregar = (forcarAtualizar = false): void => {
      const atual = ++geracao;
      const filtroSolicitado = ambienteAtivo;
      destruirSimulacao();
      mostrarStats(VOZ.mapaCarregando);
      controles.hidden = true;
      palco.replaceChildren();

      const parametro = filtroSolicitado === FILTRO_MAPA_TODOS ? undefined : filtroSolicitado;
      void opcoes
        .carregarGrafo(parametro, forcarAtualizar ? { atualizar: true } : undefined)
        .then((bruto) => {
          if (cancelado || atual !== geracao) return;
          const { grafo, exemplo } = normalizarResultado(bruto);
          mostrarStats(formatarResumo(rotuloDoFiltro(filtroSolicitado), grafo), exemplo);
          if (grafo.nos.length === 0) {
            controles.hidden = true;
            palco.replaceChildren(
              criarCartaoVazio({ titulo: VOZ.mapaVazioTitulo, texto: VOZ.mapaVazioTexto }),
            );
            return;
          }
          const canvas = document.createElement("canvas");
          canvas.className = "karu-grafo-canvas";
          canvas.setAttribute("role", "img");
          canvas.setAttribute("aria-label", VOZ.mapaCanvasRotulo);
          palco.replaceChildren(canvas);
          controles.hidden = false;
          simulacao = iniciarSimulacaoMapa(canvas, grafo, (caminho) => {
            contexto.navegar(`/nota/${codificarCaminhoRotaNota(caminho)}`);
          });
        })
        .catch(() => {
          if (cancelado || atual !== geracao) return;
          mostrarStats(VOZ.erroMapa.titulo);
          controles.hidden = true;
          palco.replaceChildren(
            criarCartaoErro({
              titulo: VOZ.erroMapa.titulo,
              texto: VOZ.erroMapa.descricao,
              rotuloVoltar: VOZ.erroMapa.acao,
              aoVoltar: () => carregar(forcarAtualizar),
            }),
          );
        });
    };

    const cancelarAtualizacao = opcoes.registrarAtualizacao?.(() => carregar(true));

    montarFiltros();
    carregar();

    return () => {
      cancelado = true;
      cancelarAtualizacao?.();
      destruirSimulacao();
    };
  };
}
