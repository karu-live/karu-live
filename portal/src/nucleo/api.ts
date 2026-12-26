import type { ResultadoBuscaApi } from "../componentes/busca";
import type { PropostaApi } from "../componentes/proposta";
import type { ConversaApi, ConversaResumoApi, MensagemApi, ReferenciaPropostaApi } from "../telas/conversa";
import type {
  ContagensTarefasApi,
  BlocoAtivoApi,
  PainelTarefasApi,
  ProjetoVencidoApi,
  TarefaApi,
} from "../telas/tarefas";

/**
 * Contrato de tipos e validação em tempo de execução da API de leitura do cofre (v2).
 * Alinhado com `src/karu/api/app.py` (`GET /api/v1/cofre/arvore` e `GET /api/v1/cofre/nota`).
 */

import type { AlteracaoApi } from "../componentes/alteracoes";
import type { AvisoConviteApi } from "../componentes/aviso-convite";

export const ROTA_API_ARVORE = "/api/v1/cofre/arvore";
export const ROTA_API_NOTA = "/api/v1/cofre/nota";
export const ROTA_API_NOTA_ARQUIVAR = `${ROTA_API_NOTA}/arquivar`;
export const ROTA_API_NOTA_STATUS = `${ROTA_API_NOTA}/status`;
export const ROTA_API_BUSCA = "/api/v1/busca";
export const ROTA_API_RECENTES = "/api/v1/recentes";
export const ROTA_API_CODIGOS_RAPIDOS = "/api/v1/codigos-rapidos";
export const ROTA_API_SESSAO = "/api/v1/sessao";
export const ROTA_API_SESSAO_ENTRAR = "/api/v1/sessao/entrar";
export const ROTA_API_SESSAO_PRIMEIRO_ACESSO = "/api/v1/sessao/primeiro-acesso";
export const ROTA_API_SESSAO_SAIR = "/api/v1/sessao/sair";
export const ROTA_API_CONVITES = "/api/v1/sessao/convites";
export const ROTA_API_CONVITES_VISTO = "/api/v1/sessao/convites/visto";
export const ROTA_API_TAREFAS_ADICIONAR = "/api/v1/tarefas/adicionar";
export const ROTA_API_TAREFAS_DESTINOS = "/api/v1/tarefas/destinos";
export const ROTA_API_TAREFAS_MARCAR = "/api/v1/tarefas/marcar";
export const ROTA_API_ESCRITA_DESFAZER = "/api/v1/escrita/desfazer";
export const ROTA_API_ESCRITA_RECIBOS = "/api/v1/escrita/recibos";
export const ROTA_API_CONVERSAS = "/api/v1/conversas";
export const ROTA_API_PROPOSTAS = "/api/v1/propostas";
export const ROTA_API_INBOX_CURAR = "/api/v1/inbox/curar";
export const ROTA_API_INBOX_DESCARTAR = "/api/v1/inbox/descartar";
export const ROTA_API_INBOX_ITEM = "/api/v1/inbox/item";
export const ROTA_API_INBOX_ITENS = "/api/v1/inbox/itens";
export const ROTA_API_TELEGRAM_VINCULO = "/api/v1/telegram/vinculo";
export const ROTA_API_VINCULOS = "/api/v1/vinculos";

export interface PessoaLogadaApi {
  readonly id: string;
  readonly nome: string;
  readonly ambiente: string;
  readonly site?: string;
  readonly aviso_convite?: AvisoConviteApi | null;
}

export interface ConviteGeradoApi {
  readonly codigo: string;
  readonly expira: string;
}

export interface DadosEntrarApi {
  readonly pessoa: string;
  readonly senha: string;
  readonly lembrar: boolean;
}

export interface DadosPrimeiroAcessoApi {
  readonly pessoa: string;
  readonly convite: string;
  readonly senha: string;
  readonly lembrar: boolean;
}

export type EstadoAmbienteApi = "pessoa" | "compartilhado" | "arquivado";

export interface PessoaResumoApi {
  readonly id: string;
  readonly ambiente: string;
  readonly nome: string;
}

export interface NotaResumoApi {
  readonly caminho: string;
  readonly titulo: string;
  /** Só em projetos e áreas: o `status` tira o item do "a fazer" (inativo, pausado...). */
  readonly inativo?: boolean;
}

export interface PastaArvoreApi {
  readonly nome: string;
  readonly caminho: string;
  readonly pastas: readonly PastaArvoreApi[];
  readonly notas: readonly NotaResumoApi[];
}

