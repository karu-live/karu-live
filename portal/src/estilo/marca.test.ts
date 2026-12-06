/**
 * Guardas de marca do Portal, lidas direto dos arquivos.
 *
 * São testes de contrato da marca: se alguém voltar a usar as cores neutras do Tailwind, trocar a
 * cor de marca no tema escuro, quebrar a UX-2 (barras de topo com alturas diferentes) ou depender
 * de CDN, o teste cai.
 */

import { readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const AQUI = dirname(fileURLToPath(import.meta.url));
const SRC = dirname(AQUI);

const PUBLICO_FONTES = join(SRC, "..", "public", "fontes");

const TOKENS = readFileSync(join(AQUI, "tokens.css"), "utf8");
const TOKENS_V1 = join(AQUI, "tokens-paridade-v1.css");
const BASE = readFileSync(join(AQUI, "base.css"), "utf8");
const FONTES = readFileSync(join(AQUI, "fontes.css"), "utf8");

function bloco(css: string, seletor: string): string {
  const marcador = `${seletor} {`;
  const indice = css.indexOf(marcador);
  if (indice === -1) {
    throw new Error(`seletor não encontrado em CSS: ${seletor}`);
  }
  const inicio = css.indexOf("{", indice);
  const fim = css.indexOf("}", inicio);
  return css.slice(inicio + 1, fim);
}

function valorDoToken(css: string, nome: string): string {
  const encontrado = new RegExp(`${nome}\\s*:\\s*([^;]+);`).exec(css);
  if (!encontrado || !encontrado[1]) {
    throw new Error(`token não encontrado: ${nome}`);
  }
  return encontrado[1].trim();
}

/** Converte um valor de CSS (`px` ou `rem`) para pixels, dado o tamanho da letra raiz. */
function paraPx(valor: string, raizPx: number): number {
  const emPx = /^([\d.]+)px$/.exec(valor);
  if (emPx && emPx[1]) return Number(emPx[1]);
  const emRem = /^([\d.]+)rem$/.exec(valor);
  if (emRem && emRem[1]) return Number(emRem[1]) * raizPx;
  throw new Error(`unidade não suportada no clamp: ${valor}`);
}

/** Avalia um `clamp(…)` para um tamanho de letra raiz (px ou rem em qualquer das três pontas). */
function avaliarClamp(valor: string, raizPx: number): number {
  const partes = /^clamp\(\s*([^,]+),\s*([^,]+),\s*([^)]+)\)$/.exec(valor);
  if (!partes || !partes[1] || !partes[2] || !partes[3]) {
    throw new Error(`clamp fora do formato esperado: ${valor}`);
  }
  const minimo = paraPx(partes[1].trim(), raizPx);
  const preferido = paraPx(partes[2].trim(), raizPx);
  const maximo = paraPx(partes[3].trim(), raizPx);
  return Math.min(Math.max(preferido, minimo), maximo);
}

function listarFontes(diretorio: string): string[] {
  const arquivos: string[] = [];
  for (const entrada of readdirSync(diretorio, { withFileTypes: true })) {
    const caminho = join(diretorio, entrada.name);
    if (entrada.isDirectory()) {
      arquivos.push(...listarFontes(caminho));
    } else if (/\.(ts|css)$/.test(entrada.name) && !entrada.name.endsWith(".test.ts")) {
      arquivos.push(caminho);
    }
  }
  return arquivos;
}

const FONTES_DO_PORTAL = listarFontes(SRC);

