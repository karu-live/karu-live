import { COFRE_EXEMPLO, type DadosCofreFalso } from "../dados/cofre-exemplo";
import { ROTA_API_ARVORE, ROTA_API_NOTA } from "./api";
import type { ClienteHttp, MetodoHttp, RespostaHttp } from "./cliente-http";

export class RotaNaoSimuladaError extends Error {
  readonly status: number;

  constructor(status: number, mensagem: string) {
    super(mensagem);
    this.name = "RotaNaoSimuladaError";
    this.status = status;
  }
}

/**
 * Cliente HTTP falso em memória que serve o cofre de exemplo (ou dados fornecidos)
 * para testes e `vite dev`, sem rede.
 */
export function criarClienteHttpCofreFalso(dados: DadosCofreFalso = COFRE_EXEMPLO): ClienteHttp {
  const requisitar = async <T>(metodo: MetodoHttp, caminho: string): Promise<RespostaHttp<T>> => {
    if (metodo !== "GET") {
      throw new RotaNaoSimuladaError(405, `Método não suportado no cliente falso: ${metodo}`);
    }

    const url = new URL(caminho, "http://karu.local");
    if (url.pathname === ROTA_API_ARVORE) {
      return {
        status: 200,
        dados: dados.arvore as T,
      };
    }

    if (url.pathname === ROTA_API_NOTA) {
      const caminhoNota = url.searchParams.get("caminho") ?? "";
      const nota = Object.hasOwn(dados.notas, caminhoNota) ? dados.notas[caminhoNota] : undefined;
      if (!nota) {
        throw new RotaNaoSimuladaError(404, `Nota não encontrada: ${caminhoNota}`);
      }
      return {
        status: 200,
        dados: nota as T,
      };
    }

    throw new RotaNaoSimuladaError(404, `Rota não simulada: ${url.pathname}`);
  };

  return {
    requisitar,
    obter: <T>(caminho: string) => requisitar<T>("GET", caminho),
    enviar: <T>(caminho: string) => requisitar<T>("POST", caminho),
  };
}
