/**
 * Chamadas de sessão da API (`/api/v1/sessao/*`) e tratamento de 401 nas rotas do cofre.
 */

import type { FalhaConvite, ResultadoConvite } from "../componentes/convite";
import type { DadosEntrada, FalhaEntrar } from "../telas/entrar";
import type { DadosPrimeiroAcesso, FalhaPrimeiroAcesso } from "../telas/primeiro-acesso";
import {
  ehConviteGeradoApi,
  ehPessoaLogadaApi,
  ROTA_API_CONVITES,
  ROTA_API_CONVITES_VISTO,
  ROTA_API_SESSAO,
  ROTA_API_SESSAO_ENTRAR,
  ROTA_API_SESSAO_PRIMEIRO_ACESSO,
  ROTA_API_SESSAO_SAIR,
  type PessoaLogadaApi,
} from "./api";
import {
  ErroClienteHttp,
  mensagemLimitePedidos,
  type ClienteHttp,
  type MetodoHttp,
  type OpcoesRequisicao,
  type RespostaHttp,
} from "./cliente-http";

export type ResultadoEntrar =
  | { readonly ok: true; readonly pessoa: PessoaLogadaApi }
  | { readonly ok: false; readonly falha: FalhaEntrar };

export type ResultadoPrimeiroAcesso =
  | { readonly ok: true; readonly pessoa: PessoaLogadaApi }
  | { readonly ok: false; readonly falha: FalhaPrimeiroAcesso };