describe("tokens da marca", () => {
  it("define as alturas compartilhadas da UX-2 e dos rodapés", () => {
    const raiz = bloco(TOKENS, '[data-theme="light"]');
    // teto em px de propósito: a barra acompanha a letra até 64px e para
    expect(raiz).toContain("--karu-altura-barra-topo: clamp(48px, 3.5rem, 64px)");
    expect(raiz).toContain("--karu-altura-rodape: 48px");
    expect(raiz).toContain("--karu-altura-controle-topo: clamp(30px, 2rem, 40px)");
    expect(raiz).toContain("--karu-altura-controle-rodape: clamp(28px, 2rem, 36px)");
  });

  it("traz as cores oficiais do brandbook", () => {
    const raiz = bloco(TOKENS, '[data-theme="light"]');
    for (const cor of [
      "--karu-cor-primaria: #101b38",
      "--karu-cor-secundaria: #195ca0",
      "--karu-cor-ceu: #3aa6d0",
      "--karu-cor-destaque: #f19e19",
      "--karu-cor-ouro: #e4cb41",
      "--karu-cor-laranja: #d36d0d",
      "--karu-cor-verde: #5fa34a",
      "--karu-cor-texto: #0e1116",
      "--karu-cor-texto-suave: #45524b",
      "--karu-cor-texto-sutil: #8a94a6",
      "--karu-cor-fundo: #f3f4f2",
      "--karu-cor-borda: #d1deec",
    ]) {
      expect(raiz).toContain(cor);
    }
  });

  it("não troca a cor de MARCA no tema escuro", () => {
    const escuro = bloco(TOKENS, '[data-theme="dark"]');
    for (const corDeMarca of [
      "--karu-cor-primaria:",
      "--karu-cor-secundaria:",
      "--karu-cor-ceu:",
      "--karu-cor-destaque:",
      "--karu-cor-ouro:",
      "--karu-cor-laranja:",
      "--karu-cor-verde:",
    ]) {
      expect(escuro).not.toContain(corDeMarca);
    }
  });

  it("mantém a exceção aprovada do cinza da barra lateral (valor da v1)", () => {
    // O mantenedor preferiu o cinza da v1 ao neutro do brandbook. É a única cor fora do brandbook.
    expect(bloco(TOKENS, '[data-theme="light"]')).toContain("--karu-cor-barra-lateral: #f1f5f9");
    expect(bloco(TOKENS, '[data-theme="dark"]')).toContain("--karu-cor-barra-lateral: #090f1f");
    expect(bloco(TOKENS, '[data-theme="light"]')).toContain("--karu-cor-fundo-secundario: #e7e8eb");
  });

  it("usa a família do Índigo no tema escuro", () => {
    const escuro = bloco(TOKENS, '[data-theme="dark"]');
    expect(escuro).toContain("--karu-cor-superficie: #101b38");
    expect(escuro).toContain("--karu-cor-borda: #0e3358");
    expect(escuro).toContain("--karu-cor-texto: #f3f4f2");
  });
});

describe("UX-2: barras de topo com a mesma altura", () => {
  it("a barra da lateral e a barra de controle leem o mesmo token de altura", () => {
    expect(bloco(BASE, ".karu-barra-lateral-cabecalho")).toContain(
      "height: var(--karu-altura-barra-topo)",
    );
    expect(bloco(BASE, ".karu-barra-controle")).toContain("height: var(--karu-altura-barra-topo)");
  });

  it("os dois rodapés usam o mesmo token de altura", () => {
    expect(bloco(BASE, ".karu-barra-lateral-rodape")).toContain(
      "height: var(--karu-altura-rodape)",
    );
    expect(bloco(BASE, ".karu-barra-karu")).toContain("height: var(--karu-altura-rodape)");
  });
});

