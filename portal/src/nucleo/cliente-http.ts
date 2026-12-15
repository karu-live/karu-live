import { VOZ } from "../voz";
import {
  ROTA_API_CONVERSAS,
  ROTA_API_CONVITES,
  ROTA_API_CONVITES_VISTO,
  ROTA_API_ESCRITA_DESFAZER,
  ROTA_API_INBOX_CURAR,
  ROTA_API_INBOX_DESCARTAR,
  ROTA_API_INBOX_ITEM,
  ROTA_API_NOTA,
  ROTA_API_NOTA_ARQUIVAR,
  ROTA_API_NOTA_STATUS,
  ROTA_API_SESSAO_ENTRAR,
  ROTA_API_SESSAO_PRIMEIRO_ACESSO,
  ROTA_API_SESSAO_SAIR,
  ROTA_API_TAREFAS_ADICIONAR,
  ROTA_API_TAREFAS_MARCAR,
  ROTA_API_TELEGRAM_VINCULO,
  ROTA_API_VINCULOS,
} from "./api";

/** Métodos HTTP previstos pelo cliente do Portal. */
export type MetodoHttp = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

export interface OpcoesRequisicao {
  readonly headers?: Readonly<Record<string, string>>;
  readonly corpo?: unknown;
  readonly signal?: AbortSignal;
}

export interface RespostaHttp<T> {
  readonly status: number;
  readonly dados: T;
}

export type TipoErroHttp =
  | "nao_encontrado"
  | "nao_autorizado"
  | "senha_incorreta"
  | "conflito"
  | "limite_excedido"
  | "requisicao_invalida"
  | "erro_servidor"
  | "http"
  | "tempo_esgotado"
  | "rede"
  | "formato_invalido"
  | "metodo_nao_permitido"
  | "payload_grande";

export class ErroClienteHttp extends Error {
  readonly tipo: TipoErroHttp;
  readonly status?: number;
  readonly dados?: unknown;

  constructor(tipo: TipoErroHttp, mensagem: string, status?: number, dados?: unknown) {
    super(mensagem);
    this.name = "ErroClienteHttp";
    this.tipo = tipo;
    this.status = status;
    this.dados = dados;
  }
}

/** Reconhece o limite por pessoa sem confundir com o teto de custo ou a proteção do login. */
export function mensagemLimitePedidos(dados: unknown): string | undefined {
  if (dados === null || typeof dados !== "object") return undefined;
  const { codigo, detail } = dados as Record<string, unknown>;
  return codigo === "limite_pedidos" && typeof detail === "string" && detail.trim()
    ? detail : undefined;
}

export class ClienteHttpNaoLigadoError extends Error {
  constructor(metodo: MetodoHttp, caminho: string) {
    super(
      `Cliente HTTP do esqueleto não está ligado ao motor (chamada ${metodo} ${caminho} bloqueada).`,
    );
    this.name = "ClienteHttpNaoLigadoError";
  }
}

/**
 * Contrato mínimo de comunicação com o motor.
 * Telas e componentes dependem desta interface, permitindo trocar o cliente real por um falso nos testes.
 */
export interface ClienteHttp {
  requisitar<T>(
    metodo: MetodoHttp,
    caminho: string,
    opcoes?: OpcoesRequisicao,
  ): Promise<RespostaHttp<T>>;
  obter<T>(caminho: string, opcoes?: Omit<OpcoesRequisicao, "corpo">): Promise<RespostaHttp<T>>;
  enviar<T>(caminho: string, corpo: unknown, opcoes?: Omit<OpcoesRequisicao, "corpo">): Promise<RespostaHttp<T>>;
  readonly fetchImpl?: typeof fetch;
}

export interface OpcoesClienteHttpReal {
  readonly timeoutMs?: number;
  readonly fetchImpl?: typeof fetch;
}

const TIMEOUT_PADRAO_MS = 10_000;

