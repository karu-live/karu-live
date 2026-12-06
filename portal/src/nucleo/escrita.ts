import type { AlteracaoApi, ResultadoDesfazer } from "../componentes/alteracoes";
import type { FalhaEscrita, ResultadoSalvarNota } from "../componentes/editor-nota";
import type { DadosNovaNota, ResultadoCriarNota } from "../componentes/nova-nota";
import type { ResultadoMarcarTarefa } from "../telas/tarefas";
import {
  ehRespostaGravadaApi,
  ehRespostaNotaCofre,
  ehRespostaRecibosApi,
  ROTA_API_ESCRITA_DESFAZER,
  ROTA_API_ESCRITA_RECIBOS,
  ROTA_API_NOTA,
  ROTA_API_TAREFAS_MARCAR,
  type RespostaGravadaApi,
  type RespostaNotaCofre,
  type RespostaRecibosApi,
} from "./api";
import { ErroClienteHttp, type ClienteHttp } from "./cliente-http";

export interface PedidoMarcarTarefaEscrita {
  readonly caminho: string;
  readonly linha: number;
  readonly texto: string;
  readonly concluida: boolean;
  readonly versao?: string;
  readonly id?: string;
}

/** Texto de comparação da API: remove só as anotações reconhecidas por tarefas.py. */
export function textoTarefaDaNota(texto: string): string {
  return texto.replace(/(?:📅|⏳)\s*\d{4}-\d{2}-\d{2}/gu, "")
    .replace(/✅\s*\d{4}-\d{2}-\d{2}/gu, "")
    .replace(/(?:⏰|(?<![\p{L}\p{N}_])às|(?<![\p{L}\p{N}_])as)\s*([01]?\d|2[0-3]):([0-5]\d)(?![\p{L}\p{N}_])/gu, "").trim();
}

const PASTA_POR_TIPO = {
  nota: "notas",
  projeto: "projetos",
  area: "areas",
  fonte: "fontes",
  registro: "diario",
} as const satisfies Record<DadosNovaNota["tipo"], string>;

function ehObjeto(valor: unknown): valor is Record<string, unknown> {
  return typeof valor === "object" && valor !== null && !Array.isArray(valor);
}

/** Mapeia um erro HTTP para a chave de `VOZ.erroEscrita`. */
export function mapearFalhaEscrita(
  erro: unknown,
  contexto: "editar" | "criar" | "marcar" | "desfazer",
): FalhaEscrita {
  if (!(erro instanceof ErroClienteHttp)) {
    return "generica";
  }
  switch (erro.tipo) {
    case "limite_excedido":
      return "limite";
    case "tempo_esgotado":
      return "demorou";
    case "erro_servidor":
    case "rede":
      return "semResposta";
    case "payload_grande":
      return "grande";
    case "conflito":
      return contexto === "criar" ? "repetida" : "mudou";
    default:
      return "generica";
  }
}

/**
 * Converte a linha 1-based do Markdown renderizado (sem frontmatter e sem `# Título`) na linha
 * 1-based correspondente dentro do arquivo completo.
 */
export function calcularLinhaArquivo(
  conteudoCompleto: string,
  corpoRenderizado: string,
  linhaCorpo: number,
): number {
  const linhasConteudo = conteudoCompleto.replace(/\r\n?/g, "\n").split("\n").length;
  const linhasCorpo = corpoRenderizado.replace(/\r\n?/g, "\n").split("\n").length;
  return linhaCorpo + Math.max(0, linhasConteudo - linhasCorpo);
}

/** Salva a edição de uma nota (`PUT /api/v1/cofre/nota`). No 409 devolve a versão atual do disco. */
export async function salvarNotaEscrita(
  http: ClienteHttp,
  caminho: string,
  conteudo: string,
  versao: string,
): Promise<ResultadoSalvarNota> {
  try {
    const resp = await http.requisitar<RespostaGravadaApi>("PUT", ROTA_API_NOTA, {
      corpo: { caminho, conteudo, versao },
    });
    if (!ehRespostaGravadaApi(resp.dados)) {
      throw new ErroClienteHttp("formato_invalido", "Resposta fora do formato esperado.");
    }
    return { ok: true, versao: resp.dados.versao };
  } catch (erro) {
    if (erro instanceof ErroClienteHttp) {
      if (erro.tipo === "nao_autorizado") {
        throw erro;
      }
      if (erro.tipo === "conflito" && ehObjeto(erro.dados)) {
        const conteudoAtual = erro.dados["conteudo_atual"];
        const versaoAtual = erro.dados["versao_atual"];
        if (typeof conteudoAtual === "string" && typeof versaoAtual === "string") {
          return { ok: false, conflito: { conteudoAtual, versaoAtual } };
        }
      }
    }
    return { ok: false, falha: mapearFalhaEscrita(erro, "editar") };
  }
}

