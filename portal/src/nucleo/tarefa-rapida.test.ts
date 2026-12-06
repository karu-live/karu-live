import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import arvore from "../../../tests/contrato/fixtures/api-arvore.json";
import sessao from "../../../tests/contrato/fixtures/api-sessao.json";
import { iniciarPortal } from "../aplicacao";
import { VOZ } from "../voz";
import { ROTA_API_TAREFAS_ADICIONAR } from "./api";
import { criarClienteHttpReal, ErroClienteHttp } from "./cliente-http";
import { adicionarTarefaRapida } from "./tarefa-rapida";

const GRAVADA = {
  caminho: "usuario1/tarefas.md", versao: "a".repeat(64), recibo: "b".repeat(32), alterou: true,
};
const DETALHE_PROJETO = "Projeto ou área não encontrado.";
const DETALHE_AMBIGUO =
  "Tag ambígua. Fichas encontradas: operacao, karu-portal. Use um apelido ou nome mais específico.";
const PEDIDO = { texto: "Comprar aveia amanhã", ambiente: "usuario1" };
const resposta = (dados: unknown, status = 200): Response =>
  new Response(JSON.stringify(dados), { status, headers: { "Content-Type": "application/json" } });

let parar: (() => void) | undefined;
beforeEach(() => {
  document.body.innerHTML = '<div id="app"></div>';
  window.location.hash = "#/inicio";
  window.localStorage.clear();
});
afterEach(() => { parar?.(); parar = undefined; });

