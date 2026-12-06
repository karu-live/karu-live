/**
 * Abas plugáveis iniciais do painel de apoio (UX-5 / PK-V2-BOTAO-AJUDA):
 * 1) Ajuda rápida (o que cada tela e botão faz, na voz de Karu);
 * 2) Atalhos de teclado reais do Portal;
 * 3) Últimos documentos abertos (só em memória da sessão, até 10, nunca no cofre);
 * 4) Tarefa rápida (pronta no molde do `org-quick-add-form` da v1 com data natural em português;
 *    desabilitada com "Em breve" quando a rota de adição de tarefa ainda não está ligada).
 */

import type { DescricaoAmbiente } from "../nucleo/estado";
import { VOZ } from "../voz";
import type { AbaPainelApoio } from "./painel-apoio";

export interface DocumentoRecente {
  readonly caminho: string;
  readonly titulo: string;
}

export interface HistoricoDocumentosRecentes {
  registrar(doc: DocumentoRecente): void;
  listar(): readonly DocumentoRecente[];
  limpar(): void;
}

/** Mantém os últimos documentos abertos apenas na memória da sessão (sem tocar no cofre). */
export function criarHistoricoDocumentosRecentes(limite = 10): HistoricoDocumentosRecentes {
  let itens: DocumentoRecente[] = [];
  return {
    registrar(doc: DocumentoRecente): void {
      const caminho = doc.caminho.trim();
      if (caminho === "") return;
      const titulo = doc.titulo.trim() || caminho;
      itens = [{ caminho, titulo }, ...itens.filter((item) => item.caminho !== caminho)].slice(
        0,
        Math.max(1, limite),
      );
    },
    listar(): readonly DocumentoRecente[] {
      return itens;
    },
    limpar(): void {
      itens = [];
    },
  };
}

export interface DestinoTarefa {
  readonly tag: string;
  readonly titulo: string;
}

export interface PedidoTarefaRapida {
  readonly texto: string;
  readonly ambiente: string;
}

export interface ItemTarefaGravada {
  readonly caminho: string;
  readonly recibo: string;
  readonly texto: string;
}

export type ResultadoTarefaRapida =
  | { readonly ok: true; readonly caminho?: string; readonly itens?: readonly ItemTarefaGravada[] }
  | { readonly ok: false; readonly erro?: string };

export interface OpcoesAbasApoio {
  readonly obterRecentes: () => readonly DocumentoRecente[];
  readonly aoAbrirNota: (caminho: string) => void;
  readonly obterAmbientes?: () => readonly DescricaoAmbiente[];
  readonly obterAmbientePadrao?: () => string;
  /** Quando presente, não há seletor de perfil: o destino é o perfil já escolhido na tela. */
  readonly obterAmbienteSelecionado?: () => string;
  readonly obterDestinosTarefa?: () => Promise<readonly DestinoTarefa[]>;
  readonly aoAdicionarTarefa?: (pedido: PedidoTarefaRapida) => Promise<ResultadoTarefaRapida>;
}

