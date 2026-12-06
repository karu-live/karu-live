/**
 * Chamadas da API de vínculo com o Telegram (`/api/v1/telegram/vinculo`).
 */

import type {
  FalhaTelegram,
  ResultadoCodigo,
  ResultadoDesvincular,
  ResultadoVinculo,
} from "../componentes/telegram";
import {
  ehCodigoTelegramApi,
  ehVinculoTelegramApi,
  ROTA_API_TELEGRAM_VINCULO,
} from "./api";
import { ErroClienteHttp, type ClienteHttp } from "./cliente-http";

function mapearFalhaTelegram(erro: unknown): FalhaTelegram {
  if (!(erro instanceof ErroClienteHttp)) return "generica";
  switch (erro.tipo) {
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

/** Consulta `GET /api/v1/telegram/vinculo`; propaga 401 para o fluxo de sessão expirada. */
export async function conferirVinculoTelegram(http: ClienteHttp): Promise<ResultadoVinculo> {
  try {
    const resp = await http.obter(ROTA_API_TELEGRAM_VINCULO);
    if (!ehVinculoTelegramApi(resp.dados)) {
      return { ok: false, falha: "generica" };
    }
    return { ok: true, vinculado: resp.dados.vinculado };
  } catch (erro) {
    if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") {
      throw erro;
    }
    return { ok: false, falha: mapearFalhaTelegram(erro) };
  }
}

/** Gera um código curto de vínculo (`POST /api/v1/telegram/vinculo`). */
export async function gerarCodigoTelegram(http: ClienteHttp): Promise<ResultadoCodigo> {
  try {
    const resp = await http.requisitar("POST", ROTA_API_TELEGRAM_VINCULO);
    if (!ehCodigoTelegramApi(resp.dados)) {
      return { ok: false, falha: "generica" };
    }
    return { ok: true, codigo: resp.dados.codigo, expira: resp.dados.expira };
  } catch (erro) {
    if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") {
      throw erro;
    }
    return { ok: false, falha: mapearFalhaTelegram(erro) };
  }
}

/** Desfaz o vínculo da pessoa logada (`DELETE /api/v1/telegram/vinculo`). */
export async function desvincularTelegram(http: ClienteHttp): Promise<ResultadoDesvincular> {
  try {
    await http.requisitar("DELETE", ROTA_API_TELEGRAM_VINCULO);
    return { ok: true };
  } catch (erro) {
    if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") {
      throw erro;
    }
    return { ok: false, falha: mapearFalhaTelegram(erro) };
  }
}
