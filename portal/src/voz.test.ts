/** Guardas da voz da marca no microcopy do Portal. */

import { describe, expect, it } from "vitest";
import { VOZ } from "./voz";

function juntarTextos(valor: unknown, destino: string[] = []): string[] {
  if (typeof valor === "string") {
    destino.push(valor);
  } else if (valor && typeof valor === "object") {
    for (const item of Object.values(valor)) {
      juntarTextos(item, destino);
    }
  }
  return destino;
}

const TEXTOS = juntarTextos(VOZ);

describe("voz da marca", () => {
  it("tem bastante microcopy para valer a pena conferir", () => {
    expect(TEXTOS.length).toBeGreaterThan(30);
  });

  it("nunca usa artigo definido antes de Karu (nome próprio invariável)", () => {
    for (const texto of TEXTOS) {
      expect(texto, `texto com artigo antes de Karu: ${texto}`).not.toMatch(/\b[oa]s? Karu\b/);
    }
  });

  it("nunca usa termo derrotista nem clichê vazio", () => {
    const proibidos = [
      "desista",
      "não dá",
      "difícil demais",
      "não vai dar certo",
      "revolucionário",
      "melhor do mundo",
    ];
    for (const texto of TEXTOS) {
      const minusculo = texto.toLowerCase();
      for (const proibido of proibidos) {
        expect(minusculo.includes(proibido), `termo proibido "${proibido}": ${texto}`).toBe(false);
      }
    }
  });

  it("guarda a assinatura e o lema da marca", () => {
    expect(VOZ.nome).toBe("Karu");
    expect(VOZ.assinatura).toBe("🦜");
    expect(VOZ.lema).toBe("Cresce com você, não por você.");
  });

  it("não deixa texto de andaime de desenvolvimento na cara do usuário", () => {
    const andaimes = ["v2", "esqueleto", "rota", "framework", "typescript", "testar rota"];
    for (const texto of TEXTOS) {
      const minusculo = texto.toLowerCase();
      for (const andaime of andaimes) {
        expect(minusculo.includes(andaime), `andaime "${andaime}" em: ${texto}`).toBe(false);
      }
    }
  });
});