/** Cria as quatro abas iniciais plugáveis do painel de apoio. */
export function criarAbasApoioPadrao(opcoes: OpcoesAbasApoio): readonly AbaPainelApoio[] {
  const abaAjuda: AbaPainelApoio = {
    id: "ajuda",
    rotulo: VOZ.apoioAbaAjuda,
    titulo: VOZ.apoioAbaAjudaTitulo,
    montar(corpo) {
      const lista = document.createElement("ul");
      lista.className = "karu-painel-apoio-ajuda";
      for (const secao of VOZ.apoioAjudaSecoes) {
        const li = document.createElement("li");
        li.className = "karu-painel-apoio-ajuda-item";
        const titulo = document.createElement("strong");
        titulo.className = "karu-painel-apoio-ajuda-titulo";
        titulo.textContent = secao.titulo;
        const texto = document.createElement("span");
        texto.className = "karu-painel-apoio-ajuda-texto";
        texto.textContent = secao.texto;
        li.append(titulo, texto);
        lista.append(li);
      }
      corpo.append(lista);
    },
  };

  const abaAtalhos: AbaPainelApoio = {
    id: "atalhos",
    rotulo: VOZ.apoioAbaAtalhos,
    titulo: VOZ.apoioAbaAtalhosTitulo,
    montar(corpo) {
      const lista = document.createElement("dl");
      lista.className = "karu-painel-apoio-atalhos";
      for (const item of VOZ.apoioAtalhos) {
        const linha = document.createElement("div");
        linha.className = "karu-painel-apoio-atalho";
        const dt = document.createElement("dt");
        const kbd = document.createElement("kbd");
        kbd.className = "karu-painel-apoio-tecla";
        kbd.textContent = item.teclas;
        dt.append(kbd);
        const dd = document.createElement("dd");
        dd.textContent = item.descricao;
        linha.append(dt, dd);
        lista.append(linha);
      }
      corpo.append(lista);
    },
  };

  const abaRecentes: AbaPainelApoio = {
    id: "recentes",
    rotulo: VOZ.apoioAbaRecentes,
    titulo: VOZ.apoioAbaRecentesTitulo,
    montar(corpo) {
      const recentes = opcoes.obterRecentes();
      if (recentes.length === 0) {
        const vazio = document.createElement("p");
        vazio.className = "karu-painel-apoio-vazio";
        vazio.textContent = VOZ.apoioRecentesVazio;
        corpo.append(vazio);
        return;
      }
      const lista = document.createElement("ul");
      lista.className = "karu-painel-apoio-recentes";
      for (const doc of recentes) {
        const li = document.createElement("li");
        const botao = document.createElement("button");
        botao.type = "button";
        botao.className = "karu-painel-apoio-recente";
        botao.dataset["caminho"] = doc.caminho;

        const titulo = document.createElement("span");
        titulo.className = "karu-painel-apoio-recente-titulo";
        titulo.textContent = doc.titulo;

        const caminho = document.createElement("span");
        caminho.className = "karu-painel-apoio-recente-caminho";
        caminho.textContent = doc.caminho;

        botao.append(titulo, caminho);
        botao.addEventListener("click", () => {
          opcoes.aoAbrirNota(doc.caminho);
        });
        li.append(botao);
        lista.append(li);
      }
      corpo.append(lista);
    },
  };

  const tarefaDisponivel = opcoes.aoAdicionarTarefa !== undefined;
  const abaTarefaRapida: AbaPainelApoio = {
    id: "tarefa-rapida",
    rotulo: VOZ.apoioAbaTarefaRapida,
    titulo: VOZ.apoioAbaTarefaRapidaTitulo,
    desabilitada: !tarefaDisponivel,
    selo: tarefaDisponivel ? undefined : VOZ.emBreveSelo,
    dica: tarefaDisponivel ? undefined : VOZ.apoioTarefaRapidaEmBreve,
    montar(corpo) {
      if (!opcoes.aoAdicionarTarefa) {
        const aviso = document.createElement("p");
        aviso.className = "karu-painel-apoio-vazio";
        aviso.textContent = VOZ.apoioTarefaRapidaEmBreve;
        corpo.append(aviso);
        return;
      }

      return montarFormularioTarefaRapida(corpo, opcoes, opcoes.aoAdicionarTarefa);
    },
  };

  return [abaAjuda, abaAtalhos, abaRecentes, abaTarefaRapida];
}

/** Sugere as tags (`@casa`, `@rafa`...) enquanto a pessoa digita, com as setas e Enter ou Tab. */
function anexarSugestoesDeTag(
  campo: HTMLInputElement,
  form: HTMLFormElement,
  obter: () => Promise<readonly DestinoTarefa[]>,
): void {
  const semAcento = (t: string): string => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  let destinos: Promise<readonly DestinoTarefa[]> | undefined;
  const lista = document.createElement("ul");
  lista.className = "karu-painel-apoio-tarefa-sugestoes";
  lista.setAttribute("role", "listbox");
  lista.hidden = true;
  form.append(lista);
  let achados: readonly DestinoTarefa[] = [];
  let ativo = 0;
  let inicio = 0;

  const fechar = (): void => {
    lista.hidden = true;
    achados = [];
  };
  const desenhar = (): void => {
    lista.replaceChildren(
      ...achados.map((d, i) => {
        const item = document.createElement("li");
        item.className = "karu-painel-apoio-tarefa-sugestao";
        item.setAttribute("role", "option");
        item.setAttribute("aria-selected", String(i === ativo));
        const tag = document.createElement("strong");
        tag.textContent = `@${d.tag}`;
        const titulo = document.createElement("span");
        titulo.textContent = d.titulo;
        item.append(tag, titulo);
        item.addEventListener("mousedown", (ev) => {
          ev.preventDefault();
          escolher(i);
        });
        return item;
      }),
    );
    lista.hidden = achados.length === 0;
  };
  const escolher = (i: number): void => {
    const d = achados[i];
    if (!d) return;
    const fim = campo.selectionStart ?? campo.value.length;
    const depois = campo.value.slice(fim);
    campo.value = `${campo.value.slice(0, inicio)}@${d.tag} ${depois.trimStart()}`;
    const cursor = inicio + d.tag.length + 2;
    campo.setSelectionRange(cursor, cursor);
    fechar();
    campo.focus();
  };

  campo.addEventListener("input", () => {
    const cursor = campo.selectionStart ?? campo.value.length;
    const trecho = /(?:^|\s)@([\w-]*)$/.exec(campo.value.slice(0, cursor));
    if (!trecho) return fechar();
    const prefixo = semAcento(trecho[1] ?? "");
    inicio = cursor - prefixo.length - 1;
    destinos ??= obter().catch(() => []);
    void destinos.then((todos) => {
      if (campo.selectionStart !== cursor || campo.value.slice(inicio, cursor) !== `@${trecho[1]}`) return;
      achados = todos.filter((d) => semAcento(d.tag).startsWith(prefixo)).slice(0, 6);
      ativo = 0;
      desenhar();
    });
  });
  campo.addEventListener("keydown", (ev) => {
    if (lista.hidden) return;
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      ev.preventDefault();
      ativo = (ativo + (ev.key === "ArrowDown" ? 1 : achados.length - 1)) % achados.length;
      desenhar();
    } else if (ev.key === "Enter" || ev.key === "Tab") {
      ev.preventDefault();
      escolher(ativo);
    } else if (ev.key === "Escape") {
      ev.preventDefault();
      ev.stopPropagation();
      fechar();
    }
  });
  campo.addEventListener("blur", fechar);
}

