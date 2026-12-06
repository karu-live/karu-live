/** Leitor da tabela única de códigos rápidos exposta pela API do Karu. */
import { ROTA_API_CODIGOS_RAPIDOS } from "./api";
import type { ClienteHttp } from "./cliente-http";

export interface CodigoRapido {
  readonly acao: string;
  readonly descricao: string;
}

export interface CodigosRapidos {
  readonly versao: number;
  readonly codigos: Readonly<Record<string, CodigoRapido>>;
}

export async function lerCodigosRapidos(http: ClienteHttp): Promise<CodigosRapidos> {
  const { dados } = await http.obter<unknown>(ROTA_API_CODIGOS_RAPIDOS);
  if (typeof dados !== "object" || dados === null || Array.isArray(dados)) {
    throw new Error("Tabela de códigos inválida");
  }
  const tabela = dados as Record<string, unknown>;
  if (tabela.versao !== 1 || typeof tabela.codigos !== "object" || tabela.codigos === null) {
    throw new Error("Tabela de códigos inválida");
  }
  const codigos = tabela.codigos as Record<string, unknown>;
  for (const simbolo of ["#", "$", "@", "%"]) {
    const codigo = codigos[simbolo];
    if (typeof codigo !== "object" || codigo === null) throw new Error("Código inválido");
    const item = codigo as Record<string, unknown>;
    if (typeof item.acao !== "string" || typeof item.descricao !== "string") {
      throw new Error("Código inválido");
    }
  }
  return tabela as unknown as CodigosRapidos;
}
