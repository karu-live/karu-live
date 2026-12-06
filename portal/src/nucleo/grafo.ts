/**
 * Contrato e cliente HTTP da rota `GET /api/v1/grafo` (Mapa de Conexões).
 * Alinhado com `ESPEC-MAPA-CONEXOES.md`.
 */

import { ErroClienteHttp, type ClienteHttp } from "./cliente-http";

export const ROTA_API_GRAFO = "/api/v1/grafo";
export const LIMITE_NOS_GRAFO_PADRAO = 500;
export const TTL_CACHE_GRAFO_MS = 10 * 60 * 1000;

export type TipoNoGrafo = "nota" | "projeto" | "area" | "tarefas_avulsas";

export interface NoGrafoApi {
  readonly caminho: string;
  readonly titulo: string;
  readonly ambiente: string;
  readonly tipo: TipoNoGrafo;
}

export interface ArestaGrafoApi {
  readonly origem: string;
  readonly destino: string;
}

export interface RespostaGrafoApi {
  readonly nos: readonly NoGrafoApi[];
  readonly arestas: readonly ArestaGrafoApi[];
  readonly total_nos: number;
  readonly truncado: boolean;
}

const TIPOS_VALIDOS = new Set<string>(["nota", "projeto", "area", "tarefas_avulsas"]);

function ehObjeto(valor: unknown): valor is Record<string, unknown> {
  return typeof valor === "object" && valor !== null && !Array.isArray(valor);
}

function ehCaminhoRelativoSeguro(valor: unknown): valor is string {
  return (
    typeof valor === "string" &&
    valor.trim() !== "" &&
    !valor.startsWith("/") &&
    !valor.includes("\\") &&
    !valor.split("/").includes("..")
  );
}

function ehNoGrafoApi(valor: unknown): valor is NoGrafoApi {
  return (
    ehObjeto(valor) &&
    ehCaminhoRelativoSeguro(valor["caminho"]) &&
    typeof valor["titulo"] === "string" &&
    typeof valor["ambiente"] === "string" &&
    valor["ambiente"].trim() !== "" &&
    typeof valor["tipo"] === "string" &&
    TIPOS_VALIDOS.has(valor["tipo"])
  );
}

function ehArestaGrafoApi(valor: unknown): valor is ArestaGrafoApi {
  return (
    ehObjeto(valor) &&
    ehCaminhoRelativoSeguro(valor["origem"]) &&
    ehCaminhoRelativoSeguro(valor["destino"]) &&
    valor["origem"] !== valor["destino"]
  );
}

/** Valida em tempo de execução o payload de `GET /api/v1/grafo`. */
export function ehRespostaGrafoApi(valor: unknown): valor is RespostaGrafoApi {
  return (
    ehObjeto(valor) &&
    Array.isArray(valor["nos"]) &&
    valor["nos"].every(ehNoGrafoApi) &&
    Array.isArray(valor["arestas"]) &&
    valor["arestas"].every(ehArestaGrafoApi) &&
    typeof valor["total_nos"] === "number" &&
    Number.isInteger(valor["total_nos"]) &&
    valor["total_nos"] >= 0 &&
    typeof valor["truncado"] === "boolean"
  );
}

export interface OpcoesCarregarGrafo {
  readonly ambiente?: string;
  readonly limite?: number;
  readonly atualizar?: boolean;
}

/** Busca o grafo no servidor (`GET /api/v1/grafo`) e valida o contrato. */
export async function carregarGrafoApi(
  http: ClienteHttp,
  opcoes: OpcoesCarregarGrafo = {},
): Promise<RespostaGrafoApi> {
  const params = new URLSearchParams();
  if (opcoes.ambiente && opcoes.ambiente !== "todos") {
    params.set("ambiente", opcoes.ambiente);
  }
  if (opcoes.limite !== undefined) {
    params.set("limite", String(opcoes.limite));
  }
  if (opcoes.atualizar) {
    params.set("atualizar", "1");
  }
  const query = params.toString();
  const url = query === "" ? ROTA_API_GRAFO : `${ROTA_API_GRAFO}?${query}`;
  const resp = await http.obter<RespostaGrafoApi>(url);
  if (!ehRespostaGrafoApi(resp.dados)) {
    throw new ErroClienteHttp("formato_invalido", "Resposta do grafo fora do formato esperado.");
  }
  return resp.dados;
}

export interface ResultadoGrafoCache {
  readonly grafo: RespostaGrafoApi;
  readonly exemplo: boolean;
}

export interface OpcoesCacheGrafo {
  readonly buscar: (opcoes: OpcoesCarregarGrafo) => Promise<RespostaGrafoApi>;
  readonly exemplo?: RespostaGrafoApi;
  readonly ttlMs?: number;
  readonly agora?: () => number;
}

export interface CacheGrafo {
  obter(ambiente?: string, opcoes?: { readonly atualizar?: boolean }): Promise<ResultadoGrafoCache>;
  invalidar(): void;
}

/**
 * Cache em memória do grafo na sessão: reaproveita o resultado por até 10 min,
 * recarrega ao invalidar (escritas/sair) ou quando `atualizar: true` (`?atualizar=1`),
 * e cai no exemplo sinalizado (`exemplo: true`) apenas quando a rota responde 404.
 */
export function criarCacheGrafo(opcoes: OpcoesCacheGrafo): CacheGrafo {
  const ttlMs = opcoes.ttlMs ?? TTL_CACHE_GRAFO_MS;
  const agora = opcoes.agora ?? (() => Date.now());
  const entradas = new Map<string, { readonly resultado: ResultadoGrafoCache; readonly obtidoEm: number }>();

  const chaveDe = (ambiente?: string): string =>
    ambiente && ambiente !== "todos" ? ambiente : "todos";

  return {
    async obter(
      ambiente?: string,
      opts: { readonly atualizar?: boolean } = {},
    ): Promise<ResultadoGrafoCache> {
      const chave = chaveDe(ambiente);
      const atualizar = opts.atualizar === true;
      if (atualizar) {
        entradas.clear();
      } else {
        const salva = entradas.get(chave);
        if (salva && agora() - salva.obtidoEm < ttlMs) {
          return salva.resultado;
        }
      }

      let resultado: ResultadoGrafoCache;
      try {
        const grafo = await opcoes.buscar({
          ambiente: chave === "todos" ? undefined : chave,
          atualizar,
        });
        resultado = { grafo, exemplo: false };
      } catch (erro: unknown) {
        if (opcoes.exemplo && erro instanceof ErroClienteHttp && erro.status === 404) {
          resultado = {
            grafo: filtrarGrafoLocal(opcoes.exemplo, chave === "todos" ? undefined : chave),
            exemplo: true,
          };
        } else {
          throw erro;
        }
      }

      entradas.set(chave, { resultado, obtidoEm: agora() });
      return resultado;
    },
    invalidar(): void {
      entradas.clear();
    },
  };
}

/** Filtra um grafo local (fixture) por ambiente, preservando apenas arestas internas ao filtro. */
export function filtrarGrafoLocal(
  grafo: RespostaGrafoApi,
  ambiente?: string,
): RespostaGrafoApi {
  if (!ambiente || ambiente === "todos") {
    return grafo;
  }
  const nos = grafo.nos.filter((no) => no.ambiente === ambiente);
  const presentes = new Set(nos.map((no) => no.caminho));
  const arestas = grafo.arestas.filter(
    (aresta) => presentes.has(aresta.origem) && presentes.has(aresta.destino),
  );
  return {
    nos,
    arestas,
    total_nos: nos.length,
    truncado: false,
  };
}
