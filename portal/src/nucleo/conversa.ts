import type { FalhaProposta, PropostaApi, ResultadoAcaoProposta } from "../componentes/proposta";
import type {
  EventoConversa,
  FalhaConversa,
  MensagemApi,
  ResultadoConversa,
  ResultadoConversas,
} from "../telas/conversa";
import {
  ehConversaApi,
  ehConversaResumoApi,
  ehMensagemApi,
  ehReferenciaPropostaApi,
  ehRespostaListaConversasApi,
  ehRespostaListaPropostasApi,
  ROTA_API_CONVERSAS,
  ROTA_API_PROPOSTAS,
} from "./api";
import { ErroClienteHttp, mensagemLimitePedidos, type ClienteHttp } from "./cliente-http";

export interface OpcoesStreamingConversa {
  readonly fetchImpl?: typeof fetch;
  readonly aoNaoAutorizado?: () => void;
}

function ehObjeto(valor: unknown): valor is Record<string, unknown> {
  return typeof valor === "object" && valor !== null && !Array.isArray(valor);
}

/** Mapeia `ErroClienteHttp` (ou desconhecido) para `FalhaConversa`. */
export function mapearFalhaConversa(erro: unknown): FalhaConversa {
  if (!(erro instanceof ErroClienteHttp)) return "generica";
  switch (erro.tipo) {
    case "nao_autorizado":
      return "sessao";
    case "limite_excedido":
      return "custo";
    case "tempo_esgotado":
      return "demorou";
    case "erro_servidor":
    case "rede":
      return "semResposta";
    default:
      return "generica";
  }
}

/** Mapeia `ErroClienteHttp` para `FalhaProposta`. */
export function mapearFalhaProposta(erro: unknown): FalhaProposta {
  if (!(erro instanceof ErroClienteHttp)) return "generica";
  switch (erro.tipo) {
    case "conflito":
      return "mudou";
    case "nao_autorizado":
      return "sessao";
    case "limite_excedido":
      return "custo";
    case "tempo_esgotado":
      return "demorou";
    case "erro_servidor":
    case "rede":
      return "semResposta";
    default:
      return "generica";
  }
}

/** Lista as conversas da pessoa logada (`GET /api/v1/conversas`). */
export async function listarConversasApi(
  http: ClienteHttp, arquivadas = false, termo = "",
): Promise<ResultadoConversas> {
  const params = new URLSearchParams();
  if (arquivadas) params.set("arquivadas", "1");
  if (termo.trim()) params.set("q", termo.trim());
  try {
    const caminho = params.size ? `${ROTA_API_CONVERSAS}?${params}` : ROTA_API_CONVERSAS;
    const resp = await http.obter(caminho);
    if (!ehRespostaListaConversasApi(resp.dados)) {
      return { ok: false, falha: "generica" };
    }
    return { ok: true, conversas: resp.dados.conversas };
  } catch (erro) {
    return { ok: false, falha: mapearFalhaConversa(erro) };
  }
}

/** Carrega uma conversa completa (`GET /api/v1/conversas/{id}`). */
export async function carregarConversaApi(
  http: ClienteHttp,
  id: string,
): Promise<ResultadoConversa> {
  try {
    const resp = await http.obter(`${ROTA_API_CONVERSAS}/${encodeURIComponent(id)}`);
    if (!ehConversaApi(resp.dados)) {
      return { ok: false, falha: "generica" };
    }
    return { ok: true, conversa: resp.dados };
  } catch (erro) {
    return { ok: false, falha: mapearFalhaConversa(erro) };
  }
}

/** Cria uma conversa nova (`POST /api/v1/conversas`). */
export async function criarConversaApi(http: ClienteHttp): Promise<ResultadoConversa> {
  try {
    const resp = await http.enviar(ROTA_API_CONVERSAS, {});
    if (!ehConversaResumoApi(resp.dados)) {
      return { ok: false, falha: "generica" };
    }
    return { ok: true, conversa: { ...resp.dados, mensagens: [] } };
  } catch (erro) {
    return { ok: false, falha: mapearFalhaConversa(erro) };
  }
}

