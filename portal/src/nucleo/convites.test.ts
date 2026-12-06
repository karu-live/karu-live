import { beforeEach, describe, expect, it } from "vitest";
import contratoArvore from "../../../tests/contrato/fixtures/api-arvore.json";
import contratoConvite401 from "../../../tests/contrato/fixtures/api-convite-401.json";
import contratoConviteGerado from "../../../tests/contrato/fixtures/api-convite-gerado.json";
import contratoConviteInexistente from "../../../tests/contrato/fixtures/api-convite-inexistente.json";
import contratoConvitePropria from "../../../tests/contrato/fixtures/api-convite-propria.json";
import contratoConviteSenhaIncorreta from "../../../tests/contrato/fixtures/api-convite-senha-incorreta.json";
import contratoSessaoAviso from "../../../tests/contrato/fixtures/api-sessao-aviso.json";
import contratoSessao from "../../../tests/contrato/fixtures/api-sessao.json";
import { iniciarPortal } from "../aplicacao";
import { VOZ } from "../voz";
import { ehConviteGeradoApi, ehPessoaLogadaApi } from "./api";
import { criarClienteHttpReal } from "./cliente-http";
import { gerarConviteSessao } from "./sessao";

async function aguardarMicrotarefas(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
}

describe("lógica de recuperar senha, convites por outro membro e aviso", () => {
  beforeEach(() => {
    document.body.innerHTML = '<main id="app"></main>';
    window.location.hash = "";
    window.localStorage.clear();
  });

  it("valida contratos de sessão com aviso e convite gerado", () => {
    expect(ehPessoaLogadaApi(contratoSessao)).toBe(true);
    expect(ehPessoaLogadaApi(contratoSessaoAviso)).toBe(true);
    expect(ehConviteGeradoApi(contratoConviteGerado)).toBe(true);
    expect(ehConviteGeradoApi({ codigo: "ABC" })).toBe(false);
  });

  it("classifica 401 de senha incorreta separado de 401 de sessão expirada e mapeia falhas de convite", async () => {
    const httpSenhaErrada = criarClienteHttpReal({
      fetchImpl: async () =>
        new Response(JSON.stringify(contratoConviteSenhaIncorreta), { status: 401 }),
    });
    expect(await gerarConviteSessao(httpSenhaErrada, "usuario2", "errada")).toEqual({
      ok: false,
      falha: "senhaIncorreta",
    });

    const httpSessaoExpirada = criarClienteHttpReal({
      fetchImpl: async () => new Response(JSON.stringify(contratoConvite401), { status: 401 }),
    });
    await expect(gerarConviteSessao(httpSessaoExpirada, "usuario2", "certa")).rejects.toMatchObject({
      name: "ErroClienteHttp",
      tipo: "nao_autorizado",
    });

    const httpPropria = criarClienteHttpReal({
      fetchImpl: async () => new Response(JSON.stringify(contratoConvitePropria), { status: 400 }),
    });
    expect(await gerarConviteSessao(httpPropria, "usuario1", "certa")).toEqual({
      ok: false,
      falha: "propria",
    });

    const httpSemSenha = criarClienteHttpReal({
      fetchImpl: async () => new Response("{}", { status: 409 }),
    });
    expect(await gerarConviteSessao(httpSemSenha, "usuario2", "certa")).toEqual({
      ok: false,
      falha: "semSenha",
    });

    const httpInexistente = criarClienteHttpReal({
      fetchImpl: async () =>
        new Response(JSON.stringify(contratoConviteInexistente), { status: 404 }),
    });
    expect(await gerarConviteSessao(httpInexistente, "ninguem", "certa")).toEqual({
      ok: false,
      falha: "naoEncontrada",
    });

    const httpLimite = criarClienteHttpReal({
      fetchImpl: async () => new Response("{}", { status: 429 }),
    });
    expect(await gerarConviteSessao(httpLimite, "usuario2", "certa")).toEqual({
      ok: false,
      falha: "limite",
    });
  });

  it("esqueci a senha: abre a explicação pela tela de entrada e volta sem pedir nada", async () => {
    const http = criarClienteHttpReal({
      fetchImpl: async () => new Response(JSON.stringify(contratoConvite401), { status: 401 }),
    });

    const app = document.getElementById("app") as HTMLElement;
    const destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    const botoesRodape = Array.from(app.querySelectorAll<HTMLButtonElement>(".karu-acesso-rodape button"));
    const botaoEsqueci = botoesRodape.find((b) => b.textContent === VOZ.esqueciSenhaLink);
    expect(botaoEsqueci).toBeDefined();
    botaoEsqueci?.click();

    expect(app.querySelector('[data-tela="esqueci-senha"]')).not.toBeNull();
    expect(app.querySelectorAll("input")).toHaveLength(0);

    (app.querySelector(".karu-acesso-rodape button") as HTMLButtonElement).click();
    expect(app.querySelector('[data-tela="entrar"]')).not.toBeNull();

    destruir();
  });

  it("gerar convite pelo menu: lista outros membros, trata senha errada sem derrubar sessão, exibe código sem vazar e trata 401", async () => {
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
            : new Response(JSON.stringify(contratoConvite401), { status: 401 });
        }
        if (url === "/api/v1/cofre/arvore") {
          return new Response(JSON.stringify(contratoArvore), { status: 200 });
        }
        if (url === "/api/v1/sessao/convites" && metodo === "POST") {
          if (!sessaoAtiva) {
            return new Response(JSON.stringify(contratoConvite401), { status: 401 });
          }
          const corpo = JSON.parse(String(init?.body)) as { senha_atual?: string };
          if (corpo.senha_atual === "errada") {
            return new Response(JSON.stringify(contratoConviteSenhaIncorreta), { status: 401 });
          }
          return new Response(JSON.stringify(contratoConviteGerado), { status: 200 });
        }
        return new Response("{}", { status: 404 });
      },
    });

    const app = document.getElementById("app") as HTMLElement;
    const destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    const botaoPessoa = app.querySelector(".karu-pessoa-botao") as HTMLButtonElement;
    const botaoConvidar = app.querySelector(".karu-pessoa-convidar") as HTMLButtonElement;
    expect(botaoConvidar.classList.contains("karu-oculto")).toBe(false);

    botaoPessoa.click();
    botaoConvidar.click();

    const dialogo = app.querySelector('[role="dialog"]') as HTMLElement;
    expect(dialogo).not.toBeNull();

    const opcoes = Array.from(dialogo.querySelectorAll("option")).map((o) => o.value);
    expect(opcoes).toContain("usuario2");
    expect(opcoes).toContain("usuario3");
    expect(opcoes).not.toContain("usuario1");

    // 1) Senha atual incorreta: mostra erro no diálogo e NÃO derruba a sessão
    const seletor = dialogo.querySelector("select") as HTMLSelectElement;
    const senha = dialogo.querySelector('input[type="password"]') as HTMLInputElement;
    const form = dialogo.querySelector("form") as HTMLFormElement;

    seletor.value = "usuario2";
    senha.value = "errada";
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    await aguardarMicrotarefas();

    expect(app.querySelector(".karu-layout")).not.toBeNull();
    expect(app.querySelector('[data-tela="sessao-expirada"]')).toBeNull();
    expect(dialogo.querySelector('[role="alert"]')?.textContent).toContain(
      VOZ.erroConvite.senhaIncorreta.titulo,
    );

    // 2) Senha certa: mostra o código uma vez e não grava em localStorage nem na URL
    senha.value = "senha-correta-10";
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    await aguardarMicrotarefas();

    expect(dialogo.textContent).toContain(contratoConviteGerado.codigo);
    expect(window.localStorage.length).toBe(0);
    expect(window.location.href).not.toContain(contratoConviteGerado.codigo);

    // 3) Sessão expirada durante geração (401 "É preciso entrar."): fecha diálogo e vai para entrada
    (dialogo.querySelector(".karu-convite-fechar") as HTMLButtonElement).click();
    botaoPessoa.click();
    botaoConvidar.click();
    sessaoAtiva = false;
    const dialogo2 = app.querySelector('[role="dialog"]') as HTMLElement;
    (dialogo2.querySelector("select") as HTMLSelectElement).value = "usuario2";
    (dialogo2.querySelector('input[type="password"]') as HTMLInputElement).value = "qualquer";
    (dialogo2.querySelector("form") as HTMLFormElement).dispatchEvent(
      new Event("submit", { cancelable: true }),
    );
    await aguardarMicrotarefas();

    expect(app.querySelector('[data-tela="sessao-expirada"]')).not.toBeNull();
    expect(app.querySelector('[role="dialog"]')).toBeNull();

    destruir();
  });

  it("aviso de convite: exibe banner ao entrar com aviso_convite e envia visto ao clicar Entendi", async () => {
    const chamadas: string[] = [];
    const corposVisto: string[] = [];
    const http = criarClienteHttpReal({
      fetchImpl: async (input, init) => {
        const url = typeof input === "string" ? input : input.toString();
        const metodo = init?.method ?? "GET";
        chamadas.push(`${metodo} ${url}`);

        if (url === "/api/v1/sessao" && metodo === "GET") {
          return new Response(JSON.stringify(contratoSessaoAviso), { status: 200 });
        }
        if (url === "/api/v1/cofre/arvore") {
          return new Response(JSON.stringify(contratoArvore), { status: 200 });
        }
        if (url === "/api/v1/sessao/convites/visto" && metodo === "POST") {
          corposVisto.push(String(init?.body));
          return new Response(JSON.stringify({ ok: true }), { status: 200 });
        }
        return new Response("{}", { status: 404 });
      },
    });

    const app = document.getElementById("app") as HTMLElement;
    const destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    const aviso = app.querySelector('[data-aviso="convite"]');
    expect(aviso).not.toBeNull();
    expect(aviso?.textContent).toContain("Usuário 1");

    (aviso?.querySelector("button") as HTMLButtonElement).click();
    await aguardarMicrotarefas();

    expect(app.querySelector('[data-aviso="convite"]')).toBeNull();
    expect(chamadas).toContain("POST /api/v1/sessao/convites/visto");
    expect(JSON.parse(corposVisto[0] ?? "{}")).toEqual({ id: contratoSessaoAviso.aviso_convite.id });

    destruir();
  });
});
