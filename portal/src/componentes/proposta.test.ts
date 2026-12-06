import { beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../voz";
import {
  montarCartaoProposta,
  type OpcoesPropostaPendente,
  type PropostaApi,
  type ResultadoAcaoProposta,
} from "./proposta";

const PROPOSTA: PropostaApi = {
  id: "p1",
  caminho: "usuario1/notas/Fermentação natural.md",
  diff: ["--- antes", "+++ depois", "@@ -22,2 +22,3 @@", " Mais uma linha.", "+- [[Padaria]]"],
  pediu_por: "usuario1",
  quando: "2026-11-19T12:00:00+00:00",
  pode_aprovar: true,
};

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="raiz"></div>';
  return document.getElementById("raiz") as HTMLElement;
}

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

function opcoes(parcial: Partial<OpcoesPropostaPendente> = {}) {
  return {
    proposta: PROPOSTA,
    aoAprovar: async (): Promise<ResultadoAcaoProposta> => ({ ok: true }),
    aoRecusar: async (): Promise<ResultadoAcaoProposta> => ({ ok: true }),
    ...parcial,
  };
}

describe("montarCartaoProposta", () => {
  beforeEach(() => {
    preparar();
  });

  it("mostra o cartão da v1: título, arquivo e mudanças recolhidas por arquivo", () => {
    const raiz = preparar();
    const limpar = montarCartaoProposta(raiz, opcoes());

    expect(raiz.querySelector(".karu-proposta-tag")?.textContent).toBe(VOZ.propostaTag);
    expect(raiz.querySelector(".karu-proposta-arquivo")?.textContent).toContain(PROPOSTA.caminho);
    const caixa = raiz.querySelector<HTMLElement>(".karu-proposta-diff-container")!;
    expect(caixa.hidden).toBe(true);
    expect(caixa.querySelector(".karu-diff-badge")?.textContent).toBe("+1 -0");
    const ver = raiz.querySelector<HTMLButtonElement>(".karu-proposta-ver")!;
    expect(ver.textContent).toBe(VOZ.propostaVerMudancas);
    ver.click();
    expect(caixa.hidden).toBe(false);
    expect(ver.textContent).toBe(VOZ.propostaOcultarMudancas);
    expect(caixa.querySelector(".diff-line-add")?.textContent).toContain("[[Padaria]]");
    expect(raiz.textContent).not.toMatch(/--- antes|\+\+\+ depois/);
    expect(raiz.querySelector(".karu-proposta-aprovar")?.textContent).toBe(VOZ.propostaAprovar);
    expect(raiz.querySelector(".karu-proposta-recusar")?.textContent).toBe(VOZ.propostaRecusar);

    limpar();
  });

  it("mostra a justificativa da triagem antes da aprovação", () => {
    const raiz = preparar();
    const proposta = { ...PROPOSTA, origem_inbox: "inbox/captura.md", justificativa: "É uma ação executável." };
    montarCartaoProposta(raiz, opcoes({ proposta }));
    expect(raiz.querySelector(".karu-proposta-justificativa")?.textContent).toBe(proposta.justificativa);
    expect(raiz.querySelector(".karu-proposta-arquivo")?.textContent).toContain(proposta.caminho);
  });

  it("aprovar chama a lógica e conclui", async () => {
    const raiz = preparar();
    const aoAprovar = vi.fn(async (): Promise<ResultadoAcaoProposta> => ({ ok: true, recibo: "r1" }));
    const limpar = montarCartaoProposta(raiz, opcoes({ aoAprovar }));

    (raiz.querySelector(".karu-proposta-aprovar") as HTMLButtonElement).click();
    await flush();

    expect(aoAprovar).toHaveBeenCalledWith("p1");
    expect(raiz.querySelector(".karu-proposta-aviso")?.textContent).toContain(VOZ.propostaAprovada);
    expect((raiz.querySelector(".karu-proposta-aprovar") as HTMLButtonElement).disabled).toBe(true);
    limpar();
  });

  it("no 409, diz que a nota mudou desde a proposta e não conclui", async () => {
    const raiz = preparar();
    const aoAprovar = vi.fn(async (): Promise<ResultadoAcaoProposta> => ({ ok: false, falha: "mudou" }));
    const limpar = montarCartaoProposta(raiz, opcoes({ aoAprovar }));

    (raiz.querySelector(".karu-proposta-aprovar") as HTMLButtonElement).click();
    await flush();

    expect(raiz.textContent).toContain(VOZ.propostaMudou);
    expect((raiz.querySelector(".karu-proposta-aprovar") as HTMLButtonElement).disabled).toBe(false);
    limpar();
  });

  it("sem poder aprovar, os botões ficam desabilitados com a dica", () => {
    const raiz = preparar();
    const limpar = montarCartaoProposta(raiz, opcoes({ proposta: { ...PROPOSTA, pode_aprovar: false } }));

    const aprovar = raiz.querySelector(".karu-proposta-aprovar") as HTMLButtonElement;
    expect(aprovar.disabled).toBe(true);
    expect(aprovar.title).toBe(VOZ.propostaNaoSua);
    limpar();
  });
});
