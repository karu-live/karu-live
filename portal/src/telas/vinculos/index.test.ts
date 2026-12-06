import { afterEach, expect, it, vi } from "vitest";
import { criarEstado } from "../../nucleo/estado";
import { criarClienteHttpReal } from "../../nucleo/cliente-http";
import { VOZ } from "../../voz";
import { montarTelaVinculos } from "./index";

const ROTA = "/api/v1/vinculos/reconciliacao";
const ALVO = "usuario1/projetos/casa.md";
const AREA = "usuario1/areas/cozinha.md";
const NOTA = "usuario1/notas/ideia.md";
const OUTRA = "usuario1/notas/apoio.md";
let limpar: (() => void) | void;
afterEach(() => { limpar?.(); vi.restoreAllMocks(); });

function botao(pai: ParentNode, texto: string): HTMLButtonElement {
  const resultado = Array.from(pai.querySelectorAll("button")).find(b => b.textContent === texto);
  if (!resultado) throw new Error(texto);
  return resultado;
}

function montar({ falhar = false } = {}) {
  const raiz = document.createElement("main");
  let pendencias = [{ nota: NOTA, titulo: "Ideia" }, { nota: OUTRA, titulo: "Apoio" }];
  let descartado = false;
  const posts: { rota: string; corpo: Record<string, unknown> }[] = [];
  const consultar = vi.fn();
  const json = (dados: unknown, status = 200) => new Response(JSON.stringify(dados), {
    status, headers: { "Content-Type": "application/json" },
  });
  const gravada = (caminho: string) => json({
    caminho, versao: "a".repeat(64), recibo: "b".repeat(32), alterou: true,
  });
  const fetchImpl = vi.fn<typeof fetch>(async (input, init) => {
    const rota = String(input);
    if (init?.method === "GET") {
      consultar(rota);
      if (rota === ROTA) return json({
        alvos: [{
          caminho: ALVO, titulo: "Casa", tipo: "projeto", secao: "## Vínculos no cofre",
          editavel: true, pendencias,
        }, {
          caminho: AREA, titulo: "Cozinha", tipo: "area", secao: "## Referências",
          editavel: false, pendencias: [{ nota: OUTRA, titulo: "Apoio" }],
        }],
        conflitos_apelidos: [{ caminho: "Não aparece" }],
        total_descartados: Number(descartado),
      });
      if (rota === ROTA + "/descartados") return json({ descartados: descartado ? [{
        alvo: ALVO, nota: NOTA, descartado_por: "usuario1", descartado_em: "2026-11-27T00:00:00Z",
      }] : [] });
      throw new Error(rota);
    }
    const corpo = JSON.parse(String(init?.body)) as Record<string, unknown>;
    posts.push({ rota, corpo });
    if (rota === ROTA + "/adicionar") {
      if (falhar) return json({ detail: "Falha" }, 409);
      pendencias = pendencias.filter(item => item.nota !== corpo["nota"]);
      return gravada(ALVO);
    }
    if (rota === ROTA + "/adicionar-todos") {
      pendencias = [];
      return gravada(ALVO);
    }
    if (rota === ROTA + "/descartar") {
      descartado = true;
      pendencias = pendencias.filter(item => item.nota !== corpo["nota"]);
      return json({ alvo: ALVO, nota: NOTA });
    }
    if (rota === ROTA + "/restaurar" || rota === "/api/v1/escrita/desfazer") {
      descartado = false;
      pendencias.unshift({ nota: NOTA, titulo: "Ideia" });
      return rota === ROTA + "/restaurar" ? json({ restaurado: true }) : gravada(ALVO);
    }
    throw new Error(rota);
  });
  limpar = montarTelaVinculos(raiz, {
    caminho: "/vinculos", estado: criarEstado(), http: criarClienteHttpReal({ fetchImpl }), navegar: vi.fn(),
  });
  return { raiz, posts, consultar };
}

