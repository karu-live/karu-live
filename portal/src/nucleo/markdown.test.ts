import { describe, expect, it, vi } from "vitest";
import { classificarUrl, ehUrlSegura, renderizarMarkdownParaDom, rotaDoOriginal, urlDoOriginal } from "./markdown";

const BASE_TESTE = "http://localhost:5173/nota";

function renderizarEmDiv(
  md: string,
  opcoes?: Parameters<typeof renderizarMarkdownParaDom>[1],
): HTMLDivElement {
  const div = document.createElement("div");
  div.append(renderizarMarkdownParaDom(md, opcoes));
  return div;
}

describe("classificarUrl e ehUrlSegura", () => {
  it("classifica links internos (mesma origem) e externos (outra origem http/https ou mailto)", () => {
    expect(classificarUrl("#secao", BASE_TESTE)).toBe("interno");
    expect(classificarUrl("/notas/teste", BASE_TESTE)).toBe("interno");
    expect(classificarUrl("notas/teste.md", BASE_TESTE)).toBe("interno");
    expect(classificarUrl("http://localhost:5173/outra", BASE_TESTE)).toBe("interno");

    expect(classificarUrl("https://exemplo.invalid/nota", BASE_TESTE)).toBe("externo");
    expect(classificarUrl("http://localhost:3000", BASE_TESTE)).toBe("externo");
    expect(classificarUrl("mailto:contato@exemplo.invalid", BASE_TESTE)).toBe("externo");

    expect(ehUrlSegura("https://exemplo.invalid/nota")).toBe(true);
    expect(ehUrlSegura("#secao")).toBe(true);
    expect(ehUrlSegura("/notas/teste")).toBe(true);
  });

  it("classifica variantes com barras invertidas, //, tab e quebra de linha como externo", () => {
    const variantesExternas = [
      "//externo.invalid/saida",
      "/\\externo.invalid/saida",
      "\\/externo.invalid/saida",
      "\\\\externo.invalid/saida",
      "/\t/externo.invalid/saida",
      "/\n/externo.invalid/saida",
      "/\r/externo.invalid/saida",
      "http\t://externo.invalid/saida",
      "HTTPS://externo.invalid/saida",
    ];

    for (const url of variantesExternas) {
      expect(classificarUrl(url, BASE_TESTE)).toBe("externo");
      expect(ehUrlSegura(url, BASE_TESTE)).toBe(true);
    }
  });

  it("recusa esquemas perigosos, outros esquemas, controles inválidos e URLs malformadas", () => {
    const invalidas = [
      "",
      "   ",
      "javascript:alert(1)",
      "  JaVaScRiPt:alert(1)",
      "java\tscript:alert(1)",
      "java\nscript:alert(1)",
      "data:text/html,<script>alert(1)</script>",
      "vbscript:msgbox(1)",
      "file:///etc/passwd",
      "ftp://externo.invalid/arquivo",
      "tel:+5511999999999",
      "\u0000//externo.invalid/saida",
      "/\u0001/externo.invalid/saida",
      "java\u0000script:alert(1)",
      "http://[::1",
    ];

    for (const url of invalidas) {
      expect(classificarUrl(url, BASE_TESTE)).toBe("invalida");
      expect(ehUrlSegura(url, BASE_TESTE)).toBe(false);
    }
  });
});

