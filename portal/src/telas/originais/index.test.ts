import { afterEach, expect, it, vi } from "vitest";
import { VOZ } from "../../voz";
import { montarTelaOriginais, relativoDaRota } from "./index";

afterEach(() => {
  localStorage.clear();
  document.body.innerHTML = "";
});

function montar(caminho: string, buscar: typeof fetch) {
  const raiz = document.createElement("div");
  document.body.append(raiz);
  const limpar = montarTelaOriginais(buscar)(raiz, { caminho } as never);
  return { raiz, limpar };
}

it("decodifica a rota e recusa caminho que sobe de pasta", () => {
  expect(relativoDaRota("/originais/xadrez/Repert%C3%B3rio%202025")).toBe("xadrez/Repertório 2025");
  expect(relativoDaRota("/originais")).toBe("");
  expect(relativoDaRota("/originais/a/../b")).toBeNull();
  expect(relativoDaRota("/originais/%2e%2e/b")).toBeNull();
  expect(relativoDaRota("/originais/%E0%A4%A")).toBeNull();
});

it("com o servidor local no ar, mostra a lista num quadro e não lê a resposta", async () => {
  const buscar = vi.fn<typeof fetch>(async () => new Response(null));
  const { raiz } = montar("/originais/xadrez/Nuvem", buscar);
  await vi.waitFor(() => expect(raiz.querySelector("iframe")).not.toBeNull());
  expect(raiz.querySelector("iframe")?.getAttribute("src")).toBe("http://127.0.0.1:8787/xadrez/Nuvem");
  expect(buscar.mock.calls[0]?.[1]).toMatchObject({ mode: "no-cors" });
  expect(raiz.querySelector("iframe")?.referrerPolicy).toBe("no-referrer");
});

it("sem servidor local, avisa que o arquivo está no computador, e mostra o caminho", async () => {
  const buscar = vi.fn<typeof fetch>(async () => {
    throw new TypeError("falhou");
  });
  const { raiz } = montar("/originais/xadrez/Nuvem", buscar);
  await vi.waitFor(() => expect(raiz.querySelector(".karu-originais-aviso")).not.toBeNull());
  expect(raiz.textContent).toContain(VOZ.originaisForaDoComputador);
  expect(raiz.textContent).toContain("/xadrez/Nuvem");
  expect(raiz.querySelector("iframe")).toBeNull();
});

it("caminho inválido nem tenta falar com o servidor local", () => {
  const buscar = vi.fn<typeof fetch>();
  const { raiz } = montar("/originais/%2e%2e/x", buscar);
  expect(buscar).not.toHaveBeenCalled();
  expect(raiz.textContent).toContain(VOZ.originaisCaminhoInvalido);
});

it("sair da tela antes da resposta não monta o quadro", async () => {
  let responder: () => void = () => undefined;
  const buscar = vi.fn<typeof fetch>(
    () => new Promise<Response>((r) => { responder = () => r(new Response(null)); }),
  );
  const { raiz, limpar } = montar("/originais/a", buscar);
  (limpar as () => void)();
  responder();
  await new Promise((r) => setTimeout(r, 10));
  expect(raiz.querySelector("iframe")).toBeNull();
});

it("depois de já ter falado com o servidor, a falha diz que ele está desligado", async () => {
  const ligado = vi.fn<typeof fetch>(async () => new Response(null));
  const primeira = montar("/originais/a", ligado);
  await vi.waitFor(() => expect(primeira.raiz.querySelector("iframe")).not.toBeNull());
  expect(localStorage.getItem("karu.armazenamento.respondeu")).toBe("1");

  const desligado = vi.fn<typeof fetch>(async () => {
    throw new TypeError("falhou");
  });
  const segunda = montar("/originais/a", desligado);
  await vi.waitFor(() => expect(segunda.raiz.querySelector(".karu-originais-aviso")).not.toBeNull());
  expect(segunda.raiz.textContent).toContain(VOZ.originaisServidorDesligado);
  expect(segunda.raiz.textContent).not.toContain(VOZ.originaisForaDoComputador);
});
