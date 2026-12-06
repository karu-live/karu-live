import { describe, expect, it } from "vitest";
import { extrairDataNatural } from "./data-natural";

describe("extrairDataNatural", () => {
  // Sábado, 21/11/2026
  const ref = new Date(2026, 10, 21);

  it("interpreta hoje, amanhã e depois de amanhã", () => {
    expect(extrairDataNatural("Pagar conta hoje", ref)).toEqual({
      textoLimpo: "Pagar conta",
      prazo: "2026-11-21",
      textoComPrazo: "Pagar conta 📅 2026-11-21",
    });
    expect(extrairDataNatural("Ligar para o dentista amanhã", ref)).toEqual({
      textoLimpo: "Ligar para o dentista",
      prazo: "2026-11-22",
      textoComPrazo: "Ligar para o dentista 📅 2026-11-22",
    });
    expect(extrairDataNatural("Revisar texto depois de amanhã", ref)).toEqual({
      textoLimpo: "Revisar texto",
      prazo: "2026-11-23",
      textoComPrazo: "Revisar texto 📅 2026-11-23",
    });
  });

  it("interpreta dias da semana, dia do mês e DD/MM", () => {
    expect(extrairDataNatural("Enviar relatório sexta", ref)).toEqual({
      textoLimpo: "Enviar relatório",
      prazo: "2026-11-27",
      textoComPrazo: "Enviar relatório 📅 2026-11-27",
    });
    expect(extrairDataNatural("Comprar presente dia 27", ref)).toEqual({
      textoLimpo: "Comprar presente",
      prazo: "2026-11-27",
      textoComPrazo: "Comprar presente 📅 2026-11-27",
    });
    expect(extrairDataNatural("Consulta 05/12", ref)).toEqual({
      textoLimpo: "Consulta",
      prazo: "2026-12-05",
      textoComPrazo: "Consulta 📅 2026-12-05",
    });
  });

  it("preserva frase sem data e frase que já tem 📅 AAAA-MM-DD", () => {
    expect(extrairDataNatural("Comprar aveia", ref)).toEqual({
      textoLimpo: "Comprar aveia",
      prazo: null,
      textoComPrazo: "Comprar aveia",
    });
    expect(extrairDataNatural("Fechar malas 📅 2026-12-01", ref)).toEqual({
      textoLimpo: "Fechar malas",
      prazo: "2026-12-01",
      textoComPrazo: "Fechar malas 📅 2026-12-01",
    });
  });
});