export interface OpcoesFormularioTarefaRapida {
  readonly obterAmbientes?: () => readonly { readonly id: string; readonly rotulo: string }[];
  readonly obterAmbientePadrao?: () => string;
  /** Quando presente, não há seletor de perfil: o destino é o perfil já escolhido na tela. */
  readonly obterAmbienteSelecionado?: () => string;
  readonly obterDestinosTarefa?: () => Promise<readonly DestinoTarefa[]>;
  /** Chamado depois que a tarefa foi gravada (a tela A Fazer recarrega a lista). */
  readonly aposGravar?: () => void;
}

/** Formulário da tarefa rápida, usado no painel `?` e no topo da tela A Fazer. Devolve a limpeza. */
export function montarFormularioTarefaRapida(
  corpo: HTMLElement,
  opcoes: OpcoesFormularioTarefaRapida,
  enviarTarefa: (pedido: PedidoTarefaRapida) => Promise<ResultadoTarefaRapida>,
): () => void {
  const form = document.createElement("form");
  form.className = "karu-painel-apoio-tarefa-form";
  form.autocomplete = "off";

  const campo = document.createElement("input");
  campo.type = "text";
  campo.className = "karu-painel-apoio-tarefa-campo";
  campo.placeholder = VOZ.apoioTarefaRapidaPlaceholder;
  campo.setAttribute("aria-label", VOZ.apoioAbaTarefaRapidaTitulo);
  campo.required = true;
  campo.maxLength = 1000;

  const seletor = document.createElement("select");
  seletor.className = "karu-seletor";
  seletor.setAttribute("aria-label", VOZ.apoioTarefaRapidaDestino);
  const ambientes = opcoes.obterAmbientes?.() ?? [
    { id: "compartilhado", rotulo: "Compartilhado" },
  ];
  const padrao = opcoes.obterAmbientePadrao?.() ?? ambientes[0]?.id ?? "compartilhado";
  const auto = document.createElement("option");
  auto.value = "auto";
  auto.textContent = VOZ.apoioTarefaRapidaAuto;
  auto.selected = true;
  seletor.append(auto);
  for (const amb of ambientes) {
    const opt = document.createElement("option");
    opt.value = amb.id;
    opt.textContent = amb.rotulo;
    seletor.append(opt);
  }

  const botao = document.createElement("button");
  botao.type = "submit";
  botao.className = "karu-botao karu-botao--ambar";
  botao.textContent = VOZ.apoioTarefaRapidaEnviar;

  const status = document.createElement("p");
  status.className = "karu-painel-apoio-tarefa-status";
  status.setAttribute("role", "status");
  status.hidden = true;

  let cancelado = false;
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const bruto = campo.value.trim();
    if (cancelado || botao.disabled || bruto === "") return;
    botao.disabled = true;
    campo.disabled = true;
    seletor.disabled = true;
    botao.textContent = VOZ.apoioTarefaRapidaSalvando;
    status.hidden = true;
    status.classList.remove("karu-painel-apoio-tarefa-status--erro");

    void enviarTarefa({
      texto: bruto,
      ambiente: opcoes.obterAmbienteSelecionado
        ? opcoes.obterAmbienteSelecionado()
        : seletor.value === "auto" ? padrao : seletor.value,
    })
      .then((res) => {
        if (cancelado) return;
        if (res.ok) {
          campo.value = "";
          opcoes.aposGravar?.();
          status.textContent =
            res.itens && res.itens.length > 1
              ? VOZ.apoioTarefaRapidaSalvas(res.itens)
              : res.caminho
                ? VOZ.apoioTarefaRapidaSalvaEm(res.caminho)
                : VOZ.apoioTarefaRapidaSalva;
          status.hidden = false;
        } else {
          status.textContent = res.erro || VOZ.apoioTarefaRapidaErro;
          status.classList.add("karu-painel-apoio-tarefa-status--erro");
          status.hidden = false;
        }
      })
      .catch(() => {
        if (cancelado) return;
        status.textContent = VOZ.apoioTarefaRapidaErro;
        status.classList.add("karu-painel-apoio-tarefa-status--erro");
        status.hidden = false;
      })
      .finally(() => {
        if (cancelado) return;
        botao.disabled = false;
        campo.disabled = false;
        seletor.disabled = false;
        campo.focus();
        botao.textContent = VOZ.apoioTarefaRapidaEnviar;
      });
  });

  if (opcoes.obterAmbienteSelecionado) form.append(campo, botao);
  else form.append(campo, seletor, botao);
  if (opcoes.obterDestinosTarefa) anexarSugestoesDeTag(campo, form, opcoes.obterDestinosTarefa);
  corpo.append(form, status);

  return () => {
    cancelado = true;
  };
}