describe("renderizarMarkdownParaDom", () => {
  it.each(["\n", "\r\n"])("tabelas usam rolagem acessível e classes de alinhamento, sem CSS inline (%j)", (quebra) => {
    const div = renderizarEmDiv([
      "| Esquerda | Centro | Direita |",
      "| :--- | :---: | ---: |",
      "| a | b | c |",
    ].join(quebra));
    const regiao = div.querySelector<HTMLElement>(".karu-tabela-rolagem")!;
    expect(regiao.getAttribute("role")).toBe("region");
    expect(regiao.getAttribute("aria-label")).toBe("Tabela");
    expect(regiao.tabIndex).toBe(0);
    const th = regiao.querySelectorAll("th");
    expect(th[0]?.className).toBe("karu-alinhar-left");
    expect(th[1]?.className).toBe("karu-alinhar-center");
    expect(th[2]?.className).toBe("karu-alinhar-right");
    expect(regiao.querySelector("td.karu-alinhar-right")?.textContent).toBe("c");
    expect(div.querySelector("[style]")).toBeNull();
  });

  it("tarefas têm rótulo acessível e refletem conclusão e reabertura", () => {
    const marcar = vi.fn();
    const div = renderizarEmDiv("- [x] Ler **a nota**\n- [ ] Próxima ação", { aoMarcarTarefa: marcar });
    document.body.append(div);
    const caixas = div.querySelectorAll<HTMLInputElement>("input");
    expect(caixas[0]?.getAttribute("aria-label")).toBe("Ler a nota");
    expect(caixas[0]?.closest("li")?.classList.contains("karu-item-tarefa--concluida")).toBe(true);
    caixas[0]!.click();
    expect(caixas[0]?.closest("li")?.classList.contains("karu-item-tarefa--concluida")).toBe(false);
    expect(marcar).toHaveBeenLastCalledWith({ texto: "Ler **a nota**", linha: 1, concluida: false });
    caixas[1]!.click();
    expect(caixas[1]?.closest("li")?.classList.contains("karu-item-tarefa--concluida")).toBe(true);
    expect(marcar).toHaveBeenLastCalledWith({ texto: "Próxima ação", linha: 2, concluida: true });
    div.remove();
  });

  it("a tarefa assíncrona só muda a linha depois do OK e restaura se a promessa falhar", async () => {
    let resolver!: (ok: boolean) => void;
    const div = renderizarEmDiv("- [ ] Primeira", { aoMarcarTarefa: () => new Promise(r => { resolver = r; }) });
    document.body.append(div);
    const cb = div.querySelector("input")!;
    cb.click(); expect(cb.indeterminate).toBe(true); expect(cb.disabled).toBe(true);
    expect(div.querySelector(".karu-item-tarefa--concluida")).toBeNull();
    resolver(false); await Promise.resolve(); await Promise.resolve();
    expect(cb.checked).toBe(false); expect(cb.indeterminate).toBe(false); expect(cb.disabled).toBe(false);
    cb.click(); resolver(true); await Promise.resolve(); await Promise.resolve();
    expect(cb.checked).toBe(true); expect(div.querySelector(".karu-item-tarefa--concluida")).not.toBeNull();
    div.remove();
  });

  it("código é focável para rolagem e preserva bytes de HTML como texto", () => {
    const div = renderizarEmDiv('```html\n<img src=x onerror="alert(1)">\n```');
    expect(div.querySelector("pre")?.tabIndex).toBe(0);
    expect(div.querySelector("code")?.textContent).toBe('<img src=x onerror="alert(1)">');
    expect(div.querySelector("img")).toBeNull();
  });

  it("cerca de quatro crases só fecha com quatro ou mais, e o bloco de dentro fica como texto", () => {
    const md = [
      "````text",
      "# Título dentro",
      "",
      "| A | B |",
      "|---|---|",
      "| 1 | 2 |",
      "",
      "```mermaid",
      "flowchart LR",
      "    A --> B",
      "```",
      "````",
      "",
      "Depois da cerca.",
    ].join("\n");
    const div = renderizarEmDiv(md);
    const codigos = div.querySelectorAll("pre code");
    expect(codigos).toHaveLength(1);
    expect(codigos[0]?.textContent).toContain("```mermaid\nflowchart LR");
    expect(codigos[0]?.textContent).toContain("| A | B |");
    expect(div.querySelector("table")).toBeNull();
    expect(div.querySelector("h1")).toBeNull();
    expect(div.querySelector("p")?.textContent).toBe("Depois da cerca.");
  });

  it("uma linha de crases com texto depois não fecha o bloco", () => {
    const div = renderizarEmDiv("```js\nconst a = 1;\n```mermaid\nainda código\n```\n\nfim");
    expect(div.querySelectorAll("pre code")).toHaveLength(1);
    expect(div.querySelector("code")?.textContent).toBe("const a = 1;\n```mermaid\nainda código");
  });

  it("crases na mesma linha não abrem bloco e não travam o parágrafo", () => {
    const div = renderizarEmDiv("antes\n```x``` no meio\ndepois");
    expect(div.querySelector("pre")).toBeNull();
    expect(div.querySelector("p")?.textContent).toBe("antes x no meio depois");
  });

  it("renderiza títulos, parágrafos, negrito, itálico, código, citação, listas, tarefas e tabelas (LF e CRLF)", () => {
    const md = [
      "# Título principal",
      "",
      "Texto com **negrito**, *itálico*, `código` e [link](https://exemplo.invalid).",
      "",
      "> Uma citação importante",
      "",
      "- Item simples",
      "- [ ] Tarefa aberta",
      "- [x] Tarefa feita",
      "",
      "1. Primeiro",
      "2. Segundo",
      "",
      "| Coluna A | Coluna B |",
      "| :--- | ---: |",
      "| valor 1 | valor 2 |",
      "",
      "```ts",
      "const x = 1;",
      "```",
    ].join("\r\n");

    const div = renderizarEmDiv(md);

    expect(div.querySelector("h1")?.textContent).toBe("Título principal");
    expect(div.querySelector("strong")?.textContent).toBe("negrito");
    expect(div.querySelector("em")?.textContent).toBe("itálico");
    expect(div.querySelector("p code")?.textContent).toBe("código");
    expect(div.querySelector("a.karu-link-externo")?.getAttribute("href")).toBe(
      "https://exemplo.invalid",
    );
    expect(div.querySelector("blockquote")?.textContent).toContain("Uma citação importante");

    const checkboxes = div.querySelectorAll<HTMLInputElement>('input[type="checkbox"]');
    expect(checkboxes).toHaveLength(2);
    expect(checkboxes[0]?.checked).toBe(false);
    expect(checkboxes[1]?.checked).toBe(true);

    expect(div.querySelectorAll("ol li")).toHaveLength(2);
    expect(div.querySelectorAll("table thead th")).toHaveLength(2);
    expect(div.querySelectorAll("table tbody td")).toHaveLength(2);
    expect(div.querySelector("pre code")?.textContent).toBe("const x = 1;");
  });

  it("resolve [[wikilinks]] existentes e sinaliza notas ausentes", () => {
    const aoNavegarNota = vi.fn();
    const div = renderizarEmDiv("Veja [[Farinhas|farinhas da casa]] e [[Inexistente]].", {
      resolverWikilink: (alvo) =>
        alvo === "Farinhas"
          ? { existe: true, caminho: "usuario1/notas/Farinhas.md" }
          : { existe: false, caminho: `${alvo}.md` },
      aoNavegarNota,
    });

    const links = div.querySelectorAll<HTMLAnchorElement>("a.karu-wikilink");
    expect(links).toHaveLength(2);
    expect(links[0]?.textContent).toBe("farinhas da casa");
    expect(links[0]?.dataset["wikilinkExiste"]).toBe("true");
    expect(links[0]?.getAttribute("href")).toBe("#/nota/usuario1/notas/Farinhas.md");

    expect(links[1]?.textContent).toBe("Inexistente");
    expect(links[1]?.dataset["wikilinkExiste"]).toBe("false");

    links[0]?.click();
    expect(aoNavegarNota).toHaveBeenCalledWith("usuario1/notas/Farinhas.md");
  });

  it("bloqueia XSS em tags HTML, atributos onerror, links javascript:/data: e wikilinks com HTML", () => {
    const mdMalicioso = [
      "# <script>alert(1)</script>",
      "",
      "<img src=x onerror=alert(1)>",
      "",
      "[clique](javascript:alert(1)) e [clique2](java\tscript:alert(2)) e [clique3](data:text/html,<svg onload=alert(3)>)",
      "",
      "[[<img onerror=alert(4)>]] e [[nota|<script>alert(5)</script>]]",
    ].join("\n");

    const div = renderizarEmDiv(mdMalicioso);

    expect(div.querySelector("script")).toBeNull();
    expect(div.querySelector("img")).toBeNull();
    expect(div.querySelector("svg")).toBeNull();
    expect(div.querySelector("[onerror]")).toBeNull();
    expect(div.querySelector("[onload]")).toBeNull();

    // Nenhum link <a> deve ter javascript:, data: ou vbscript:
    const anchors = Array.from(div.querySelectorAll("a"));
    for (const a of anchors) {
      const href = a.getAttribute("href") ?? "";
      expect(href.toLowerCase()).not.toContain("javascript:");
      expect(href.toLowerCase()).not.toContain("data:");
    }

    expect(div.querySelectorAll("span.karu-link-bloqueado")).toHaveLength(3);
    expect(div.textContent).toContain("<script>alert(1)</script>");
    expect(div.textContent).toContain("<img src=x onerror=alert(1)>");
    expect(div.textContent).toContain("<img onerror=alert(4)>");
  });

  it("abre links internos na mesma aba e força nova aba segura para variantes externas", () => {
    const md = [
      "[âncora](#secao)",
      "[interno](/notas/teste)",
      "[externo](https://externo.invalid/saida)",
      "[email](mailto:contato@exemplo.invalid)",
      "[barra1](/\\externo.invalid/saida)",
      "[barra2](\\/externo.invalid/saida)",
      "[barra3](\\\\externo.invalid/saida)",
      "[barra4](//externo.invalid/saida)",
      "[tab](/\t/externo.invalid/saida)",
      "[vb](vbscript:msgbox(1))",
      "[ctrl](\u0000//externo.invalid/saida)",
    ].join(" ");

    const div = renderizarEmDiv(md);
    const links = Array.from(div.querySelectorAll<HTMLAnchorElement>("a.karu-link-externo"));
    expect(links).toHaveLength(9);

    const ancora = links.find((a) => a.textContent === "âncora");
    const interno = links.find((a) => a.textContent === "interno");
    expect(ancora?.getAttribute("target")).toBeNull();
    expect(interno?.getAttribute("target")).toBeNull();

    const rotulosExternos = [
      "externo",
      "email",
      "barra1",
      "barra2",
      "barra3",
      "barra4",
      "tab",
    ];
    for (const rotulo of rotulosExternos) {
      const a = links.find((el) => el.textContent === rotulo);
      expect(a).toBeDefined();
      expect(a?.getAttribute("target")).toBe("_blank");
      expect(a?.getAttribute("rel")).toBe("noopener noreferrer");
    }

    const bloqueados = Array.from(div.querySelectorAll("span.karu-link-bloqueado"));
    expect(bloqueados.map((el) => el.textContent)).toEqual(["vb", "ctrl"]);
  });

  it("renderiza apenas imagens locais sob /marca/ e bloqueia URLs externas, data: e travessias", () => {
    const md = [
      "![Karu dando oi](/marca/mascote.png)",
      "![externa](https://example.com/marca/mascote.png)",
      "![dados](data:image/png;base64,AAAA)",
      "![travessia](/marca/../segredo.png)",
      "![outra-pasta](/outro/foto.png)",
      "![protocol-rel](//evil.example/marca/mascote.png)",
      "![query](/marca/mascote.png?x=1)",
      "![js](javascript:alert(1))",
    ].join("\n\n");

    const div = document.createElement("div");
    div.append(renderizarMarkdownParaDom(md));

    const imagens = Array.from(div.querySelectorAll<HTMLImageElement>("img"));
    expect(imagens).toHaveLength(1);
    expect(imagens[0]?.className).toBe("karu-imagem-marca");
    expect(imagens[0]?.getAttribute("src")).toBe("/marca/mascote.png");
    expect(imagens[0]?.getAttribute("alt")).toBe("Karu dando oi");

    expect(div.querySelectorAll("a")).toHaveLength(0);
    const bloqueadas = Array.from(div.querySelectorAll("span.karu-imagem-bloqueada"));
    expect(bloqueadas.map((el) => el.textContent)).toEqual([
      "externa",
      "dados",
      "travessia",
      "outra-pasta",
      "protocol-rel",
      "query",
      "js",
    ]);
  });
});