export interface AmbienteArvoreApi {
  readonly nome: string;
  readonly estado: EstadoAmbienteApi;
  readonly pessoa: PessoaResumoApi | null;
  readonly pastas: readonly PastaArvoreApi[];
  readonly notas: readonly NotaResumoApi[];
}

export interface RespostaArvoreCofre {
  readonly ambientes: readonly AmbienteArvoreApi[];
}

/** Frontmatter canônico de 5 campos (todos podem ser `null` na resposta da API). */
export interface FrontmatterNota {
  readonly tipo: string | null;
  readonly ambiente: string | null;
  readonly autor: string | null;
  readonly criado: string | null;
  readonly origem: string | null;
  /** Só projetos e áreas: `ativo`, `inativo`, `arquivado`... */
  readonly status?: string | null;
}

export interface RespostaNotaCofre {
  readonly caminho: string;
  readonly frontmatter: FrontmatterNota;
  readonly corpo: string;
  readonly versao?: string;
  readonly conteudo?: string;
}

export interface RespostaGravadaApi {
  readonly caminho: string;
  readonly versao: string;
  readonly recibo: string | null;
  readonly alterou: boolean;
}

export interface RespostaRecibosApi {
  readonly recibos: readonly AlteracaoApi[];
}

function ehObjeto(valor: unknown): valor is Record<string, unknown> {
  return typeof valor === "object" && valor !== null && !Array.isArray(valor);
}

function ehTextoOuNulo(valor: unknown): valor is string | null {
  return valor === null || typeof valor === "string";
}

function ehPessoaResumo(valor: unknown): valor is PessoaResumoApi {
  return (
    ehObjeto(valor) &&
    typeof valor["id"] === "string" &&
    typeof valor["ambiente"] === "string" &&
    typeof valor["nome"] === "string"
  );
}

function ehNotaResumo(valor: unknown): valor is NotaResumoApi {
  return (
    ehObjeto(valor) &&
    typeof valor["caminho"] === "string" &&
    typeof valor["titulo"] === "string" &&
    (valor["inativo"] === undefined || typeof valor["inativo"] === "boolean")
  );
}

function ehPastaArvore(valor: unknown, profundidade = 0): valor is PastaArvoreApi {
  if (profundidade > 64 || !ehObjeto(valor)) return false;
  if (typeof valor["nome"] !== "string" || typeof valor["caminho"] !== "string") return false;
  if (!Array.isArray(valor["notas"]) || !valor["notas"].every(ehNotaResumo)) return false;
  if (!Array.isArray(valor["pastas"])) return false;
  return valor["pastas"].every((sub) => ehPastaArvore(sub, profundidade + 1));
}

function ehAmbienteArvore(valor: unknown): valor is AmbienteArvoreApi {
  if (!ehObjeto(valor)) return false;
  if (typeof valor["nome"] !== "string") return false;
  if (valor["estado"] !== "pessoa" && valor["estado"] !== "compartilhado" && valor["estado"] !== "arquivado") return false;
  if (valor["pessoa"] !== null && !ehPessoaResumo(valor["pessoa"])) return false;
  if (!Array.isArray(valor["notas"]) || !valor["notas"].every(ehNotaResumo)) return false;
  if (!Array.isArray(valor["pastas"]) || !valor["pastas"].every((p) => ehPastaArvore(p))) {
    return false;
  }
  return true;
}

/** Valida em tempo de execução se `dados` segue o contrato de `GET /api/v1/cofre/arvore`. */
export function ehRespostaArvoreCofre(dados: unknown): dados is RespostaArvoreCofre {
  if (!ehObjeto(dados)) return false;
  if (!Array.isArray(dados["ambientes"])) return false;
  return dados["ambientes"].every(ehAmbienteArvore);
}

function ehFrontmatterNota(valor: unknown): valor is FrontmatterNota {
  if (!ehObjeto(valor)) return false;
  return (
    ehTextoOuNulo(valor["tipo"]) &&
    ehTextoOuNulo(valor["ambiente"]) &&
    ehTextoOuNulo(valor["autor"]) &&
    ehTextoOuNulo(valor["criado"]) &&
    ehTextoOuNulo(valor["origem"]) &&
    (valor["status"] === undefined || ehTextoOuNulo(valor["status"]))
  );
}

/** Valida em tempo de execução se `dados` segue o contrato de `GET /api/v1/cofre/nota`. */
export function ehRespostaNotaCofre(dados: unknown): dados is RespostaNotaCofre {
  if (!ehObjeto(dados)) return false;
  return (
    typeof dados["caminho"] === "string" &&
    typeof dados["corpo"] === "string" &&
    ehFrontmatterNota(dados["frontmatter"]) &&
    (dados["versao"] === undefined || typeof dados["versao"] === "string") &&
    (dados["conteudo"] === undefined || typeof dados["conteudo"] === "string")
  );
}

