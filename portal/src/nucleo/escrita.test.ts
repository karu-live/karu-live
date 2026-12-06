import { beforeEach, describe, expect, it, vi } from "vitest";
import contratoArvore from "../../../tests/contrato/fixtures/api-arvore.json";
import contratoConflito from "../../../tests/contrato/fixtures/api-escrita-conflito.json";
import contratoCriar from "../../../tests/contrato/fixtures/api-escrita-criar.json";
import contratoDesfazer from "../../../tests/contrato/fixtures/api-escrita-desfazer.json";
import contratoEditar from "../../../tests/contrato/fixtures/api-escrita-editar.json";
import contratoMarcar from "../../../tests/contrato/fixtures/api-escrita-marcar.json";
import contratoRecibos from "../../../tests/contrato/fixtures/api-escrita-recibos.json";
import contratoNota from "../../../tests/contrato/fixtures/api-nota.json";
import contratoSessao from "../../../tests/contrato/fixtures/api-sessao.json";
import { iniciarPortal } from "../aplicacao";
import { ehRespostaGravadaApi, ehRespostaNotaCofre, ehRespostaRecibosApi } from "./api";
import { criarClienteHttpReal } from "./cliente-http";
import {
  calcularLinhaArquivo,
  textoTarefaDaNota,
  criarNotaEscrita,
  desfazerEscrita,
  listarRecibosEscrita,
  marcarTarefaEscrita,
  salvarNotaEscrita,
} from "./escrita";