describe("link do anexo de uma ficha de fonte", () => {
  it("abre o arquivo guardado no próprio servidor, sem nova aba e sem rota de original", () => {
    const sha = "a".repeat(64);
    const div = renderizarEmDiv(`- **Anexo:** [Abrir arquivo](/api/v1/anexos/${sha}.pdf)\n`);
    const a = div.querySelector("a");
    expect(a?.getAttribute("href")).toBe(`/api/v1/anexos/${sha}.pdf`);
    expect(a?.textContent).toBe("Abrir arquivo");
    expect(a?.getAttribute("target")).toBeNull();
    expect(div.querySelector(".karu-link-bloqueado")).toBeNull();
  });
});

describe("links dos originais (servidor local)", () => {
  it("troca armazenamento:<relativo> pelo servidor local, com acentos e espaços codificados", () => {
    expect(urlDoOriginal("armazenamento:documentos/laudo.pdf")).toBe(
      "http://127.0.0.1:8787/documentos/laudo.pdf",
    );
    expect(urlDoOriginal("armazenamento:livros/Ação e Reação.pdf")).toBe(
      "http://127.0.0.1:8787/livros/A%C3%A7%C3%A3o%20e%20Rea%C3%A7%C3%A3o.pdf",
    );
  });

  it("não mexe em outros links e recusa caminho que sobe de pasta", () => {
    expect(urlDoOriginal("https://exemplo.invalid/a")).toBe(
      "https://exemplo.invalid/a",
    );
    expect(urlDoOriginal("file:///etc/passwd")).toBe("file:///etc/passwd");
    expect(urlDoOriginal("armazenamento:../segredo.pdf")).toBe(
      "armazenamento:../segredo.pdf",
    );
    expect(urlDoOriginal("armazenamento:a/%2e%2e/b.pdf")).toBe(
      "armazenamento:a/%2e%2e/b.pdf",
    );
  });

  it("só aceita endereço configurado se for loopback", () => {
    localStorage.setItem(
      "karu.armazenamento",
      "http://localhost:9000/qualquer",
    );
    expect(urlDoOriginal("armazenamento:a.pdf")).toBe(
      "http://localhost:9000/a.pdf",
    );
    localStorage.setItem("karu.armazenamento", "http://atacante.example:9000");
    expect(urlDoOriginal("armazenamento:a.pdf")).toBe(
      "http://127.0.0.1:8787/a.pdf",
    );
    localStorage.removeItem("karu.armazenamento");
  });

  it("o link do original abre na área de leitura, pela rota do Portal", () => {
    const div = renderizarEmDiv(
      "[Abrir](armazenamento:documentos/x.pdf)",
    );
    const a = div.querySelector("a");
    expect(a?.getAttribute("href")).toBe("#/originais/documentos/x.pdf");
    expect(a?.target).toBe("");
  });

  it("link de original inválido não vira rota", () => {
    expect(rotaDoOriginal("armazenamento:../x.pdf")).toBeNull();
    expect(rotaDoOriginal("https://exemplo.org")).toBeNull();
    expect(rotaDoOriginal("armazenamento:livros/Ação e Reação/")).toBe(
      "#/originais/livros/A%C3%A7%C3%A3o%20e%20Rea%C3%A7%C3%A3o",
    );
  });
});
