import { afterEach, expect, it, vi } from "vitest";
import { iniciarPortal } from "../../aplicacao";
import { criarApiRealVinculos } from "../../testes/api-real-vinculos";
import { VOZ } from "../../voz";

// Este teste sobe a API de verdade; sob carga (suíte inteira, CI) o padrão de 1 s por espera e de
// 5 s por teste fica justo. As asserções não mudam, só o tempo que damos a elas.
const ESPERA = { timeout: 15_000 };
const LIMITE_DO_TESTE = 60_000;

let api: Awaited<ReturnType<typeof criarApiRealVinculos>> | undefined;
let parar: (() => void) | undefined;
afterEach(async () => {
  parar?.();
  await api?.fechar();
});

function botao(pai: ParentNode, texto: string): HTMLButtonElement {
  const resultado = Array.from(pai.querySelectorAll("button")).find(b => b.textContent === texto);
  if (!resultado) throw new Error(texto);
  return resultado;
}

it("reconcilia, desfaz, descarta e restaura pela API real", async () => {
  document.body.innerHTML = '<main id="app"></main>';
  window.localStorage.clear();
  window.location.hash = "#/inicio";
  api = await criarApiRealVinculos();
  const raiz = document.getElementById("app")!;
  const inicial = await api.snapshot();
  parar = iniciarPortal(raiz, { http: api.http });
  const lateral = await vi.waitFor(() => botao(raiz, VOZ.ferramentaVinculos), ESPERA);
  lateral.click();
  const lista = () => raiz.querySelector(".reconciliacao-alvo");
  const volta = () => lista()?.querySelectorAll("li").length ?? 0;
  // O Portal descarta cliques enquanto uma operação está em andamento (`ocupado`), e a lista atualiza
  // na tela um instante antes de a operação terminar. Clicar nesse intervalo perde o clique; então
  // cada ação espera a tela ficar ociosa (o botão "Atualizar" volta a ficar habilitado).
  const ocioso = () =>
    vi.waitFor(() => expect(botao(raiz, VOZ.vinculosAtualizar).disabled).toBe(false), ESPERA);

  await vi.waitFor(() => expect(volta()).toBe(2), ESPERA);
  expect(lateral.getAttribute("aria-current")).toBe("page");
  await ocioso();
  botao(lista()!, VOZ.vinculosAdicionar).click();
  await vi.waitFor(() => expect(volta()).toBe(1), ESPERA);
  const aceito = await api.snapshot();
  expect(aceito.arquivos[api.alvo]).toContain(`[[${api.origens[1]!.slice(0, -3)}|`);
  expect(aceito.recibos).toHaveLength(1);
  expect(aceito.recibos[0]).toMatchObject({ tipo: "editar", quem: "usuario1", como: "humano" });

  await ocioso();
  botao(raiz, VOZ.vinculosDesfazer).click();
  await vi.waitFor(() => expect(volta()).toBe(2), ESPERA);
  expect((await api.snapshot()).arquivos).toEqual(inicial.arquivos);
  const confirmar = vi.spyOn(window, "confirm").mockReturnValue(true);
  await ocioso();
  botao(lista()!, VOZ.vinculosDescartar).click();
  await vi.waitFor(() => expect(volta()).toBe(1), ESPERA);
  await ocioso();
  botao(raiz, VOZ.vinculosAtualizar).click();
  await vi.waitFor(() => expect(botao(raiz, VOZ.vinculosAtualizar).disabled).toBe(false), ESPERA);
  expect(volta()).toBe(1);

  const descartados = raiz.querySelector<HTMLDetailsElement>(".reconciliacao-descartados-box")!;
  descartados.open = true;
  descartados.dispatchEvent(new Event("toggle"));
  const restaurar = await vi.waitFor(() => botao(descartados, VOZ.vinculosRestaurar), ESPERA);
  await ocioso();
  restaurar.click();
  await vi.waitFor(() => expect(volta()).toBe(2), ESPERA);
  expect((await api.snapshot()).arquivos).toEqual(inicial.arquivos);

  await ocioso();
  botao(lista()!, VOZ.vinculosAdicionarTodos(2)).click();
  await vi.waitFor(() => expect(raiz.textContent).toContain(VOZ.vinculosVazio), ESPERA);
  const lote = await api.snapshot();
  for (const caminho of api.origens)
    expect(lote.arquivos[api.alvo]).toContain(`[[${caminho.slice(0, -3)}|`);
  expect(Object.keys(lote.arquivos).sort()).toEqual(Object.keys(inicial.arquivos).sort());
  expect(lote.recibos.map(r => r.tipo)).toEqual(["editar", "desfazer", "editar"]);

  await ocioso();
  botao(raiz, VOZ.vinculosDesfazer).click();
  await vi.waitFor(() => expect(volta()).toBe(2), ESPERA);
  expect((await api.snapshot()).arquivos).toEqual(inicial.arquivos);
  confirmar.mockRestore();

  const nota = raiz.querySelector<HTMLAnchorElement>(".link-alvo-doc")!;
  nota.click();
  await vi.waitFor(() => expect(raiz.querySelector(".karu-nota-corpo")).not.toBeNull(), ESPERA);
  expect(raiz.querySelector("[data-tela='vinculos']")).toBeNull();
}, LIMITE_DO_TESTE);