function jsonResp(dados: unknown, status = 200): Response {
  return new Response(JSON.stringify(dados), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function aguardar(ms = 25): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

describe("lógica das telas de escrita", () => {
  beforeEach(() => {
    document.body.innerHTML = '<div id="app"></div>';
    window.localStorage.clear();
    window.location.hash = "";
  });

  it("valida os fixtures oficiais de escrita e nota com versão", () => {
    expect(ehRespostaNotaCofre(contratoNota)).toBe(true);
    expect(typeof contratoNota.versao).toBe("string");
    expect(typeof contratoNota.conteudo).toBe("string");
    expect(ehRespostaGravadaApi(contratoEditar)).toBe(true);
    expect(ehRespostaGravadaApi(contratoCriar)).toBe(true);
    expect(ehRespostaGravadaApi(contratoMarcar)).toBe(true);
    expect(ehRespostaGravadaApi(contratoDesfazer)).toBe(true);
    expect(ehRespostaRecibosApi(contratoRecibos)).toBe(true);
  });

  it("calcula o deslocamento de linha do Markdown renderizado para o arquivo completo", () => {
    const completo = [
      "---",
      "tipo: nota",
      "ambiente: usuario1",
      "autor: usuario1",
      "criado: 2026-03-02T09:10",
      "origem: obsidian",
      "---",
      "",
      "# Tarefas",
      "",
      "- [ ] Comprar farinha",
      "- [x] Alimentar fermento",
    ].join("\n");
    const renderizado = "- [ ] Comprar farinha\n- [x] Alimentar fermento";
    expect(calcularLinhaArquivo(completo, renderizado, 1)).toBe(11);
    expect(calcularLinhaArquivo(completo, renderizado, 2)).toBe(12);
    expect(calcularLinhaArquivo("- [ ] Só corpo", "- [ ] Só corpo", 1)).toBe(1);
  });

  it("salvarNotaEscrita envia PUT com versão, devolve conflito no 409 e mapeia 413/429", async () => {
    const chamadas: Array<{ url: string; method?: string; body?: string }> = [];
    let modo: "ok" | "409" | "413" | "429" = "ok";

    const http = criarClienteHttpReal({
      fetchImpl: (async (input: RequestInfo | URL, init?: RequestInit) => {
        chamadas.push({
          url: String(input),
          method: init?.method,
          body: typeof init?.body === "string" ? init.body : undefined,
        });
        if (modo === "409") return jsonResp(contratoConflito, 409);
        if (modo === "413") return jsonResp({ detail: "Grande." }, 413);
        if (modo === "429") return jsonResp({ detail: "Limite." }, 429);
        return jsonResp(contratoEditar, 200);
      }) as typeof fetch,
    });

    const ok = await salvarNotaEscrita(
      http,
      "usuario1/notas/Fermentação natural.md",
      contratoNota.conteudo,
      contratoNota.versao,
    );
    expect(ok).toEqual({ ok: true, versao: contratoEditar.versao });
    expect(chamadas[0]).toMatchObject({
      url: "/api/v1/cofre/nota",
      method: "PUT",
    });

    modo = "409";
    const conflito = await salvarNotaEscrita(http, "usuario1/notas/Fermentação natural.md", "meu texto", "0".repeat(64));
    expect(conflito).toEqual({
      ok: false,
      conflito: {
        conteudoAtual: contratoConflito.conteudo_atual,
        versaoAtual: contratoConflito.versao_atual,
      },
    });

    modo = "413";
    expect(await salvarNotaEscrita(http, "a.md", "x", "0".repeat(64))).toEqual({
      ok: false,
      falha: "grande",
    });

    modo = "429";
    expect(await salvarNotaEscrita(http, "a.md", "x", "0".repeat(64))).toEqual({
      ok: false,
      falha: "limite",
    });
  });

  it("criarNotaEscrita, marcarTarefaEscrita, listarRecibosEscrita e desfazerEscrita seguem os contratos", async () => {
    const corpos: Array<{ url: string; corpo: unknown }> = [];
    let repetida = false;

    const http = criarClienteHttpReal({
      fetchImpl: (async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const body = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
        corpos.push({ url, corpo: body });

        if (url === "/api/v1/cofre/nota" && init?.method === "POST") {
          return repetida ? jsonResp({ detail: "Repetida." }, 409) : jsonResp(contratoCriar, 201);
        }
        if (url.startsWith("/api/v1/cofre/nota?caminho=")) {
          return jsonResp(contratoNota, 200);
        }
        if (url === "/api/v1/tarefas/marcar") {
          return jsonResp(contratoMarcar, 200);
        }
        if (url.startsWith("/api/v1/escrita/recibos")) {
          return jsonResp(contratoRecibos, 200);
        }
        if (url === "/api/v1/escrita/desfazer") {
          return jsonResp(contratoDesfazer, 200);
        }
        return jsonResp({}, 404);
      }) as typeof fetch,
    });

    const criada = await criarNotaEscrita(http, {
      ambiente: "usuario1",
      tipo: "projeto",
      titulo: "Pão de queijo",
    });
    expect(criada).toEqual({ ok: true, caminho: contratoCriar.caminho });
    expect(corpos[0]?.corpo).toEqual({
      ambiente: "usuario1",
      pasta: "projetos",
      titulo: "Pão de queijo",
      corpo: "",
    });

    await criarNotaEscrita(http, {
      ambiente: "usuario2", tipo: "fonte", titulo: "Artigo", fonte: "Revista de exemplo",
    });
    expect(corpos.at(-1)?.corpo).toEqual({
      ambiente: "usuario2", pasta: "fontes", titulo: "Artigo", fonte: "Revista de exemplo", corpo: "",
    });

    await criarNotaEscrita(http, {
      ambiente: "compartilhado", tipo: "registro", data: "2026-11-26",
    });
    expect(corpos.at(-1)?.corpo).toEqual({
      ambiente: "compartilhado", pasta: "diario", data: "2026-11-26", corpo: "",
    });

    repetida = true;
    expect(
      await criarNotaEscrita(http, { ambiente: "usuario1", tipo: "nota", titulo: "Pão de queijo" }),
    ).toEqual({ ok: false, falha: "repetida" });

    // Sem versão (tela de Tarefas): busca GET /nota antes
    const marcada = await marcarTarefaEscrita(http, {
      caminho: "usuario1/tarefas.md",
      linha: 3,
      texto: "Comprar farinha",
      concluida: true,
      id: "a".repeat(64),
    });
    expect(marcada).toEqual({ ok: true, recibo: contratoMarcar.recibo });
    expect(corpos.some((c) => c.url.startsWith("/api/v1/cofre/nota?caminho="))).toBe(true);

    const recibos = await listarRecibosEscrita(http);
    expect(recibos).toHaveLength(contratoRecibos.recibos.length);

    expect(await desfazerEscrita(http, contratoMarcar.recibo)).toEqual({ ok: true });
  });

  it("integra edição no Portal: preserva rascunho em memória no 401 (sem localStorage) e marca tarefa da nota com offset", async () => {
    const app = document.getElementById("app") as HTMLElement;
    const chamadas: string[] = [];
    let autenticado = true;
    let expirarAoSalvar = true;
    let ultimoPut: { caminho: string; conteudo: string; versao: string } | undefined;
    let ultimoMarcar: { caminho: string; linha: number; texto: string; concluida: boolean } | undefined;

    const notaComTarefa = {
      ...contratoNota,
      caminho: "usuario1/notas/Fermentação natural.md",
      corpo: "\n# Fermentação natural\n\n- [ ] Alimentar levain\n",
      conteudo: [
        "---",
        "tipo: nota",
        "ambiente: usuario1",
        "autor: usuario1",
        "criado: 2026-03-02T09:10",
        "origem: obsidian",
        "---",
        "",
        "# Fermentação natural",
        "",
        "- [ ] Alimentar levain",
        "",
      ].join("\n"),
    };

    window.location.hash = `#/nota/${encodeURIComponent("usuario1/notas/Fermentação natural.md")}`;

    const http = criarClienteHttpReal({
      fetchImpl: (async (input: RequestInfo | URL, init?: RequestInit) => {
        const metodo = init?.method ?? "GET";
        const url = String(input);
        chamadas.push(`${metodo} ${url}`);

        if (url === "/api/v1/sessao" && metodo === "GET") {
          return autenticado ? jsonResp(contratoSessao, 200) : jsonResp({ detail: "Não." }, 401);
        }
        if (url === "/api/v1/sessao/entrar" && metodo === "POST") {
          autenticado = true;
          return jsonResp(contratoSessao, 200);
        }
        if (url === "/api/v1/cofre/arvore") {
          return jsonResp(contratoArvore, 200);
        }
        if (url.startsWith("/api/v1/cofre/nota?caminho=") && metodo === "GET") {
          return autenticado ? jsonResp(notaComTarefa, 200) : jsonResp({ detail: "Não." }, 401);
        }
        if (url === "/api/v1/cofre/nota" && metodo === "PUT") {
          if (expirarAoSalvar) {
            autenticado = false;
            expirarAoSalvar = false;
            return jsonResp({ detail: "Sessão expirada." }, 401);
          }
          ultimoPut = JSON.parse(String(init?.body));
          return jsonResp(contratoEditar, 200);
        }
        if (url === "/api/v1/tarefas/marcar" && metodo === "POST") {
          ultimoMarcar = JSON.parse(String(init?.body));
          return jsonResp(contratoMarcar, 200);
        }
        return jsonResp({}, 404);
      }) as typeof fetch,
    });

    const parar = iniciarPortal(app, { http });
    await aguardar(40);

    // 1. Marcar checkbox dentro da nota soma o deslocamento (linha 11 no arquivo)
    const cb = app.querySelector('.karu-nota-corpo input[type="checkbox"]') as HTMLInputElement;
    expect(cb).not.toBeNull();
    expect(cb.disabled).toBe(false);
    cb.checked = true;
    cb.dispatchEvent(new Event("change", { bubbles: true }));
    await aguardar(30);
    expect(ultimoMarcar).toMatchObject({
      caminho: "usuario1/notas/Fermentação natural.md",
      linha: 11,
      texto: "Alimentar levain",
      concluida: true,
    });

    // 2. Abrir editor, digitar rascunho e tomar 401 ao salvar -> volta para login sem tocar em localStorage
    const btnEditar = app.querySelector(".karu-nota-editar") as HTMLButtonElement;
    expect(btnEditar).not.toBeNull();
    btnEditar.click();
    await aguardar(10);

    const textarea = app.querySelector(".karu-editor-area") as HTMLTextAreaElement;
    textarea.value = `${notaComTarefa.conteudo}\nRascunho importante sem perder.\n`;
    textarea.dispatchEvent(new Event("input", { bubbles: true }));

    // Confirma que rascunho nunca vai para localStorage
    expect(window.localStorage.length).toBe(0);

    (app.querySelector(".karu-editor-salvar") as HTMLButtonElement).click();
    await aguardar(40);

    // Deve estar na tela de entrada com aviso de sessão expirada
    const formEntrar = app.querySelector('[data-tela="sessao-expirada"] form') as HTMLFormElement;
    expect(formEntrar).not.toBeNull();
    expect(window.localStorage.length).toBe(0);

    // 3. Logar novamente -> volta à nota com o editor aberto e o rascunho intacto!
    const senhaInput = formEntrar.querySelector('input[type="password"]') as HTMLInputElement;
    const usuarioSelect = formEntrar.querySelector("select, input") as HTMLInputElement;
    if (usuarioSelect && usuarioSelect.type !== "password") {
      usuarioSelect.value = "usuario1";
    }
    senhaInput.value = "segredo-valido";
    formEntrar.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    await aguardar(60);

    const textareaRestaurada = app.querySelector(".karu-editor-area") as HTMLTextAreaElement;
    expect(textareaRestaurada).not.toBeNull();
    expect(textareaRestaurada.value).toContain("Rascunho importante sem perder.");

    // 4. Salvar agora conclui com PUT 200
    (app.querySelector(".karu-editor-salvar") as HTMLButtonElement).click();
    await aguardar(40);
    expect(ultimoPut?.conteudo).toContain("Rascunho importante sem perder.");
    expect(chamadas).toContain("PUT /api/v1/cofre/nota");

    parar();
  });
});


describe("texto de comparação da tarefa na nota", () => {
  it.each(["📅 2026-11-21", "⏳2026-11-21", "✅ 2026-11-21", "⏰ 09:30", "às 9:30", "as 23:59"])("retira %s sem tirar Markdown humano", anotacao => {
    expect(textoTarefaDaNota(`Ler **a nota** [[Exemplo]] ${anotacao}`)).toBe("Ler **a nota** [[Exemplo]]");
  });
  it("conserva datas comuns e símbolos sem anotação reconhecida", () => {
    expect(textoTarefaDaNota("Texto de 2026-11-21, ✅ ideia e às vezes")).toBe("Texto de 2026-11-21, ✅ ideia e às vezes");
  });
});
