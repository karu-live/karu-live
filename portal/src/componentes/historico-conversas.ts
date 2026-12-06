/** Histórico local à pessoa logada; apresentação sem transporte HTTP próprio. */
import type { ResultadoConversa, ResultadoConversas, ConversaResumoApi } from "../telas/conversa";
import { VOZ } from "../voz";
import { montarRenomearConversa } from "./renomear-conversa";
export interface OpcoesHistoricoConversas {
  readonly listar: (arquivadas: boolean, termo: string) => Promise<ResultadoConversas>;
  readonly restaurar: (id: string) => Promise<{ readonly ok: boolean }>;
  readonly renomear: (id: string, titulo: string) => Promise<string | null>;
  readonly aoRenomear?: (id: string, titulo: string) => void;
  readonly criar: () => Promise<ResultadoConversa>;
  readonly arquivar: (id: string) => Promise<{
    readonly ok: boolean;
  }>;
  readonly obterAtiva: () => string | null;
  readonly aoSelecionar: (id: string) => void;
  readonly aoArquivarAtiva: () => void;
  readonly botao?: HTMLButtonElement;
  readonly popup?: boolean;
}
export function montarHistoricoConversas(container: HTMLElement, opcoes: OpcoesHistoricoConversas) {
  let encerrado = false;
  let criando = false;
  let geracao = 0;
  let arquivadas = false;
  let timerBusca: ReturnType<typeof setTimeout> | undefined;
  let conversas: readonly ConversaResumoApi[] = [];
  const raiz = document.createElement("section");
  raiz.id = "karu-historico-conversas";
  raiz.className = "karu-historico-conversas" + (opcoes.popup ? " karu-historico-conversas--popup" : "");
  raiz.hidden = opcoes.popup === true;
  raiz.setAttribute("aria-label", VOZ.conversaListaRotulo);
  const cabecalho = document.createElement("div");
  cabecalho.className = "karu-historico-cabecalho";
  const titulo = document.createElement("strong");
  titulo.textContent = VOZ.conversaMenu;
  const fecharBotao = document.createElement("button");
  fecharBotao.type = "button";
  fecharBotao.textContent = "×";
  fecharBotao.setAttribute("aria-label", VOZ.conversaFecharHistorico);
  fecharBotao.hidden = !opcoes.popup;
  cabecalho.append(titulo, fecharBotao);
  const busca = document.createElement("input");
  busca.type = "search";
  busca.maxLength = 200;
  busca.className = "karu-historico-busca";
  busca.placeholder = VOZ.conversaBuscar;
  busca.setAttribute("aria-label", VOZ.conversaBuscar);
  const aviso = document.createElement("p");
  aviso.className = "karu-historico-aviso";
  aviso.hidden = true;
  aviso.setAttribute("role", "alert");
  const lista = document.createElement("ul");
  lista.className = "karu-conversa-lista-itens";
  const novaBotao = document.createElement("button");
  novaBotao.type = "button";
  novaBotao.className = "karu-conversa-nova";
  novaBotao.textContent = VOZ.conversaNova;
  const filtro = document.createElement("div");
  filtro.className = "karu-historico-filtro";
  const ativas = document.createElement("button");
  ativas.type = "button";
  ativas.textContent = VOZ.conversaAtivas;
  ativas.setAttribute("aria-pressed", "true");
  const arquivo = document.createElement("button");
  arquivo.type = "button";
  arquivo.textContent = VOZ.conversaArquivadas;
  arquivo.setAttribute("aria-pressed", "false");
  filtro.append(ativas, arquivo);
  raiz.append(cabecalho, filtro, busca, aviso, lista, novaBotao);
  container.append(raiz);
  opcoes.botao?.setAttribute("aria-controls", raiz.id);
  opcoes.botao?.setAttribute("aria-expanded", "false");
  const informar = (): void => { aviso.textContent = VOZ.erroConversa.generica.descricao; aviso.hidden = false; };
  const fechar = (): void => { if (opcoes.popup) {
    raiz.hidden = true;
    opcoes.botao?.setAttribute("aria-expanded", "false");
  } };
  const atualizarSelecao = (): void => {
    for (const item of lista.querySelectorAll<HTMLElement>("[data-id]")) {
      const atual = item.dataset["id"] === opcoes.obterAtiva();
      if (atual)
        item.setAttribute("aria-current", "true");
      else
        item.removeAttribute("aria-current");
      item.querySelector(".karu-conversa-item-abrir")?.setAttribute("aria-current", String(atual));
    }
  };
  const desenhar = (): void => {
    lista.replaceChildren();
    for (const conversa of conversas) {
      const item = document.createElement("li");
      item.className = "karu-conversa-item";
      item.dataset["id"] = conversa.id;
      const abrir = document.createElement("button");
      abrir.type = "button";
      abrir.className = "karu-conversa-item-abrir";
      const nome = document.createElement("span");
      nome.className = "karu-conversa-item-titulo";
      nome.textContent = conversa.titulo ?? VOZ.conversaSemTitulo;
      const data = document.createElement("time");
      data.dateTime = conversa.atualizada;
      const instante = new Date(conversa.atualizada);
      data.textContent = Number.isNaN(instante.getTime()) ? "" : instante.toLocaleDateString("pt-BR");
      abrir.append(nome, data);
      if (arquivadas) {
        abrir.disabled = true;
        const restaurar = document.createElement("button");
        restaurar.type = "button";
        restaurar.textContent = VOZ.conversaRestaurar;
        restaurar.addEventListener("click", async () => {
          restaurar.disabled = true;
          const resultado = await opcoes.restaurar(conversa.id).catch(() => null);
          if (encerrado) return;
          if (resultado?.ok) {
            await carregar();
            if (!encerrado && !raiz.hidden && arquivadas) arquivo.focus();
          } else {
            informar();
            restaurar.disabled = false;
          }
        });
        item.append(abrir, restaurar);
        lista.append(item);
        continue;
      }
      abrir.addEventListener("click", () => { fechar(); opcoes.aoSelecionar(conversa.id); });
      const renomear = document.createElement("button");
      renomear.type = "button";
      renomear.textContent = VOZ.conversaRenomear;
      renomear.addEventListener("click", () => {
        montarRenomearConversa(item, renomear, conversa.titulo, async novo => {
          const titulo = await opcoes.renomear(conversa.id, novo);
          if (titulo === null) return false;
          if (!encerrado) {
            opcoes.aoRenomear?.(conversa.id, titulo);
            nome.textContent = titulo;
            void carregar();
          }
          return true;
        });
      });
      const arquivar = document.createElement("button");
      arquivar.type = "button";
      arquivar.className = "karu-conversa-item-arquivar";
      arquivar.textContent = VOZ.conversaArquivarConfirmar;
      arquivar.setAttribute("aria-label", VOZ.conversaArquivar);
      arquivar.addEventListener("click", () => {
        if (item.querySelector(".karu-conversa-confirmar"))
          return;
        const confirmar = document.createElement("div");
        confirmar.className = "karu-conversa-confirmar";
        const texto = document.createElement("span");
        texto.textContent = VOZ.conversaArquivarTitulo;
        const sim = document.createElement("button");
        sim.type = "button";
        sim.className = "karu-conversa-arquivar-confirmar";
        sim.textContent = VOZ.conversaArquivarConfirmar;
        const nao = document.createElement("button");
        nao.type = "button";
        nao.className = "karu-conversa-arquivar-cancelar";
        nao.textContent = VOZ.conversaArquivarCancelar;
        nao.addEventListener("click", () => confirmar.remove());
        sim.addEventListener("click", () => {
          sim.disabled = true;
          nao.disabled = true;
          void opcoes.arquivar(conversa.id).then(res => {
            if (encerrado)
              return;
            if (!res.ok) {
              informar();
              sim.disabled = false;
              nao.disabled = false;
              return;
            }
            conversas = conversas.filter(c => c.id !== conversa.id);
            if (opcoes.obterAtiva() === conversa.id)
              opcoes.aoArquivarAtiva();
            desenhar();
            void carregar();
          }).catch(() => { if (!encerrado) {
            informar();
            sim.disabled = false;
            nao.disabled = false;
          } });
        });
        confirmar.append(texto, sim, nao);
        item.append(confirmar);
      });
      item.append(abrir, renomear, arquivar);
      lista.append(item);
    }
    if (lista.children.length === 0) {
      const vazio = document.createElement("li");
      vazio.className = "karu-conversa-lista-vazia";
      vazio.textContent = busca.value.trim()
        ? VOZ.conversaBuscaVazia
        : arquivadas ? VOZ.conversaArquivadasVazio : VOZ.conversaHistoricoVazio;
      lista.append(vazio);
    }
    atualizarSelecao();
  };
  const carregar = async (): Promise<ResultadoConversas> => {
    clearTimeout(timerBusca);
    const atual = ++geracao;
    const resultado = await opcoes.listar(arquivadas, busca.value.trim()).catch(() => ({ ok: false as const, falha: "generica" as const }));
    if (encerrado || atual !== geracao)
      return resultado;
    if (!resultado.ok)
      informar();
    else {
      conversas = resultado.conversas;
      aviso.hidden = true;
      desenhar();
    }
    return resultado;
  };
  const abrir = (): void => { raiz.hidden = false; opcoes.botao?.setAttribute("aria-expanded", "true"); void carregar(); busca.focus(); };
  const nova = async (): Promise<void> => {
    if (criando || encerrado)
      return;
    criando = true;
    geracao++;
    novaBotao.disabled = true;
    try {
      const resultado = await opcoes.criar();
      if (encerrado)
        return;
      if (!resultado.ok) {
        raiz.hidden = false;
        opcoes.botao?.setAttribute("aria-expanded", "true");
        informar();
        return;
      }
      if (!arquivadas && !busca.value.trim()) {
        conversas = [resultado.conversa, ...conversas.filter(c => c.id !== resultado.conversa.id)];
        desenhar();
      }
      fechar();
      opcoes.aoSelecionar(resultado.conversa.id);
    }
    catch {
      if (!encerrado) {
        raiz.hidden = false;
        opcoes.botao?.setAttribute("aria-expanded", "true");
        informar();
      }
    }
    finally {
      criando = false;
      novaBotao.disabled = false;
    }
  };
  novaBotao.addEventListener("click", () => { void nova(); });
  const mudarFiltro = (valor: boolean): void => {
    if (arquivadas === valor) return;
    arquivadas = valor;
    ativas.setAttribute("aria-pressed", String(!valor));
    arquivo.setAttribute("aria-pressed", String(valor));
    conversas = [];
    lista.replaceChildren();
    void carregar();
  };
  ativas.addEventListener("click", () => mudarFiltro(false));
  arquivo.addEventListener("click", () => mudarFiltro(true));
  busca.addEventListener("input", () => {
    geracao++;
    clearTimeout(timerBusca);
    timerBusca = setTimeout(() => { void carregar(); }, 200);
  });
  fecharBotao.addEventListener("click", () => { fechar(); opcoes.botao?.focus(); });
  const aoTeclar = (e: KeyboardEvent): void => { if (e.key === "Escape" && opcoes.popup && !raiz.hidden) {
    fechar();
    opcoes.botao?.focus();
  } };
  const aoClicar = (e: Event): void => {
    const caminho = e.composedPath();
    if (opcoes.popup && !raiz.hidden && !caminho.includes(raiz) &&
        (!opcoes.botao || !caminho.includes(opcoes.botao))) fechar();
  };
  container.ownerDocument.addEventListener("keydown", aoTeclar);
  container.ownerDocument.addEventListener("click", aoClicar);
  return {
    carregar, atualizarSelecao, nova, abrir, fechar,
    alternar: () => { if (raiz.hidden)
      abrir();
    else
      fechar(); },
    atualizar: () => { if (!raiz.hidden)
      void carregar(); },
    destruir: () => { clearTimeout(timerBusca); encerrado = true; geracao++; container.ownerDocument.removeEventListener("keydown", aoTeclar); container.ownerDocument.removeEventListener("click", aoClicar); raiz.remove(); },
  };
}