describe("limites de tamanho quando a letra muda", () => {
  const RAIZES = [10, 12, 14, 16, 20, 24, 32, 48];
  const TETO_BARRA = 64;
  const PISO_BARRA = 48;
  const TETO_CONTROLE = 40;
  const TETO_CONTROLE_RODAPE = 36;

  const alturaTopo = valorDoToken(TOKENS, "--karu-altura-barra-topo");
  const alturaControle = valorDoToken(TOKENS, "--karu-altura-controle-topo");
  const alturaControleRodape = valorDoToken(TOKENS, "--karu-altura-controle-rodape");
  const fonteControle = valorDoToken(TOKENS, "--karu-fonte-controle");

  it("a barra de topo acompanha a letra e para no teto, sem crescer sem limite", () => {
    for (const raiz of RAIZES) {
      const altura = avaliarClamp(alturaTopo, raiz);
      expect(altura).toBeGreaterThanOrEqual(PISO_BARRA);
      expect(altura).toBeLessThanOrEqual(TETO_BARRA);
    }
    // acompanha a letra na faixa do meio…
    expect(avaliarClamp(alturaTopo, 16)).toBe(56);
    // …e trava no teto quando a letra fica grande
    expect(avaliarClamp(alturaTopo, 24)).toBe(TETO_BARRA);
    expect(avaliarClamp(alturaTopo, 48)).toBe(TETO_BARRA);
    expect(avaliarClamp(alturaTopo, 10)).toBe(PISO_BARRA);
  });

  it("os controles da barra de topo cabem na barra em qualquer tamanho de letra", () => {
    for (const raiz of RAIZES) {
      expect(avaliarClamp(alturaControle, raiz)).toBeGreaterThanOrEqual(30);
      expect(avaliarClamp(alturaControle, raiz)).toBeLessThanOrEqual(TETO_CONTROLE);
      expect(avaliarClamp(alturaControle, raiz)).toBeLessThanOrEqual(PISO_BARRA);
    }
  });

  it("o botão do rodapé tem tamanho máximo e mínimo, e cabe no rodapé", () => {
    for (const raiz of RAIZES) {
      const altura = avaliarClamp(alturaControleRodape, raiz);
      expect(altura).toBeGreaterThanOrEqual(28);
      expect(altura).toBeLessThanOrEqual(TETO_CONTROLE_RODAPE);
      expect(altura).toBeLessThanOrEqual(48);
    }
    expect(bloco(BASE, ".karu-barra-karu .karu-botao")).toContain(
      "height: var(--karu-altura-controle-rodape)",
    );
    expect(bloco(BASE, ".karu-barra-karu-campo")).toContain(
      "height: var(--karu-altura-controle-rodape)",
    );
  });

  it("a fonte dos controles também tem teto", () => {
    // o teto precisa ser em px; em rem ele cresceria junto com a letra
    expect(fonteControle).toMatch(/,\s*\d+px\)$/);
    expect(avaliarClamp(fonteControle, 16)).toBeCloseTo(14, 1);
    expect(avaliarClamp(fonteControle, 32)).toBe(16);
    expect(avaliarClamp(fonteControle, 48)).toBe(16);
    // em letra pequena ela encolhe junto (nunca some)
    expect(avaliarClamp(fonteControle, 10)).toBeGreaterThanOrEqual(8);
  });

  it("os controles da barra de topo leem o token com teto", () => {
    for (const seletor of [".karu-busca-entrada", ".karu-icone-botao", ".karu-seletor"]) {
      expect(bloco(BASE, seletor)).toContain("height: var(--karu-altura-controle-topo)");
    }
  });
});

describe("fontes da marca, sem CDN", () => {
  it("declara Inter e JetBrains Mono a partir do próprio servidor", () => {
    expect(FONTES).toContain('@font-face');
    expect(FONTES).toContain('font-family: "Inter"');
    expect(FONTES).toContain('font-family: "JetBrains Mono"');
    expect(FONTES).toContain('url("/fontes/inter.woff2")');
    expect(FONTES).toContain('url("/fontes/jetbrains-mono.woff2")');
    expect(FONTES).toContain("font-display: swap");
  });

  it("não carrega nada de fonte remota", () => {
    expect(FONTES).not.toContain("googleapis");
    expect(FONTES).not.toContain("gstatic");
    expect(FONTES).not.toContain("https://");
  });

  it("leva a licença OFL de cada fonte junto dos arquivos", () => {
    for (const licenca of ["OFL-Inter.txt", "OFL-JetBrainsMono.txt"]) {
      const texto = readFileSync(join(PUBLICO_FONTES, licenca), "utf8");
      expect(texto).toContain("SIL OPEN FONT LICENSE Version 1.1");
      expect(texto).toContain("Copyright");
    }
  });
});