it("agrupa por alvo, escreve direto e desfaz pelo recibo", async () => {
  const { raiz, posts, consultar } = montar();
  await vi.waitFor(() => expect(raiz.querySelectorAll(".reconciliacao-alvo")).toHaveLength(2));
  expect(consultar.mock.calls).toEqual([[ROTA]]);
  const [projeto, area] = raiz.querySelectorAll(".reconciliacao-alvo");
  expect(projeto!.querySelector("a")?.getAttribute("href")).toBe("#/nota/usuario1/projetos/casa.md");
  expect(projeto!.querySelectorAll("li")).toHaveLength(2);
  expect(botao(area!, VOZ.vinculosAdicionar).disabled).toBe(true);
  expect(raiz.textContent).not.toMatch(/Enriquecer|Apelidos|órfãs|quebrados/);
  expect(raiz.querySelector("[data-proposta]")).toBeNull();

  botao(projeto!, VOZ.vinculosAdicionar).click();
  await vi.waitFor(() => expect(raiz.querySelector(".reconciliacao-alvo")?.querySelectorAll("li")).toHaveLength(1));
  expect(posts[0]).toEqual({ rota: ROTA + "/adicionar", corpo: { alvo: ALVO, nota: NOTA } });
  botao(raiz, VOZ.vinculosDesfazer).click();
  await vi.waitFor(() => expect(raiz.querySelector(".reconciliacao-alvo")?.querySelectorAll("li")).toHaveLength(2));
  expect(posts[1]).toEqual({ rota: "/api/v1/escrita/desfazer", corpo: { recibo: "b".repeat(32) } });
});

it("descarta com confirmação, lista ao abrir e restaura o par exato", async () => {
  const { raiz, posts, consultar } = montar();
  const confirmar = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
  await vi.waitFor(() => expect(raiz.querySelectorAll(".reconciliacao-alvo")).toHaveLength(2));
  const descartar = botao(raiz, VOZ.vinculosDescartar);
  descartar.click();
  expect(posts).toEqual([]);
  descartar.click();
  await vi.waitFor(() => expect(raiz.querySelector("summary")?.textContent).toBe(VOZ.vinculosDescartados(1)));
  expect(posts[0]).toEqual({ rota: ROTA + "/descartar", corpo: { alvo: ALVO, nota: NOTA } });
  expect(consultar).not.toHaveBeenCalledWith(ROTA + "/descartados");

  const detalhes = raiz.querySelector("details")!;
  detalhes.open = true;
  detalhes.dispatchEvent(new Event("toggle"));
  const restaurar = await vi.waitFor(() => botao(detalhes, VOZ.vinculosRestaurar));
  restaurar.click();
  await vi.waitFor(() => expect(detalhes.textContent).toContain(VOZ.vinculosDescartadosVazio));
  expect(posts[1]).toEqual({ rota: ROTA + "/restaurar", corpo: { alvo: ALVO, nota: NOTA } });
  expect(raiz.querySelector(".reconciliacao-alvo")?.querySelectorAll("li")).toHaveLength(2);
  expect(confirmar).toHaveBeenCalledTimes(2);
});

it("limita Adicionar todos ao alvo do cartão", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  const { raiz, posts } = montar();
  const adicionar = await vi.waitFor(() => botao(raiz, VOZ.vinculosAdicionarTodos(2)));
  adicionar.click();
  await vi.waitFor(() => expect(raiz.querySelectorAll(".reconciliacao-alvo")).toHaveLength(1));
  expect(raiz.querySelector(".reconciliacao-alvo h3")?.textContent).toBe("Cozinha");
  expect(posts).toEqual([{ rota: ROTA + "/adicionar-todos", corpo: { caminho: ALVO } }]);
});

it("mostra erro sem retirar a pendência e permite atualizar", async () => {
  const { raiz, consultar } = montar({ falhar: true });
  const adicionar = await vi.waitFor(() => botao(raiz, VOZ.vinculosAdicionar));
  adicionar.click();
  await vi.waitFor(() => expect(raiz.querySelector('[role="alert"]')?.textContent).toBe(VOZ.vinculosErroAcao));
  expect(raiz.querySelectorAll(".reconciliacao-alvo li")).toHaveLength(3);
  expect(raiz.querySelector(".reconciliacao-recibos")?.childElementCount).toBe(0);
  botao(raiz, VOZ.vinculosAtualizar).click();
  await vi.waitFor(() => expect(consultar).toHaveBeenCalledTimes(2));
});