function ehCaminhoMesmaOrigem(caminho: string): boolean {
  if (!caminho.startsWith("/")) return false;
  if (caminho.startsWith("//") || caminho.startsWith("/\\") || caminho.startsWith("\\/")) {
    return false;
  }
  const origemBase =
    typeof location !== "undefined" && location.origin && location.origin !== "null"
      ? location.origin
      : "http://localhost";
  try {
    const resolvida = new URL(caminho, origemBase);
    return resolvida.origin === origemBase;
  } catch {
    return false;
  }
}

function erroParaStatusHttp(status: number): ErroClienteHttp {
  if (status === 400) {
    return new ErroClienteHttp("requisicao_invalida", "Pedido inválido.", status);
  }
  if (status === 401) {
    return new ErroClienteHttp("nao_autorizado", "É preciso entrar.", status);
  }
  if (status === 404) {
    return new ErroClienteHttp("nao_encontrado", "Conteúdo não encontrado.", status);
  }
  if (status === 409) {
    return new ErroClienteHttp("conflito", "Conflito.", status);
  }
  if (status === 413) {
    return new ErroClienteHttp("payload_grande", "A nota é grande demais.", status);
  }
  if (status >= 500) {
    return new ErroClienteHttp("erro_servidor", "O servidor não conseguiu responder.", status);
  }
  return new ErroClienteHttp("http", "Não foi possível concluir a leitura.", status);
}

/** Converte erros HTTP ou de contrato em mensagens amigáveis, na voz do Karu, sem detalhes técnicos. */
export function mensagemAmigavelErroHttp(
  erro: unknown,
  contexto: "nota" | "arvore" = "nota",
): { readonly titulo: string; readonly descricao: string } {
  const tipo = erro instanceof ErroClienteHttp ? erro.tipo : undefined;

  if (tipo === "nao_encontrado") {
    return contexto === "nota" ? VOZ.erro.notaNaoEncontrada : VOZ.erro.cofreNaoEncontrado;
  }

  if (tipo === "requisicao_invalida") {
    return VOZ.erro.caminhoInvalido;
  }

  if (tipo === "tempo_esgotado") {
    return VOZ.erro.demorou;
  }

  if (tipo === "formato_invalido") {
    return VOZ.erro.respostaInesperada;
  }

  if (tipo === "erro_servidor" || tipo === "rede") {
    return VOZ.erro.semResposta;
  }

  return contexto === "nota" ? VOZ.erro.abrirNota : VOZ.erro.carregarCofre;
}

const ROTAS_POST_PERMITIDAS: ReadonlySet<string> = new Set([
  ROTA_API_SESSAO_ENTRAR,
  ROTA_API_SESSAO_PRIMEIRO_ACESSO,
  ROTA_API_SESSAO_SAIR,
  ROTA_API_CONVITES,
  ROTA_API_CONVITES_VISTO,
  ROTA_API_NOTA,
  ROTA_API_NOTA_ARQUIVAR,
  ROTA_API_NOTA_STATUS,
  ROTA_API_TAREFAS_ADICIONAR,
  ROTA_API_TAREFAS_MARCAR,
  ROTA_API_ESCRITA_DESFAZER,
  ROTA_API_CONVERSAS,
  `${ROTA_API_CONVERSAS}/injetar-nota`,
  ROTA_API_INBOX_CURAR,
  ROTA_API_INBOX_DESCARTAR,
  ROTA_API_TELEGRAM_VINCULO,
  `${ROTA_API_VINCULOS}/enriquecer`,
  `${ROTA_API_VINCULOS}/jardinagem`,
  `${ROTA_API_VINCULOS}/jardinagem/aceitar`,
  `${ROTA_API_VINCULOS}/jardinagem/descartar`,
  `${ROTA_API_VINCULOS}/reconciliacao`,
  `${ROTA_API_VINCULOS}/reconciliacao/adicionar`,
  `${ROTA_API_VINCULOS}/reconciliacao/adicionar-todos`,
  `${ROTA_API_VINCULOS}/reconciliacao/renumerar-apelido`,
  `${ROTA_API_VINCULOS}/reconciliacao/descartar`,
  `${ROTA_API_VINCULOS}/reconciliacao/restaurar`,
]);

