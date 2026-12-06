/**
 * Guardas de construção do DOM: o Portal nunca injeta HTML, nunca monta `style=` por texto e nunca
 * depende de CDN. São as três restrições técnicas da v2 que mais fácil se quebram sem querer.
 */

import { readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const SRC = dirname(fileURLToPath(import.meta.url));

/** Tira comentários para a guarda olhar só o que o código faz (o `//` de URL fica de fora). */
function semComentarios(conteudo: string): string {
  return conteudo.replace(/\/\*[\s\S]*?\*\//g, " ").replace(/(^|[^:])\/\/.*$/gm, "$1");
}

function listarFontes(diretorio: string): string[] {
  const arquivos: string[] = [];
  for (const entrada of readdirSync(diretorio, { withFileTypes: true })) {
    const caminho = join(diretorio, entrada.name);
    if (entrada.isDirectory()) {
      arquivos.push(...listarFontes(caminho));
    } else if (entrada.name.endsWith(".ts") && !entrada.name.endsWith(".test.ts")) {
      arquivos.push(caminho);
    }
  }
  return arquivos;
}

const FONTES = listarFontes(SRC);

describe("construção do DOM", () => {
  it("há fontes suficientes para a guarda valer", () => {
    expect(FONTES.length).toBeGreaterThan(10);
  });

  it("nenhuma fonte injeta HTML", () => {
    const proibidos = [
      "innerHTML",
      "outerHTML",
      "insertAdjacentHTML",
      "createContextualFragment",
      "document.write",
    ];
    for (const arquivo of FONTES) {
      const conteudo = semComentarios(readFileSync(arquivo, "utf8"));
      for (const proibido of proibidos) {
        expect(conteudo.includes(proibido), `${arquivo} usa ${proibido}`).toBe(false);
      }
    }
  });

  it("nenhuma fonte monta atributo style por texto (a CSP bloqueia)", () => {
    for (const arquivo of FONTES) {
      const conteudo = semComentarios(readFileSync(arquivo, "utf8"));
      expect(conteudo.includes('style="'), `${arquivo} monta style= por texto`).toBe(false);
    }
  });

  it("nenhuma fonte depende de CDN", () => {
    const proibidos = ["fonts.googleapis", "fonts.gstatic", "cdn.", "unpkg", "jsdelivr"];
    for (const arquivo of FONTES) {
      const conteudo = readFileSync(arquivo, "utf8").toLowerCase();
      for (const proibido of proibidos) {
        expect(conteudo.includes(proibido), `${arquivo} cita ${proibido}`).toBe(false);
      }
    }
  });
});