function mapearFalhaEntrar(erro: unknown): FalhaEntrar {
  if (!(erro instanceof ErroClienteHttp)) return "generica";
  switch (erro.tipo) {
    case "nao_autorizado":
      return "credenciais";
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

function mapearFalhaPrimeiroAcesso(erro: unknown): FalhaPrimeiroAcesso {
  if (!(erro instanceof ErroClienteHttp)) return "generica";
  switch (erro.tipo) {
    case "nao_autorizado":
      return "convite";
    case "requisicao_invalida":
      return "senhaCurta";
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

/** Consulta `GET /api/v1/sessao`. Devolve `null` quando a API responde 401 (sem sessão). */
export async function obterSessao(http: ClienteHttp): Promise<PessoaLogadaApi | null> {
  try {
    const resp = await http.obter<PessoaLogadaApi>(ROTA_API_SESSAO);
    if (!ehPessoaLogadaApi(resp.dados)) {
      throw new ErroClienteHttp("formato_invalido", "Resposta fora do formato esperado.");
    }
    return resp.dados;
  } catch (erro) {
    if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") {
      return null;
    }
    throw erro;
  }
}

/** Envia `POST /api/v1/sessao/entrar` e mapeia falhas para as chaves de `VOZ.erroEntrar`. */
export async function entrarSessao(
  http: ClienteHttp,
  dados: DadosEntrada,
): Promise<ResultadoEntrar> {
  try {
    const resp = await http.enviar<PessoaLogadaApi>(ROTA_API_SESSAO_ENTRAR, {
      pessoa: dados.pessoa,
      senha: dados.senha,
      lembrar: dados.lembrar,
    });
    if (!ehPessoaLogadaApi(resp.dados)) {
      return { ok: false, falha: "generica" };
    }
    return { ok: true, pessoa: resp.dados };
  } catch (erro) {
    return { ok: false, falha: mapearFalhaEntrar(erro) };
  }
}

/** Envia `POST /api/v1/sessao/primeiro-acesso` e mapeia falhas para `VOZ.erroPrimeiroAcesso`. */
export async function primeiroAcessoSessao(
  http: ClienteHttp,
  dados: DadosPrimeiroAcesso,
): Promise<ResultadoPrimeiroAcesso> {
  try {
    const resp = await http.enviar<PessoaLogadaApi>(ROTA_API_SESSAO_PRIMEIRO_ACESSO, {
      pessoa: dados.pessoa,
      convite: dados.convite,
      senha: dados.senha,
      lembrar: dados.lembrar,
    });
    if (!ehPessoaLogadaApi(resp.dados)) {
      return { ok: false, falha: "generica" };
    }
    return { ok: true, pessoa: resp.dados };
  } catch (erro) {
    return { ok: false, falha: mapearFalhaPrimeiroAcesso(erro) };
  }
}

export type ResultadoSair = { readonly ok: boolean };

/** Encerra a sessão no servidor via `POST /api/v1/sessao/sair`. Só confirma com 2xx ou 401. */
export async function sairSessao(http: ClienteHttp): Promise<ResultadoSair> {
  try {
    await http.requisitar("POST", ROTA_API_SESSAO_SAIR);
    return { ok: true };
  } catch (erro) {
    if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") {
      return { ok: true };
    }
    return { ok: false };
  }
}

function mapearFalhaConvite(erro: unknown): FalhaConvite {
  if (!(erro instanceof ErroClienteHttp)) return "generica";
  switch (erro.tipo) {
    case "senha_incorreta":
      return "senhaIncorreta";
    case "requisicao_invalida":
      return "propria";
    case "conflito":
      return "semSenha";
    case "nao_encontrado":
      return "naoEncontrada";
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

/**
 * Gera um convite para outro membro (`POST /api/v1/sessao/convites`) mediante reautenticação.
 * Se a sessão tiver expirado (401 "É preciso entrar."), propaga para o fluxo de 401.
 */
export async function gerarConviteSessao(
  http: ClienteHttp,
  pessoa: string,
  senhaAtual: string,
): Promise<ResultadoConvite> {
  try {
    const resp = await http.enviar(ROTA_API_CONVITES, {
      pessoa,
      senha_atual: senhaAtual,
    });
    if (!ehConviteGeradoApi(resp.dados)) {
      return { ok: false, falha: "generica" };
    }
    return { ok: true, codigo: resp.dados.codigo, expira: resp.dados.expira };
  } catch (erro) {
    if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") {
      throw erro;
    }
    return { ok: false, falha: mapearFalhaConvite(erro) };
  }
}

/** Marca o aviso de convite como visto (`POST /api/v1/sessao/convites/visto`). */
export async function marcarAvisoConviteVisto(http: ClienteHttp, id: string): Promise<void> {
  await http.requisitar("POST", ROTA_API_CONVITES_VISTO, { corpo: { id } });
}

/**
 * Envolve `http` para disparar `aoNaoAutorizado()` sempre que uma rota protegida devolver 401.
 */
export function criarHttpComSessao(
  http: ClienteHttp,
  aoNaoAutorizado: () => void,
  aoLimitePedidos?: (mensagem: string) => void,
): ClienteHttp {
  const envolver = async <T>(promessa: Promise<RespostaHttp<T>>): Promise<RespostaHttp<T>> => {
    try {
      return await promessa;
    } catch (erro) {
      if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") {
        aoNaoAutorizado();
      } else if (erro instanceof ErroClienteHttp && erro.tipo === "limite_excedido") {
        const mensagem = mensagemLimitePedidos(erro.dados);
        if (mensagem) aoLimitePedidos?.(mensagem);
      }
      throw erro;
    }
  };

  return {
    requisitar: <T>(metodo: MetodoHttp, caminho: string, opcoes?: OpcoesRequisicao) =>
      envolver(http.requisitar<T>(metodo, caminho, opcoes)),
    obter: <T>(caminho: string, opcoes?: Omit<OpcoesRequisicao, "corpo">) =>
      envolver(http.obter<T>(caminho, opcoes)),
    enviar: <T>(
      caminho: string,
      corpo: unknown,
      opcoes?: Omit<OpcoesRequisicao, "corpo">,
    ) => envolver(http.enviar<T>(caminho, corpo, opcoes)),
  };
}
