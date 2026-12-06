import { beforeEach, describe, expect, it } from "vitest";
import contratoArvore from "../../../tests/contrato/fixtures/api-arvore.json";
import contratoNota from "../../../tests/contrato/fixtures/api-nota.json";
import contratoSessao from "../../../tests/contrato/fixtures/api-sessao.json";
import { iniciarPortal } from "../aplicacao";
import { VOZ } from "../voz";
import { criarClienteHttpReal } from "./cliente-http";
import { sairSessao } from "./sessao";

async function aguardarMicrotarefas(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
}

function criarSimuladorApi(opcoes: {
  autenticadoInicial?: boolean;
  limite429?: boolean;
  expirarDados?: boolean;
} = {}): {
  readonly fetchImpl: typeof fetch;
  readonly chamadas: string[];
  definirExpirarDados: (ativo: boolean) => void;
} {
  let autenticado = opcoes.autenticadoInicial ?? false;
  let expirarDados = opcoes.expirarDados ?? false;
  const chamadas: string[] = [];

  const fetchImpl: typeof fetch = async (input, init) => {
    const url = typeof input === "string" ? input : input.toString();
    const metodo = init?.method ?? "GET";
    chamadas.push(`${metodo} ${url}`);

    const caminho = url.split("?")[0] ?? "";
    if (caminho === "/api/v1/sessao" && metodo === "GET") {
      if (!autenticado) {
        return new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 });
      }
      return new Response(JSON.stringify(contratoSessao), { status: 200 });
    }

    if (caminho === "/api/v1/sessao/entrar" && metodo === "POST") {
      if (opcoes.limite429) {
        return new Response(JSON.stringify({ detail: "Muitas tentativas." }), {
          status: 429,
          headers: { "Retry-After": "30" },
        });
      }
      const corpo = init?.body ? (JSON.parse(String(init.body)) as { senha?: string }) : {};
      if (corpo.senha === "senha-incorreta") {
        return new Response(JSON.stringify({ detail: "Pessoa ou senha incorretas." }), {
          status: 401,
        });
      }
      autenticado = true;
      expirarDados = false;
      return new Response(JSON.stringify(contratoSessao), { status: 200 });
    }

    if (caminho === "/api/v1/sessao/primeiro-acesso" && metodo === "POST") {
      if (opcoes.limite429) {
        return new Response(JSON.stringify({ detail: "Muitas tentativas." }), { status: 429 });
      }
      autenticado = true;
      expirarDados = false;
      return new Response(JSON.stringify(contratoSessao), { status: 200 });
    }

    if (caminho === "/api/v1/sessao/sair" && metodo === "POST") {
      autenticado = false;
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    }

    if (!autenticado || expirarDados) {
      autenticado = false;
      return new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 });
    }

    if (caminho === "/api/v1/cofre/arvore" && metodo === "GET") {
      return new Response(JSON.stringify(contratoArvore), { status: 200 });
    }

    if (caminho === "/api/v1/cofre/nota" && metodo === "GET") {
      return new Response(JSON.stringify(contratoNota), { status: 200 });
    }

    return new Response(JSON.stringify({ detail: "Não encontrado." }), { status: 404 });
  };

  return {
    fetchImpl,
    chamadas,
    definirExpirarDados: (ativo: boolean) => {
      expirarDados = ativo;
    },
  };
}

