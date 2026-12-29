/**
 * Diagramas Mermaid nas notas. A biblioteca só é baixada quando a nota tem um bloco `mermaid`.
 * A política de segurança do Portal não aceita estilo em linha, então o SVG gerado passa por um
 * tratamento: as regras `<style>` viram uma folha construída e os atributos `style` viram CSSOM.
 * Nada é inserido como HTML: o SVG é lido com DOMParser e importado como nós.
 */

let contador = 0;

function temaAtual(): "dark" | "default" {
  const tema = document.documentElement.getAttribute("data-theme");
  if (tema === "dark") return "dark";
  if (tema === "light") return "default";
  return typeof matchMedia === "function" && matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "default";
}

function aplicarEstilos(svg: Element): void {
  const regras: string[] = [];
  for (const estilo of Array.from(svg.querySelectorAll("style"))) {
    regras.push(estilo.textContent ?? "");
    estilo.remove();
  }
  const texto = regras.join("\n").trim();
  if (texto !== "" && typeof CSSStyleSheet !== "undefined") {
    try {
      const folha = new CSSStyleSheet();
      folha.replaceSync(texto);
      document.adoptedStyleSheets = [...document.adoptedStyleSheets, folha];
    } catch (e) {
      console.warn("mermaid", String(e));
      /* sem a folha o diagrama aparece sem cores, mas continua legível */
    }
  }
  for (const no of Array.from(svg.querySelectorAll("[style]"))) {
    const css = no.getAttribute("style") ?? "";
    no.removeAttribute("style");
    if (no instanceof SVGElement || no instanceof HTMLElement) {
      for (const par of css.split(";")) {
        const corte = par.indexOf(":");
        if (corte > 0) {
          no.style.setProperty(par.slice(0, corte).trim(), par.slice(corte + 1).trim());
        }
      }
    }
  }
}

const TAGS_PROIBIDAS = "script, iframe, object, embed";

/** O Mermaid já limpa o SVG (modo strict); aqui sai o que ainda executaria algo, por garantia. */
function limparSvg(svg: Element): void {
  for (const no of Array.from(svg.querySelectorAll(TAGS_PROIBIDAS))) no.remove();
  for (const no of [svg, ...Array.from(svg.querySelectorAll("*"))]) {
    for (const atributo of Array.from(no.attributes)) {
      const nome = atributo.name.toLowerCase();
      const valor = atributo.value.trim().toLowerCase();
      if (nome.startsWith("on") || (nome.endsWith("href") && valor.startsWith("javascript:"))) {
        no.removeAttribute(atributo.name);
      }
    }
  }
}

/** Troca o bloco de código pelo diagrama; se falhar, o código original fica e ganha um aviso. */
export async function renderizarMermaid(pre: HTMLElement, codigo: string): Promise<void> {
  contador += 1;
  const id = `karu-mermaid-${contador}`;
  try {
    const { default: mermaid } = await import("mermaid");
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: "strict",
      theme: temaAtual(),
      flowchart: { htmlLabels: false },
    });
    await mermaid.parse(codigo);
    const { svg } = await mermaid.render(id, codigo);
    // Lido como HTML: o Mermaid 12 escreve `<br>` nos rótulos, e isso não é XML bem formado.
    const raiz = new DOMParser().parseFromString(svg, "text/html").body.querySelector("svg");
    if (raiz === null) {
      throw new Error("svg inválido");
    }
    const importado = document.importNode(raiz, true);
    limparSvg(importado);
    aplicarEstilos(importado);
    const quadro = document.createElement("figure");
    quadro.className = "karu-diagrama";
    quadro.append(importado);
    pre.replaceWith(quadro);
  } catch (e) {
    console.warn("mermaid", String(e));
    document.getElementById(id)?.remove();
    document.getElementById(`d${id}`)?.remove();
    const aviso = document.createElement("p");
    aviso.className = "karu-diagrama-erro";
    aviso.textContent = "Não consegui desenhar este diagrama. Mostro o código como está.";
    pre.before(aviso);
  }
}
