import type { ModoTarefas } from "../componentes/abas-tarefas";
/**
 * Lógica de consulta e filtro por ambiente do painel de Tarefas (`/api/v1/tarefas/painel`).
 */

import {
  AMBIENTE_TODOS,
  ROTA_API_TAREFAS,
  type PainelTarefasApi,
} from "../telas/tarefas";
import { ehPainelTarefasApi } from "./api";
import { ErroClienteHttp, type ClienteHttp } from "./cliente-http";

/** Lê `?ambiente=<id>` da rota hash; sem parâmetro ou vazio devolve `AMBIENTE_TODOS`. */
export function extrairAmbienteDaRota(rota: string): string {
  const idx = rota.indexOf("?");
  if (idx === -1) return AMBIENTE_TODOS;
  const params = new URLSearchParams(rota.slice(idx + 1));
  const ambiente = params.get("ambiente")?.trim() ?? "";
  return ambiente !== "" ? ambiente : AMBIENTE_TODOS;
}

/** Monta a rota hash de `/tarefas` preservando o filtro de ambiente, se houver. */
export function caminhoComFiltroAmbiente(ambiente: string, modo: ModoTarefas = "tarefas"): string {
  const limpo = ambiente.trim();
  if (limpo === "" || limpo === AMBIENTE_TODOS) {
    return modo === "tarefas" ? "/tarefas" : `/tarefas?modo=${modo}`;
  }
  return `/tarefas?ambiente=${encodeURIComponent(limpo)}${modo === "tarefas" ? "" : `&modo=${modo}`}`;
}

/** Busca `GET /api/v1/tarefas/painel` e valida o formato em tempo de execução. */
export async function carregarPainelTarefas(
  http: ClienteHttp,
  ambiente: string,
): Promise<PainelTarefasApi> {
  const limpo = ambiente.trim();
  const url =
    limpo === "" || limpo === AMBIENTE_TODOS
      ? ROTA_API_TAREFAS
      : `${ROTA_API_TAREFAS}?ambiente=${encodeURIComponent(limpo)}`;

  const resp = await http.obter<PainelTarefasApi>(url);
  if (!ehPainelTarefasApi(resp.dados)) {
    throw new ErroClienteHttp("formato_invalido", "Resposta fora do formato esperado.");
  }
  return resp.dados;
}

/** Reconhece as quatro apresentações suportadas, sem alterar a consulta da API. */
export function extrairModoTarefas(rota: string): ModoTarefas {
  const query = rota.split("?")[1] ?? "";
  const modo = new URLSearchParams(query).get("modo");
  return modo === "compras" || modo === "projetos" || modo === "areas" ? modo : "tarefas";
}