/** Valida a resposta de escrita (`PUT /nota`, `POST /nota`, `POST /tarefas/marcar`, `POST /escrita/desfazer`). */
export function ehRespostaGravadaApi(dados: unknown): dados is RespostaGravadaApi {
  if (!ehObjeto(dados)) return false;
  return (
    typeof dados["caminho"] === "string" &&
    typeof dados["versao"] === "string" &&
    (dados["recibo"] === null || typeof dados["recibo"] === "string") &&
    typeof dados["alterou"] === "boolean"
  );
}

function ehAlteracaoApi(valor: unknown): valor is AlteracaoApi {
  if (!ehObjeto(valor)) return false;
  return (
    typeof valor["id"] === "string" &&
    typeof valor["quem"] === "string" &&
    typeof valor["como"] === "string" &&
    typeof valor["caminho"] === "string" &&
    typeof valor["quando"] === "string" &&
    typeof valor["tipo"] === "string" &&
    typeof valor["desfeito"] === "boolean"
  );
}

/** Valida em tempo de execução a resposta de `GET /api/v1/escrita/recibos`. */
export function ehRespostaRecibosApi(dados: unknown): dados is RespostaRecibosApi {
  if (!ehObjeto(dados)) return false;
  return Array.isArray(dados["recibos"]) && dados["recibos"].every(ehAlteracaoApi);
}

function ehAvisoConviteApi(valor: unknown): valor is AvisoConviteApi {
  if (!ehObjeto(valor)) return false;
  return (
    typeof valor["id"] === "string" &&
    typeof valor["por"] === "string" &&
    typeof valor["por_nome"] === "string" &&
    typeof valor["em"] === "string" &&
    typeof valor["expira"] === "string"
  );
}

/** Valida em tempo de execução se `dados` segue o contrato de `PessoaLogada` da API de sessão. */
export function ehPessoaLogadaApi(dados: unknown): dados is PessoaLogadaApi {
  if (!ehObjeto(dados)) return false;
  if (
    typeof dados["id"] !== "string" ||
    typeof dados["nome"] !== "string" ||
    typeof dados["ambiente"] !== "string"
  ) {
    return false;
  }
  const aviso = dados["aviso_convite"];
  if (dados["site"] !== undefined && !ehUrlSite(dados["site"])) return false;
  return aviso === undefined || aviso === null || ehAvisoConviteApi(aviso);
}

