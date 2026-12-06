/** Exercita a passagem da versão real do transporte ao editor, sem rede. */
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import arvore from "../../../tests/contrato/fixtures/api-arvore.json";
import sessao from "../../../tests/contrato/fixtures/api-sessao.json";
import { iniciarPortal } from "../aplicacao";
import { criarClienteHttpReal } from "./cliente-http";

async function aguardar(): Promise<void> {
  for (let i = 0; i < 4; i++) await new Promise((resolve) => setTimeout(resolve, 0));
}

function montar(expirarPrimeiroPut = false, aguardarArvore?: Promise<void>) {
  const caminho = "usuario1/notas/Exemplo.md";
  const frontmatter = { tipo: "nota", ambiente: "usuario1", autor: "usuario1", criado: "2026-11-19", origem: "portal" };
  let corpo = "# Exemplo\n\n## Nas minhas palavras\n\nTexto original.";
  let conteudo = "---\ntipo: nota\nambiente: usuario1\nautor: usuario1\ncriado: 2026-11-19\norigem: portal\n---\n\n" + corpo;
  let revisao = 1;
  const versao = () => String(revisao).padStart(64, "0");
  let autenticado = true;
  let buscasArvore = 0;
  const puts: Record<string, unknown>[] = [];
  const resposta = (dados: unknown, status = 200) => new Response(JSON.stringify(dados), { status });
  const http = criarClienteHttpReal({ fetchImpl: async (input, init) => {
    const url = String(input).split("?")[0];
    if (url === "/api/v1/sessao") return resposta(autenticado ? sessao : { detail: "É preciso entrar." }, autenticado ? 200 : 401);
    if (url === "/api/v1/sessao/entrar") { autenticado = true; return resposta(sessao); }
    if (url === "/api/v1/cofre/arvore") {
      buscasArvore++;
      await aguardarArvore;
      return resposta(arvore);
    }
    if (url === "/api/v1/cofre/nota" && init?.method === "PUT") {
      const pedido = JSON.parse(String(init.body)) as Record<string, unknown>;
      puts.push(pedido);
      if (expirarPrimeiroPut) { expirarPrimeiroPut = false; autenticado = false; return resposta({ detail: "É preciso entrar." }, 401); }
      if (pedido["versao"] !== versao()) return resposta({ conteudo_atual: conteudo, versao_atual: versao() }, 409);
      conteudo = String(pedido["conteudo"]);
      corpo = conteudo.replace(/^---\n[\s\S]*?\n---\n/, "").trimStart();
      revisao++;
      return resposta({ caminho, versao: versao(), recibo: null, alterou: true });
    }
    if (url === "/api/v1/cofre/nota") return resposta({ caminho, frontmatter, corpo, conteudo, versao: versao() });
    throw new Error("Rota inesperada no teste");
  } });
  const app = document.getElementById("app")!;
  window.location.hash = "#/nota/usuario1/notas/Exemplo.md";
  const limpar = iniciarPortal(app, { http });
  return {
    app, limpar, puts, versao,
    contarBuscasArvore: () => buscasArvore,
    lerConteudo: () => conteudo,
    mudarRemotamente: () => { corpo += "\n\nTexto de outro usuário."; conteudo += "\n\nTexto de outro usuário."; revisao++; },
  };
}

let limpar: (() => void) | undefined;
beforeEach(() => { document.body.innerHTML = '<div id="app"></div>'; window.location.hash = ""; localStorage.clear(); });
afterEach(() => { limpar?.(); limpar = undefined; });

