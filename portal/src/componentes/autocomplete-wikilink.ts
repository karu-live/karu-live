import type { NotaResumoApi } from "../nucleo/api";

export type ObterNotasWikilink = () => readonly NotaResumoApi[] | Promise<readonly NotaResumoApi[]>;

function semAcentoLink(texto: string): string {
  return texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

function buscarNotasParaLink(
  notas: readonly NotaResumoApi[],
  consulta: string,
): NotaResumoApi[] {
  const q = semAcentoLink(consulta.trim());
  const palavras = q.split(/\s+/).filter(Boolean);
  const achados: (NotaResumoApi & { pontos: number })[] = [];
  for (const nota of notas) {
    const { caminho } = nota;
    const nome = caminho.split("/").pop() ?? caminho;
    if (!caminho.endsWith(".md") || caminho.endsWith("/index.md") || caminho.includes("diario/")) continue;
    // A árvore viva da v1 já deixava esses arquivos de fora.
    if (nome.startsWith(".") || nome.startsWith("~$") || nome.includes(".sync-conflict-")) continue;
    const titulo = nota.titulo || nome.replace(/\.md$/, "");
    const t = semAcentoLink(titulo);
    const c = semAcentoLink(caminho);
    let pontos = 0;
    if (!q) pontos = 1;
    else if (t.startsWith(q)) pontos = 100 - Math.min(t.length, 50) * 0.1;
    else if (t.includes(q)) pontos = 60;
    else if (palavras.every((palavra) => c.includes(palavra))) pontos = 30;
    if (pontos > 0) achados.push({ pontos, titulo, caminho });
  }
  achados.sort((a, b) => b.pontos - a.pontos || a.titulo.localeCompare(b.titulo));
  return achados.slice(0, 8);
}

function coordenadasDoCursor(textarea: HTMLTextAreaElement, pos: number, janela: Window) {
  const documento = textarea.ownerDocument;
  const estilo = janela.getComputedStyle(textarea);
  const espelho = documento.createElement("div");
  for (const propriedade of [
    "boxSizing", "width", "fontFamily", "fontSize", "fontWeight", "lineHeight", "letterSpacing",
    "paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "borderTopWidth",
    "borderRightWidth", "borderBottomWidth", "borderLeftWidth", "tabSize",
  ] as const) {
    espelho.style[propriedade] = estilo[propriedade];
  }
  Object.assign(espelho.style, {
    position: "absolute", visibility: "hidden", top: "0", left: "-9999px",
    whiteSpace: "pre-wrap", wordWrap: "break-word",
  });
  espelho.textContent = textarea.value.substring(0, pos);
  const marca = documento.createElement("span");
  marca.textContent = textarea.value.substring(pos) || ".";
  espelho.append(marca);
  documento.body.append(espelho);
  const coordenadas = {
    top: marca.offsetTop - textarea.scrollTop,
    left: marca.offsetLeft - textarea.scrollLeft,
    altura: parseInt(estilo.lineHeight, 10) || 18,
  };
  espelho.remove();
  return coordenadas;
}

let proximoId = 0;

export function anexarAutocompleteWikilink(
  textarea: HTMLTextAreaElement,
  obterNotas: ObterNotasWikilink,
): () => void {
  const documento = textarea.ownerDocument;
  const janela = documento.defaultView;
  if (!janela || textarea.dataset.acLink) return () => undefined;
  textarea.dataset.acLink = "1";
  if (!textarea.id) textarea.id = `ac-${++proximoId}`;

  let menu = documento.getElementById("karu-ac-menu");
  if (!menu) {
    menu = documento.createElement("div");
    menu.id = "karu-ac-menu";
    menu.className = "karu-ac-menu";
    menu.setAttribute("role", "listbox");
    menu.style.display = "none";
    documento.body.append(menu);
  }

  const lista = menu;
  let sugestoes: NotaResumoApi[] = [];
  let indice = 0;
  let geracao = 0;
  let atraso: number | undefined;

  const aberto = (): boolean => lista.style.display !== "none" && lista.dataset.dono === textarea.id;
  const fechar = (): void => {
    geracao++;
    if (lista.dataset.dono === textarea.id) {
      lista.style.display = "none";
      delete lista.dataset.dono;
      lista.onmousedown = null;
      lista.replaceChildren();
    }
    sugestoes = [];
  };

  const contexto = () => {
    const pos = textarea.selectionStart;
    if (textarea.disabled || textarea.readOnly || pos !== textarea.selectionEnd) return null;
    const antes = textarea.value.slice(0, pos);
    const inicio = antes.lastIndexOf("[[");
    if (inicio < 0) return null;
    const consulta = antes.slice(inicio + 2);
    if (/[\]\n|]/.test(consulta)) return null;
    return { inicio, consulta, pos };
  };

  const aceitar = (nota: NotaResumoApi | undefined): void => {
    const ctx = contexto();
    if (!ctx || !nota) { fechar(); return; }
    const link = `[[${nota.caminho.replace(/\.md$/, "")}|${nota.titulo}]]`;
    const fim = textarea.value.slice(ctx.pos, ctx.pos + 2) === "]]" ? ctx.pos + 2 : ctx.pos;
    textarea.setRangeText(link, ctx.inicio, fim, "end");
    fechar();
    textarea.dispatchEvent(new Event("input", { bubbles: true }));
    textarea.focus();
  };

  const clicarItem = (evento: MouseEvent): void => {
    const alvo = evento.target;
    const item = alvo instanceof Element ? alvo.closest<HTMLElement>("[data-i]") : null;
    if (!item) return;
    evento.preventDefault();
    aceitar(sugestoes[Number(item.dataset.i)]);
  };

  const desenhar = (pos: number): void => {
    lista.replaceChildren(...sugestoes.map((nota, i) => {
      const item = documento.createElement("div");
      item.className = "karu-ac-item" + (i === indice ? " ativo" : "");
      item.dataset.i = String(i);
      item.setAttribute("role", "option");
      const titulo = documento.createElement("span");
      titulo.className = "karu-ac-titulo";
      titulo.textContent = nota.titulo;
      const caminho = documento.createElement("span");
      caminho.className = "karu-ac-caminho";
      caminho.textContent = nota.caminho.replace(/\.md$/, "");
      item.append(titulo, caminho);
      return item;
    }));
    lista.dataset.dono = textarea.id;
    lista.onmousedown = clicarItem;
    lista.style.display = "block";

    const rect = textarea.getBoundingClientRect();
    const c = coordenadasDoCursor(textarea, pos, janela);
    const largura = lista.offsetWidth || 320;
    const altura = lista.offsetHeight || 200;
    let x = rect.left + c.left;
    let y = rect.top + c.top + c.altura + 4;
    if (x + largura > janela.innerWidth - 8) x = Math.max(8, janela.innerWidth - largura - 8);
    if (y + altura > janela.innerHeight - 8) y = Math.max(8, rect.top + c.top - altura - 4);
    lista.style.left = `${x}px`;
    lista.style.top = `${y}px`;
    lista.querySelector(".ativo")?.scrollIntoView?.({ block: "nearest" });
  };

  const atualizar = async (): Promise<void> => {
    const ctx = contexto();
    if (!ctx) { fechar(); return; }
    const atual = ++geracao;
    try {
      const notas = await obterNotas();
      if (geracao !== atual) return;
      sugestoes = buscarNotasParaLink(notas, ctx.consulta);
      if (!sugestoes.length) { fechar(); return; }
      indice = 0;
      desenhar(ctx.pos);
    } catch {
      if (geracao === atual) fechar();
    }
  };

  const teclado = (evento: KeyboardEvent): void => {
    if (!aberto() || !sugestoes.length) return;
    if (evento.key === "ArrowDown" || evento.key === "ArrowUp") {
      evento.preventDefault();
      const passo = evento.key === "ArrowDown" ? 1 : sugestoes.length - 1;
      indice = (indice + passo) % sugestoes.length;
      desenhar(textarea.selectionStart);
    } else if (evento.key === "Enter" || evento.key === "Tab") {
      evento.preventDefault();
      evento.stopImmediatePropagation();
      aceitar(sugestoes[indice]);
    } else if (evento.key === "Escape") {
      evento.preventDefault();
      fechar();
    }
  };

  const aoSair = (): void => {
    const atual = ++geracao;
    janela.clearTimeout(atraso);
    atraso = janela.setTimeout(() => { if (geracao === atual) fechar(); }, 150);
  };

  textarea.addEventListener("input", atualizar);
  textarea.addEventListener("click", atualizar);
  // A escolha com Tab vem antes da indentação do editor de notas.
  textarea.addEventListener("keydown", teclado, true);
  textarea.addEventListener("blur", aoSair);
  return () => {
    janela.clearTimeout(atraso);
    fechar();
    delete textarea.dataset.acLink;
    textarea.removeEventListener("input", atualizar);
    textarea.removeEventListener("click", atualizar);
    textarea.removeEventListener("keydown", teclado, true);
    textarea.removeEventListener("blur", aoSair);
  };
}