/** Arquiva uma conversa (`DELETE /api/v1/conversas/{id}`). */
export async function arquivarConversaApi(
  http: ClienteHttp,
  id: string,
): Promise<{ readonly ok: boolean }> {
  try {
    await http.requisitar("DELETE", `${ROTA_API_CONVERSAS}/${encodeURIComponent(id)}`);
    return { ok: true };
  } catch {
    return { ok: false };
  }
}

export async function restaurarConversaApi(
  http: ClienteHttp, id: string,
): Promise<{ readonly ok: boolean }> {
  try {
    await http.enviar(`${ROTA_API_CONVERSAS}/${encodeURIComponent(id)}/restaurar`, {});
    return { ok: true };
  } catch {
    return { ok: false };
  }
}

export async function renomearConversaApi(
  http: ClienteHttp, id: string, titulo: string,
): Promise<string | null> {
  try {
    const { dados } = await http.requisitar(
      "PATCH", `${ROTA_API_CONVERSAS}/${encodeURIComponent(id)}`, { corpo: { titulo } },
    );
    return ehObjeto(dados) && typeof dados["titulo"] === "string" ? dados["titulo"] : null;
  } catch {
    return null;
  }
}

export async function desfazerComandoConversaApi(
  http: ClienteHttp, id: string, mensagem: number,
): Promise<MensagemApi | null> {
  try {
    const { dados } = await http.enviar(
      `${ROTA_API_CONVERSAS}/${encodeURIComponent(id)}/mensagens/${mensagem}/desfazer`, {},
    );
    return ehMensagemApi(dados) && dados.papel === "system" ? dados : null;
  } catch {
    return null;
  }
}

/** Lista as propostas pendentes (`GET /api/v1/propostas`). */
export type ResultadoPropostas =
  | { readonly ok: true; readonly propostas: readonly PropostaApi[] }
  | { readonly ok: false; readonly falha: FalhaConversa };

export async function listarPropostasApi(http: ClienteHttp): Promise<ResultadoPropostas> {
  try {
    const resp = await http.obter(ROTA_API_PROPOSTAS);
    if (!ehRespostaListaPropostasApi(resp.dados)) {
      return { ok: false, falha: "generica" };
    }
    return { ok: true, propostas: resp.dados.propostas };
  } catch (erro) {
    return { ok: false, falha: mapearFalhaConversa(erro) };
  }
}

export interface PropostaDecididaApi {
  readonly id: string;
  readonly caminho: string;
  readonly estado: string;
  readonly quando: string;
  readonly pediu_por: string | null;
  readonly diff: readonly string[];
  readonly justificativa?: string | null;
  readonly origem_inbox?: string | null;
}

/** Lista as propostas já decididas (`GET /api/v1/propostas/historico`); `null` se falhar. */
export async function listarHistoricoPropostasApi(
  http: ClienteHttp, estado: string,
): Promise<readonly PropostaDecididaApi[] | null> {
  try {
    const { dados } = await http.obter(`${ROTA_API_PROPOSTAS}/historico?estado=${encodeURIComponent(estado)}`);
    if (!ehObjeto(dados) || !Array.isArray(dados["propostas"])) return null;
    return (dados["propostas"] as unknown[]).filter(ehObjeto).map((p) => ({
      id: String(p["id"]), caminho: String(p["caminho"]), estado: String(p["estado"]),
      quando: String(p["quando"]), pediu_por: typeof p["pediu_por"] === "string" ? p["pediu_por"] : null,
      diff: Array.isArray(p["diff"]) ? p["diff"].filter((linha): linha is string => typeof linha === "string") : [],
      justificativa: typeof p["justificativa"] === "string" ? p["justificativa"] : null,
      origem_inbox: typeof p["origem_inbox"] === "string" ? p["origem_inbox"] : null,
    }));
  } catch {
    return null;
  }
}

