import { describe, expect, it } from "vitest";
import { saudacao } from "./saudacao";

describe("saudacao", () => {
  it("usa o nome sem espaços sobrando", () => {
    expect(saudacao("  usuario1 ")).toBe("Olá, usuario1! 🦜");
  });

  it("recusa nome vazio", () => {
    expect(() => saudacao("   ")).toThrow("nome vazio");
  });
});
