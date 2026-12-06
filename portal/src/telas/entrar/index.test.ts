import { beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../../voz";
import { montarTelaEntrar } from "./index";

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="app"></div>';
  return document.getElementById("app") as HTMLElement;
}

function enviar(raiz: HTMLElement): void {
  raiz
    .querySelector("form")
    ?.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
}

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

function preencher(raiz: HTMLElement, pessoa: string, senha: string): void {
  (raiz.querySelector("#entrar-pessoa") as HTMLInputElement).value = pessoa;
  (raiz.querySelector("#entrar-senha") as HTMLInputElement).value = senha;
}

describe("montarTelaEntrar", () => {
  beforeEach(() => {
    preparar();
  });

  it("pede o identificador digitado e a senha, sem lista de nomes", () => {
    const raiz = preparar();
    const limpar = montarTelaEntrar(raiz, {});

    // Decisão do mantenedor: nada de lista de pessoas na tela.
    expect(raiz.querySelector("select")).toBeNull();
    expect(raiz.querySelector("#entrar-pessoa")).not.toBeNull();
    expect((raiz.querySelector("#entrar-pessoa") as HTMLInputElement).type).toBe("text");
    expect((raiz.querySelector("#entrar-senha") as HTMLInputElement).type).toBe("password");
    expect(raiz.querySelector("#entrar-lembrar")).not.toBeNull();
    expect(raiz.querySelector(".karu-acesso-titulo")?.textContent).toBe(VOZ.entrarTitulo);

    limpar();
    expect(raiz.textContent).toBe("");
  });

  it("envia pessoa, senha e lembrar", async () => {
    const raiz = preparar();
    const aoEnviar = vi.fn(async () => undefined);
    montarTelaEntrar(raiz, { aoEnviar });

    preencher(raiz, "usuario1", "uma senha bem longa");
    (raiz.querySelector("#entrar-lembrar") as HTMLInputElement).checked = true;
    enviar(raiz);
    await flush();

    expect(aoEnviar).toHaveBeenCalledWith({
      pessoa: "usuario1",
      senha: "uma senha bem longa",
      lembrar: true,
    });
  });

  it("na falha, mostra a mensagem da voz sem revelar se a pessoa existe", async () => {
    const raiz = preparar();
    montarTelaEntrar(raiz, { aoEnviar: async () => "credenciais" });

    preencher(raiz, "quem-quer-que-seja", "senha qualquer");
    enviar(raiz);
    await flush();

    const aviso = raiz.querySelector(".karu-aviso");
    expect(aviso?.classList.contains("karu-oculto")).toBe(false);
    expect(raiz.querySelector(".karu-aviso-titulo")?.textContent).toBe(
      VOZ.erroEntrar.credenciais.titulo,
    );
    // reabilita o botão para tentar de novo
    expect((raiz.querySelector(".karu-acesso-enviar") as HTMLButtonElement).disabled).toBe(false);
  });

  it("campos vazios não chamam o envio", async () => {
    const raiz = preparar();
    const aoEnviar = vi.fn(async () => undefined);
    montarTelaEntrar(raiz, { aoEnviar });

    enviar(raiz);
    await flush();

    expect(aoEnviar).not.toHaveBeenCalled();
    expect(raiz.querySelector(".karu-aviso")?.classList.contains("karu-oculto")).toBe(false);
  });

  it("no modo sessão expirada, muda o título e mantém o formulário", () => {
    const raiz = preparar();
    montarTelaEntrar(raiz, { sessaoExpirada: true });

    expect(raiz.querySelector(".karu-acesso-titulo")?.textContent).toBe(VOZ.sessaoExpiradaTitulo);
    expect((raiz.querySelector(".karu-acesso") as HTMLElement).dataset["tela"]).toBe(
      "sessao-expirada",
    );
    expect(raiz.querySelector("#entrar-pessoa")).not.toBeNull();
  });

  it("o link do rodapé leva ao primeiro acesso", () => {
    const raiz = preparar();
    const aoAbrirPrimeiroAcesso = vi.fn();
    montarTelaEntrar(raiz, { aoAbrirPrimeiroAcesso });

    const link = raiz.querySelector(".karu-acesso-link") as HTMLButtonElement;
    expect(link.textContent).toBe(VOZ.irParaPrimeiroAcesso);
    link.click();
    expect(aoAbrirPrimeiroAcesso).toHaveBeenCalledTimes(1);
  });

  it('o rodapé traz o "Esqueci a senha", que abre a explicação', () => {
    const raiz = preparar();
    const aoAbrirEsqueciSenha = vi.fn();
    montarTelaEntrar(raiz, { aoAbrirEsqueciSenha });

    const links = raiz.querySelectorAll(".karu-acesso-link");
    expect(links).toHaveLength(2);
    expect(links[1]?.textContent).toBe(VOZ.esqueciSenhaLink);
    (links[1] as HTMLButtonElement).click();
    expect(aoAbrirEsqueciSenha).toHaveBeenCalledTimes(1);
  });

  it("mostra o envio em andamento e reabilita ao falhar", async () => {
    const raiz = preparar();
    let resolver: (falha: "credenciais") => void = () => undefined;
    const promessa = new Promise<"credenciais">((resolve) => {
      resolver = resolve;
    });
    montarTelaEntrar(raiz, { aoEnviar: () => promessa });

    preencher(raiz, "usuario1", "senha longa demais");
    enviar(raiz);

    const botao = raiz.querySelector(".karu-acesso-enviar") as HTMLButtonElement;
    expect(botao.textContent).toBe(VOZ.entrando);
    expect(botao.disabled).toBe(true);

    resolver("credenciais");
    await flush();

    expect(botao.textContent).toBe(VOZ.entrarAcao);
    expect(botao.disabled).toBe(false);
  });
});
