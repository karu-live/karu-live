/**
 * Lógica de consulta da caixa de busca (`/api/v1/busca`) e sincronização com a hash `#/busca?q=`.
 */

import type { ConsultaBusca, FalhaBusca, ResultadoDaBusca } from "../componentes/busca";
import { ehRespostaBuscaApi, ROTA_API_BUSCA, type RespostaBuscaApi } from "./api";
import { ErroClienteHttp, type ClienteHttp } from "./cliente-http";

const CONSULTA_MAXIMA = 200;

/** Extrai `q` de `#/busca?q=...`; fora de `/busca`, devolve `""`. */
export function extrairConsultaBuscaDaRota(rota: string): string {
  const idx = rota.indexOf("?");
  const caminhoBase = (idx === -1 ? rota : rota.slice(0, idx)) || "/";
  if (caminhoBase !== "/busca" || idx === -1) {
    return "";
  }
  const params = new URLSearchParams(rota.slice(idx + 1));
  return params.get("q")?.trim() ?? "";
}

/** Monta a rota hash `#/busca?q=...` ou `/inicio` quando a consulta é limpa. */
export function caminhoBuscaComConsulta(q: string): string {
  const limpa = q.trim();
  if (limpa === "") {
    return "/inicio";
  }
  return `/busca?q=${encodeURIComponent(limpa)}`;
}

function mapearFalhaBusca(erro: unknown, consultaLimpa: string): FalhaBusca {
  if (!(erro instanceof ErroClienteHttp)) return "generica";
  switch (erro.tipo) {
    case "nao_encontrado":
      return "ambiente";
    case "requisicao_invalida":
      if (consultaLimpa === "") return "consultaVazia";
      if (consultaLimpa.length > CONSULTA_MAXIMA) return "consultaLonga";
      return "generica";
    case "limite_excedido":
      return "limite";
    case "tempo_esgotado":
      return "demorou";
    case "rede":
      return "semResposta";
    default:
      return "generica";
  }
}

/** Consulta `GET /api/v1/busca` com `AbortSignal`, validação de contrato e propagação de 401. */
export async function executarBusca(
  http: ClienteHttp,
  consulta: ConsultaBusca,
  sinal: AbortSignal,
): Promise<ResultadoDaBusca> {
  const q = consulta.q.trim();
  if (q === "") {
    return { ok: false, falha: "consultaVazia" };
  }
  if (q.length > CONSULTA_MAXIMA) {
    return { ok: false, falha: "consultaLonga" };
  }

  const params = new URLSearchParams({ q });
  if (consulta.ambiente && consulta.ambiente.trim() !== "") {
    params.set("ambiente", consulta.ambiente.trim());
  }
  if (consulta.tipo && consulta.tipo.trim() !== "") {
    params.set("tipo", consulta.tipo.trim());
  }

  try {
    const resp = await http.obter<RespostaBuscaApi>(`${ROTA_API_BUSCA}?${params.toString()}`, {
      signal: sinal,
    });
    if (!ehRespostaBuscaApi(resp.dados)) {
      return { ok: false, falha: "generica" };
    }
    return { ok: true, resultados: resp.dados.resultados };
  } catch (erro) {
    if (sinal.aborted) {
      throw erro;
    }
    if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") {
      throw erro;
    }
    return { ok: false, falha: mapearFalhaBusca(erro, q) };
  }
}