describe("paleta de comparação do workspace", () => {
  it("reproduz os neutros da v1 nos dois temas sem alterar os tokens oficiais", () => {
    const v1 = readFileSync(TOKENS_V1, "utf8");
    const claro = bloco(v1, '[data-theme="light"]');
    const escuro = bloco(v1, '[data-theme="dark"]');
    expect(valorDoToken(claro, "--karu-v1-fundo")).toBe("#f8fafc");
    expect(valorDoToken(claro, "--karu-v1-borda")).toBe("#cbd5e1");
    expect(valorDoToken(claro, "--karu-v1-texto")).toBe("#0f172a");
    expect(valorDoToken(escuro, "--karu-v1-fundo")).toBe("#0b1120");
    expect(valorDoToken(escuro, "--karu-v1-superficie")).toBe("#0f172a");
    expect(valorDoToken(escuro, "--karu-v1-secundaria")).toBe("#38bdf8");
    const moldura = readFileSync(join(AQUI, "moldura.css"), "utf8");
    expect(bloco(moldura, ".karu-layout")).toContain("--karu-cor-borda: var(--karu-v1-borda)");
    expect(moldura).not.toMatch(/#[0-9a-f]{3,8}\b/i);
  });
});

describe("cores da v1 confinadas aos tokens de paridade", () => {
  // `#f1f5f9` e `#090f1f` saíram da lista: são a exceção aprovada do cinza da barra lateral,
  // presa lá em cima por um teste próprio.
  const DESVIO = [
    "#f8fafc",
    "#cbd5e1",
    "#0f172a",
    "#334155",
    "#64748b",
    "#38bdf8",
    "#1e293b",
    "#0b1120",
    "#94a3b8",
    "#e2e8f0",
  ];

  it("nenhum componente fixa a paleta fora dos tokens dedicados", () => {
    for (const arquivo of FONTES_DO_PORTAL) {
      const fonte = readFileSync(arquivo, "utf8").toLowerCase();
      // Decisão de paridade de 19/11: os neutros da v1 só entram nos tokens
      // dedicados à comparação, nunca espalhados pelos componentes.
      const conteudo = arquivo === TOKENS_V1
        ? fonte.replace(/--karu-v1-(?:fundo|superficie|fundo-secundario|borda|texto|texto-suave|texto-sutil|secundaria):\s*#[0-9a-f]{6};/g, "")
        : fonte;
      for (const cor of DESVIO) {
        expect(conteudo.includes(cor), `${arquivo} usa a cor fora da marca ${cor}`).toBe(false);
      }
    }
  });
});

/** Lê os tipos de chunk de um PNG, para pegar `tEXt`/`zTXt`/`iTXt` sem depender de `identify`. */
function tiposDeChunkPng(bytes: Buffer): string[] {
  const tipos: string[] = [];
  let pos = 8; // assinatura de 8 bytes
  while (pos + 8 <= bytes.length) {
    const tamanho = bytes.readUInt32BE(pos);
    const tipo = bytes.toString("ascii", pos + 4, pos + 8);
    tipos.push(tipo);
    if (tipo === "IEND") break;
    pos += 12 + tamanho; // tamanho(4) + tipo(4) + dados + crc(4)
  }
  return tipos;
}

const PUBLICO_MARCA = join(SRC, "..", "public", "marca");

/** Limpeza pedida pelo portão da marca: SVG sem `<style>`/`<script>` e PNG sem chunk de texto. */
describe("assets de marca em public/", () => {
  const arquivos = readdirSync(PUBLICO_MARCA).filter((nome) => /\.(svg|png)$/i.test(nome));

  it("há assets para conferir", () => {
    expect(arquivos.length).toBeGreaterThanOrEqual(6);
  });

  it("SVG sem <style> nem <script> (a CSP bloqueia)", () => {
    for (const nome of arquivos.filter((n) => n.endsWith(".svg"))) {
      const texto = readFileSync(join(PUBLICO_MARCA, nome), "utf8");
      expect(/<style[\s>]/i.test(texto), `${nome} tem <style>`).toBe(false);
      expect(/<script[\s>]/i.test(texto), `${nome} tem <script>`).toBe(false);
    }
  });

  it("PNG sem chunks de texto (tEXt/zTXt/iTXt)", () => {
    const deTexto = ["tEXt", "zTXt", "iTXt"];
    for (const nome of arquivos.filter((n) => n.endsWith(".png"))) {
      const tipos = tiposDeChunkPng(readFileSync(join(PUBLICO_MARCA, nome)));
      for (const tipo of deTexto) {
        expect(tipos, `${nome} tem chunk ${tipo}`).not.toContain(tipo);
      }
    }
  });
});
