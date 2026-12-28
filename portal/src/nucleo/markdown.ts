import { VOZ } from "../voz";

/**
 * Renderizador de Markdown puro para nós DOM.
 * Nunca usa `innerHTML`: todo texto passa por `textContent` / `createTextNode`,
 * e URLs passam por allowlist estrita de protocolos seguros.
 */

export interface ResultadoWikilink {
  readonly existe: boolean;
  readonly caminho: string;
}

export interface OpcoesMarkdown {
  readonly resolverWikilink?: (alvo: string) => ResultadoWikilink;
  readonly aoNavegarNota?: (caminho: string) => void;
  /**
   * Quando presente, as checkboxes de tarefa ficam habilitadas e chamam isto ao mudar. A `linha` é
   * a do Markdown recebido (1-based); quem chama soma o deslocamento até a linha do arquivo.
   */
  readonly aoMarcarTarefa?: (dados: {
    readonly texto: string;
    readonly linha: number;
    readonly concluida?: boolean;
  }) => void | Promise<boolean>;
}

export type ClassificacaoUrl = "interno" | "externo" | "invalida";

const BASE_URL_FALLBACK = "http://localhost/";
const ESQUEMAS_HTTP = new Set(["http:", "https:"]);
const REGEX_IMAGEM_MARCA = /^\/marca\/[a-z0-9][a-z0-9._-]*$/i;
// Controles ASCII exceto \t, \n e \r (que o parser WHATWG normaliza como o navegador)
// eslint-disable-next-line no-control-regex
const REGEX_CONTROLE_BLOQUEADO = /[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/;

/** Permite apenas imagens locais da marca sob `/marca/` (mesma origem, sem URL externa nem `data:`). */
export function ehCaminhoImagemMarca(urlBruta: string, baseExplicita?: string): boolean {
  const limpa = urlBruta.trim();
  if (!REGEX_IMAGEM_MARCA.test(limpa) || limpa.includes("..") || REGEX_CONTROLE_BLOQUEADO.test(limpa)) {
    return false;
  }
  try {
    const base = new URL(obterBaseUrl(baseExplicita));
    const resolvida = new URL(limpa, base);
    return (
      ESQUEMAS_HTTP.has(resolvida.protocol) &&
      resolvida.origin === base.origin &&
      resolvida.pathname === limpa &&
      resolvida.search === "" &&
      resolvida.hash === ""
    );
  } catch {
    return false;
  }
}

function obterBaseUrl(baseExplicita?: string): string {
  if (baseExplicita) return baseExplicita;
  if (typeof location !== "undefined" && location.href && location.href !== "about:blank") {
    return location.href;
  }
  if (typeof document !== "undefined" && document.baseURI && document.baseURI !== "about:blank") {
    return document.baseURI;
  }
  return BASE_URL_FALLBACK;
}

/** Codifica cada segmento de um caminho de nota para uso seguro em hash `#/nota/...`. */
export function codificarCaminhoRotaNota(caminho: string): string {
  return caminho
    .split("/")
    .map((seg) => encodeURIComponent(seg))
    .join("/");
}

/**
 * Classifica uma URL de link Markdown pelo destino efetivo resolvido pelo navegador.
 * - "interno": mesma origem (http/https), abre na mesma aba.
 * - "externo": outra origem (http/https) ou mailto:, abre em nova aba com noopener noreferrer.
 * - "invalida": esquema não permitido, controles inválidos ou URL malformada (vira texto).
 */
export function classificarUrl(urlBruta: string, baseExplicita?: string): ClassificacaoUrl {
  const limpa = urlBruta.trim();
  if (limpa === "" || REGEX_CONTROLE_BLOQUEADO.test(limpa)) {
    return "invalida";
  }

  try {
    const base = new URL(obterBaseUrl(baseExplicita));
    const resolvida = new URL(limpa, base);

    if (resolvida.protocol === "mailto:") {
      return "externo";
    }

    if (!ESQUEMAS_HTTP.has(resolvida.protocol)) {
      return "invalida";
    }

    return resolvida.origin === base.origin ? "interno" : "externo";
  } catch {
    return "invalida";
  }
}

const CHAVE_ARMAZENAMENTO = "karu.armazenamento";
const BASE_ARMAZENAMENTO_PADRAO = "http://127.0.0.1:8787";
const REGEX_ORIGINAL = /^armazenamento:(.+)$/i;

/** Endereço do servidor local de originais. Só aceita loopback; outro valor volta ao padrão. */
export function baseDoArmazenamento(): string {
  try {
    const configurada =
      typeof localStorage !== "undefined"
        ? localStorage.getItem(CHAVE_ARMAZENAMENTO)
        : null;
    if (configurada) {
      const u = new URL(configurada);
      if (
        u.protocol === "http:" &&
        (u.hostname === "127.0.0.1" || u.hostname === "localhost")
      ) {
        return u.origin;
      }
    }
  } catch {
    // valor inválido: usa o padrão
  }
  return BASE_ARMAZENAMENTO_PADRAO;
}

/** Caminho relativo de um link `armazenamento:<relativo>`, ou null se não for um original válido. */
export function relativoDoOriginal(urlBruta: string): string | null {
  const achou = REGEX_ORIGINAL.exec(urlBruta.trim());
  if (!achou) {
    return null;
  }
  let relativo = achou[1] ?? "";
  try {
    relativo = decodeURIComponent(relativo);
  } catch {
    return null;
  }
  const partes = relativo.replace(/\/$/, "").split("/");
  if (partes.some((parte) => parte === "" || parte === "." || parte === "..")) {
    return null;
  }
  return partes.join("/");
}

/**
 * Os originais ficam no disco de quem navega, não na VPS. Um link `armazenamento:<relativo>`
 * vira um endereço do servidor local.
 * Devolve a URL original quando o link não é de um original.
 */
export function urlDoOriginal(urlBruta: string): string {
  const relativo = relativoDoOriginal(urlBruta);
  if (relativo === null) {
    return urlBruta;
  }
  return `${baseDoArmazenamento()}/${relativo.split("/").map(encodeURIComponent).join("/")}`;
}

/** Rota do Portal que mostra o original dentro da área de leitura (`#/originais/...`). */
export function rotaDoOriginal(urlBruta: string): string | null {
  const relativo = relativoDoOriginal(urlBruta);
  if (relativo === null) {
    return null;
  }
  return `#/originais/${relativo.split("/").map(encodeURIComponent).join("/")}`;
}

/** Verifica se uma URL de link Markdown usa apenas protocolo seguro ou caminho relativo. */
export function ehUrlSegura(urlBruta: string, baseExplicita?: string): boolean {
  return classificarUrl(urlBruta, baseExplicita) !== "invalida";
}

function criarNoWikilink(
  alvoBruto: string,
  rotuloBruto: string | undefined,
  opcoes: OpcoesMarkdown,
): HTMLElement {
  const alvo = alvoBruto.trim();
  const rotulo = (rotuloBruto ?? alvo).trim();

  const resolvido = opcoes.resolverWikilink
    ? opcoes.resolverWikilink(alvo)
    : { existe: true, caminho: alvo };

  const a = document.createElement("a");
  a.className = resolvido.existe ? "karu-wikilink" : "karu-wikilink karu-wikilink-ausente";
  a.dataset["wikilinkExiste"] = resolvido.existe ? "true" : "false";
  a.dataset["caminhoNota"] = resolvido.caminho;
  a.href = `#/nota/${codificarCaminhoRotaNota(resolvido.caminho)}`;
  a.textContent = rotulo;

  if (!resolvido.existe) {
    a.title = "Nota não encontrada no cofre";
  }

  if (opcoes.aoNavegarNota) {
    const navegar = opcoes.aoNavegarNota;
    a.addEventListener("click", (ev) => {
      ev.preventDefault();
      navegar(resolvido.caminho);
    });
  }

  return a;
}

function adicionarTextoInline(
  pai: HTMLElement,
  texto: string,
  opcoes: OpcoesMarkdown,
): void {
  let i = 0;
  let acumulado = "";

  const descarregarTexto = (): void => {
    if (acumulado !== "") {
      pai.append(document.createTextNode(acumulado));
      acumulado = "";
    }
  };

  while (i < texto.length) {
    // 1. Código inline: `...`
    if (texto[i] === "`") {
      const fim = texto.indexOf("`", i + 1);
      if (fim !== -1) {
        descarregarTexto();
        const code = document.createElement("code");
        code.className = "karu-codigo";
        code.textContent = texto.slice(i + 1, fim);
        pai.append(code);
        i = fim + 1;
        continue;
      }
    }

    // 2. Wikilink: [[alvo]] ou [[alvo|rotulo]]
    if (texto.startsWith("[[", i)) {
      const fim = texto.indexOf("]]", i + 2);
      if (fim !== -1) {
        const conteudo = texto.slice(i + 2, fim);
        if (!conteudo.includes("\n")) {
          descarregarTexto();
          const sep = conteudo.indexOf("|");
          const alvo = sep === -1 ? conteudo : conteudo.slice(0, sep);
          const rotulo = sep === -1 ? undefined : conteudo.slice(sep + 1);
          pai.append(criarNoWikilink(alvo, rotulo, opcoes));
          i = fim + 2;
          continue;
        }
      }
    }

    // 2.5. Imagem Markdown: ![alt](/marca/arquivo) — lista fechada à pasta /marca/
    if (texto.startsWith("![", i)) {
      const fechaColchete = texto.indexOf("]", i + 2);
      if (fechaColchete !== -1 && texto[fechaColchete + 1] === "(") {
        const fechaParen = texto.indexOf(")", fechaColchete + 2);
        if (fechaParen !== -1) {
          const alt = texto.slice(i + 2, fechaColchete);
          const url = texto.slice(fechaColchete + 2, fechaParen).trim();
          descarregarTexto();
          if (ehCaminhoImagemMarca(url)) {
            const img = document.createElement("img");
            img.className = "karu-imagem-marca";
            img.src = url;
            img.alt = alt;
            pai.append(img);
          } else {
            const span = document.createElement("span");
            span.className = "karu-imagem-bloqueada";
            span.textContent = alt;
            pai.append(span);
          }
          i = fechaParen + 1;
          continue;
        }
      }
    }

    // 3. Link Markdown: [texto](url)
    if (texto[i] === "[") {
      const fechaColchete = texto.indexOf("]", i + 1);
      if (fechaColchete !== -1 && texto[fechaColchete + 1] === "(") {
        const fechaParen = texto.indexOf(")", fechaColchete + 2);
        if (fechaParen !== -1) {
          const rotulo = texto.slice(i + 1, fechaColchete);
          const alvoBruto = texto.slice(fechaColchete + 2, fechaParen).trim();
          const rotaOriginal = rotaDoOriginal(alvoBruto);
          const url = rotaOriginal ?? alvoBruto;
          const classificacao = rotaOriginal ? "interno" : classificarUrl(url);
          descarregarTexto();
          if (classificacao !== "invalida") {
            const a = document.createElement("a");
            a.className = "karu-link-externo";
            a.href = url;
            if (classificacao === "externo") {
              a.target = "_blank";
              a.rel = "noopener noreferrer";
            }
            adicionarTextoInline(a, rotulo, opcoes);
            pai.append(a);
          } else {
            const span = document.createElement("span");
            span.className = "karu-link-bloqueado";
            span.textContent = rotulo;
            pai.append(span);
          }
          i = fechaParen + 1;
          continue;
        }
      }
    }

    // 4. Negrito: **...** ou __...__
    if (texto.startsWith("**", i) || texto.startsWith("__", i)) {
      const marcador = texto.slice(i, i + 2);
      const fim = texto.indexOf(marcador, i + 2);
      if (fim !== -1 && fim > i + 2) {
        descarregarTexto();
        const strong = document.createElement("strong");
        adicionarTextoInline(strong, texto.slice(i + 2, fim), opcoes);
        pai.append(strong);
        i = fim + 2;
        continue;
      }
    }

    // 5. Itálico: *...* ou _..._
    if (texto[i] === "*" || texto[i] === "_") {
      const marcador = texto[i] as string;
      const fim = texto.indexOf(marcador, i + 1);
      if (fim !== -1 && fim > i + 1 && texto[i + 1] !== " ") {
        descarregarTexto();
        const em = document.createElement("em");
        adicionarTextoInline(em, texto.slice(i + 1, fim), opcoes);
        pai.append(em);
        i = fim + 1;
        continue;
      }
    }

    acumulado += texto[i];
    i += 1;
  }

  descarregarTexto();
}

function dividirLinhaTabelaGfm(linha: string): string[] {
  let limpa = linha.trim();
  if (limpa.startsWith("|")) limpa = limpa.slice(1);
  if (limpa.endsWith("|")) limpa = limpa.slice(0, -1);

  const celulas: string[] = [];
  let atual = "";
  for (let i = 0; i < limpa.length; i += 1) {
    if (limpa[i] === "\\" && limpa[i + 1] === "|") {
      atual += "|";
      i += 1;
      continue;
    }
    if (limpa[i] === "|") {
      celulas.push(atual.trim());
      atual = "";
      continue;
    }
    atual += limpa[i];
  }
  celulas.push(atual.trim());
  return celulas;
}

function ehSeparadorTabelaGfm(linha: string): boolean {
  if (!linha.includes("|")) return false;
  const celulas = dividirLinhaTabelaGfm(linha);
  if (celulas.length === 0) return false;
  return celulas.every((c) => /^:?-{3,}:?$/.test(c));
}

function alinhamentoTabela(separador: string): "left" | "center" | "right" | "" {
  const s = separador.trim();
  if (s.startsWith(":") && s.endsWith(":")) return "center";
  if (s.endsWith(":")) return "right";
  if (s.startsWith(":")) return "left";
  return "";
}

const REGEX_ABERTURA_CERCA = /^(`{3,})([^`]*)$/;
const REGEX_FECHO_CERCA = /^(`{3,})\s*$/;

/** Abertura de bloco de código: 3 crases ou mais e, depois, só a linguagem (sem crases). */
function aberturaDeCerca(linha: string): { tamanho: number; linguagem: string } | null {
  const m = REGEX_ABERTURA_CERCA.exec(linha.trimStart());
  return m ? { tamanho: (m[1] ?? "").length, linguagem: (m[2] ?? "").trim() } : null;
}

/** Só fecha quem tem ao menos as crases da abertura e nada depois: "```mermaid" não fecha "````". */
function fechaCerca(linha: string, tamanho: number): boolean {
  const m = REGEX_FECHO_CERCA.exec(linha.trimStart());
  return m !== null && (m[1] ?? "").length >= tamanho;
}

const REGEX_TITULO = /^(#{1,6})\s+(.+)$/;
const REGEX_TAREFA = /^\s*[-*]\s+\[([ xX])\]\s+(.*)$/;
const REGEX_LISTA_NAO_ORD = /^\s*[-*+]\s+(.*)$/;
const REGEX_LISTA_ORD = /^\s*\d+\.\s+(.*)$/;

/** Renderiza Markdown em um `DocumentFragment` seguro (sem `innerHTML`). */
export function renderizarMarkdownParaDom(
  mdBruto: string,
  opcoes: OpcoesMarkdown = {},
): DocumentFragment {
  const fragmento = document.createDocumentFragment();
  const linhas = mdBruto.replace(/\r\n?/g, "\n").split("\n");
  let i = 0;

  while (i < linhas.length) {
    const linha = linhas[i] ?? "";

    if (linha.trim() === "") {
      i += 1;
      continue;
    }

    // Bloco de código cercado (```)
    const cerca = aberturaDeCerca(linha);
    if (cerca !== null) {
      const lang = cerca.linguagem;
      const corpoCodigo: string[] = [];
      i += 1;
      while (i < linhas.length && !fechaCerca(linhas[i] ?? "", cerca.tamanho)) {
        corpoCodigo.push(linhas[i] ?? "");
        i += 1;
      }
      if (i < linhas.length) i += 1;

      const pre = document.createElement("pre");
      pre.className = "karu-bloco-codigo";
      pre.tabIndex = 0;
      const code = document.createElement("code");
      if (lang !== "") {
        code.dataset["linguagem"] = lang;
      }
      code.textContent = corpoCodigo.join("\n");
      pre.append(code);
      fragmento.append(pre);
      if (lang.toLowerCase() === "mermaid") {
        void import("./mermaid").then((m) => m.renderizarMermaid(pre, corpoCodigo.join("\n")));
      }
      continue;
    }

    // Título (# .. ######)
    const matchTitulo = REGEX_TITULO.exec(linha);
    if (matchTitulo) {
      const nivel = Math.min(6, (matchTitulo[1] ?? "#").length);
      const h = document.createElement(`h${nivel}`);
      adicionarTextoInline(h, (matchTitulo[2] ?? "").trim(), opcoes);
      fragmento.append(h);
      i += 1;
      continue;
    }

    // Linha horizontal (--- ou ***)
    if (/^\s*(?:---+|===+|\*\*\*+)\s*$/.test(linha)) {
      fragmento.append(document.createElement("hr"));
      i += 1;
      continue;
    }

    // Citação (> ...)
    if (linha.trimStart().startsWith(">")) {
      const linhasCitacao: string[] = [];
      while (i < linhas.length && (linhas[i] ?? "").trimStart().startsWith(">")) {
        linhasCitacao.push((linhas[i] ?? "").trimStart().replace(/^>\s?/, ""));
        i += 1;
      }
      const bq = document.createElement("blockquote");
      bq.className = "karu-citacao";
      bq.append(renderizarMarkdownParaDom(linhasCitacao.join("\n"), opcoes));
      fragmento.append(bq);
      continue;
    }

    // Tabela GFM
    if (
      linha.includes("|") &&
      i + 1 < linhas.length &&
      ehSeparadorTabelaGfm(linhas[i + 1] ?? "")
    ) {
      const cabecalhos = dividirLinhaTabelaGfm(linha);
      const alinhamentos = dividirLinhaTabelaGfm(linhas[i + 1] ?? "").map(alinhamentoTabela);
      i += 2;

      const table = document.createElement("table");
      table.className = "karu-tabela";
      const thead = document.createElement("thead");
      const trHead = document.createElement("tr");
      cabecalhos.forEach((cel, idx) => {
        const th = document.createElement("th");
        const align = alinhamentos[idx];
        if (align) th.classList.add(`karu-alinhar-${align}`);
        adicionarTextoInline(th, cel, opcoes);
        trHead.append(th);
      });
      thead.append(trHead);
      table.append(thead);

      const tbody = document.createElement("tbody");
      while (i < linhas.length) {
        const linhaCorpo = linhas[i] ?? "";
        if (linhaCorpo.trim() === "" || !linhaCorpo.includes("|")) break;
        const celulas = dividirLinhaTabelaGfm(linhaCorpo);
        const tr = document.createElement("tr");
        cabecalhos.forEach((_, idx) => {
          const td = document.createElement("td");
          const align = alinhamentos[idx];
          if (align) td.classList.add(`karu-alinhar-${align}`);
          adicionarTextoInline(td, celulas[idx] ?? "", opcoes);
          tr.append(td);
        });
        tbody.append(tr);
        i += 1;
      }
      table.append(tbody);
      const rolagem = document.createElement("div");
      rolagem.className = "karu-tabela-rolagem";
      rolagem.tabIndex = 0;
      rolagem.setAttribute("role", "region");
      rolagem.setAttribute("aria-label", VOZ.markdownTabela);
      rolagem.append(table);
      fragmento.append(rolagem);
      continue;
    }

    // Lista de tarefas ou lista não ordenada
    if (REGEX_TAREFA.test(linha) || REGEX_LISTA_NAO_ORD.test(linha)) {
      const ul = document.createElement("ul");
      let temTarefa = false;

      while (i < linhas.length) {
        const atual = linhas[i] ?? "";
        const mTarefa = REGEX_TAREFA.exec(atual);
        if (mTarefa) {
          temTarefa = true;
          const li = document.createElement("li");
          li.className = "karu-item-tarefa";
          const cb = document.createElement("input");
          cb.type = "checkbox";
          cb.className = "karu-item-tarefa-caixa";
          cb.checked = (mTarefa[1] ?? "").toLowerCase() === "x";
          li.classList.toggle("karu-item-tarefa--concluida", cb.checked);
          const marcarTarefa = opcoes.aoMarcarTarefa;
          cb.disabled = marcarTarefa === undefined;
          if (marcarTarefa) {
            const linhaAtual = i + 1;
            const textoAtual = mTarefa[2] ?? "";
            let confirmada = cb.checked;
            let pendente = false;
            cb.addEventListener("change", () => {
              const alvo = cb.checked;
              if (pendente || cb.disabled) { cb.checked = confirmada; return; }
              const aplicar = (ok: boolean): void => {
                if (ok) confirmada = alvo;
                cb.checked = confirmada;
                li.classList.toggle("karu-item-tarefa--concluida", confirmada);
              };
              try {
                const resultado = marcarTarefa({ texto: textoAtual, linha: linhaAtual, concluida: alvo });
                if (resultado === undefined) { aplicar(true); return; }
                pendente = true; cb.checked = confirmada; cb.disabled = true; cb.indeterminate = true;
                li.classList.add("karu-item-tarefa--salvando"); li.setAttribute("aria-busy", "true");
                const estado = document.createElement("span"); estado.className = "karu-tarefa-salvando";
                estado.setAttribute("role", "status"); estado.textContent = VOZ.tarefaSalvando; li.append(estado);
                void resultado.then(aplicar, () => aplicar(false)).finally(() => {
                  pendente = false; cb.disabled = false; cb.indeterminate = false;
                  li.classList.remove("karu-item-tarefa--salvando"); li.removeAttribute("aria-busy"); estado.remove();
                });
              } catch { aplicar(false); }
            });
          }
          const textoSpan = document.createElement("span");
          adicionarTextoInline(textoSpan, mTarefa[2] ?? "", opcoes);
          cb.setAttribute("aria-label", textoSpan.textContent ?? "");
          li.append(cb, textoSpan);
          ul.append(li);
          i += 1;
          continue;
        }
        const mItem = REGEX_LISTA_NAO_ORD.exec(atual);
        if (mItem) {
          const li = document.createElement("li");
          adicionarTextoInline(li, mItem[1] ?? "", opcoes);
          ul.append(li);
          i += 1;
          continue;
        }
        break;
      }

      if (temTarefa) {
        ul.className = "karu-lista-tarefas";
      }
      fragmento.append(ul);
      continue;
    }

    // Lista ordenada
    if (REGEX_LISTA_ORD.test(linha)) {
      const ol = document.createElement("ol");
      while (i < linhas.length) {
        const mOrd = REGEX_LISTA_ORD.exec(linhas[i] ?? "");
        if (!mOrd) break;
        const li = document.createElement("li");
        adicionarTextoInline(li, mOrd[1] ?? "", opcoes);
        ol.append(li);
        i += 1;
      }
      fragmento.append(ol);
      continue;
    }

    // Parágrafo (agrupa linhas consecutivas que não iniciam outro bloco)
    const linhasParagrafo: string[] = [];
    while (i < linhas.length) {
      const atual = linhas[i] ?? "";
      if (
        atual.trim() === "" ||
        aberturaDeCerca(atual) !== null ||
        atual.trimStart().startsWith(">") ||
        REGEX_TITULO.test(atual) ||
        REGEX_TAREFA.test(atual) ||
        REGEX_LISTA_NAO_ORD.test(atual) ||
        REGEX_LISTA_ORD.test(atual) ||
        /^\s*(?:---+|===+|\*\*\*+)\s*$/.test(atual)
      ) {
        break;
      }
      linhasParagrafo.push(atual.trim());
      i += 1;
    }

    if (linhasParagrafo.length > 0) {
      const p = document.createElement("p");
      adicionarTextoInline(p, linhasParagrafo.join(" "), opcoes);
      fragmento.append(p);
    }
  }

  return fragmento;
}
