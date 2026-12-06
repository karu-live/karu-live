/** Caixa de entrada: capturas e propostas de curadoria, no fluxo do painel da v1. */
import { criarIcone } from "../../componentes/icones";
import { ErroClienteHttp } from "../../nucleo/cliente-http";
import { montarCartaoProposta, type PropostaApi, type ResultadoAcaoProposta } from "../../componentes/proposta";
import { ROTA_API_INBOX_CURAR, ROTA_API_INBOX_DESCARTAR, ROTA_API_INBOX_ITEM, ROTA_API_INBOX_ITENS, ROTA_API_PROPOSTAS } from "../../nucleo/api";
import { listarHistoricoPropostasApi, listarPropostasApi } from "../../nucleo/conversa";
import type { MontadorTela } from "../../nucleo/roteador";
import { VOZ } from "../../voz";

export interface CapturaInbox {
  readonly caminho: string;
  readonly titulo: string;
  readonly texto: string;
  readonly origem: string;
  readonly criado: string;
  readonly autor: string;
  readonly em_proposta: boolean;
  readonly versao: string;
}

export interface OpcoesTelaInbox {
  readonly aoAprovar: (id: string) => Promise<ResultadoAcaoProposta>;
  readonly aoRecusar: (id: string) => Promise<ResultadoAcaoProposta>;
  readonly aoDesfazer: (recibo: string) => Promise<{ readonly ok: boolean }>;
  readonly aoAtualizarContagem: () => void;
}

function elemento<K extends keyof HTMLElementTagNameMap>(tag: K, classe: string, texto?: string): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  el.className = classe;
  if (texto !== undefined) el.textContent = texto;
  return el;
}

function botao(texto: string, icone: "atualizar" | "nota" | "mais" | "fechar" | "seta-direita"): HTMLButtonElement {
  const el = elemento("button", "karu-botao karu-inbox-botao");
  el.type = "button";
  el.append(criarIcone(icone), document.createTextNode(texto));
  return el;
}

function dataLegivel(valor: string): string {
  const data = new Date(valor);
  return Number.isNaN(data.valueOf()) ? valor : new Intl.DateTimeFormat("pt-BR", {
    dateStyle: "medium", timeStyle: "short",
  }).format(data);
}