async function decidirProposta(
  http: ClienteHttp,
  id: string,
  acao: "aprovar" | "recusar",
): Promise<ResultadoAcaoProposta> {
  try {
    const resp = await http.enviar(
      `${ROTA_API_PROPOSTAS}/${encodeURIComponent(id)}/${acao}`,
      {},
    );
    const dados = resp.dados;
    const recibo = ehObjeto(dados) && typeof dados["recibo"] === "string" ? dados["recibo"] : undefined;
    return {
      ok: true,
      recibo,
      ...(ehObjeto(dados) && dados["inbox_arquivamento_pendente"] === true
        ? { inboxArquivamentoPendente: true } : {}),
    };
  } catch (erro) {
    return { ok: false, falha: mapearFalhaProposta(erro) };
  }
}

export function aprovarPropostaApi(http: ClienteHttp, id: string): Promise<ResultadoAcaoProposta> {
  return decidirProposta(http, id, "aprovar");
}

export function recusarPropostaApi(http: ClienteHttp, id: string): Promise<ResultadoAcaoProposta> {
  return decidirProposta(http, id, "recusar");
}

function classificarErroSse(dados: unknown): FalhaConversa {
  if (ehObjeto(dados)) {
    const codigo = String(dados["codigo"] ?? "");
    const mensagem = String(dados["mensagem"] ?? "");
    if (codigo === "custo" || /teto|custo|orçamento/i.test(mensagem)) {
      return "custo";
    }
  }
  return "generica";
}

/** Interpreta um bloco SSE (`event:` + `data:`) e envia `EventoConversa`. */
export function processarBlocoSse(
  bloco: string,
  aoEvento: (evento: EventoConversa) => void,
): void {
  const linhas = bloco.split(/\r?\n/);
  let nomeEvento = "message";
  const dadosLinhas: string[] = [];

  for (const linha of linhas) {
    if (linha === "" || linha.startsWith(":")) continue;
    if (linha.startsWith("event:")) {
      nomeEvento = linha.slice(6).trim();
    } else if (linha.startsWith("data:")) {
      dadosLinhas.push(linha.slice(5).trimStart());
    }
  }

  if (dadosLinhas.length === 0) return;
  let dados: unknown;
  try {
    dados = JSON.parse(dadosLinhas.join("\n"));
  } catch {
    return;
  }

  switch (nomeEvento) {
    case "comando":
      if (ehMensagemApi(dados) && dados.papel === "system") {
        aoEvento({ tipo: "comando", mensagem: dados });
      }
      break;
    case "comando_invalido":
      if (ehObjeto(dados) && typeof dados["mensagem"] === "string") {
        aoEvento({ tipo: "comando_invalido", mensagem: dados["mensagem"] });
      }
      break;
    case "historico_compactado":
      if (ehObjeto(dados) && typeof dados["mensagens_cobertas"] === "number") {
        aoEvento({ tipo: "historico_compactado", mensagensCobertas: dados["mensagens_cobertas"] });
      }
      break;
    case "texto":
      if (ehObjeto(dados) && typeof dados["delta"] === "string") {
        aoEvento({ tipo: "texto", delta: dados["delta"] });
      }
      break;
    case "ferramenta":
      if (
        ehObjeto(dados) &&
        (dados["fase"] === "chamada" || dados["fase"] === "resultado")
      ) {
        const resumo =
          typeof dados["resumo"] === "string"
            ? dados["resumo"]
            : String(dados["nome"] ?? "");
        aoEvento({ tipo: "ferramenta", fase: dados["fase"], resumo });
      }
      break;
    case "proposta":
      if (ehReferenciaPropostaApi(dados)) {
        aoEvento({ tipo: "proposta", proposta: { id: dados.id, caminho: dados.caminho } });
      }
      break;
    case "recomecar":
      aoEvento({ tipo: "recomecar" });
      break;
    case "titulo":
      if (ehObjeto(dados) && typeof dados["titulo"] === "string") {
        aoEvento({ tipo: "titulo", titulo: dados["titulo"] });
      }
      break;
    case "fim":
      if (
        ehObjeto(dados) &&
        (dados["parada"] === "custo" || dados["parada"] === "teto")
      ) {
        aoEvento({ tipo: "erro", falha: "custo" });
      } else {
        aoEvento({ tipo: "fim" });
      }
      break;
    case "erro":
      aoEvento({ tipo: "erro", falha: classificarErroSse(dados) });
      break;
  }
}