/** Links de configuração só navegam para sites HTTP(S), sem credenciais. */
export function ehUrlSite(valor: unknown): valor is string {
  if (typeof valor !== "string" || !/^https?:\/\//iu.test(valor) || /[\u0000-\u0020\u007f\s\\]/u.test(valor)) return false;
  try {
    const url = new URL(valor);
    return (url.protocol === "http:" || url.protocol === "https:") && url.hostname !== "" && url.username === "" && url.password === "";
  } catch { return false; }
}

/** Valida em tempo de execução se `dados` segue o contrato de `POST /api/v1/sessao/convites`. */
export function ehConviteGeradoApi(dados: unknown): dados is ConviteGeradoApi {
  if (!ehObjeto(dados)) return false;
  return typeof dados["codigo"] === "string" && typeof dados["expira"] === "string";
}

function ehNumeroFinito(valor: unknown): valor is number {
  return typeof valor === "number" && Number.isFinite(valor);
}

function ehTarefaApi(valor: unknown): valor is TarefaApi {
  if (!ehObjeto(valor)) return false;
  return (
    typeof valor["id"] === "string" &&
    typeof valor["texto"] === "string" &&
    ehTextoOuNulo(valor["prazo"]) &&
    ehTextoOuNulo(valor["horario"]) &&
    typeof valor["ambiente"] === "string" &&
    typeof valor["caminho"] === "string" &&
    typeof valor["titulo"] === "string" &&
    ehNumeroFinito(valor["linha"]) &&
    typeof valor["origem"] === "string" &&
    typeof valor["concluida"] === "boolean" &&
    ehTextoOuNulo(valor["data_conclusao"])
  );
}

function ehProjetoVencidoApi(valor: unknown): valor is ProjetoVencidoApi {
  if (!ehObjeto(valor)) return false;
  return (
    typeof valor["ambiente"] === "string" &&
    typeof valor["caminho"] === "string" &&
    typeof valor["prazo"] === "string" &&
    typeof valor["titulo"] === "string"
  );
}

function ehBlocoAtivoApi(valor: unknown, origem: BlocoAtivoApi["origem"]): valor is BlocoAtivoApi {
  return ehObjeto(valor) &&
    typeof valor["ambiente"] === "string" &&
    typeof valor["caminho"] === "string" &&
    typeof valor["titulo"] === "string" &&
    ehTextoOuNulo(valor["prazo"]) &&
    valor["origem"] === origem &&
    Array.isArray(valor["tarefas"]) &&
    valor["abertas"] === valor["tarefas"].length &&
    valor["tarefas"].every(ehTarefaApi);
}

function ehContagensTarefasApi(valor: unknown): valor is ContagensTarefasApi {
  if (!ehObjeto(valor)) return false;
  return (
    ehNumeroFinito(valor["atrasadas"]) &&
    ehNumeroFinito(valor["hoje"]) &&
    ehNumeroFinito(valor["avulsas"]) &&
    ehNumeroFinito(valor["compras"]) &&
    ehNumeroFinito(valor["projetos"]) &&
    ehNumeroFinito(valor["projetos_vencidos"])
  );
}

/** Valida em tempo de execução se `dados` segue o contrato de `GET /api/v1/tarefas/painel`. */
export function ehPainelTarefasApi(dados: unknown): dados is PainelTarefasApi {
  if (!ehObjeto(dados)) return false;
  return (
    Array.isArray(dados["atrasadas"]) &&
    dados["atrasadas"].every(ehTarefaApi) &&
    Array.isArray(dados["hoje"]) &&
    dados["hoje"].every(ehTarefaApi) &&
    Array.isArray(dados["avulsas"]) &&
    dados["avulsas"].every(ehTarefaApi) &&
    Array.isArray(dados["projetos"]) &&
    dados["projetos"].every(ehTarefaApi) &&
    Array.isArray(dados["projetos_vencidos"]) &&
    dados["projetos_vencidos"].every(ehProjetoVencidoApi) &&
    Array.isArray(dados["projetos_ativos"]) &&
    dados["projetos_ativos"].every((bloco: unknown) => ehBlocoAtivoApi(bloco, "projeto")) &&
    Array.isArray(dados["areas_ativas"]) &&
    dados["areas_ativas"].every((bloco: unknown) => ehBlocoAtivoApi(bloco, "area")) &&
    Array.isArray(dados["compras"]) &&
    dados["compras"].every(ehTarefaApi) &&
    ehObjeto(dados["cronograma"]) &&
    Object.entries(dados["cronograma"]).every(
      ([dia, itens]) => /^\d{4}-\d{2}-\d{2}$/.test(dia) &&
        Array.isArray(itens) && itens.every(ehTarefaApi),
    ) &&
    ehContagensTarefasApi(dados["contagens"]) &&
    typeof dados["data"] === "string" &&
    ehNumeroFinito(dados["total_pendentes"])
  );
}

export interface RespostaBuscaApi {
  readonly resultados: readonly ResultadoBuscaApi[];
}

function ehResultadoBuscaApi(valor: unknown): valor is ResultadoBuscaApi {
  if (!ehObjeto(valor)) return false;
  return (
    typeof valor["caminho"] === "string" &&
    typeof valor["titulo"] === "string" &&
    typeof valor["ambiente"] === "string" &&
    typeof valor["tipo"] === "string" &&
    typeof valor["trecho"] === "string" &&
    typeof valor["pontuacao"] === "number" &&
    Number.isFinite(valor["pontuacao"])
  );
}

/** Valida em tempo de execução se `dados` segue o contrato de `GET /api/v1/busca`. */
export function ehRespostaBuscaApi(dados: unknown): dados is RespostaBuscaApi {
  if (!ehObjeto(dados)) return false;
  return Array.isArray(dados["resultados"]) && dados["resultados"].every(ehResultadoBuscaApi);
}

/** Um item de `GET /api/v1/recentes`: o que entrou por último, com data e origem quando há. */
export interface RecenteApi {
  readonly caminho: string;
  readonly titulo: string;
  readonly ambiente: string;
  readonly tipo: string;
  readonly criado: string | null;
  readonly origem: string | null;
}

export interface RespostaRecentesApi {
  readonly resultados: readonly RecenteApi[];
}

function ehRecenteApi(valor: unknown): valor is RecenteApi {
  if (!ehObjeto(valor)) return false;
  return (
    typeof valor["caminho"] === "string" &&
    typeof valor["titulo"] === "string" &&
    typeof valor["ambiente"] === "string" &&
    typeof valor["tipo"] === "string" &&
    ehTextoOuNulo(valor["criado"]) &&
    ehTextoOuNulo(valor["origem"])
  );
}

/** Valida em tempo de execução se `dados` segue o contrato de `GET /api/v1/recentes`. */
export function ehRespostaRecentesApi(dados: unknown): dados is RespostaRecentesApi {
  if (!ehObjeto(dados)) return false;
  return Array.isArray(dados["resultados"]) && dados["resultados"].every(ehRecenteApi);
}

/** Valida um resumo de conversa (`POST /api/v1/conversas` e item de `GET /api/v1/conversas`). */
export function ehConversaResumoApi(valor: unknown): valor is ConversaResumoApi {
  if (!ehObjeto(valor)) return false;
  return (
    typeof valor["id"] === "string" &&
    ehTextoOuNulo(valor["titulo"]) &&
    typeof valor["criada"] === "string" &&
    typeof valor["atualizada"] === "string"
  );
}

export function ehMensagemApi(valor: unknown): valor is MensagemApi {
  if (!ehObjeto(valor)) return false;
  return (
    ehNumeroFinito(valor["id"]) &&
    (valor["papel"] === "user" || valor["papel"] === "assistant" ||
      (valor["papel"] === "system" && typeof valor["desfazivel"] === "boolean")) &&
    typeof valor["conteudo"] === "string" &&
    Array.isArray(valor["acoes"]) &&
    valor["acoes"].every((item) => typeof item === "string") &&
    typeof valor["quando"] === "string"
  );
}

export interface RespostaListaConversasApi {
  readonly conversas: readonly ConversaResumoApi[];
}

/** Valida `GET /api/v1/conversas`. */
export function ehRespostaListaConversasApi(dados: unknown): dados is RespostaListaConversasApi {
  if (!ehObjeto(dados)) return false;
  return Array.isArray(dados["conversas"]) && dados["conversas"].every(ehConversaResumoApi);
}

/** Valida `GET /api/v1/conversas/{id}`. */
export function ehConversaApi(dados: unknown): dados is ConversaApi {
  if (!ehConversaResumoApi(dados)) return false;
  const reg = dados as unknown as Record<string, unknown>;
  return Array.isArray(reg["mensagens"]) && reg["mensagens"].every(ehMensagemApi);
}

/** Valida a identificação mínima do evento SSE `proposta`. */
export function ehReferenciaPropostaApi(valor: unknown): valor is ReferenciaPropostaApi {
  return ehObjeto(valor) &&
    typeof valor["id"] === "string" && valor["id"].trim() !== "" &&
    typeof valor["caminho"] === "string" && valor["caminho"].trim() !== "";
}

/** Valida a proposta completa vinda de `GET /api/v1/propostas`. */
export function ehPropostaApi(valor: unknown): valor is PropostaApi {
  if (!ehObjeto(valor)) return false;
  return (
    typeof valor["id"] === "string" &&
    typeof valor["caminho"] === "string" &&
    Array.isArray(valor["diff"]) &&
    valor["diff"].every((linha) => typeof linha === "string") &&
    (typeof valor["pediu_por"] === "string" || valor["pediu_por"] === null) &&
    typeof valor["quando"] === "string" &&
    typeof valor["pode_aprovar"] === "boolean" &&
    (valor["origem_inbox"] === undefined || valor["origem_inbox"] === null || typeof valor["origem_inbox"] === "string") &&
    (valor["justificativa"] === undefined || valor["justificativa"] === null || typeof valor["justificativa"] === "string")
  );
}

export interface RespostaListaPropostasApi {
  readonly propostas: readonly PropostaApi[];
}

/** Valida `GET /api/v1/propostas`. */
export function ehRespostaListaPropostasApi(dados: unknown): dados is RespostaListaPropostasApi {
  if (!ehObjeto(dados)) return false;
  return Array.isArray(dados["propostas"]) && dados["propostas"].every(ehPropostaApi);
}

/** Valida em tempo de execução se `dados` segue `GET /api/v1/telegram/vinculo`. */
export function ehVinculoTelegramApi(dados: unknown): dados is { readonly vinculado: boolean } {
  return ehObjeto(dados) && typeof dados["vinculado"] === "boolean";
}

/** Valida em tempo de execução se `dados` segue `POST /api/v1/telegram/vinculo`. */
export function ehCodigoTelegramApi(
  dados: unknown,
): dados is { readonly codigo: string; readonly expira: string } {
  return (
    ehObjeto(dados) &&
    typeof dados["codigo"] === "string" &&
    typeof dados["expira"] === "string"
  );
}
