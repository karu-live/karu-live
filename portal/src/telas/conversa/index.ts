/** Conversa: seleção, mensagens e streaming, com transporte injetado. */
import { montarBarraKaru } from "../../componentes/barra-karu";
import { montarHistoricoConversas } from "../../componentes/historico-conversas";
import { montarRenomearConversa } from "../../componentes/renomear-conversa";
import { criarBlocoCarregando, criarCartaoErro } from "../../componentes/estados";
import { codificarCaminhoRotaNota, renderizarMarkdownParaDom, type ResultadoWikilink } from "../../nucleo/markdown";
import type { MontadorTela } from "../../nucleo/roteador";
import { VOZ } from "../../voz";
export interface MensagemApi {
  readonly id: number;
  readonly papel: "user" | "assistant" | "system";
  readonly desfazivel?: boolean;
  readonly conteudo: string;
  readonly acoes: readonly string[];
  readonly quando: string;
}
export interface ConversaResumoApi {
  readonly id: string;
  readonly titulo: string | null;
  readonly criada: string;
  readonly atualizada: string;
}
export interface ConversaApi extends ConversaResumoApi {
  readonly mensagens: readonly MensagemApi[];
}
/** Identificação emitida pelo servidor; o cartão completo vem de GET /propostas. */
export interface ReferenciaPropostaApi {
  readonly id: string;
  readonly caminho: string;
}
export type FalhaConversa = "custo" | "sessao" | "demorou" | "semResposta" | "generica";
export type EventoConversa =
  | { readonly tipo: "comando"; readonly mensagem: MensagemApi }
  | { readonly tipo: "comando_invalido" | "limite"; readonly mensagem: string }
  | { readonly tipo: "historico_compactado"; readonly mensagensCobertas: number; } | {
  readonly tipo: "texto";
  readonly delta: string;
} | {
  readonly tipo: "ferramenta";
  readonly resumo: string;
  readonly fase: "chamada" | "resultado";
} | {
  readonly tipo: "proposta";
  readonly proposta: ReferenciaPropostaApi;
} | {
  readonly tipo: "recomecar";
} | {
  readonly tipo: "titulo";
  readonly titulo: string;
} | {
  readonly tipo: "fim";
} | {
  readonly tipo: "erro";
  readonly falha: FalhaConversa;
};
export type ResultadoConversas = {
  readonly ok: true;
  readonly conversas: readonly ConversaResumoApi[];
} | {
  readonly ok: false;
  readonly falha: FalhaConversa;
};
export type ResultadoConversa = {
  readonly ok: true;
  readonly conversa: ConversaApi;
} | {
  readonly ok: false;
  readonly falha: FalhaConversa;
};
export interface OpcoesTelaConversa {
  readonly obterNotaInjetada?: () => { readonly id: string; readonly titulo: string } | undefined;
  readonly aoConsumirNotaInjetada?: () => void;
  readonly historicoNaTela?: boolean;
  readonly aoAbrirHistorico?: () => void;
  readonly aoAtualizarHistorico?: () => void;
  readonly aoFechar?: () => void;
  readonly listarConversas: (arquivadas?: boolean, termo?: string) => Promise<ResultadoConversas>;
  readonly restaurarConversa: (id: string) => Promise<{ readonly ok: boolean }>;
  readonly renomearConversa: (id: string, titulo: string) => Promise<string | null>;
  readonly observarRenomeacao?: (ouvinte: (id: string, titulo: string) => void) => () => void;
  readonly desfazerComando: (id: string, mensagem: number) => Promise<MensagemApi | null>;
  readonly carregarConversa: (id: string) => Promise<ResultadoConversa>;
  readonly criarConversa: () => Promise<ResultadoConversa>;
  readonly arquivarConversa: (id: string) => Promise<{
    readonly ok: boolean;
  }>;
  /** O envio pelo streaming: chama `aoEvento` a cada evento e respeita o `sinal`. */
  readonly enviarMensagem: (id: string, texto: string, aoEvento: (evento: EventoConversa) => void, sinal: AbortSignal) => Promise<void>;
  readonly conversaInicial?: string;
  readonly obterConversaInicial?: () => string | null | undefined;
  readonly aoMudarConversa?: (id: string | null) => void;
  readonly rascunhoInicial?: string;
  readonly obterRascunhoInicial?: () => string;
  readonly aoMudarRascunho?: (texto: string) => void;
  readonly mensagemInicial?: string;
  readonly obterMensagemInicial?: () => string | undefined;
  readonly aoConsumirMensagemInicial?: () => void;
  readonly aoMudarProposta?: () => void;
  readonly aoAlternarApoio?: () => void;
  readonly resolverWikilink?: (alvo: string) => ResultadoWikilink;
}
export function criarMontadorTelaConversa(opcoes: OpcoesTelaConversa): MontadorTela {
  return (raiz, contexto) => {
    let cancelado = false;
    let enviando = false;
    let geracao = 0;
    let revisaoRascunho = 0;
    let revisaoTitulo = 0;
    let tituloAtual: string | null = null;
    let controlador: AbortController | undefined;
    let conversaAtual = opcoes.obterConversaInicial?.() ?? opcoes.conversaInicial ?? null;
    raiz.classList.add("karu-leitura--conversa");
    const pagina = document.createElement("div");
    pagina.className = "karu-conversa";
    pagina.dataset["tela"] = "conversa";
    const principal = document.createElement("section");
    principal.className = "karu-conversa-principal";
    const cabecalho = document.createElement("header");
    cabecalho.className = "karu-conversa-cabecalho";
    const titulo = document.createElement("h1");
    titulo.className = "karu-conversa-titulo";
    const definirTitulo = (valor: string | null): void => {
      tituloAtual = valor;
      titulo.textContent = valor ?? VOZ.conversaSemTitulo;
    };
    definirTitulo(null);
    const acoes = document.createElement("div");
    acoes.className = "karu-conversa-cabecalho-acoes";
    if (opcoes.aoAbrirHistorico) {
      const abrir = document.createElement("button");
      abrir.type = "button";
      abrir.textContent = VOZ.conversaMenu;
      abrir.addEventListener("click", e => { e.stopPropagation(); opcoes.aoAbrirHistorico?.(); });
      acoes.append(abrir);
    }
    if (opcoes.aoFechar) {
      const fechar = document.createElement("button");
      fechar.type = "button";
      fechar.className = "karu-conversa-fechar";
      fechar.textContent = `× ${VOZ.conversaFechar}`;
      fechar.addEventListener("click", opcoes.aoFechar);
      acoes.append(fechar);
    }
    const renomear = document.createElement("button");
    renomear.type = "button";
    renomear.className = "karu-conversa-renomear";
    renomear.textContent = VOZ.conversaRenomear;
    renomear.disabled = true;
    const refletirRenomeacao = (id: string, novo: string): void => {
      if (conversaAtual !== id) return;
      revisaoTitulo++;
      definirTitulo(novo);
    };
    const pararObservacao = opcoes.observarRenomeacao?.(refletirRenomeacao);
    renomear.addEventListener("click", () => {
      const id = conversaAtual;
      if (id === null) return;
      montarRenomearConversa(cabecalho, renomear, tituloAtual, async novo => {
        const salvo = await opcoes.renomearConversa(id, novo);
        if (salvo === null) return false;
        if (!cancelado) {
          refletirRenomeacao(id, salvo);
          atualizarHistorico();
        }
        return true;
      });
    });
    acoes.append(renomear);
    cabecalho.append(titulo, acoes);
    const fluxo = document.createElement("div");
    fluxo.className = "karu-conversa-fluxo";
    const mensagens = document.createElement("div");
    mensagens.className = "karu-conversa-mensagens";
    mensagens.setAttribute("role", "log");
    mensagens.setAttribute("aria-live", "polite");
    mensagens.setAttribute("aria-label", VOZ.conversaTitulo);
    const indicador = document.createElement("p");
    indicador.className = "karu-conversa-procurando karu-oculto";
    indicador.dataset["estado"] = "procurando";
    indicador.textContent = VOZ.conversaProcurando;
    const aviso = document.createElement("div");
    aviso.className = "karu-conversa-limite";
    fluxo.append(mensagens, indicador, aviso);
    const barraEl = document.createElement("div");
    barraEl.className = "karu-conversa-barra";
    principal.append(cabecalho, fluxo, barraEl);
    pagina.append(principal);
    raiz.replaceChildren(pagina);
    const mensagemDoErro = (falha: FalhaConversa): string => `${VOZ.erroConversa[falha].titulo}. ${VOZ.erroConversa[falha].descricao}`;
    const informar = (texto: string, erro = false): void => {
      const p = document.createElement("p");
      p.className = "karu-conversa-aviso" + (erro ? " karu-conversa-aviso--erro" : "");
      p.setAttribute("role", erro ? "alert" : "status");
      p.textContent = texto;
      aviso.replaceChildren(p);
    };
    const markdown = (texto: string) => renderizarMarkdownParaDom(texto, {
      resolverWikilink: opcoes.resolverWikilink,
      aoNavegarNota: (caminho: string) => contexto.navegar(`/nota/${codificarCaminhoRotaNota(caminho)}`),
    });
    const rolar = (): void => { fluxo.scrollTop = fluxo.scrollHeight; };
    const mensagem = (papel: MensagemApi["papel"], texto: string, quando = "", acoes: readonly string[] = []) => {
      const bloco = document.createElement("article");
      bloco.className = `karu-mensagem karu-mensagem--${papel}`;
      const header = document.createElement("div");
      header.className = "karu-mensagem-cabecalho";
      const autor = document.createElement("span");
      autor.className = "karu-mensagem-rotulo";
      autor.textContent = papel === "system" ? VOZ.conversaSistema
        : papel === "user" ? VOZ.conversaVoce : VOZ.conversaKaru;
      header.append(autor);
      const data = new Date(quando);
      if (!Number.isNaN(data.getTime())) {
        const hora = document.createElement("time");
        hora.dateTime = quando;
        hora.textContent = data.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
        header.append(hora);
      }
      const corpo = document.createElement("div");
      corpo.className = `karu-mensagem-corpo karu-mensagem-corpo--${papel}`;
      if (papel === "assistant")
        corpo.append(markdown(texto));
      else
        corpo.textContent = texto;
      bloco.append(header, corpo);
      if (acoes.length) {
        const lista = document.createElement("ul");
        lista.className = "karu-mensagem-acoes";
        for (const acao of acoes) {
          const li = document.createElement("li");
          li.textContent = acao;
          lista.append(li);
        }
        bloco.append(lista);
      }
      mensagens.append(bloco);
      rolar();
      return { bloco, corpo };
    };
    const mostrarMensagemSalva = (m: MensagemApi, id: string): void => {
      const { bloco, corpo } = mensagem(m.papel, m.conteudo, m.quando, m.acoes);
      if (m.papel !== "system" || !m.desfazivel) return;
      const botao = document.createElement("button");
      botao.type = "button";
      botao.className = "karu-mensagem-desfazer";
      botao.textContent = VOZ.historicoDesfazer;
      botao.addEventListener("click", async () => {
        const g = geracao;
        botao.disabled = true;
        const res = await opcoes.desfazerComando(id, m.id).catch(() => null);
        if (cancelado || g !== geracao) return;
        if (res === null) {
          informar(VOZ.conversaErroDesfazer, true);
          botao.disabled = false;
          return;
        }
        aviso.replaceChildren();
        corpo.textContent = res.conteudo;
        botao.remove();
        opcoes.aoMudarProposta?.();
      });
      bloco.append(botao);
    };
    const barra = montarBarraKaru(barraEl, {
      rascunhoInicial: opcoes.obterRascunhoInicial?.() ?? opcoes.rascunhoInicial ?? "",
      aoMudarRascunho: texto => { revisaoRascunho++; opcoes.aoMudarRascunho?.(texto); },
      aoEnviar: texto => { void enviarMensagem(texto); },
      aoParar: () => controlador?.abort(),
      aoAlternarApoio: opcoes.aoAlternarApoio,
    });
    barraEl.querySelector("textarea")?.classList.add("karu-conversa-campo");
    barraEl.querySelector(".karu-barra-karu-enviar")?.classList.add("karu-conversa-enviar");
    barraEl.querySelector(".karu-barra-karu-parar")?.classList.add("karu-conversa-parar");
    const definirEnviando = (valor: boolean): void => {
      enviando = valor;
      barra.definirPensando(valor);
      barraEl.dataset["enviando"] = String(valor);
      mensagens.setAttribute("aria-busy", String(valor));
    };
    const restaurarTexto = (texto: string): void => {
      const proximo = barra.obterRascunho();
      const restaurado = proximo === "" ? texto : `${texto}\n\n${proximo}`;
      barra.definirRascunho(restaurado);
      opcoes.aoMudarRascunho?.(restaurado);
    };
    let historicoLocal: ReturnType<typeof montarHistoricoConversas> | undefined;
    const atualizarHistorico = (): void => { historicoLocal?.atualizar(); opcoes.aoAtualizarHistorico?.(); };
    async function enviarMensagem(texto: string): Promise<void> {
      if (cancelado || enviando)
        return;
      const g = geracao;
      const revisao = revisaoRascunho;
      const revisaoAntesDoEnvio = revisaoTitulo;
      const atual = new AbortController();
      controlador = atual;
      opcoes.aoMudarRascunho?.(texto); // preserva o pedido antes de qualquer 401
      definirEnviando(true);
      aviso.replaceChildren();
      if (conversaAtual === null) {
        const criada = await opcoes.criarConversa().catch(() => null);
        if (cancelado || g !== geracao)
          return;
        if (!criada?.ok) {
          definirEnviando(false);
          restaurarTexto(texto);
          informar(mensagemDoErro(criada && !criada.ok ? criada.falha : "generica"), true);
          return;
        }
        conversaAtual = criada.conversa.id;
        definirTitulo(criada.conversa.titulo);
        renomear.disabled = false;
        opcoes.aoMudarConversa?.(conversaAtual);
        atualizarHistorico();
      }
      if (atual.signal.aborted) {
        definirEnviando(false);
        restaurarTexto(texto);
        informar(VOZ.conversaInterrompida);
        return;
      }
      const id = conversaAtual;
      const enviada = mensagem("user", texto, new Date().toISOString());
      const resposta = mensagem("assistant", "", new Date().toISOString());
      let acumulado = "";
      let finalizado = false;
      let restaurado = false;
      const renderizar = (): void => { resposta.corpo.replaceChildren(markdown(acumulado)); rolar(); };
      const selosDoTurno: HTMLElement[] = [];
      const aoEvento = (evento: EventoConversa): void => {
        if (cancelado || g !== geracao || atual.signal.aborted)
          return;
        switch (evento.tipo) {
          case "comando":
          case "comando_invalido":
          case "limite":
            finalizado = true;
            enviada.bloco.remove();
            resposta.bloco.remove();
            if (evento.tipo === "comando") {
              mostrarMensagemSalva(evento.mensagem, id);
              if (revisao === revisaoRascunho) opcoes.aoMudarRascunho?.("");
              opcoes.aoMudarProposta?.();
              atualizarHistorico();
            } else {
              restaurarTexto(texto);
              informar(evento.mensagem, true);
            }
            break;
          case "historico_compactado": {
            const selo = document.createElement("span");
            selo.className = "ws-chat-selo ws-chat-selo-ok";
            selo.textContent = VOZ.conversaCompactada(evento.mensagensCobertas);
            selo.title = VOZ.conversaCompactadaDica; selosDoTurno.push(selo);
            break;
          }
          case "texto":
            acumulado += evento.delta;
            resposta.corpo.textContent = acumulado;
            rolar();
            break;
          case "recomecar":
            acumulado = "";
            resposta.corpo.textContent = "";
            break;
          case "ferramenta":
            indicador.classList.toggle("karu-oculto", evento.fase !== "chamada");
            break;
          case "proposta":
            opcoes.aoMudarProposta?.();
            break;
          case "titulo":
            if (revisaoAntesDoEnvio === revisaoTitulo) definirTitulo(evento.titulo);
            atualizarHistorico();
            break;
          case "fim":
            finalizado = true;
            indicador.classList.add("karu-oculto");
            renderizar();
            if (revisao === revisaoRascunho)
              opcoes.aoMudarRascunho?.("");
            atualizarHistorico();
            break;
          case "erro":
            finalizado = true;
            indicador.classList.add("karu-oculto");
            if (acumulado)
              renderizar();
            else
              resposta.bloco.remove();
            if (!acumulado || evento.falha === "sessao") {
              restaurarTexto(texto);
              restaurado = true;
            }
            else if (revisao === revisaoRascunho)
              opcoes.aoMudarRascunho?.("");
            informar(evento.falha === "custo" ? VOZ.conversaCusto : evento.falha === "sessao" ? VOZ.conversaSessaoExpirada : mensagemDoErro(evento.falha), true);
            break;
        }
      };
      try {
        await opcoes.enviarMensagem(id, texto, aoEvento, atual.signal);
      }
      catch {
        if (!cancelado && g === geracao && !atual.signal.aborted)
          informar(mensagemDoErro("semResposta"), true);
      }
      finally {
        if (!cancelado && g === geracao) {
          indicador.classList.add("karu-oculto");
          definirEnviando(false);
          if (selosDoTurno.length) {
            const selos = document.createElement("div"); selos.className = "ws-chat-selos";
            selos.append(...selosDoTurno); resposta.bloco.append(selos);
          }
          if (!finalizado) {
            if (acumulado)
              renderizar();
            else
              resposta.bloco.remove();
            if (atual.signal.aborted) {
              informar(VOZ.conversaInterrompida);
              if (revisao === revisaoRascunho && acumulado)
                opcoes.aoMudarRascunho?.("");
            }
            else
              informar(mensagemDoErro("semResposta"), true);
            if (!acumulado && !restaurado)
              restaurarTexto(texto);
          }
        }
      }
    }
    async function abrirConversa(id: string | null, pendente?: string): Promise<void> {
      const g = ++geracao;
      cabecalho.querySelector("form")?.remove();
      renomear.hidden = false;
      renomear.disabled = true;
      controlador?.abort();
      definirEnviando(false);
      conversaAtual = id;
      opcoes.aoMudarConversa?.(id);
      historicoLocal?.atualizarSelecao();
      aviso.replaceChildren();
      indicador.classList.add("karu-oculto");
      if (id === null) {
        definirTitulo(null);
        mensagens.replaceChildren();
        mensagem("assistant", VOZ.conversaSemMensagens);
        barra.definirDisponivel(true);
      }
      else {
        barra.definirDisponivel(false);
        mensagens.replaceChildren(criarBlocoCarregando(VOZ.conversaCarregando, { esqueleto: true }));
        const res = await opcoes.carregarConversa(id).catch(() => null);
        if (cancelado || g !== geracao)
          return;
        if (!res?.ok || res.conversa.id !== id) {
          const falha = res && !res.ok ? res.falha : "generica";
          mensagens.replaceChildren(criarCartaoErro({ titulo: VOZ.erroConversa[falha].titulo, texto: VOZ.erroConversa[falha].descricao, aoVoltar: () => { void abrirConversa(id); } }));
          return;
        }
        definirTitulo(res.conversa.titulo);
        renomear.disabled = false;
        mensagens.replaceChildren();
        if (res.conversa.mensagens.length === 0)
          mensagem("assistant", VOZ.conversaSemMensagens);
        for (const m of res.conversa.mensagens)
          mostrarMensagemSalva(m, id);
        barra.definirDisponivel(true);
      }
      const injetada = opcoes.obterNotaInjetada?.();
      if (injetada?.id === id) {
        const campo = barraEl.querySelector("textarea");
        if (campo) { campo.placeholder = VOZ.notaChatPlaceholder(injetada.titulo); campo.focus(); }
        opcoes.aoConsumirNotaInjetada?.();
      }
      if (pendente) {
        barra.definirRascunho("");
        void enviarMensagem(pendente);
      }
    }
    if (opcoes.historicoNaTela !== false) {
      const alvo = document.createElement("aside");
      alvo.className = "karu-conversa-lista";
      pagina.prepend(alvo);
      historicoLocal = montarHistoricoConversas(alvo, {
        listar: opcoes.listarConversas, criar: opcoes.criarConversa, arquivar: opcoes.arquivarConversa,
        restaurar: opcoes.restaurarConversa, renomear: opcoes.renomearConversa, aoRenomear: refletirRenomeacao,
        obterAtiva: () => conversaAtual, aoSelecionar: id => { void abrirConversa(id); }, aoArquivarAtiva: () => { void abrirConversa(null); },
      });
    }
    const pendente = (opcoes.obterMensagemInicial?.() ?? opcoes.mensagemInicial)?.trim();
    if (pendente) {
      opcoes.aoMudarRascunho?.(pendente);
      opcoes.aoConsumirMensagemInicial?.();
    }
    barra.definirDisponivel(false);
    const geracaoInicial = geracao;
    void (historicoLocal?.carregar() ?? opcoes.listarConversas()).then(res => {
      if (cancelado || geracao !== geracaoInicial)
        return;
      if (!res.ok) {
        informar(mensagemDoErro(res.falha), true);
        return;
      }
      const selecionada = res.conversas.find(c => c.id === conversaAtual);
      void abrirConversa(selecionada?.id ?? res.conversas[0]?.id ?? null, pendente);
    }).catch(() => { if (!cancelado)
      informar(mensagemDoErro("generica"), true); });
    return () => {
      cancelado = true;
      geracao++;
      controlador?.abort();
      pararObservacao?.();
      historicoLocal?.destruir();
      barra.destruir();
      raiz.classList.remove("karu-leitura--conversa");
    };
  };
}
