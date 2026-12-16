/** Editor Markdown com a barra da v1 e controle de versão obrigatório da v2. */
import { tipoParaArquivar, VOZ } from "../voz";
import { criarAviso } from "./acesso";
import { anexarAutocompleteWikilink, type ObterNotasWikilink } from "./autocomplete-wikilink";

export type FalhaEscrita = "limite" | "demorou" | "semResposta" | "generica" | "repetida" | "grande" | "mudou";
export interface ConflitoNota { readonly conteudoAtual: string; readonly versaoAtual: string; }
export type ResultadoSalvarNota =
  | { readonly ok: true; readonly versao?: string }
  | { readonly ok: false; readonly conflito: ConflitoNota }
  | { readonly ok: false; readonly falha: FalhaEscrita };

export interface OpcoesEditorNota {
  readonly conteudo: string;
  readonly conteudoOriginal?: string;
  readonly versao: string;
  readonly titulo?: string;
  readonly caminho?: string;
  readonly conflitoInicial?: ConflitoNota;
  readonly obterNotasWikilink?: ObterNotasWikilink;
  readonly aoSalvar: (conteudo: string, versao: string) => Promise<ResultadoSalvarNota>;
  readonly aoArquivar?: (versao: string) => void;
  readonly aoCancelar: () => void;
  readonly aoMudarRascunho?: (conteudo: string, versao: string) => void;
  readonly aoVerVersaoNova?: (conteudo: string, versao: string) => void;
}

function criarBotao(rotulo: string, classe: string, aoClicar: () => void): HTMLButtonElement {
  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = `karu-botao ${classe}`;
  botao.textContent = rotulo;
  botao.addEventListener("click", aoClicar);
  return botao;
}