/**
 * Envia uma mensagem pelo SSE (`POST /api/v1/conversas/{id}/mensagens`) usando `fetch` com
 * `AbortController` para suportar o botão "Parar".
 */
export async function enviarMensagemSse(
  id: string,
  texto: string,
  aoEvento: (evento: EventoConversa) => void,
  sinal: AbortSignal,
  opcoes: OpcoesStreamingConversa = {},
): Promise<void> {
  const executarFetch = opcoes.fetchImpl ?? globalThis.fetch;
  const url = `${ROTA_API_CONVERSAS}/${encodeURIComponent(id)}/mensagens`;

  let resposta: Response;
  try {
    resposta = await executarFetch(url, {
      method: "POST",
      credentials: "same-origin",
      redirect: "error",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify({ texto }),
      signal: sinal,
    });
  } catch {
    if (sinal.aborted) return;
    aoEvento({ tipo: "erro", falha: "semResposta" });
    return;
  }

  if (!resposta.ok) {
    if (resposta.status === 401) {
      aoEvento({ tipo: "erro", falha: "sessao" });
      opcoes.aoNaoAutorizado?.();
      return;
    }
    if (resposta.status === 429) {
      const mensagem = mensagemLimitePedidos(await resposta.json().catch(() => undefined));
      aoEvento(mensagem ? { tipo: "limite", mensagem } : { tipo: "erro", falha: "custo" });
      return;
    }
    if (resposta.status >= 500) {
      aoEvento({ tipo: "erro", falha: "semResposta" });
      return;
    }
    aoEvento({ tipo: "erro", falha: "generica" });
    return;
  }

  if (!resposta.body) {
    const bruto = await resposta.text();
    for (const bloco of bruto.split(/\r?\n\r?\n/)) {
      if (bloco.trim() !== "") processarBlocoSse(bloco, aoEvento);
    }
    return;
  }

  const leitor = resposta.body.getReader();
  const decodificador = new TextDecoder("utf-8");
  let acumulador = "";

  const aoAbortar = (): void => {
    void leitor.cancel().catch(() => undefined);
  };
  sinal.addEventListener("abort", aoAbortar, { once: true });

  try {
    while (!sinal.aborted) {
      const { done, value } = await leitor.read();
      if (done) break;
      acumulador += decodificador.decode(value, { stream: true });
      const partes = acumulador.split(/\r?\n\r?\n/);
      acumulador = partes.pop() ?? "";
      for (const bloco of partes) {
        if (bloco.trim() !== "") processarBlocoSse(bloco, aoEvento);
      }
    }
    acumulador += decodificador.decode();
    if (!sinal.aborted && acumulador.trim() !== "") {
      processarBlocoSse(acumulador, aoEvento);
    }
  } catch {
    if (!sinal.aborted) {
      aoEvento({ tipo: "erro", falha: "semResposta" });
    }
  } finally {
    sinal.removeEventListener("abort", aoAbortar);
  }
}

/** A nota vira mensagem do assistente no histórico existente, como na v1. */
export async function injetarNotaApi(http: ClienteHttp, caminho: string, tipo: "compact_generoso" | "completo", sessao: string | null): Promise<string> {
  let resp;
  try {
    resp = await http.enviar("/api/v1/conversas/injetar-nota", { caminho_rel: caminho, tipo, sessao_id: sessao });
  } catch (erro) {
    if (erro instanceof ErroClienteHttp && erro.status) throw new Error(`HTTP ${erro.status}`);
    throw erro;
  }
  if (!ehObjeto(resp.dados) || typeof resp.dados["sessao_id"] !== "string") throw new Error("HTTP 502");
  return resp.dados["sessao_id"];
}
