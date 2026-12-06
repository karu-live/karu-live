import type { PessoaLogadaApi } from "./api";

/** Tema visual suportado pelo Portal. */
export type Tema = "light" | "dark";

/**
 * Identificador livre de ambiente: `compartilhado` ou o identificador individual de qualquer pessoa.
 * Sem enumeração fechada no núcleo para suportar número livre de membros.
 */
export type Ambiente = string;

/** Descrição de um ambiente disponível para seleção no Portal. */
export interface DescricaoAmbiente {
  readonly id: Ambiente;
  readonly rotulo: string;
}

/** Estado mínimo compartilhado entre cabeçalho, roteador e telas. */
export interface EstadoPortal {
  readonly tema: Tema;
  readonly ambientes: readonly DescricaoAmbiente[];
  readonly rotaAtual: string;
  readonly pessoa: PessoaLogadaApi | null;
}

export type OuvinteEstado = (estado: EstadoPortal) => void;

export interface ArmazemEstado {
  obter(): EstadoPortal;
  atualizar(parcial: Partial<EstadoPortal>): EstadoPortal;
  assinar(ouvinte: OuvinteEstado): () => void;
}

const ESTADO_PADRAO: EstadoPortal = {
  tema: "light",
  ambientes: [{ id: "compartilhado", rotulo: "compartilhado" }],
  rotaAtual: "/inicio",
  pessoa: null,
};

/** Cria um armazém de estado mínimo reativo em memória. */
export function criarEstado(inicial: Partial<EstadoPortal> = {}): ArmazemEstado {
  let atual: EstadoPortal = { ...ESTADO_PADRAO, ...inicial };
  const ouvintes = new Set<OuvinteEstado>();

  return {
    obter(): EstadoPortal {
      return atual;
    },
    atualizar(parcial: Partial<EstadoPortal>): EstadoPortal {
      atual = { ...atual, ...parcial };
      for (const ouvinte of ouvintes) {
        ouvinte(atual);
      }
      return atual;
    },
    assinar(ouvinte: OuvinteEstado): () => void {
      ouvintes.add(ouvinte);
      return () => {
        ouvintes.delete(ouvinte);
      };
    },
  };
}
