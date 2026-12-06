import { afterEach, expect, it, vi } from "vitest";
import arvore from "../../../../tests/contrato/fixtures/api-arvore.json";
import sessao from "../../../../tests/contrato/fixtures/api-sessao.json";
import { iniciarPortal } from "../../aplicacao";
import { criarClienteHttpReal } from "../../nucleo/cliente-http";
import { VOZ } from "../../voz";

let parar: (() => void) | undefined;
afterEach(() => {
  parar?.();
  parar = undefined;
  vi.unstubAllGlobals();
  localStorage.clear();
});

function iniciar(rota = "#/inicio") {
  document.body.innerHTML = '<main id="app"></main>';
  location.hash = rota;
  const fetchImpl = vi.fn<typeof fetch>(async input => {
    const caminho = String(input);
    if (caminho === "/api/v1/sessao") return Response.json(sessao);
    if (caminho === "/api/v1/cofre/arvore") return Response.json(arvore);
    return Response.json({}, { status: 404 });
  });
  const app = document.getElementById("app")!;
  parar = iniciarPortal(app, { http: criarClienteHttpReal({ fetchImpl }) });
  return { app, fetchImpl };
}

it("abre no rodapé, rende as onze seções, admite os dois temas e volta ao início", async () => {
  const { app, fetchImpl } = iniciar();
  const entrada = await vi.waitFor(() => {
    const link = app.querySelector<HTMLAnchorElement>(".karu-marca-rodape");
    expect(link).not.toBeNull();
    return link!;
  });
  expect(entrada.getAttribute("href")).toBe("#/sobre-o-karu");
  expect(entrada.getAttribute("aria-label")).toBe(VOZ.sobreTitulo);
  entrada.click();

  const artigo = await vi.waitFor(() => {
    const tela = app.querySelector<HTMLElement>('article[data-tela="sobre"]');
    expect(tela).not.toBeNull();
    return tela!;
  });
  expect(entrada.getAttribute("aria-current")).toBe("page");
  expect(document.title).toBe("Sobre Karu · Karu");
  expect(app.querySelector(".karu-trilha-atual")?.textContent).toBe("Sobre Karu");
  expect(artigo.querySelector("h1")?.textContent).toBe("O que é Karu");
  expect(artigo.querySelector(".karu-sobre-mascote")?.getAttribute("src"))
    .toBe("/marca/mascote.png");
  expect(Array.from(artigo.querySelectorAll("h2")).map(h => h.textContent)).toEqual([
    "1. O que é Karu",
    "2. A que se propõe",
    "3. Como ajuda você, individualmente",
    "4. Como ajuda vocês, em grupo",
    "5. Por onde falar com Karu",
    "6. Comece devagar",
    "7. Passo a passo simulado — uma área, um projeto e suas notas",
    "8. Tarefas dentro de uma área e de um projeto",
    "9. O dia a dia — afazeres rápidos e lembretes",
    "10. Os métodos por baixo do capô — CODE, PARA e Zettelkasten",
    "11. Comece por uma nota",
  ]);
  const texto = artigo.querySelector(".karu-nota-corpo")?.textContent ?? "";
  expect(texto).toContain("/hoje N");
  expect(texto).toContain("Reconciliar Vínculos");
  expect(texto).not.toMatch(/backlog|agenda|revisão semanal|🎉/iu);
  expect(texto.match(/🦜/gu)).toHaveLength(1);
  expect(artigo.querySelector('a[href="#/tarefas"]')).not.toBeNull();
  expect(fetchImpl.mock.calls.some(([url]) => String(url).includes("/cofre/nota"))).toBe(false);

  expect(document.documentElement.getAttribute("data-theme")).toBe("light");
  app.querySelector<HTMLButtonElement>(".karu-botao-tema")!.click();
  expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  expect(artigo.isConnected).toBe(true);

  const voltar = artigo.querySelector<HTMLAnchorElement>('footer a[href="#/inicio"]')!;
  expect(voltar.textContent).toBe(VOZ.voltarAoInicio);
  voltar.click();
  await vi.waitFor(() => expect(app.querySelector(".karu-boas-vindas-titulo")).not.toBeNull());
  expect(entrada.hasAttribute("aria-current")).toBe(false);
  expect(artigo.isConnected).toBe(false);
});

it("aceita acesso direto e só inicia a leitura em voz alta ao clicar", async () => {
  const tocar = vi.fn().mockResolvedValue(undefined);
  const pausar = vi.fn();
  const audio = vi.fn(function () {
    return { play: tocar, pause: pausar, removeAttribute: vi.fn() };
  });
  vi.stubGlobal("Audio", audio);
  vi.stubGlobal("fetch", vi.fn(async () => new Response("mp3", { headers: { "Content-Type": "audio/mpeg" } })));
  vi.stubGlobal("URL", class extends URL {
    static override createObjectURL = () => "blob:audio-local";
    static override revokeObjectURL = vi.fn();
  });
  const { app } = iniciar("#/sobre-o-karu");
  const artigo = await vi.waitFor(() => {
    const tela = app.querySelector<HTMLElement>('article[data-tela="sobre"]');
    expect(tela).not.toBeNull();
    return tela!;
  });
  const acoes = artigo.querySelectorAll<HTMLButtonElement>(".karu-nota-acoes button");
  expect(acoes).toHaveLength(1);
  expect(acoes[0]?.getAttribute("aria-label")).toBe(VOZ.audioOuvir);
  expect(audio).not.toHaveBeenCalled();
  acoes[0]?.click();
  await vi.waitFor(() => expect(audio).toHaveBeenCalledExactlyOnceWith("blob:audio-local"));
  expect(tocar).toHaveBeenCalledOnce();
  expect(artigo.querySelector(".karu-audio-dock.visible")).not.toBeNull();

  artigo.querySelector<HTMLAnchorElement>('footer a[href="#/inicio"]')!.click();
  await vi.waitFor(() => expect(pausar).toHaveBeenCalledOnce());
  expect(artigo.querySelector(".karu-audio-dock")).toBeNull();
});
