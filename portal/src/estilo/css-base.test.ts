/** Regressão da integração: blocos abertos não podem engolir outros componentes. */
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

function ler(nome: string): string {
  return readFileSync(new URL(nome, import.meta.url), "utf8");
}

describe("estrutura das folhas de estilo", () => {
  it("mantém tarefas, diálogos, acesso e conversa no nível raiz do CSS", () => {
    const estilo = document.createElement("style");
    estilo.textContent = ler("base.css");
    document.head.append(estilo);
    try {
      expect(estilo.sheet).not.toBeNull();
      const seletores = Array.from(estilo.sheet!.cssRules)
        .filter((r): r is CSSStyleRule => "selectorText" in r)
        .map((r) => r.selectorText);
      for (const seletor of [".karu-tarefas-grupo-cabecalho", ".karu-esqueci", ".karu-dialogo-fundo", ".karu-dialogo-cabecalho", ".karu-tarefas-item--projeto", ".karu-aviso-convite-texto", ".karu-conversa"]) {
        expect(seletores, seletor).toContain(seletor);
      }
    } finally { estilo.remove(); }
  });

  it("a aba não selecionada permanece oculta apesar de o painel usar grid", () => {
    const estilo = document.createElement("style");
    estilo.textContent = ler("tarefas.css");
    const painel = document.createElement("div");
    painel.className = "karu-tarefas-grade";
    painel.hidden = true;
    document.head.append(estilo);
    document.body.append(painel);
    try { expect(getComputedStyle(painel).display).toBe("none"); }
    finally { estilo.remove(); painel.remove(); }
  });

  it("histórico oculto continuam fora do layout do chat", () => {
    const estilo = document.createElement("style"); estilo.textContent = ler("conversa.css");
    document.head.append(estilo);
    try {
      for (const classe of ["karu-historico-conversas", "karu-nova-conversa-rodape"]) {
        const el = document.createElement("div"); el.className = classe; el.hidden = true; document.body.append(el);
        expect(getComputedStyle(el).display, classe).toBe("none"); el.remove();
      }
    } finally { estilo.remove(); }
  });

  it("painel de apoio mantém altura fixa com rolagem interna no corpo e oculta quando fechado", () => {
    const estilo = document.createElement("style");
    estilo.textContent = ler("painel-apoio.css");
    document.head.append(estilo);
    const envoltorio = document.createElement("div");
    envoltorio.className = "karu-painel-apoio-envoltorio";
    const corpo = document.createElement("div");
    corpo.className = "karu-painel-apoio-corpo";
    document.body.append(envoltorio, corpo);
    try {
      const altura = parseFloat(getComputedStyle(envoltorio).height);
      expect(altura).toBeGreaterThanOrEqual(220);
      expect(altura).toBeCloseTo(Math.max(220, window.innerHeight * 0.4), 1);
      expect(getComputedStyle(corpo).overflowY).toBe("auto");
      envoltorio.hidden = true;
      expect(getComputedStyle(envoltorio).display).toBe("none");
    } finally {
      estilo.remove();
      envoltorio.remove();
      corpo.remove();
    }
  });

  it("leitura e editor da nota compartilham largura ampla (teto 1600px) e margem lateral não-zero", () => {
    const estilo = document.createElement("style");
    estilo.textContent = `${ler("leitura-nota.css")}\n${ler("editor-nota.css")}`;
    document.head.append(estilo);
    const leitura = document.createElement("div");
    leitura.className = "karu-leitura";
    const nota = document.createElement("article");
    nota.className = "karu-artigo";
    nota.dataset["tela"] = "nota";
    leitura.append(nota);
    const edicao = document.createElement("article");
    edicao.className = "karu-artigo karu-artigo--edicao";
    edicao.dataset["tela"] = "nota";
    const editor = document.createElement("div");
    editor.className = "karu-editor";
    edicao.append(editor);
    document.body.append(leitura, edicao);
    try {
      expect(getComputedStyle(nota).maxWidth).toBe("1600px");
      expect(getComputedStyle(edicao).maxWidth).toBe("1600px");
      expect(getComputedStyle(editor).maxWidth).toBe("100%");
      expect(parseFloat(getComputedStyle(nota).paddingLeft)).toBeGreaterThan(0);
      expect(getComputedStyle(edicao).paddingLeft).toBe(getComputedStyle(nota).paddingLeft);
      expect(parseFloat(getComputedStyle(leitura).paddingLeft)).toBeGreaterThan(0);
      expect(parseFloat(getComputedStyle(leitura).paddingRight)).toBeGreaterThan(0);
    } finally {
      estilo.remove();
      leitura.remove();
      edicao.remove();
    }
  });

  it("barra superior alinha borda direita com o rodapé e amplia a busca em 20%", () => {
    const estilo = document.createElement("style");
    estilo.textContent = `${ler("tokens.css")}\n${ler("tokens-paridade-v1.css")}\n${ler("base.css")}\n${ler("moldura.css")}`;
    document.head.append(estilo);
    const barra = document.createElement("header");
    barra.className = "karu-barra-controle";
    const acoes = document.createElement("div");
    acoes.className = "karu-barra-controle-acoes";
    const busca = document.createElement("div");
    busca.className = "karu-busca-slot";
    acoes.append(busca);
    barra.append(acoes);
    const rodape = document.createElement("div");
    rodape.className = "karu-barra-karu";
    const entrada = document.createElement("div");
    entrada.className = "karu-barra-karu-entrada";
    rodape.append(entrada);
    document.body.append(barra, rodape);
    try {
      const folgaTopo = parseFloat(getComputedStyle(barra).paddingRight);
      const folgaRodape =
        parseFloat(getComputedStyle(rodape).paddingRight) +
        parseFloat(getComputedStyle(entrada).paddingRight) +
        1;
      expect(folgaTopo).toBeCloseTo(folgaRodape, 1);
      expect(parseFloat(getComputedStyle(busca).width)).toBe(264);
    } finally {
      estilo.remove();
      barra.remove();
      rodape.remove();
    }
  });

  it("mapa posiciona controles de zoom no canto superior direito e reduz altura do grafo", () => {
    const estilo = document.createElement("style");
    estilo.textContent = ler("mapa.css");
    document.head.append(estilo);
    const container = document.createElement("div");
    container.className = "karu-grafo-container";
    const controles = document.createElement("div");
    controles.className = "karu-grafo-controles";
    container.append(controles);
    document.body.append(container);
    try {
      expect(getComputedStyle(controles).top).toBe("14px");
      expect(getComputedStyle(controles).right).toBe("16px");
      expect(getComputedStyle(controles).bottom).toBe("auto");
      expect(getComputedStyle(container).minHeight).toBe("336px");
    } finally {
      estilo.remove();
      container.remove();
    }
  });
});