/** Cria uma nota nova (`POST /api/v1/cofre/nota`). */
export async function criarNotaEscrita(
  http: ClienteHttp,
  dados: DadosNovaNota,
): Promise<ResultadoCriarNota> {
  try {
    const resp = await http.enviar<RespostaGravadaApi>(ROTA_API_NOTA, {
      ambiente: dados.ambiente,
      pasta: PASTA_POR_TIPO[dados.tipo],
      ...(dados.tipo === "registro" ? { data: dados.data } : { titulo: dados.titulo }),
      ...(dados.tipo === "fonte" ? { fonte: dados.fonte } : {}),
      corpo: "",
    });
    if (!ehRespostaGravadaApi(resp.dados)) {
      throw new ErroClienteHttp("formato_invalido", "Resposta fora do formato esperado.");
    }
    return { ok: true, caminho: resp.dados.caminho };
  } catch (erro) {
    if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") {
      throw erro;
    }
    return { ok: false, falha: mapearFalhaEscrita(erro, "criar") };
  }
}

/**
 * Marca ou desmarca uma tarefa (`POST /api/v1/tarefas/marcar`).
 * Quando `versao` não é informada (caso do painel de Tarefas), lê `GET /api/v1/cofre/nota` antes.
 */
export async function marcarTarefaEscrita(
  http: ClienteHttp,
  pedido: PedidoMarcarTarefaEscrita,
): Promise<ResultadoMarcarTarefa> {
  try {
    let versao = pedido.versao;
    if (versao === undefined) {
      const urlNota = `${ROTA_API_NOTA}?caminho=${encodeURIComponent(pedido.caminho)}`;
      const notaResp = await http.obter<RespostaNotaCofre>(urlNota);
      if (!ehRespostaNotaCofre(notaResp.dados) || typeof notaResp.dados.versao !== "string") {
        throw new ErroClienteHttp("formato_invalido", "Nota sem versão para marcar tarefa.");
      }
      versao = notaResp.dados.versao;
    }

    const corpo: Record<string, unknown> = {
      caminho: pedido.caminho,
      linha: pedido.linha,
      texto: pedido.texto,
      versao,
      concluida: pedido.concluida,
    };
    if (pedido.id !== undefined) {
      corpo["id"] = pedido.id;
    }

    const resp = await http.enviar<RespostaGravadaApi>(ROTA_API_TAREFAS_MARCAR, corpo);
    if (!ehRespostaGravadaApi(resp.dados)) {
      throw new ErroClienteHttp("formato_invalido", "Resposta fora do formato esperado.");
    }
    return { ok: true, recibo: resp.dados.recibo ?? "" };
  } catch (erro) {
    if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") {
      throw erro;
    }
    return { ok: false, falha: mapearFalhaEscrita(erro, "marcar") };
  }
}

/** Desfaz uma alteração anterior pelo identificador do recibo (`POST /api/v1/escrita/desfazer`). */
export async function desfazerEscrita(
  http: ClienteHttp,
  recibo: string,
): Promise<ResultadoDesfazer> {
  try {
    const resp = await http.enviar<RespostaGravadaApi>(ROTA_API_ESCRITA_DESFAZER, { recibo });
    if (!ehRespostaGravadaApi(resp.dados)) {
      throw new ErroClienteHttp("formato_invalido", "Resposta fora do formato esperado.");
    }
    return { ok: true };
  } catch (erro) {
    if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") {
      throw erro;
    }
    return { ok: false, falha: mapearFalhaEscrita(erro, "desfazer") };
  }
}

/** Lista as últimas alterações (`GET /api/v1/escrita/recibos`). */
export async function listarRecibosEscrita(
  http: ClienteHttp,
  limite = 20,
): Promise<readonly AlteracaoApi[]> {
  const resp = await http.obter<RespostaRecibosApi>(
    `${ROTA_API_ESCRITA_RECIBOS}?limite=${encodeURIComponent(String(limite))}`,
  );
  if (!ehRespostaRecibosApi(resp.dados)) {
    throw new ErroClienteHttp("formato_invalido", "Resposta fora do formato esperado.");
  }
  return resp.dados.recibos;
}
