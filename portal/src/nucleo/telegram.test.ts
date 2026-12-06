import { beforeEach, describe, expect, it } from "vitest";
import contratoArvore from "../../../tests/contrato/fixtures/api-arvore.json";
import contratoSessao from "../../../tests/contrato/fixtures/api-sessao.json";
import contratoTelegramCodigo from "../../../tests/contrato/fixtures/api-telegram-codigo.json";
import contratoTelegramVinculo from "../../../tests/contrato/fixtures/api-telegram-vinculo.json";
import { iniciarPortal } from "../aplicacao";
import { VOZ } from "../voz";
import { ehCodigoTelegramApi, ehVinculoTelegramApi } from "./api";
import { criarClienteHttpReal } from "./cliente-http";
import {
  conferirVinculoTelegram,
  desvincularTelegram,
  gerarCodigoTelegram,
} from "./telegram";

async function aguardarMicrotarefas(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
}

describe("lógica de vínculo com o Telegram", () => {
  beforeEach(() => {
    document.body.innerHTML = '<main id="app"></main>';
    window.location.hash = "";
    window.localStorage.clear();
  });

  it("valida contratos de vínculo e código e recusa formatos inválidos", () => {
    expect(ehVinculoTelegramApi(contratoTelegramVinculo)).toBe(true);
    expect(ehVinculoTelegramApi({ vinculado: "nao" })).toBe(false);

    expect(ehCodigoTelegramApi(contratoTelegramCodigo)).toBe(true);
    expect(ehCodigoTelegramApi({ codigo: "ABCD-EFGH" })).toBe(false);
  });

  it("mapeia falhas e propaga 401 nas chamadas de vínculo", async () => {
    const http401 = criarClienteHttpReal({
      fetchImpl: async () => new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 }),
    });
    await expect(conferirVinculoTelegram(http401)).rejects.toMatchObject({ tipo: "nao_autorizado" });
    await expect(gerarCodigoTelegram(http401)).rejects.toMatchObject({ tipo: "nao_autorizado" });
    await expect(desvincularTelegram(http401)).rejects.toMatchObject({ tipo: "nao_autorizado" });

    const http429 = criarClienteHttpReal({ fetchImpl: async () => new Response("{}", { status: 429 }) });
    expect(await gerarCodigoTelegram(http429)).toEqual({ ok: false, falha: "limite" });

    const httpRede = criarClienteHttpReal({
      fetchImpl: async () => {
        throw new Error("rede");
      },
    });
    expect(await desvincularTelegram(httpRede)).toEqual({ ok: false, falha: "semResposta" });
  });

  it("integra Telegram no menu da pessoa: gera código sem vazar, desvincula com confirmação e trata 401", async () => {
    let vinculado = false;
    let sessaoAtiva = true;
    const chamadas: string[] = [];

    const http = criarClienteHttpReal({
      fetchImpl: async (input, init) => {
        const url = typeof input === "string" ? input : input.toString();
        const metodo = init?.method ?? "GET";
        chamadas.push(`${metodo} ${url}`);

        if (url === "/api/v1/sessao" && metodo === "GET") {
          return sessaoAtiva
            ? new Response(JSON.stringify(contratoSessao), { status: 200 })
            : new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 });
        }
        if (url === "/api/v1/cofre/arvore") {
          return new Response(JSON.stringify(contratoArvore), { status: 200 });
        }
        if (url === "/api/v1/telegram/vinculo") {
          if (!sessaoAtiva) {
            return new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 });
          }
          if (metodo === "GET") {
            return new Response(JSON.stringify({ vinculado }), { status: 200 });
          }
          if (metodo === "POST") {
            return new Response(JSON.stringify(contratoTelegramCodigo), { status: 200 });
          }
          if (metodo === "DELETE") {
            vinculado = false;
            return new Response(JSON.stringify({ ok: true }), { status: 200 });
          }
        }
        return new Response("{}", { status: 404 });
      },
    });

    const app = document.getElementById("app") as HTMLElement;
    const destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    const botaoPessoa = app.querySelector(".karu-pessoa-botao") as HTMLButtonElement;
    const botaoTelegram = app.querySelector(".karu-pessoa-telegram") as HTMLButtonElement;
    expect(botaoTelegram.classList.contains("karu-oculto")).toBe(false);

    // 1) Sem vínculo: gera código e não grava em localStorage nem URL
    botaoPessoa.click();
    botaoTelegram.click();
    await aguardarMicrotarefas();

    const dialogo = app.querySelector('[role="dialog"]') as HTMLElement;
    expect(dialogo).not.toBeNull();
    const botaoGerar = Array.from(dialogo.querySelectorAll("button")).find(
      (b) => b.textContent === VOZ.telegramGerar,
    ) as HTMLButtonElement;
    expect(botaoGerar).toBeDefined();
    botaoGerar.click();
    await aguardarMicrotarefas();

    expect(chamadas).toContain("POST /api/v1/telegram/vinculo");
    expect(dialogo.textContent).toContain(contratoTelegramCodigo.codigo);
    expect(window.localStorage.length).toBe(0);
    expect(window.location.href).not.toContain(contratoTelegramCodigo.codigo);
    (dialogo.querySelector(".karu-telegram-fechar") as HTMLButtonElement).click();

    // 2) Com vínculo: desvincula com confirmação
    vinculado = true;
    botaoPessoa.click();
    botaoTelegram.click();
    await aguardarMicrotarefas();

    const dialogo2 = app.querySelector('[role="dialog"]') as HTMLElement;
    const botaoDesvincular = Array.from(dialogo2.querySelectorAll("button")).find(
      (b) => b.textContent === VOZ.telegramDesvincular,
    ) as HTMLButtonElement;
    botaoDesvincular.click();

    const botaoConfirmar = Array.from(dialogo2.querySelectorAll("button")).find(
      (b) => b.textContent === VOZ.telegramDesvincularConfirmar,
    ) as HTMLButtonElement;
    botaoConfirmar.click();
    await aguardarMicrotarefas();

    expect(chamadas).toContain("DELETE /api/v1/telegram/vinculo");
    expect(dialogo2.textContent).toContain(VOZ.telegramGerar);
    (dialogo2.querySelector(".karu-telegram-fechar") as HTMLButtonElement).click();

    // 3) 401 ao abrir diálogo leva à tela de sessão expirada
    sessaoAtiva = false;
    botaoPessoa.click();
    botaoTelegram.click();
    await aguardarMicrotarefas();

    expect(app.querySelector('[data-tela="sessao-expirada"]')).not.toBeNull();
    expect(app.querySelector('[role="dialog"]')).toBeNull();

    destruir();
  });
});