describe("fluxo de sessão e acesso do Portal", () => {
  beforeEach(() => {
    document.body.innerHTML = '<main id="app"></main>';
    window.location.hash = "";
    window.localStorage.clear();
  });

  it("sem sessão: exibe tela de entrada e não monta o workspace", async () => {
    const app = document.getElementById("app") as HTMLElement;
    const api = criarSimuladorApi({ autenticadoInicial: false });
    const http = criarClienteHttpReal({ fetchImpl: api.fetchImpl });

    const destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    expect(app.querySelector('[data-tela="entrar"]')).not.toBeNull();
    expect(app.querySelector(".karu-layout")).toBeNull();
    expect(api.chamadas).toEqual(["GET /api/v1/sessao"]);

    destruir();
  });

  it("entrar: guarda a rota pedida, mostra nome da pessoa na barra e abre a nota após entrar", async () => {
    window.location.hash = "#/nota/usuario1/notas/Fermenta%C3%A7%C3%A3o%20natural.md";
    const app = document.getElementById("app") as HTMLElement;
    const api = criarSimuladorApi({ autenticadoInicial: false });
    const http = criarClienteHttpReal({ fetchImpl: api.fetchImpl });

    const destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    expect(app.querySelector('[data-tela="entrar"]')).not.toBeNull();

    const campoPessoa = app.querySelector('input[name="pessoa"]') as HTMLInputElement;
    const campoSenha = app.querySelector('input[name="senha"]') as HTMLInputElement;
    const lembrar = app.querySelector('input[type="checkbox"]') as HTMLInputElement;
    const form = app.querySelector("form") as HTMLFormElement;

    campoPessoa.value = "usuario1";
    campoSenha.value = "segredo-super-seguro";
    lembrar.checked = true;
    form.dispatchEvent(new Event("submit", { cancelable: true }));

    await aguardarMicrotarefas();

    expect(app.querySelector(".karu-layout")).not.toBeNull();
    expect(app.querySelector(".karu-pessoa-nome-curto")?.textContent).toBe("Usuário 1");
    expect((app.querySelector(".karu-pessoa-sair") as HTMLButtonElement).disabled).toBe(false);
    expect(app.querySelector('[data-tela="nota"] h1')?.textContent).toBe("Fermentação natural");
    expect(api.chamadas).toContain("POST /api/v1/sessao/entrar");

    destruir();
  });

  it("401 no meio: leva para sessão expirada guardando a rota e retorna a ela após entrar", async () => {
    window.location.hash = "#/inicio";
    const app = document.getElementById("app") as HTMLElement;
    const api = criarSimuladorApi({ autenticadoInicial: true });
    const http = criarClienteHttpReal({ fetchImpl: api.fetchImpl });

    const destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    expect(app.querySelector(".karu-layout")).not.toBeNull();

    // Sessão expira no servidor antes de abrir uma nota
    api.definirExpirarDados(true);
    window.location.hash = "#/nota/usuario1/notas/Fermenta%C3%A7%C3%A3o%20natural.md";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    await aguardarMicrotarefas();

    expect(app.querySelector('[data-tela="sessao-expirada"]')).not.toBeNull();
    expect(app.querySelector(".karu-layout")).toBeNull();

    const campoPessoa = app.querySelector('input[name="pessoa"]') as HTMLInputElement;
    const campoSenha = app.querySelector('input[name="senha"]') as HTMLInputElement;
    const form = app.querySelector("form") as HTMLFormElement;
    campoPessoa.value = "usuario1";
    campoSenha.value = "segredo-super-seguro";
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    await aguardarMicrotarefas();

    expect(app.querySelector(".karu-layout")).not.toBeNull();
    expect(app.querySelector('[data-tela="nota"] h1')?.textContent).toBe("Fermentação natural");

    destruir();
  });

  it("sair: chama POST /api/v1/sessao/sair e volta para a tela de entrada", async () => {
    const app = document.getElementById("app") as HTMLElement;
    const api = criarSimuladorApi({ autenticadoInicial: true });
    const http = criarClienteHttpReal({ fetchImpl: api.fetchImpl });

    const destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    const botaoPessoa = app.querySelector(".karu-pessoa-botao") as HTMLButtonElement;
    const botaoSair = app.querySelector(".karu-pessoa-sair") as HTMLButtonElement;
    botaoPessoa.click();
    botaoSair.click();
    await aguardarMicrotarefas();

    expect(api.chamadas).toContain("POST /api/v1/sessao/sair");
    expect(app.querySelector('[data-tela="entrar"]')).not.toBeNull();
    expect(app.querySelector(".karu-layout")).toBeNull();

    destruir();
  });

  it("primeiro acesso: envia convite e nova senha e entra no workspace", async () => {
    const app = document.getElementById("app") as HTMLElement;
    const api = criarSimuladorApi({ autenticadoInicial: false });
    const http = criarClienteHttpReal({ fetchImpl: api.fetchImpl });

    const destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    const botaoLink = app.querySelector(".karu-acesso-rodape button") as HTMLButtonElement;
    botaoLink.click();

    expect(app.querySelector('[data-tela="primeiro-acesso"]')).not.toBeNull();

    (app.querySelector('input[name="pessoa"]') as HTMLInputElement).value = "usuario1";
    (app.querySelector('input[name="convite"]') as HTMLInputElement).value = "ABCD-EFGH-IJKL-MNOP";
    (app.querySelector('input[name="senha"]') as HTMLInputElement).value = "nova-senha-bem-longa";
    (app.querySelector('input[name="confirmar"]') as HTMLInputElement).value =
      "nova-senha-bem-longa";
    (app.querySelector("form") as HTMLFormElement).dispatchEvent(
      new Event("submit", { cancelable: true }),
    );
    await aguardarMicrotarefas();

    expect(api.chamadas).toContain("POST /api/v1/sessao/primeiro-acesso");
    expect(app.querySelector(".karu-layout")).not.toBeNull();
    expect(app.querySelector(".karu-pessoa-nome-curto")?.textContent).toBe("Usuário 1");

    destruir();
  });

  it("limite 429: mostra aviso de muitas tentativas ao entrar e no primeiro acesso", async () => {
    const app = document.getElementById("app") as HTMLElement;
    const api = criarSimuladorApi({ autenticadoInicial: false, limite429: true });
    const http = criarClienteHttpReal({ fetchImpl: api.fetchImpl });

    const destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    (app.querySelector('input[name="pessoa"]') as HTMLInputElement).value = "usuario1";
    (app.querySelector('input[name="senha"]') as HTMLInputElement).value = "qualquer-senha-longa";
    (app.querySelector("form") as HTMLFormElement).dispatchEvent(
      new Event("submit", { cancelable: true }),
    );
    await aguardarMicrotarefas();

    const alertaEntrar = app.querySelector('[role="alert"]');
    expect(alertaEntrar?.textContent).toContain(VOZ.erroEntrar.limite.titulo);

    const botaoLink = app.querySelector(".karu-acesso-rodape button") as HTMLButtonElement;
    botaoLink.click();

    (app.querySelector('input[name="pessoa"]') as HTMLInputElement).value = "usuario1";
    (app.querySelector('input[name="convite"]') as HTMLInputElement).value = "ABCD-EFGH";
    (app.querySelector('input[name="senha"]') as HTMLInputElement).value = "nova-senha-bem-longa";
    (app.querySelector('input[name="confirmar"]') as HTMLInputElement).value =
      "nova-senha-bem-longa";
    (app.querySelector("form") as HTMLFormElement).dispatchEvent(
      new Event("submit", { cancelable: true }),
    );
    await aguardarMicrotarefas();

    const alertaPrimeiro = app.querySelector('[role="alert"]');
    expect(alertaPrimeiro?.textContent).toContain(VOZ.erroPrimeiroAcesso.limite.titulo);

    destruir();
  });

  it("sairSessao trata 2xx e 401 como saída, e rede, timeout, 403 e 500 como falha", async () => {
    const http200 = criarClienteHttpReal({
      fetchImpl: async () => new Response(JSON.stringify({ ok: true }), { status: 200 }),
    });
    expect(await sairSessao(http200)).toEqual({ ok: true });

    const http401 = criarClienteHttpReal({
      fetchImpl: async () => new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 }),
    });
    expect(await sairSessao(http401)).toEqual({ ok: true });

    const http403 = criarClienteHttpReal({
      fetchImpl: async () => new Response("{}", { status: 403 }),
    });
    expect(await sairSessao(http403)).toEqual({ ok: false });

    const http500 = criarClienteHttpReal({
      fetchImpl: async () => new Response("{}", { status: 500 }),
    });
    expect(await sairSessao(http500)).toEqual({ ok: false });

    const httpRede = criarClienteHttpReal({
      fetchImpl: async () => {
        throw new Error("rede indisponível");
      },
    });
    expect(await sairSessao(httpRede)).toEqual({ ok: false });

    const httpTimeout = criarClienteHttpReal({
      timeoutMs: 15,
      fetchImpl: (_url, init) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => {
            reject(new DOMException("Aborted", "AbortError"));
          });
        }),
    });
    expect(await sairSessao(httpTimeout)).toEqual({ ok: false });
  });

  it.each([
    { cenario: "rede", status: 0 },
    { cenario: "403", status: 403 },
    { cenario: "500", status: 500 },
  ])("ao falhar ao sair ($cenario), mantém workspace com aviso e permite tentar de novo", async ({ status }) => {
    let falhaSair = true;
    let sessaoViva = true;
    const http = criarClienteHttpReal({
      fetchImpl: async (input, init) => {
        const url = typeof input === "string" ? input : input.toString();
        const metodo = init?.method ?? "GET";
        if (url === "/api/v1/sessao" && metodo === "GET") {
          return sessaoViva
            ? new Response(JSON.stringify(contratoSessao), { status: 200 })
            : new Response(JSON.stringify({ detail: "É preciso entrar." }), { status: 401 });
        }
        if (url === "/api/v1/cofre/arvore") {
          return new Response(JSON.stringify(contratoArvore), { status: 200 });
        }
        if (url === "/api/v1/sessao/sair" && metodo === "POST") {
          if (falhaSair) {
            if (status === 0) throw new Error("rede indisponível");
            return new Response("{}", { status });
          }
          sessaoViva = false;
          return new Response(JSON.stringify({ ok: true }), { status: 200 });
        }
        return new Response("{}", { status: 404 });
      },
    });

    const app = document.getElementById("app") as HTMLElement;
    const destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    (app.querySelector(".karu-pessoa-botao") as HTMLButtonElement).click();
    (app.querySelector(".karu-pessoa-sair") as HTMLButtonElement).click();
    await aguardarMicrotarefas();

    expect(app.querySelector('[data-tela="entrar"]')).toBeNull();
    expect(app.querySelector(".karu-layout")).not.toBeNull();
    const aviso = app.querySelector('[data-aviso-sair="true"][role="alert"]');
    expect(aviso).not.toBeNull();
    expect(aviso?.textContent).toContain(VOZ.erroSair.titulo);
    expect(aviso?.textContent).toContain(VOZ.erroSair.descricao);

    // Quando a conexão volta, tentar de novo pelo botão do aviso encerra a sessão
    falhaSair = false;
    (aviso?.querySelector("button") as HTMLButtonElement).click();
    await aguardarMicrotarefas();

    expect(app.querySelector('[data-tela="entrar"]')).not.toBeNull();
    destruir();
  });

  it("reabrir o Portal com sessão remota viva após falha ao sair mantém o aviso prévio e retoma workspace", async () => {
    const http = criarClienteHttpReal({
      fetchImpl: async (input, init) => {
        const url = typeof input === "string" ? input : input.toString();
        const metodo = init?.method ?? "GET";
        if (url === "/api/v1/sessao" && metodo === "GET") {
          return new Response(JSON.stringify(contratoSessao), { status: 200 });
        }
        if (url === "/api/v1/cofre/arvore") {
          return new Response(JSON.stringify(contratoArvore), { status: 200 });
        }
        if (url === "/api/v1/sessao/sair" && metodo === "POST") {
          throw new Error("rede indisponível");
        }
        return new Response("{}", { status: 404 });
      },
    });

    const app = document.getElementById("app") as HTMLElement;
    let destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();

    (app.querySelector(".karu-pessoa-sair") as HTMLButtonElement).click();
    await aguardarMicrotarefas();

    expect(app.querySelector('[data-aviso-sair="true"]')).not.toBeNull();
    expect(app.querySelector('[data-tela="entrar"]')).toBeNull();
    destruir();

    // Reabre o Portal: a sessão remota continua viva e o workspace volta autenticado
    destruir = iniciarPortal(app, { http });
    await aguardarMicrotarefas();
    expect(app.querySelector(".karu-layout")).not.toBeNull();
    expect(app.querySelector(".karu-pessoa-nome-curto")?.textContent).toBe("Usuário 1");
    destruir();
  });
});
