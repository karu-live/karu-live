import { describe, expect, it, vi } from "vitest";
import { GRAFO_EXEMPLO } from "../dados/grafo-exemplo";
import { ErroClienteHttp, type ClienteHttp } from "./cliente-http";
import {
  carregarGrafoApi,
  criarCacheGrafo,
  ehRespostaGrafoApi,
  filtrarGrafoLocal,
  ROTA_API_GRAFO,
  TTL_CACHE_GRAFO_MS,
  type RespostaGrafoApi,
} from "./grafo";

function criarHttpFalso(dados: unknown): { http: ClienteHttp; obter: ReturnType<typeof vi.fn> } {
  const obter = vi.fn(async () => ({ status: 200, dados }));
  const http: ClienteHttp = {
    requisitar: async () => {
      throw new Error("não usado");
    },
    obter: obter as unknown as ClienteHttp["obter"],
    enviar: async () => {
      throw new Error("não usado");
    },
  };
  return { http, obter };
}

describe("contrato do grafo (/api/v1/grafo)", () => {
  it("valida o fixture de exemplo e recusa caminhos absolutos ou auto-laços", () => {
    expect(ehRespostaGrafoApi(GRAFO_EXEMPLO)).toBe(true);
    expect(
      ehRespostaGrafoApi({
        ...GRAFO_EXEMPLO,
        nos: [{ caminho: "/etc/passwd", titulo: "x", ambiente: "usuario1", tipo: "nota" }],
      }),
    ).toBe(false);
    expect(
      ehRespostaGrafoApi({
        ...GRAFO_EXEMPLO,
        arestas: [{ origem: "a.md", destino: "a.md" }],
      }),
    ).toBe(false);
  });

  it("chama GET /api/v1/grafo com filtros opcionais e valida o retorno", async () => {
    const { http, obter } = criarHttpFalso(GRAFO_EXEMPLO);
    const res = await carregarGrafoApi(http, { ambiente: "usuario1", limite: 200 });
    expect(obter).toHaveBeenCalledWith(`${ROTA_API_GRAFO}?ambiente=usuario1&limite=200`);
    expect(res).toEqual(GRAFO_EXEMPLO);

    const { http: httpTodos, obter: obterTodos } = criarHttpFalso(GRAFO_EXEMPLO);
    await carregarGrafoApi(httpTodos, { ambiente: "todos" });
    expect(obterTodos).toHaveBeenCalledWith(ROTA_API_GRAFO);

    const { http: httpAtualizar, obter: obterAtualizar } = criarHttpFalso(GRAFO_EXEMPLO);
    await carregarGrafoApi(httpAtualizar, { ambiente: "usuario1", atualizar: true });
    expect(obterAtualizar).toHaveBeenCalledWith(`${ROTA_API_GRAFO}?ambiente=usuario1&atualizar=1`);

    const { http: httpAtualizarTodos, obter: obterAtualizarTodos } = criarHttpFalso(GRAFO_EXEMPLO);
    await carregarGrafoApi(httpAtualizarTodos, { atualizar: true });
    expect(obterAtualizarTodos).toHaveBeenCalledWith(`${ROTA_API_GRAFO}?atualizar=1`);
  });

  it("cache de sessão reaproveita por 10 min, recarrega ao invalidar, ao expirar e com atualizar=1", async () => {
    let relogio = 1_000;
    const buscar = vi.fn(async () => GRAFO_EXEMPLO);
    const cache = criarCacheGrafo({
      buscar,
      exemplo: GRAFO_EXEMPLO,
      agora: () => relogio,
    });

    const primeiro = await cache.obter();
    expect(primeiro.exemplo).toBe(false);
    expect(buscar).toHaveBeenCalledTimes(1);

    // Dentro de 10 minutos, reaproveita sem nova chamada.
    relogio += TTL_CACHE_GRAFO_MS - 1;
    await cache.obter();
    expect(buscar).toHaveBeenCalledTimes(1);

    // Após 10 minutos, busca de novo.
    relogio += 2;
    await cache.obter();
    expect(buscar).toHaveBeenCalledTimes(2);

    // Invalidação (após escrita) força nova carga.
    cache.invalidar();
    await cache.obter();
    expect(buscar).toHaveBeenCalledTimes(3);

    // Atualização explícita (botão Sincronizar) envia atualizar=true e limpa o cache.
    await cache.obter("usuario1", { atualizar: true });
    expect(buscar).toHaveBeenLastCalledWith({ ambiente: "usuario1", atualizar: true });
    expect(buscar).toHaveBeenCalledTimes(4);
  });

  it("no 404 sinaliza dados de exemplo; outros erros propagam normalmente", async () => {
    const cache404 = criarCacheGrafo({
      buscar: async () => {
        throw new ErroClienteHttp("nao_encontrado", "404", 404);
      },
      exemplo: GRAFO_EXEMPLO,
    });
    const res = await cache404.obter("usuario1");
    expect(res.exemplo).toBe(true);
    expect(res.grafo.nos.every((n) => n.ambiente === "usuario1")).toBe(true);

    const cache500 = criarCacheGrafo({
      buscar: async () => {
        throw new ErroClienteHttp("erro_servidor", "500", 500);
      },
      exemplo: GRAFO_EXEMPLO,
    });
    await expect(cache500.obter()).rejects.toThrow("500");
  });

  it("rejeita resposta fora do contrato", async () => {
    const { http } = criarHttpFalso({ nos: "invalido" });
    await expect(carregarGrafoApi(http)).rejects.toThrow(/formato/i);
  });

  it("filtra grafo local por ambiente mantendo apenas arestas internas", () => {
    const filtrado: RespostaGrafoApi = filtrarGrafoLocal(GRAFO_EXEMPLO, "usuario1");
    expect(filtrado.nos.length).toBeGreaterThan(0);
    expect(filtrado.nos.every((n) => n.ambiente === "usuario1")).toBe(true);
    const caminhos = new Set(filtrado.nos.map((n) => n.caminho));
    for (const aresta of filtrado.arestas) {
      expect(caminhos.has(aresta.origem)).toBe(true);
      expect(caminhos.has(aresta.destino)).toBe(true);
    }
    expect(filtrarGrafoLocal(GRAFO_EXEMPLO, "todos")).toBe(GRAFO_EXEMPLO);
  });
});