describe("tarefa rápida", () => {
  it("envia o texto original para o servidor interpretar a data, com credenciais da sessão", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(resposta(GRAVADA, 201));
    const resultado = await adicionarTarefaRapida(criarClienteHttpReal({ fetchImpl }), PEDIDO);
    expect(resultado).toEqual({ ok: true, caminho: GRAVADA.caminho });
    expect(fetchImpl).toHaveBeenCalledWith(ROTA_API_TAREFAS_ADICIONAR, expect.objectContaining({
      method: "POST", credentials: "same-origin", body: JSON.stringify(PEDIDO),
    }));
  });

  it("retorna a lista de itens quando o servidor grava várias tarefas de uma fala", async () => {
    const varias = {
      ...GRAVADA,
      itens: [
        { caminho: "compartilhado/lembretes_casa.md", versao: "a".repeat(64), recibo: "1".repeat(32), texto: "Comprar leite" },
        { caminho: "usuario1/tarefas.md", versao: "a".repeat(64), recibo: "2".repeat(32), texto: "Ligar para o médico" },
      ],
    };
    const fetchImpl = vi.fn().mockResolvedValue(resposta(varias, 201));
    const resultado = await adicionarTarefaRapida(criarClienteHttpReal({ fetchImpl }), {
      texto: "Comprar leite e ligar para o médico",
      ambiente: "usuario1",
    });
    expect(resultado).toEqual({
      ok: true,
      caminho: GRAVADA.caminho,
      itens: [
        { caminho: "compartilhado/lembretes_casa.md", recibo: "1".repeat(32), texto: "Comprar leite" },
        { caminho: "usuario1/tarefas.md", recibo: "2".repeat(32), texto: "Ligar para o médico" },
      ],
    });
  });

  it("traduz ambiguidade de data e recusa sucesso sem recibo", async () => {
    const fetchImpl = vi.fn()
      .mockResolvedValueOnce(resposta({ codigo: "data_ambigua" }, 400))
      .mockResolvedValueOnce(resposta({ ...GRAVADA, recibo: null }))
      .mockResolvedValueOnce(resposta({ ...GRAVADA, alterou: false }));
    const http = criarClienteHttpReal({ fetchImpl });
    expect(await adicionarTarefaRapida(http, PEDIDO)).toEqual({ ok: false, erro: VOZ.apoioTarefaRapidaDataAmbigua });
    expect(await adicionarTarefaRapida(http, PEDIDO)).toEqual({ ok: false, erro: VOZ.apoioTarefaRapidaErro });
    expect(await adicionarTarefaRapida(http, PEDIDO)).toEqual({ ok: false, erro: VOZ.apoioTarefaRapidaErro });
  });

  it("prefere o detalhe do servidor mesmo na ambiguidade", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(resposta({
      codigo: "data_ambigua", detail: "Indique uma só data para a tarefa.",
    }, 400));
    expect(await adicionarTarefaRapida(criarClienteHttpReal({ fetchImpl }), PEDIDO)).toEqual({
      ok: false, erro: "Erro ao adicionar: Indique uma só data para a tarefa.",
    });
  });

  it.each([
    [400, { detail: [] }],
    [400, { detail: " " }],
    [422, { detail: DETALHE_PROJETO }],
    [500, { detail: DETALHE_PROJETO }],
  ])("só usa detalhe textual de 400 (%s, %j)", async (status, dados) => {
    const http = criarClienteHttpReal({ fetchImpl: vi.fn().mockResolvedValue(resposta(dados, status)) });
    expect(await adicionarTarefaRapida(http, PEDIDO)).toEqual({ ok: false, erro: VOZ.apoioTarefaRapidaErro });
  });

  it("propaga 401 para o fluxo da sessão", async () => {
    const http = criarClienteHttpReal({ fetchImpl: vi.fn().mockResolvedValue(resposta({}, 401)) });
    await expect(adicionarTarefaRapida(http, PEDIDO)).rejects.toBeInstanceOf(ErroClienteHttp);
  });

  it.each([
    { status: 201, texto: PEDIDO.texto, detail: "" },
    { status: 400, texto: "fazer algo bem rápido hoje @estante", detail: DETALHE_PROJETO },
    { status: 400, texto: "Conferir medidas @karu", detail: DETALHE_AMBIGUO },
    {
      status: 400, texto: "Conferir medidas @casa",
      detail: "O cofre não tem um ambiente compartilhado para as tarefas da casa.",
    },
    { status: 401, texto: PEDIDO.texto, detail: "" },
  ])("liga a aba real do ? e trata resposta $status $detail", async ({ status, texto, detail }) => {
    let concluir!: (valor: Response) => void;
    const chamadas: string[] = [];
    const fetchImpl = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      const url = String(input);
      if (url === "/api/v1/sessao") return resposta(sessao);
      if (url === "/api/v1/cofre/arvore") return resposta(arvore);
      if (url === ROTA_API_TAREFAS_ADICIONAR) {
        chamadas.push(String(init?.body));
        return await new Promise<Response>((resolve) => { concluir = resolve; });
      }
      return resposta({}, 404);
    });
    const app = document.getElementById("app")!;
    parar = iniciarPortal(app, { http: criarClienteHttpReal({ fetchImpl }) });
    await vi.waitFor(() => expect(app.querySelector('[data-aba-id="tarefa-rapida"]')).not.toBeNull());
    const aba = app.querySelector<HTMLButtonElement>('[data-aba-id="tarefa-rapida"]')!;
    expect(aba.disabled).toBe(false);
    aba.click();
    const form = app.querySelector<HTMLFormElement>(".karu-painel-apoio-tarefa-form")!;
    const campo = app.querySelector<HTMLInputElement>(".karu-painel-apoio-tarefa-campo")!;
    const seletor = form.querySelector<HTMLSelectElement>("select")!;
    expect(seletor.value).toBe("auto");
    campo.value = texto;
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    expect(chamadas).toEqual([JSON.stringify({ ...PEDIDO, texto })]);
    expect(form.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled).toBe(true);
    expect(campo.value).toBe(texto);
    concluir(resposta(status === 201 ? GRAVADA : { detail }, status));
    if (status === 401) {
      await vi.waitFor(() => expect(app.querySelector('[data-tela="sessao-expirada"] form')).not.toBeNull());
      expect(app.querySelector(".karu-painel-apoio-tarefa-form")).toBeNull();
    } else {
      await vi.waitFor(() => expect(campo.disabled).toBe(false));
      expect(campo.value).toBe(status === 201 ? "" : texto);
      expect(app.querySelector(".karu-painel-apoio-tarefa-status")?.textContent).toBe(
        status === 201 ? VOZ.apoioTarefaRapidaSalvaEm(GRAVADA.caminho) : `Erro ao adicionar: ${detail}`,
      );
    }
  });
});