describe("edição integrada", () => {
  it("reutiliza a árvore em trânsito e em memória nas consultas do editor", async () => {
    let entregarArvore!: () => void;
    const pendente = new Promise<void>((resolve) => { entregarArvore = resolve; });
    const portal = montar(false, pendente);
    limpar = portal.limpar;
    await aguardar();
    portal.app.querySelector<HTMLButtonElement>(".karu-nota-editar")!.click();
    const area = portal.app.querySelector<HTMLTextAreaElement>("textarea")!;
    const consultar = (consulta: string): void => {
      area.value = `[[${consulta}`;
      area.setSelectionRange(area.value.length, area.value.length);
      area.dispatchEvent(new Event("input", { bubbles: true }));
    };
    consultar("farinhas");
    consultar("fermentacao");
    expect(portal.contarBuscasArvore()).toBe(1);
    entregarArvore();
    await aguardar();
    expect(document.querySelector(".karu-ac-item.ativo .karu-ac-titulo")?.textContent).toBe("Fermentação natural");
    consultar("cozinha");
    await aguardar();
    expect(document.querySelector(".karu-ac-item.ativo .karu-ac-titulo")?.textContent).toBe("Cozinha");
    expect(portal.contarBuscasArvore()).toBe(1);
  });

  it("mantém a edição após salvar e o próximo PUT usa a nova versão, ainda recusando sobrescrita", async () => {
    const portal = montar(); limpar = portal.limpar;
    await aguardar();
    portal.app.querySelector<HTMLButtonElement>('.karu-nota-editar')!.click();
    const area = portal.app.querySelector<HTMLTextAreaElement>('textarea')!;
    const antiga = portal.versao();
    area.value += "\n\nMinha primeira alteração."; area.dispatchEvent(new Event('input', { bubbles: true }));
    portal.app.querySelector<HTMLButtonElement>('.karu-editor-salvar')!.click(); await aguardar();
    expect(portal.puts[0]?.["versao"]).toBe(antiga);
    expect(portal.app.querySelector('textarea')).toBe(area);
    const salva = portal.versao();
    portal.mudarRemotamente();
    const remoto = portal.lerConteudo();
    area.value += "\n\nMinha segunda alteração."; area.dispatchEvent(new Event('input', { bubbles: true }));
    portal.app.querySelector<HTMLButtonElement>('.karu-editor-salvar')!.click(); await aguardar();
    expect(portal.puts[1]?.["versao"]).toBe(salva);
    expect(portal.app.querySelector('[data-estado="conflito"]')).not.toBeNull();
    expect(area.value).toContain("Minha segunda alteração.");
    expect(portal.lerConteudo()).toBe(remoto);
    area.dispatchEvent(new KeyboardEvent('keydown', { key: 's', ctrlKey: true, bubbles: true, cancelable: true }));
    expect(portal.puts).toHaveLength(2);
  });

  it("preserva a versão base no 401: após entrar, alteração remota exige conflito antes de outro PUT", async () => {
    const portal = montar(true); limpar = portal.limpar;
    await aguardar();
    portal.app.querySelector<HTMLButtonElement>('.karu-nota-editar')!.click();
    const area = portal.app.querySelector<HTMLTextAreaElement>('textarea')!;
    area.value += "\n\nRascunho local."; area.dispatchEvent(new Event('input', { bubbles: true }));
    portal.app.querySelector<HTMLButtonElement>('.karu-editor-salvar')!.click(); await aguardar();
    const form = portal.app.querySelector<HTMLFormElement>('[data-tela="sessao-expirada"] form')!;
    expect(form).not.toBeNull();
    portal.mudarRemotamente();
    const remoto = portal.lerConteudo();
    form.querySelector<HTMLInputElement>('input[name="pessoa"]')!.value = "usuario1";
    form.querySelector<HTMLInputElement>('input[type="password"]')!.value = "senha-ficticia";
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })); await aguardar();
    const restaurada = portal.app.querySelector<HTMLTextAreaElement>('textarea')!;
    expect(restaurada.value).toContain("Rascunho local.");
    expect(restaurada.readOnly).toBe(true);
    expect(portal.app.querySelector('[data-estado="conflito"]')).not.toBeNull();
    restaurada.dispatchEvent(new KeyboardEvent('keydown', { key: 's', metaKey: true, bubbles: true, cancelable: true }));
    expect(portal.puts).toHaveLength(1);
    expect(portal.lerConteudo()).toBe(remoto);
    expect(localStorage.length).toBe(0);
  });
});
