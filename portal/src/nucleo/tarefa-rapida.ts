import type {
  ItemTarefaGravada,
  PedidoTarefaRapida,
  ResultadoTarefaRapida,
} from "../componentes/abas-apoio";
import { VOZ } from "../voz";
import { ehRespostaGravadaApi, ROTA_API_TAREFAS_ADICIONAR } from "./api";
import { ErroClienteHttp, type ClienteHttp } from "./cliente-http";

function extrairItens(dados: unknown): readonly ItemTarefaGravada[] | undefined {
  if (typeof dados !== "object" || dados === null || !("itens" in dados)) return undefined;
  const brutos = (dados as { readonly itens?: unknown }).itens;
  if (!Array.isArray(brutos) || brutos.length <= 1) return undefined;
  const itens: ItemTarefaGravada[] = [];
  for (const item of brutos) {
    if (
      typeof item === "object" &&
      item !== null &&
      "caminho" in item &&
      "recibo" in item &&
      "texto" in item &&
      typeof item.caminho === "string" &&
      typeof item.recibo === "string" &&
      typeof item.texto === "string"
    ) {
      itens.push({ caminho: item.caminho, recibo: item.recibo, texto: item.texto });
    }
  }
  return itens.length > 1 ? itens : undefined;
}

/** O servidor interpreta a data pelo mesmo caminho de /tarefa do Telegram. */
export async function adicionarTarefaRapida(
  http: ClienteHttp,
  pedido: PedidoTarefaRapida,
): Promise<ResultadoTarefaRapida> {
  try {
    const resposta = await http.enviar(ROTA_API_TAREFAS_ADICIONAR, pedido);
    if (!ehRespostaGravadaApi(resposta.dados) || !resposta.dados.alterou || !resposta.dados.recibo) {
      return { ok: false, erro: VOZ.apoioTarefaRapidaErro };
    }
    const itens = extrairItens(resposta.dados);
    return itens
      ? { ok: true, caminho: resposta.dados.caminho, itens }
      : { ok: true, caminho: resposta.dados.caminho };
  } catch (erro) {
    if (erro instanceof ErroClienteHttp) {
      if (erro.tipo === "nao_autorizado") throw erro;
      if (erro.status === 400 && typeof erro.dados === "object" && erro.dados !== null) {
        if ("detail" in erro.dados && typeof erro.dados.detail === "string" && erro.dados.detail.trim()) {
          return { ok: false, erro: VOZ.apoioTarefaRapidaErroDetalhe(erro.dados.detail) };
        }
        if ("codigo" in erro.dados && erro.dados.codigo === "data_ambigua") {
          return { ok: false, erro: VOZ.apoioTarefaRapidaDataAmbigua };
        }
      }
    }
    return { ok: false, erro: VOZ.apoioTarefaRapidaErro };
  }
}
