import { describe, expect, it, vi } from "vitest";
import { criarEstado } from "./estado";

describe("criarEstado", () => {
  it("inicia com valores padrão e notifica assinantes ao atualizar", () => {
    const estado = criarEstado();
    expect(estado.obter()).toEqual({
      tema: "light",
      ambientes: [{ id: "compartilhado", rotulo: "compartilhado" }],
      rotaAtual: "/inicio",
      pessoa: null,
    });

    const ouvinte = vi.fn();
    const cancelar = estado.assinar(ouvinte);

    estado.atualizar({ tema: "dark" });
    expect(ouvinte).toHaveBeenCalledTimes(1);
    expect(estado.obter().tema).toBe("dark");

    cancelar();
    estado.atualizar({ tema: "light" });
    expect(ouvinte).toHaveBeenCalledTimes(1);
  });

  it("aceita identificadores de ambiente livres além dos exemplos da fixture", () => {
    const estado = criarEstado({
      ambientes: [
        { id: "compartilhado", rotulo: "compartilhado" },
        { id: "membro_sul", rotulo: "Membro Sul" },
      ],
    });
    expect(estado.obter().ambientes).toHaveLength(2);
    expect(estado.obter().ambientes[1]?.id).toBe("membro_sul");
  });
});
