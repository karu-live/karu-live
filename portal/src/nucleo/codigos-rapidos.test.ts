import { expect, it } from "vitest";
import { criarClienteHttpReal } from "./cliente-http";
import { lerCodigosRapidos } from "./codigos-rapidos";

it("lê a tabela de códigos da API para a caixa do Portal", async () => {
  const tabela = {
    versao: 1,
    codigos: Object.fromEntries(["#", "$", "@", "%"].map((chave) => [chave, { acao: chave, descricao: chave }])),
  };
  const http = criarClienteHttpReal({
    fetchImpl: async (caminho) => {
      expect(caminho).toBe("/api/v1/codigos-rapidos");
      return new Response(JSON.stringify(tabela), { status: 200 });
    },
  });
  expect(await lerCodigosRapidos(http)).toEqual(tabela);
});