export function montarEditorNota(container: HTMLElement, opcoes: OpcoesEditorNota): () => void {
  const editor = document.createElement("section");
  editor.className = "karu-editor";
  editor.dataset["tela"] = "nota-editor";
  editor.setAttribute("aria-label", VOZ.editarTitulo);
  const cabecalho = document.createElement("div");
  cabecalho.className = "karu-editor-cabecalho";
  const info = document.createElement("div");
  info.className = "karu-editor-info";
  const selo = document.createElement("span");
  selo.className = "karu-editor-selo";
  selo.textContent = VOZ.editarSelo;
  const titulo = document.createElement("h1");
  titulo.className = "karu-editor-titulo";
  titulo.textContent = opcoes.titulo ?? VOZ.editarTitulo;
  info.append(selo, titulo);
  if (opcoes.caminho) {
    const caminho = document.createElement("span");
    caminho.className = "karu-editor-caminho";
    caminho.textContent = `(${opcoes.caminho})`;
    info.append(caminho);
  }
  const ajuda = document.createElement("span");
  ajuda.id = "karu-editor-ajuda";
  ajuda.className = "karu-visualmente-oculto";
  ajuda.textContent = VOZ.editarAjuda;
  const status = document.createElement("span");
  status.className = "karu-editor-status";
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  status.setAttribute("aria-atomic", "true");
  const definirStatus = (texto: string): void => { if (status.textContent !== texto) status.textContent = texto; };

  const area = document.createElement("textarea");
  area.className = "karu-editor-area";
  area.spellcheck = false;
  area.value = opcoes.conteudo;
  area.setAttribute("aria-label", VOZ.editarTitulo);
  area.setAttribute("aria-describedby", ajuda.id);
  let versao = opcoes.versao;
  let original = (opcoes.conteudoOriginal ?? opcoes.conteudo).replace(/\r\n?/g, "\n");
  let encerrado = false;
  let ocupado = false;
  let emConflito = false;

  const salvar = criarBotao(VOZ.editarSalvar, "karu-botao--ambar karu-editor-salvar", () => enviar());
  salvar.title = VOZ.editarSalvarDica;
  const iconeSalvar = document.createElement("span");
  iconeSalvar.setAttribute("aria-hidden", "true");
  iconeSalvar.textContent = "💾";
  const atalho = document.createElement("kbd");
  atalho.textContent = "Ctrl+S";
  atalho.setAttribute("aria-hidden", "true");
  salvar.prepend(iconeSalvar);
  salvar.append(atalho);
  salvar.setAttribute("aria-label", VOZ.editarSalvar);
  const cancelar = criarBotao(VOZ.editarCancelar, "karu-editor-cancelar", () => {
    if (!ocupado) opcoes.aoCancelar();
  });
  const acoes = document.createElement("div");
  acoes.className = "karu-editor-acoes";
  const arquivar = opcoes.aoArquivar ? criarBotao(VOZ.editarArquivar, "karu-editor-arquivar", () => {
    if (!ocupado && !encerrado) opcoes.aoArquivar?.(versao);
  }) : undefined;
  if (arquivar) arquivar.title = VOZ.notaArquivar(tipoParaArquivar(opcoes.caminho ?? ""));
  acoes.append(status, salvar);
  if (arquivar) acoes.append(arquivar);
  acoes.append(cancelar);
  cabecalho.append(info, acoes);
  const corpo = document.createElement("div");
  corpo.className = "karu-editor-corpo";
  corpo.append(area);
  const erro = document.createElement("div");
  erro.className = "karu-editor-erro karu-oculto";
  editor.append(cabecalho, ajuda, erro, corpo);
  container.replaceChildren(editor);
  const limparAutocomplete = opcoes.obterNotasWikilink
    ? anexarAutocompleteWikilink(area, opcoes.obterNotasWikilink)
    : undefined;

  const atualizarAlteracoes = (): void => {
    const alterado = area.value !== original;
    status.classList.toggle("karu-editor-status--alterado", alterado);
    definirStatus(alterado ? VOZ.editarAlterado : VOZ.editarPronto);
  };
  atualizarAlteracoes();
  const guardarRascunho = (): void => opcoes.aoMudarRascunho?.(area.value, versao);
  area.addEventListener("input", () => {
    if (ocupado || emConflito) return;
    guardarRascunho();
    atualizarAlteracoes();
  });
  area.addEventListener("keydown", (evento) => {
    if (evento.key !== "Tab" || evento.shiftKey || evento.ctrlKey || evento.metaKey || evento.isComposing || ocupado || emConflito) return;
    evento.preventDefault();
    area.setRangeText("  ", area.selectionStart, area.selectionEnd, "end");
    area.dispatchEvent(new Event("input", { bubbles: true }));
  });
  editor.addEventListener("keydown", (evento) => {
    if ((evento.ctrlKey || evento.metaKey) && evento.key.toLowerCase() === "s" && !evento.isComposing) {
      evento.preventDefault();
      enviar();
    }
  });

  const definirOcupado = (valor: boolean): void => {
    ocupado = valor;
    editor.setAttribute("aria-busy", String(valor));
    area.disabled = valor;
    salvar.disabled = valor || emConflito;
    cancelar.disabled = valor;
    if (arquivar) arquivar.disabled = valor;
  };
  const mostrarErro = (falha: FalhaEscrita): void => {
    const aviso = criarAviso();
    aviso.mostrar(VOZ.erroEscrita[falha].titulo, VOZ.erroEscrita[falha].descricao);
    erro.replaceChildren(aviso.raiz);
    erro.classList.remove("karu-oculto");
    definirStatus(VOZ.editarFalhou);
  };
  const mostrarConflito = (conflito: ConflitoNota): void => {
    emConflito = true;
    editor.classList.add("karu-editor--conflito");
    definirOcupado(false);
    area.readOnly = true;
    definirStatus(VOZ.editarConflito);
    const bloco = document.createElement("div");
    bloco.className = "karu-editor-conflito";
    bloco.dataset["estado"] = "conflito";
    bloco.setAttribute("role", "alert");
    const t = document.createElement("strong");
    t.className = "karu-editor-conflito-titulo";
    t.textContent = VOZ.conflitoTitulo;
    const d = document.createElement("p");
    d.className = "karu-dialogo-texto";
    d.textContent = VOZ.conflitoTexto;
    const ver = criarBotao(VOZ.conflitoVerNova, "karu-editor-ver-nova", () => {
      opcoes.aoVerVersaoNova?.(conflito.conteudoAtual, conflito.versaoAtual);
    });
    ver.disabled = opcoes.aoVerVersaoNova === undefined;
    const copiar = criarBotao(VOZ.conflitoCopiar, "karu-botao--ambar karu-editor-copiar", () => {
      void (async () => {
        try {
          const clip = container.ownerDocument.defaultView?.navigator.clipboard;
          if (!clip) throw new Error("Clipboard indisponível");
          await clip.writeText(area.value);
          if (!encerrado) copiar.textContent = VOZ.conflitoCopiado;
        } catch {
          if (encerrado) return;
          area.focus(); area.select();
          definirStatus(VOZ.conflitoCopiarManual);
        }
      })();
    });
    const acoesConflito = document.createElement("div");
    acoesConflito.className = "karu-editor-acoes";
    acoesConflito.append(copiar, ver);
    bloco.append(t, d, acoesConflito);
    erro.replaceChildren(bloco);
    erro.classList.remove("karu-oculto");
  };

  function enviar(): void {
    if (encerrado || ocupado || emConflito) return;
    const conteudoEnviado = area.value;
    guardarRascunho();
    definirOcupado(true);
    erro.classList.add("karu-oculto");
    definirStatus(VOZ.editarSalvando);
    void opcoes.aoSalvar(conteudoEnviado, versao).then((resultado) => {
      if (encerrado) return;
      if (resultado.ok) {
        if (resultado.versao) {
          versao = resultado.versao;
          original = conteudoEnviado;
          definirOcupado(false);
          status.classList.remove("karu-editor-status--alterado");
        }
        definirStatus(VOZ.editarSalvo);
        return;
      }
      if ("conflito" in resultado) { mostrarConflito(resultado.conflito); return; }
      definirOcupado(false);
      mostrarErro(resultado.falha);
    }).catch(() => {
      if (encerrado) return;
      definirOcupado(false);
      mostrarErro("generica");
    });
  }

  if (opcoes.conflitoInicial) mostrarConflito(opcoes.conflitoInicial);
  area.focus();
  return () => {
    encerrado = true;
    limparAutocomplete?.();
    editor.remove();
  };
}