const ROTAS_PUT_PERMITIDAS: ReadonlySet<string> = new Set([ROTA_API_NOTA, ROTA_API_INBOX_ITEM]);
const ROTAS_DELETE_PERMITIDAS: ReadonlySet<string> = new Set([ROTA_API_TELEGRAM_VINCULO]);
const REGEX_POST_PROPOSTA = /^\/api\/v1\/propostas\/[^/]+\/(aprovar|recusar|editar)$/;
const REGEX_DELETE_CONVERSA = /^\/api\/v1\/conversas\/[^/]+$/;
const REGEX_PATCH_CONVERSA = /^\/api\/v1\/conversas\/[0-9a-f]{32}$/;
const REGEX_POST_CONVERSA = /^\/api\/v1\/conversas\/[0-9a-f]{32}\/(restaurar|mensagens\/[1-9][0-9]*\/desfazer)$/;

/**
 * Cliente HTTP real do Portal: GET nas rotas do cofre e POST/PUT/PATCH/DELETE apenas nas rotas
 * permitidas (escrita, conversas, propostas e vínculo do Telegram), sempre na mesma origem, com `credentials: "same-origin"`, `redirect: "error"` e
 * timeout.
 */
export function criarClienteHttpReal(opcoesCliente: OpcoesClienteHttpReal = {}): ClienteHttp {
  const timeoutMs = opcoesCliente.timeoutMs ?? TIMEOUT_PADRAO_MS;
  const executarFetch = opcoesCliente.fetchImpl ?? globalThis.fetch;

  const requisitar = async <T>(
    metodo: MetodoHttp,
    caminho: string,
    opcoes?: OpcoesRequisicao,
  ): Promise<RespostaHttp<T>> => {
    if (!ehCaminhoMesmaOrigem(caminho)) {
      throw new ErroClienteHttp("requisicao_invalida", "Caminho fora da mesma origem.");
    }
    const caminhoSemQuery = caminho.split("?")[0] ?? "";
    const metodoPermitido =
      metodo === "GET" ||
      (metodo === "POST" &&
        (ROTAS_POST_PERMITIDAS.has(caminhoSemQuery) ||
          REGEX_POST_PROPOSTA.test(caminhoSemQuery) || REGEX_POST_CONVERSA.test(caminhoSemQuery))) ||
      (metodo === "PUT" && ROTAS_PUT_PERMITIDAS.has(caminhoSemQuery)) ||
      (metodo === "PATCH" && REGEX_PATCH_CONVERSA.test(caminhoSemQuery)) ||
      (metodo === "DELETE" &&
        (ROTAS_DELETE_PERMITIDAS.has(caminhoSemQuery) ||
          REGEX_DELETE_CONVERSA.test(caminhoSemQuery)));
    if (!metodoPermitido) {
      throw new ErroClienteHttp("metodo_nao_permitido", "Operação não permitida.");
    }

    const controlador = new AbortController();
    let expirouPorTimeout = false;
    const temporizador = setTimeout(() => {
      expirouPorTimeout = true;
      controlador.abort();
    }, caminhoSemQuery === ROTA_API_INBOX_CURAR ? 600_000
      : caminhoSemQuery === `${ROTA_API_CONVERSAS}/injetar-nota` ? 40_000 : timeoutMs);

    const aoAbortarExterno = (): void => {
      controlador.abort();
    };
    if (opcoes?.signal) {
      if (opcoes.signal.aborted) {
        controlador.abort();
      } else {
        opcoes.signal.addEventListener("abort", aoAbortarExterno, { once: true });
      }
    }

    let dados: unknown;
    try {
      const temCorpo = opcoes?.corpo !== undefined && (metodo === "POST" || metodo === "PUT" || metodo === "PATCH");
      const cabecalhos = temCorpo
        ? { "Content-Type": "application/json", ...opcoes?.headers }
        : opcoes?.headers;

      const resposta = await executarFetch(caminho, {
        method: metodo,
        credentials: "same-origin",
        redirect: "error",
        headers: cabecalhos,
        body: temCorpo ? JSON.stringify(opcoes.corpo) : undefined,
        signal: controlador.signal,
      });

      if (!resposta.ok) {
        if (resposta.status === 401) {
          try {
            const corpoErro = (await resposta.json()) as { detail?: unknown };
            if (corpoErro && corpoErro.detail === "Senha incorreta.") {
              throw new ErroClienteHttp("senha_incorreta", "Senha incorreta.", 401);
            }
          } catch (erroInterno) {
            if (erroInterno instanceof ErroClienteHttp) {
              throw erroInterno;
            }
          }
        }
        if (resposta.status === 400 && (
          caminhoSemQuery === ROTA_API_TAREFAS_ADICIONAR ||
          (REGEX_POST_PROPOSTA.test(caminhoSemQuery) && caminhoSemQuery.endsWith("/editar"))
        )) {
          let corpoErro: unknown;
          try { corpoErro = await resposta.json(); } catch { corpoErro = undefined; }
          throw new ErroClienteHttp("requisicao_invalida", "Pedido inválido.", 400, corpoErro);
        }
        if (resposta.status === 409 || resposta.status === 429) {
          let corpoErro: unknown;
          try {
            corpoErro = await resposta.json();
          } catch {
            corpoErro = undefined;
          }
          if (resposta.status === 429) {
            throw new ErroClienteHttp("limite_excedido", mensagemLimitePedidos(corpoErro) ?? "Muitas tentativas.", 429, corpoErro);
          }
          throw new ErroClienteHttp("conflito", "Conflito.", 409, corpoErro);
        }
        throw erroParaStatusHttp(resposta.status);
      }

      try {
        dados = await new Promise<unknown>((resolve, reject) => {
          if (controlador.signal.aborted) {
            reject(new DOMException("Aborted", "AbortError"));
            return;
          }
          const aoAbortarCorpo = (): void => {
            reject(new DOMException("Aborted", "AbortError"));
          };
          controlador.signal.addEventListener("abort", aoAbortarCorpo, { once: true });
          resposta
            .json()
            .then(
              (json) => {
                controlador.signal.removeEventListener("abort", aoAbortarCorpo);
                resolve(json);
              },
              (err: unknown) => {
                controlador.signal.removeEventListener("abort", aoAbortarCorpo);
                reject(err);
              },
            );
        });
      } catch (erroCorpo) {
        if (expirouPorTimeout) {
          throw new ErroClienteHttp("tempo_esgotado", "Tempo limite de resposta excedido.");
        }
        if (erroCorpo instanceof ErroClienteHttp) {
          throw erroCorpo;
        }
        throw new ErroClienteHttp("formato_invalido", "Resposta JSON inválida.", resposta.status);
      }

      return {
        status: resposta.status,
        dados: dados as T,
      };
    } catch (erro) {
      if (erro instanceof ErroClienteHttp) {
        throw erro;
      }
      if (expirouPorTimeout) {
        throw new ErroClienteHttp("tempo_esgotado", "Tempo limite de resposta excedido.");
      }
      throw new ErroClienteHttp("rede", "Falha de comunicação com o servidor local.");
    } finally {
      clearTimeout(temporizador);
      opcoes?.signal?.removeEventListener("abort", aoAbortarExterno);
    }
  };

  return {
    requisitar,
    obter: <T>(caminho: string, opcoes?: Omit<OpcoesRequisicao, "corpo">) =>
      requisitar<T>("GET", caminho, opcoes),
    enviar: <T>(caminho: string, corpo: unknown, opcoes?: Omit<OpcoesRequisicao, "corpo">) =>
      requisitar<T>("POST", caminho, { ...opcoes, corpo }),
    fetchImpl: executarFetch,
  };
}

/**
 * Implementação padrão para o esqueleto: implementa a interface sem abrir rede nem chamar `fetch`.
 */
export function criarClienteHttpDesconectado(): ClienteHttp {
  const requisitar = async <T>(
    metodo: MetodoHttp,
    caminho: string,
  ): Promise<RespostaHttp<T>> => {
    throw new ClienteHttpNaoLigadoError(metodo, caminho);
  };

  return {
    requisitar,
    obter: <T>(caminho: string) => requisitar<T>("GET", caminho),
    enviar: <T>(caminho: string) => requisitar<T>("POST", caminho),
  };
}