export function criarMontadorTelaInbox(opcoes: OpcoesTelaInbox): MontadorTela {
  return (raiz, contexto) => {
    let cancelado = false;
    let ocupado = false;
    let geracaoLista = 0;
    let geracaoHistorico = 0;
    const limpezas: (() => void)[] = [];
    const limparCartoes = (): void => {
      for (const limpar of limpezas.splice(0)) limpar();
    };

    const artigo = elemento("article", "karu-artigo karu-inbox karu-inbox-container");
    artigo.dataset["tela"] = "inbox";
    const cabecalho = elemento("header", "karu-inbox-header");
    const chamada = elemento("div", "karu-inbox-header-title");
    chamada.append(
      elemento("h2", "karu-inbox-titulo", `📥 ${VOZ.inboxTituloPainel}`),
      elemento("p", "karu-inbox-subtitle", VOZ.inboxDescricao),
    );
    const acoes = elemento("div", "karu-inbox-header-action");
    const organizarTudo = elemento("button", "btn-destilar-inbox", `🧪 ${VOZ.inboxOrganizarTudo}`);
    organizarTudo.type = "button";
    organizarTudo.id = "btn-executar-destilacao-ia";
    organizarTudo.disabled = true;
    acoes.append(organizarTudo);
    cabecalho.append(chamada, acoes);
    const status = elemento("p", "karu-inbox-status");
    status.setAttribute("role", "status");
    const alteracoes = elemento("div", "karu-inbox-alteracoes");
    const propostas = elemento("div", "");
    propostas.id = "karu-propostas-projeto";
    const pendentes = elemento("div", "karu-propostas-pendentes-lista");
    const capturas = elemento("div", "karu-inbox-lista");
    capturas.id = "karu-inbox-view-body";
    const historico = elemento("details", "karu-propostas-historico");
    const resumo = elemento("summary", "karu-propostas-historico-summary");
    const filtro = elemento("select", "karu-propostas-filtro-estado");
    filtro.setAttribute("aria-label", VOZ.propostaHistoricoFiltro);
    for (const [valor, rotulo] of Object.entries(VOZ.propostaHistoricoFiltros)) {
      const opcao = elemento("option", "", rotulo);
      opcao.value = valor;
      filtro.append(opcao);
    }
    filtro.addEventListener("click", (e) => e.stopPropagation());
    resumo.append(elemento("span", "", VOZ.propostaHistorico), filtro);
    const historicoLista = elemento("div", "karu-propostas-historico-lista");
    historico.append(resumo, historicoLista);
    propostas.append(pendentes, historico);
    artigo.append(cabecalho, status, alteracoes, propostas, capturas);
    raiz.replaceChildren(artigo);

    const carregarHistorico = async (): Promise<void> => {
      const geracao = ++geracaoHistorico;
      historicoLista.replaceChildren(elemento("div", "karu-proposta-historico-vazio", VOZ.propostaHistoricoCarregando));
      const itens = await listarHistoricoPropostasApi(contexto.http, filtro.value);
      if (cancelado || geracao !== geracaoHistorico) return;
      historicoLista.replaceChildren();
      if (!itens?.length) {
        historicoLista.append(elemento("div", "karu-proposta-historico-vazio",
          itens ? VOZ.propostaHistoricoVazio : VOZ.propostaHistoricoFalha));
        return;
      }
      for (const item of itens) montarCartaoProposta(historicoLista, { proposta: item, estado: item.estado });
    };
    filtro.addEventListener("change", () => {
      if (historico.open) void carregarHistorico();
      else historico.open = true;
    });
    historico.addEventListener("toggle", () => { if (historico.open) void carregarHistorico(); });

    const registrarRecibo = (recibo: string): void => {
      const linha = elemento("div", "karu-inbox-recibo");
      linha.append(elemento("span", "", VOZ.inboxAprovada));
      const desfazer = botao(VOZ.inboxDesfazer, "seta-direita");
      desfazer.addEventListener("click", async () => {
        desfazer.disabled = true;
        const res = await opcoes.aoDesfazer(recibo).catch(() => ({ ok: false }));
        if (cancelado) return;
        if (!res.ok) {
          status.textContent = VOZ.inboxFalhaAcao;
          desfazer.disabled = false;
          return;
        }
        linha.remove();
        status.textContent = VOZ.inboxDesfeita;
        await atualizar();
      });
      linha.append(desfazer);
      alteracoes.prepend(linha);
    };

    const cartaoCaptura = (item: CapturaInbox): HTMLElement => {
      const cartao = elemento("article", "karu-inbox-card karu-cartao karu-inbox-cartao");
      cartao.dataset["captura"] = item.caminho;
      const topo = elemento("div", "karu-inbox-card-header karu-inbox-cartao-topo");
      const meta = elemento("div", "karu-inbox-card-meta");
      meta.append(elemento("span", "", `🕒 ${dataLegivel(item.criado)}`), elemento("span", "", item.origem));
      topo.append(elemento("h3", "karu-inbox-card-title karu-inbox-cartao-titulo", `📄 ${item.titulo}`), meta);
      const texto = elemento("p", "karu-inbox-card-resumo", item.texto);
      const visualizacao = elemento("pre", "karu-inbox-texto", item.texto);
      visualizacao.hidden = true;
      const editor = elemento("div", "karu-inbox-editor");
      editor.hidden = true;
      const entrada = elemento("textarea", "karu-inbox-editor-entrada");
      entrada.value = item.texto;
      entrada.rows = 8;
      const salvar = botao(VOZ.inboxSalvar, "seta-direita");
      const cancelar = botao(VOZ.inboxCancelar, "fechar");
      salvar.addEventListener("click", () => {
        salvar.disabled = true;
        void contexto.http.requisitar<{ versao: string }>("PUT", ROTA_API_INBOX_ITEM, {
          corpo: { caminho: item.caminho, texto: entrada.value, versao: item.versao },
        }).then(async () => {
          status.textContent = VOZ.inboxEditada;
          await atualizar();
        }).catch(() => { if (!cancelado) { status.textContent = VOZ.inboxFalhaAcao; salvar.disabled = false; } });
      });
      cancelar.addEventListener("click", () => { editor.hidden = true; });
      editor.append(entrada, salvar, cancelar);
      const acoesCartao = elemento("div", "karu-inbox-card-actions");
      for (const [rotulo, edita] of [[VOZ.inboxVisualizar, false], [VOZ.inboxEditar, true]] as const) {
        const abrir = elemento("button", edita ? "btn-inbox-editar" : "btn-inbox-ver", rotulo);
        abrir.classList.add("btn-inbox-card-action");
        abrir.type = "button";
        abrir.addEventListener("click", () => {
          if (edita) { editor.hidden = false; visualizacao.hidden = true; entrada.focus(); }
          else { visualizacao.hidden = !visualizacao.hidden; editor.hidden = true; }
        });
        acoesCartao.append(abrir);
      }
      const descartar = elemento("button", "btn-inbox-card-action btn-inbox-descartar", VOZ.inboxDescartar);
      descartar.type = "button";
      descartar.disabled = item.em_proposta;
      descartar.addEventListener("click", () => {
        if (!window.confirm(VOZ.inboxConfirmarDescartar)) return;
        descartar.disabled = true;
        void contexto.http.enviar<{ arquivado: string }>(ROTA_API_INBOX_DESCARTAR, { caminho: item.caminho })
          .then(async (res) => {
            if (!res.dados.arquivado) throw new Error("Arquivo ausente");
            status.textContent = VOZ.inboxDescartada;
            opcoes.aoAtualizarContagem();
            await atualizar();
          })
          .catch(() => { if (!cancelado) { status.textContent = VOZ.inboxFalhaAcao; descartar.disabled = false; } });
      });
      acoesCartao.append(descartar);
      cartao.append(topo, texto, visualizacao, editor, acoesCartao);
      return cartao;
    };

    const editorProposta = (item: PropostaApi): { painel: HTMLElement; campo: HTMLElement } => {
      const editor = elemento("div", "karu-inbox-proposta-editor");
      editor.hidden = true;
      const rotuloDestino = elemento("label", "", VOZ.inboxEditarDestino);
      const campoDestino = elemento("input", "karu-inbox-editor-entrada");
      campoDestino.value = item.caminho;
      rotuloDestino.append(campoDestino);
      const rotuloConteudo = elemento("label", "", VOZ.inboxEditarConteudo);
      const campoConteudo = elemento("textarea", "karu-inbox-editor-entrada");
      campoConteudo.rows = 16;
      campoConteudo.value = item.depois ?? "";
      rotuloConteudo.append(campoConteudo);
      const salvarEdicao = botao(VOZ.inboxSalvar, "seta-direita");
      const cancelarEdicao = botao(VOZ.inboxCancelar, "fechar");
      cancelarEdicao.addEventListener("click", () => { editor.hidden = true; });
      salvarEdicao.addEventListener("click", () => {
        if (!item.versao) return;
        salvarEdicao.disabled = true;
        void contexto.http.enviar(`${ROTA_API_PROPOSTAS}/${encodeURIComponent(item.id)}/editar`, {
          caminho: campoDestino.value, conteudo: campoConteudo.value, versao: item.versao,
        }).then(async () => {
          if (cancelado) return;
          status.textContent = VOZ.inboxPropostaEditada;
          await atualizar();
        }).catch((erro: unknown) => {
          if (cancelado) return;
          const detalhe = erro instanceof ErroClienteHttp && typeof erro.dados === "object" && erro.dados !== null
            ? String((erro.dados as { detail?: unknown }).detail ?? "") : "";
          status.textContent = /Nas minhas palavras|voz humana/i.test(detalhe)
            ? VOZ.inboxVozHumanaIntocavel
            : erro instanceof ErroClienteHttp && erro.status === 409 ? VOZ.propostaMudouTexto : VOZ.inboxEdicaoFalhou;
          salvarEdicao.disabled = false;
        });
      });
      editor.append(rotuloDestino, rotuloConteudo, salvarEdicao, cancelarEdicao);
      return { painel: editor, campo: campoConteudo };
    };

    const decidir = async (id: string, acao: "aprovar" | "recusar"): Promise<ResultadoAcaoProposta> => {
      const resultado = await (acao === "aprovar" ? opcoes.aoAprovar(id) : opcoes.aoRecusar(id));
      if (cancelado || !resultado.ok) return resultado;
      status.textContent = acao === "recusar" ? VOZ.inboxRecusada
        : resultado.inboxArquivamentoPendente ? VOZ.inboxArquivamentoPendente : VOZ.propostaAprovada;
      if (acao === "aprovar" && resultado.recibo) registrarRecibo(resultado.recibo);
      await atualizar();
      return resultado;
    };

    const atualizar = async (): Promise<void> => {
      const geracao = ++geracaoLista;
      const [lista, propostasRes] = await Promise.all([
        contexto.http.obter<{ itens: CapturaInbox[] }>(ROTA_API_INBOX_ITENS).catch(() => null),
        listarPropostasApi(contexto.http),
      ]);
      if (cancelado || geracao !== geracaoLista) return;
      const itens = lista?.dados?.itens;
      organizarTudo.disabled = ocupado || !Array.isArray(itens) || itens.every((item) => item.em_proposta);
      if (!ocupado) {
        if (!Array.isArray(itens)) {
          capturas.replaceChildren(elemento("p", "", VOZ.inboxFalhaLista));
        } else if (itens.length) {
          capturas.replaceChildren(...itens.map(cartaoCaptura));
        } else {
          const vazio = elemento("div", "karu-cartao karu-inbox-vazio");
          vazio.append(elemento("h3", "", VOZ.inboxVazioTitulo), elemento("p", "", VOZ.inboxVazioTexto));
          capturas.replaceChildren(vazio);
        }
      }
      limparCartoes();
      pendentes.replaceChildren();
      if (!propostasRes.ok) {
        pendentes.append(elemento("p", "", VOZ.inboxFalhaPropostas));
      } else {
        for (const item of propostasRes.propostas) {
          const edicao = item.pode_aprovar && item.versao && item.depois !== undefined
            ? editorProposta(item) : undefined;
          limpezas.push(montarCartaoProposta(pendentes, {
            proposta: item,
            ...(edicao ? { edicao } : {}),
            aoAprovar: (id) => decidir(id, "aprovar"),
            aoRecusar: (id) => decidir(id, "recusar"),
          }));
        }
      }
      if (historico.open) void carregarHistorico();
      opcoes.aoAtualizarContagem();
    };

    const organizar = async (): Promise<void> => {
      if (ocupado) return;
      ocupado = true;
      organizarTudo.disabled = true;
      organizarTudo.textContent = VOZ.inboxOrganizandoBotao;
      const analise = elemento("div", "karu-inbox-analise");
      analise.setAttribute("role", "status");
      const simbolo = elemento("span", "", "🧪");
      simbolo.setAttribute("aria-hidden", "true");
      analise.append(simbolo, elemento("p", "", VOZ.inboxOrganizandoTudo),
        elemento("p", "", VOZ.inboxAnaliseDescricao));
      status.textContent = "";
      capturas.replaceChildren(analise);
      try {
        let totalCriadas = 0;
        let totalArquivadas = 0;
        const falhas: string[] = [];
        let falhaModelo = false;
        while (!cancelado) {
          const resposta = await contexto.http.enviar<{ itens_processados: number; propostas_criadas: number; falhas?: { caminho: string; motivo: string; codigo?: string }[]; arquivadas?: string[] }>(ROTA_API_INBOX_CURAR, {});
          if (!Number.isInteger(resposta.dados.itens_processados) || resposta.dados.itens_processados < 0) throw new Error("inbox");
          totalCriadas += resposta.dados.propostas_criadas || 0;
          totalArquivadas += resposta.dados.arquivadas?.length ?? 0;
          falhas.push(...(resposta.dados.falhas ?? []).map((f) => `${f.caminho}: ${f.motivo}`));
          falhaModelo = resposta.dados.falhas?.every((f) => f.codigo === "modelo_indisponivel") === true;
          if (resposta.dados.itens_processados === 0 || resposta.dados.propostas_criadas === 0 || !!resposta.dados.falhas?.length) break;
        }
        if (!cancelado) {
          if (falhas.length) status.textContent = falhaModelo ? VOZ.inboxModeloIndisponivel : `${VOZ.inboxFalhaMotivo} ${falhas.join("; ")}`;
          else status.textContent = totalCriadas > 0 ? VOZ.inboxOrganizada : totalArquivadas > 0 ? VOZ.inboxArquivada : VOZ.inboxSemProposta;
        }
      } catch {
        if (!cancelado) status.textContent = VOZ.inboxFalha;
      } finally {
        ocupado = false;
        if (!cancelado) await atualizar();
      }
    };


    organizarTudo.addEventListener("click", () => { void organizar(); });
    void atualizar();
    return () => { cancelado = true; limparCartoes(); };
  };
}
