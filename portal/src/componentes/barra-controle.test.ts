import { beforeEach, describe, expect, it, vi } from "vitest";
import { criarEstado } from "../nucleo/estado";
import { VOZ } from "../voz";
import type { ResultadoDaBusca } from "./busca";
import { montarBarraControle, trilhaDaRota } from "./barra-controle";

function prepararTopo(): HTMLElement {
  document.body.innerHTML = '<div id="topo"></div>';
  document.documentElement.removeAttribute("data-theme");
  return document.getElementById("topo") as HTMLElement;
}

describe("montarBarraControle", () => {
  beforeEach(() => {
    prepararTopo();
  });

  it("não mostra seletor de ambiente ativo na barra de controle", () => {
    const topo = prepararTopo();
    const estado = criarEstado({
      ambientes: [
        { id: "compartilhado", rotulo: "compartilhado" },
        { id: "usuario1", rotulo: "Usuário 1" },
      ],
    });

    const limpar = montarBarraControle(topo, { estado, aoNavegar: () => undefined });

    expect(topo.querySelector("select.karu-seletor")).toBeNull();
    expect(topo.querySelector(".karu-botao-tema")).not.toBeNull();

    limpar();
  });

  it("alterna o tema e marca o documento com data-theme", () => {
    const topo = prepararTopo();
    const estado = criarEstado();

    const limpar = montarBarraControle(topo, { estado, aoNavegar: () => undefined });

    const botaoTema = topo.querySelector(".karu-botao-tema") as HTMLButtonElement;
    expect(botaoTema).not.toBeNull();
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");

    botaoTema.click();
    expect(estado.obter().tema).toBe("dark");
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");

    botaoTema.click();
    expect(estado.obter().tema).toBe("light");

    limpar();
  });

  it("mostra a trilha da rota atual, com o último pedaço em destaque", () => {
    const topo = prepararTopo();
    const estado = criarEstado();

    const limpar = montarBarraControle(topo, { estado, aoNavegar: () => undefined });
    expect(topo.querySelector(".karu-trilha-atual")?.textContent).toBe("Início");

    estado.atualizar({ rotaAtual: "/nota/usuario1/notas/Fermenta%C3%A7%C3%A3o%20natural.md" });
    expect(topo.querySelector(".karu-trilha-atual")?.textContent).toBe("Fermentação natural");
    expect(topo.querySelector(".karu-trilha")?.textContent).toContain("usuario1");

    limpar();
  });

  it("leva o clique na marca para o início", () => {
    const topo = prepararTopo();
    const estado = criarEstado();
    const destinos: string[] = [];

    const limpar = montarBarraControle(topo, {
      estado,
      aoNavegar: (caminho) => destinos.push(caminho),
    });

    const marca = topo.querySelector(".karu-marca-compacta") as HTMLAnchorElement;
    marca.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
    expect(destinos).toContain("/inicio");

    limpar();
  });

  it("traz a busca do topo, desabilitada (índice ainda não existe)", () => {
    const topo = prepararTopo();
    const limpar = montarBarraControle(topo, { estado: criarEstado(), aoNavegar: () => undefined });

    const busca = topo.querySelector(".karu-busca-topo .karu-busca-entrada") as HTMLInputElement;
    expect(busca).not.toBeNull();
    expect(busca.disabled).toBe(true);

    limpar();
  });

  it("com a busca ligada, a caixa fica ativa na barra", () => {
    const topo = prepararTopo();
    const buscar = vi.fn(async (): Promise<ResultadoDaBusca> => ({ ok: true, resultados: [] }));
    const limpar = montarBarraControle(topo, {
      estado: criarEstado(),
      aoNavegar: () => undefined,
      busca: { buscar, obterAmbientes: () => [], aoAbrirNota: () => undefined },
    });

    const entrada = topo.querySelector(".karu-busca-topo .karu-busca-entrada") as HTMLInputElement;
    expect(entrada).not.toBeNull();
    expect(entrada.disabled).toBe(false);

    limpar();
  });

  it("abre o menu da pessoa com o nome e chama o sair", () => {
    const topo = prepararTopo();
    const sair = vi.fn();
    const limpar = montarBarraControle(topo, {
      estado: criarEstado(),
      pessoa: { nome: "Usuário 1" },
      aoSair: sair,
      aoNavegar: () => undefined,
    });

    const botao = topo.querySelector(".karu-pessoa-botao") as HTMLButtonElement;
    expect(botao.querySelector(".karu-pessoa-nome-curto")?.textContent).toBe("Usuário 1");

    const menu = topo.querySelector(".karu-pessoa-menu") as HTMLElement;
    expect(menu.classList.contains("karu-oculto")).toBe(true);

    botao.click();
    expect(menu.classList.contains("karu-oculto")).toBe(false);
    expect(botao.getAttribute("aria-expanded")).toBe("true");

    (topo.querySelector(".karu-pessoa-sair") as HTMLButtonElement).click();
    expect(sair).toHaveBeenCalledTimes(1);
    expect(menu.classList.contains("karu-oculto")).toBe(true);

    limpar();
  });

  it("sem pessoa, o botão mostra \"Pessoa\" e o sair fica desabilitado", () => {
    const topo = prepararTopo();
    const limpar = montarBarraControle(topo, { estado: criarEstado(), aoNavegar: () => undefined });

    expect(topo.querySelector(".karu-pessoa-nome-curto")?.textContent).toBe("Pessoa");
    expect((topo.querySelector(".karu-pessoa-sair") as HTMLButtonElement).disabled).toBe(true);

    limpar();
  });

  it('o menu da pessoa traz "Gerar convite para alguém" e chama a lógica', () => {
    const topo = prepararTopo();
    const gerar = vi.fn();
    const limpar = montarBarraControle(topo, {
      estado: criarEstado(),
      pessoa: { nome: "Usuário 1" },
      aoGerarConvite: gerar,
      aoSair: () => undefined,
      aoNavegar: () => undefined,
    });

    const item = topo.querySelector(".karu-pessoa-convidar") as HTMLButtonElement;
    expect(item).not.toBeNull();
    expect(item.classList.contains("karu-oculto")).toBe(false);
    expect(item.textContent).toBe(VOZ.conviteMenu);

    (topo.querySelector(".karu-pessoa-botao") as HTMLButtonElement).click();
    item.click();
    expect(gerar).toHaveBeenCalledTimes(1);
    expect(
      (topo.querySelector(".karu-pessoa-menu") as HTMLElement).classList.contains("karu-oculto"),
    ).toBe(true);

    limpar();
  });

  it("sem a lógica do convite, o item fica oculto", () => {
    const topo = prepararTopo();
    const limpar = montarBarraControle(topo, { estado: criarEstado(), aoNavegar: () => undefined });

    expect((topo.querySelector(".karu-pessoa-convidar") as HTMLElement).classList.contains("karu-oculto")).toBe(
      true,
    );

    limpar();
  });

  it('o menu da pessoa traz "Telegram" e chama a lógica', () => {
    const topo = prepararTopo();
    const abrir = vi.fn();
    const limpar = montarBarraControle(topo, {
      estado: criarEstado(),
      pessoa: { nome: "Usuário 1" },
      aoAbrirTelegram: abrir,
      aoSair: () => undefined,
      aoNavegar: () => undefined,
    });

    const item = topo.querySelector(".karu-pessoa-telegram") as HTMLButtonElement;
    expect(item).not.toBeNull();
    expect(item.classList.contains("karu-oculto")).toBe(false);
    expect(item.textContent).toBe(VOZ.telegramMenu);

    (topo.querySelector(".karu-pessoa-botao") as HTMLButtonElement).click();
    item.click();
    expect(abrir).toHaveBeenCalledTimes(1);
    expect(
      (topo.querySelector(".karu-pessoa-menu") as HTMLElement).classList.contains("karu-oculto"),
    ).toBe(true);

    limpar();
  });

  it("sem a lógica do Telegram, o item fica oculto", () => {
    const topo = prepararTopo();
    const limpar = montarBarraControle(topo, { estado: criarEstado(), aoNavegar: () => undefined });

    expect(
      (topo.querySelector(".karu-pessoa-telegram") as HTMLElement).classList.contains("karu-oculto"),
    ).toBe(true);

    limpar();
  });

  it("fecha o menu da pessoa ao clicar fora", () => {
    const topo = prepararTopo();
    const limpar = montarBarraControle(topo, {
      estado: criarEstado(),
      pessoa: { nome: "Usuário 2" },
      aoSair: () => undefined,
      aoNavegar: () => undefined,
    });

    const menu = topo.querySelector(".karu-pessoa-menu") as HTMLElement;
    (topo.querySelector(".karu-pessoa-botao") as HTMLButtonElement).click();
    expect(menu.classList.contains("karu-oculto")).toBe(false);

    document.body.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    expect(menu.classList.contains("karu-oculto")).toBe(true);

    limpar();
  });
});

describe("trilhaDaRota", () => {
  it("traduz rotas em pedaços legíveis", () => {
    expect(trilhaDaRota("/inicio")).toEqual(["Início"]);
    expect(trilhaDaRota("/")).toEqual(["Início"]);
    expect(trilhaDaRota("/tarefas")).toEqual(["A Fazer"]);
    expect(trilhaDaRota("/mapa")).toEqual(["Mapa de Conexões"]);
    expect(trilhaDaRota("/nota/usuario1/notas/Farinhas.md")).toEqual([
      "usuario1",
      "notas",
      "Farinhas",
    ]);
    expect(trilhaDaRota("/nota/usuario1/areas/Cozinha.md")).toContain("Cozinha");
  });
});
