import type { ClienteHttp } from "./cliente-http";
import type { ArmazemEstado } from "./estado";

/** Contexto entregue a toda tela montada pelo roteador. */
export interface ContextoTela {
  readonly caminho: string;
  readonly estado: ArmazemEstado;
  readonly http: ClienteHttp;
  readonly navegar: (caminho: string) => void;
}

/** Função que monta uma tela dentro de `raiz` e opcionalmente devolve função de limpeza. */
export type MontadorTela = (raiz: HTMLElement, contexto: ContextoTela) => void | (() => void);

export interface DefinicaoRota {
  readonly caminho: string;
  readonly titulo: string;
  readonly aceitaSubrotas?: boolean;
  readonly montar: MontadorTela;
}

export interface ConfigRoteador {
  readonly rotas: readonly DefinicaoRota[];
  readonly rotaPadrao?: string;
  readonly naoEncontrada: MontadorTela;
  readonly tituloNaoEncontrada?: string;
  readonly estado: ArmazemEstado;
  readonly http: ClienteHttp;
  readonly alvo: HTMLElement;
  readonly janela?: Pick<Window, "location" | "addEventListener" | "removeEventListener">;
  readonly documento?: Pick<Document, "title">;
}

export interface RoteadorHash {
  iniciar(): void;
  destruir(): void;
  navegar(caminho: string): void;
  renderizarAtual(): void;
}

/** Normaliza um hash de URL (`""`, `"#"`, `"#/"`, `"#/inicio"`) para caminho canônico `"/..."`. */
export function normalizarCaminhoHash(hash: string, rotaPadrao = "/inicio"): string {
  const semCerquilha = hash.startsWith("#") ? hash.slice(1) : hash;
  const limpo = semCerquilha.trim();
  if (limpo === "" || limpo === "/") {
    return rotaPadrao;
  }
  const comBarra = limpo.startsWith("/") ? limpo : `/${limpo}`;
  return comBarra.length > 1 && comBarra.endsWith("/") ? comBarra.slice(0, -1) : comBarra;
}

/** Roteador simples por hash, sem dependências externas. */
export function criarRoteadorHash(config: ConfigRoteador): RoteadorHash {
  const rotaPadrao = config.rotaPadrao ?? "/inicio";
  const mapaRotas = new Map<string, DefinicaoRota>();
  const rotasPrefixo: DefinicaoRota[] = [];
  for (const rota of config.rotas) {
    const caminhoNorm = normalizarCaminhoHash(rota.caminho, rotaPadrao);
    if (rota.aceitaSubrotas) {
      rotasPrefixo.push({ ...rota, caminho: caminhoNorm });
    } else {
      mapaRotas.set(caminhoNorm, rota);
    }
  }
  rotasPrefixo.sort((a, b) => b.caminho.length - a.caminho.length);

  const janela = config.janela ?? window;
  const documento = config.documento ?? document;
  let limpezaAtual: (() => void) | undefined;

  const encontrarRota = (caminho: string): DefinicaoRota | undefined => {
    const caminhoSemQuery = caminho.split("?")[0] || "/";
    const exata = mapaRotas.get(caminhoSemQuery);
    if (exata) return exata;
    return rotasPrefixo.find(
      (r) => caminhoSemQuery === r.caminho || caminhoSemQuery.startsWith(`${r.caminho}/`),
    );
  };

  const renderizarCaminho = (caminhoBruto: string): void => {
    const caminho = normalizarCaminhoHash(caminhoBruto, rotaPadrao);

    if (limpezaAtual) {
      limpezaAtual();
      limpezaAtual = undefined;
    }

    config.alvo.replaceChildren();
    config.estado.atualizar({ rotaAtual: caminho });

    const rotaEncontrada = encontrarRota(caminho);
    const contexto: ContextoTela = {
      caminho,
      estado: config.estado,
      http: config.http,
      navegar,
    };

    if (rotaEncontrada) {
      documento.title = `${rotaEncontrada.titulo} · Karu`;
      const limpeza = rotaEncontrada.montar(config.alvo, contexto);
      if (typeof limpeza === "function") {
        limpezaAtual = limpeza;
      }
      return;
    }

    documento.title = `${config.tituloNaoEncontrada ?? "Não encontrada"} · Karu`;
    const limpeza = config.naoEncontrada(config.alvo, contexto);
    if (typeof limpeza === "function") {
      limpezaAtual = limpeza;
    }
  };

  const navegar = (caminho: string): void => {
    const normalizado = normalizarCaminhoHash(caminho, rotaPadrao);
    const novoHash = `#${normalizado}`;
    if (janela.location.hash !== novoHash) {
      janela.location.hash = novoHash;
      return;
    }
    renderizarCaminho(normalizado);
  };

  const aoMudarHash = (): void => {
    renderizarCaminho(janela.location.hash);
  };

  return {
    iniciar(): void {
      janela.addEventListener("hashchange", aoMudarHash);
      renderizarCaminho(janela.location.hash);
    },
    destruir(): void {
      janela.removeEventListener("hashchange", aoMudarHash);
      if (limpezaAtual) {
        limpezaAtual();
        limpezaAtual = undefined;
      }
    },
    navegar,
    renderizarAtual(): void {
      renderizarCaminho(janela.location.hash);
    },
  };
}
