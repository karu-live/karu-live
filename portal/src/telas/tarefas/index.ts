import { criarAbasTarefas, type ModoTarefas } from "../../componentes/abas-tarefas";
import { ordenarBlocosAtivos } from "../../nucleo/projetos-painel";
/** Painel de tarefas: apresentação da v1 com os dados e as ações da v2. */

import { mostrarAvisoAcao } from "../../componentes/aviso-acao";
import type { FalhaEscrita } from "../../componentes/editor-nota";
import { criarBlocoCarregando, criarCartaoErro, criarCartaoVazio } from "../../componentes/estados";
import type { DescricaoAmbiente } from "../../nucleo/estado";
import {
  codificarCaminhoRotaNota,
  renderizarMarkdownParaDom,
  type ResultadoWikilink,
} from "../../nucleo/markdown";
import type { ContextoTela, MontadorTela } from "../../nucleo/roteador";
import {
  montarFormularioTarefaRapida,
  type DestinoTarefa,
  type PedidoTarefaRapida,
  type ResultadoTarefaRapida,
} from "../../componentes/abas-apoio";
import { listarPropostasApi } from "../../nucleo/conversa";
import { VOZ } from "../../voz";

export const ROTA_API_TAREFAS = "/api/v1/tarefas/painel";
/** Sentinela do filtro "todos os ambientes" (o `carregarPainel` traduz para a API). */
export const AMBIENTE_TODOS = "todos";

export interface TarefaApi {
  readonly id: string;
  readonly texto: string;
  readonly prazo: string | null;
  readonly horario: string | null;
  readonly ambiente: string;
  readonly caminho: string;
  readonly titulo: string;
  readonly linha: number;
  readonly origem: string;
  readonly concluida: boolean;
  readonly data_conclusao: string | null;
}

export interface ProjetoVencidoApi {
  readonly ambiente: string;
  readonly caminho: string;
  readonly prazo: string;
  readonly titulo: string;
}

export interface BlocoAtivoApi {
  readonly ambiente: string;
  readonly caminho: string;
  readonly titulo: string;
  readonly prazo: string | null;
  readonly origem: "projeto" | "area";
  readonly tarefas: readonly TarefaApi[];
  readonly abertas: number;
}

export interface ContagensTarefasApi {
  readonly atrasadas: number;
  readonly hoje: number;
  readonly avulsas: number;
  readonly projetos: number;
  readonly projetos_vencidos: number;
  readonly compras: number;
}

export interface PainelTarefasApi {
  readonly atrasadas: readonly TarefaApi[];
  readonly hoje: readonly TarefaApi[];
  readonly avulsas: readonly TarefaApi[];
  readonly projetos: readonly TarefaApi[];
  readonly projetos_vencidos: readonly ProjetoVencidoApi[];
  readonly projetos_ativos: readonly BlocoAtivoApi[];
  readonly areas_ativas: readonly BlocoAtivoApi[];
  readonly compras: readonly TarefaApi[];
  readonly cronograma: Readonly<Record<string, readonly TarefaApi[]>>;
  readonly contagens: ContagensTarefasApi;
  readonly data: string;
  readonly total_pendentes: number;
}

export type ResultadoMarcarTarefa =
  | { readonly ok: true; readonly recibo: string }
  | { readonly ok: false; readonly falha: FalhaEscrita };

/** Cada projeto ou área mostra só as primeiras tarefas; o resto fica na nota dele. */
export const LIMITE_TAREFAS_POR_PROJETO = 5;

export interface OpcoesTelaTarefas {
  readonly obterModo?: () => ModoTarefas;
  readonly aoMudarModo?: (modo: ModoTarefas, ambiente: string) => void;
  readonly aoAtualizar?: () => void;
  readonly aoReceberPainel?: (painel: PainelTarefasApi) => void;
  /** Filtro atual: `AMBIENTE_TODOS` ou o identificador de um ambiente. */
  readonly obterAmbiente: () => string;
  readonly obterAmbientes: () => readonly DescricaoAmbiente[];
  readonly obterAmbienteProprio?: () => string;
  /** Muda o filtro (o Agy grava na hash da rota). */
  readonly aoFiltrar: (ambiente: string) => void;
  /** Busca e valida o painel (o Agy liga na `GET /api/v1/tarefas/painel`). */
  readonly carregarPainel: (ambiente: string) => Promise<PainelTarefasApi>;
  readonly resolverWikilink?: (alvo: string) => ResultadoWikilink;
  /** Marca ou desmarca a tarefa (`POST /api/v1/tarefas/marcar`). Sem ele, a checkbox fica "em breve". */
  readonly aoMarcar?: (tarefa: TarefaApi, concluida: boolean) => Promise<ResultadoMarcarTarefa>;
  /** Desfaz a marcação pelo recibo do marcar. */
  readonly aoDesfazer?: (recibo: string) => Promise<{ readonly ok: boolean }>;
  /** Barra de tarefa rápida no topo (`POST /api/v1/tarefas/adicionar`). Sem ele, a barra não aparece. */
  readonly aoAdicionarTarefa?: (pedido: PedidoTarefaRapida) => Promise<ResultadoTarefaRapida>;
  readonly obterDestinosTarefa?: () => Promise<readonly DestinoTarefa[]>;
}

/** `AAAA-MM-DD` vira `DD/MM/AAAA`; fora do formato, devolve o que veio. */
export function formatarData(iso: string): string {
  const partes = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  return partes ? `${partes[3]}/${partes[2]}/${partes[1]}` : iso;
}

/** Tira a marcação inline (wikilink, código, negrito) para o rótulo acessível. */
export function textoPlano(texto: string): string {
  return texto
    .replace(/\[\[([^\]|]+)\|([^\]]+)\]\]/g, "$2")
    .replace(/\[\[([^\]]+)\]\]/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/__([^_]+)__/g, "$1")
    .trim();
}

function criarMeta(rotulo: string, valor: string, classe: string): HTMLElement {
  const span = document.createElement("span");
  span.className = `karu-tarefas-item-meta-item karu-tarefas-item-${classe}`;
  const nome = document.createElement("span");
  nome.className = "karu-tarefas-item-meta-rotulo";
  nome.textContent = rotulo;
  const conteudo = document.createElement("span");
  conteudo.textContent = valor;
  span.append(nome, conteudo);
  return span;
}

/** Preenche o texto da tarefa com o inline do Markdown (wikilinks, código, negrito). */
function preencherTexto(pai: HTMLElement, texto: string, contexto: ContextoTela, opcoes: OpcoesTelaTarefas): void {
  const fragmento = renderizarMarkdownParaDom(texto, {
    resolverWikilink: opcoes.resolverWikilink,
    aoNavegarNota: (caminho) => {
      contexto.navegar(`/nota/${codificarCaminhoRotaNota(caminho)}`);
    },
  });
  const filho = fragmento.childNodes.length === 1 ? fragmento.firstElementChild : null;
  if (filho && filho.tagName === "P") {
    pai.append(...Array.from(filho.childNodes));
  } else {
    pai.append(fragmento);
  }
}

function criarBotaoNota(caminho: string, titulo: string, contexto: ContextoTela): HTMLButtonElement {
  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = "karu-tarefas-item-nota";
  botao.title = `${VOZ.tarefasAbrirNota}: ${titulo}`;
  botao.setAttribute("aria-label", `${VOZ.tarefasAbrirNota}: ${titulo}`);
  botao.textContent = `${VOZ.tarefasAbrirNota} →`;
  botao.addEventListener("click", () => {
    contexto.navegar(`/nota/${codificarCaminhoRotaNota(caminho)}`);
  });
  return botao;
}

function criarItemTarefa(
  tarefa: TarefaApi,
  rotuloAmbiente: string,
  contexto: ContextoTela,
  opcoes: OpcoesTelaTarefas,
): HTMLLIElement {
  const item = document.createElement("li");
  item.className = "karu-tarefas-item";
  item.dataset["id"] = tarefa.id;

  const caixa = document.createElement("input");
  caixa.type = "checkbox";
  caixa.className = "karu-tarefas-item-caixa";
  caixa.checked = tarefa.concluida;
  const marcavel = opcoes.aoMarcar !== undefined;
  caixa.disabled = !marcavel;
  if (marcavel) {
    caixa.setAttribute("aria-label", textoPlano(tarefa.texto));
  } else {
    caixa.title = VOZ.tarefasEmBreve;
    caixa.setAttribute("aria-label", `${VOZ.tarefasEmBreve}: ${textoPlano(tarefa.texto)}`);
  }
  const apresentarConclusao = (): void => {
    item.classList.toggle("karu-tarefas-item--concluido", caixa.checked);
  };
  apresentarConclusao();
  caixa.addEventListener("change", () => {
    if (!opcoes.aoMarcar) return;
    const novo = caixa.checked;
    caixa.disabled = true;
    void opcoes.aoMarcar(tarefa, novo).then((resultado) => {
      caixa.disabled = false;
      if (!resultado.ok) {
        caixa.checked = !novo;
        mostrarAvisoAcao(caixa.ownerDocument.body, {
          texto: VOZ.erroEscrita[resultado.falha].titulo,
          aparencia: "toast",
          tipo: "erro",
        });
        return;
      }
      apresentarConclusao();
      const podeDesfazer = resultado.recibo !== "" && opcoes.aoDesfazer !== undefined;
      mostrarAvisoAcao(caixa.ownerDocument.body, {
        texto: novo ? VOZ.marcarFeito : VOZ.marcarReaberta,
        aparencia: "toast",
        tipo: "sucesso",
        acao: podeDesfazer ? VOZ.marcarDesfazer : undefined,
        aoAcao: podeDesfazer ? () => {
          caixa.disabled = true;
          void opcoes.aoDesfazer?.(resultado.recibo).then((res) => {
            caixa.disabled = false;
            if (res?.ok) {
              caixa.checked = !novo;
              apresentarConclusao();
              mostrarAvisoAcao(caixa.ownerDocument.body, {
                texto: VOZ.marcarDesfeito,
                aparencia: "toast",
                tipo: "sucesso",
              });
              opcoes.aoAtualizar?.();
            }
          }).catch(() => { caixa.disabled = false; });
        } : undefined,
      });
      opcoes.aoAtualizar?.();
    }).catch(() => {
      caixa.disabled = false;
      caixa.checked = !novo;
    });
  });

  const conteudo = document.createElement("div");
  conteudo.className = "karu-tarefas-item-conteudo";

  const texto = document.createElement("p");
  texto.className = "karu-tarefas-item-texto";
  preencherTexto(texto, tarefa.texto, contexto, opcoes);

  const meta = document.createElement("p");
  meta.className = "karu-tarefas-item-meta";
  meta.append(criarMeta("", rotuloAmbiente, "ambiente"));
  if (tarefa.prazo) {
    meta.append(criarMeta(VOZ.tarefasPrazo, formatarData(tarefa.prazo), "prazo"));
  }
  if (tarefa.horario) {
    meta.append(criarMeta(VOZ.tarefasHorario, tarefa.horario, "horario"));
  }

  meta.append(criarMeta(VOZ.tarefasFonte, tarefa.titulo, "origem"));
  conteudo.append(texto, meta);
  item.append(caixa, conteudo, criarBotaoNota(tarefa.caminho, tarefa.titulo, contexto));
  return item;
}

interface GrupoTarefas {
  readonly chave: string;
  readonly titulo: string;
  readonly variante: string;
  readonly tarefas: readonly TarefaApi[];
}

function criarGrupo(
  grupo: GrupoTarefas,
  rotuloDe: (ambiente: string) => string,
  contexto: ContextoTela,
  opcoes: OpcoesTelaTarefas,
): HTMLElement {
  const secao = document.createElement("section");
  secao.className = `karu-tarefas-grupo karu-tarefas-grupo--${grupo.variante}`;
  secao.dataset["grupo"] = grupo.chave;

  const cabecalho = document.createElement("div");
  cabecalho.className = "karu-tarefas-grupo-cabecalho";

  const titulo = document.createElement("h2");
  titulo.className = "karu-tarefas-grupo-titulo";
  titulo.textContent = grupo.titulo;

  const contagem = document.createElement("span");
  contagem.className = "karu-tarefas-grupo-contagem";
  contagem.textContent = String(grupo.tarefas.length);
  contagem.setAttribute("aria-label", `${grupo.tarefas.length}`);

  cabecalho.append(titulo, contagem);
  secao.append(cabecalho);

  if (grupo.tarefas.length === 0) {
    const vazio = document.createElement("p");
    vazio.className = "karu-tarefas-grupo-vazio";
    vazio.textContent = VOZ.tarefasGrupoVazio;
    secao.append(vazio);
    return secao;
  }

  const lista = document.createElement("ul");
  lista.className = "karu-tarefas-lista";
  for (const tarefa of grupo.tarefas) {
    lista.append(criarItemTarefa(tarefa, rotuloDe(tarefa.ambiente), contexto, opcoes));
  }
  secao.append(lista);
  return secao;
}

function criarAvisoProjetos(
  projetos: readonly ProjetoVencidoApi[],
  contexto: ContextoTela,
): HTMLElement {
  const aviso = document.createElement("aside");
  aviso.className = "karu-tarefas-aviso";
  aviso.dataset["grupo"] = "projetos-vencidos";

  const cabecalho = document.createElement("div");
  cabecalho.className = "karu-tarefas-grupo-cabecalho";

  const titulo = document.createElement("h2");
  titulo.className = "karu-tarefas-grupo-titulo";
  titulo.textContent = VOZ.tarefasProjetosVencidos;

  const contagem = document.createElement("span");
  contagem.className = "karu-tarefas-grupo-contagem";
  contagem.textContent = String(projetos.length);

  cabecalho.append(titulo, contagem);
  aviso.append(cabecalho);

  const lista = document.createElement("ul");
  lista.className = "karu-tarefas-lista";
  for (const projeto of projetos) {
    const item = document.createElement("li");
    item.className = "karu-tarefas-item karu-tarefas-item--projeto";

    const conteudo = document.createElement("div");
    conteudo.className = "karu-tarefas-item-conteudo";

    const nome = document.createElement("p");
    nome.className = "karu-tarefas-item-texto";
    nome.textContent = projeto.titulo;

    const meta = document.createElement("p");
    meta.className = "karu-tarefas-item-meta";
    meta.append(criarMeta(VOZ.tarefasPrazo, formatarData(projeto.prazo), "prazo"));

    conteudo.append(nome, meta);
    item.append(conteudo, criarBotaoNota(projeto.caminho, projeto.titulo, contexto));
    lista.append(item);
  }
  aviso.append(lista);
  return aviso;
}

function criarCronograma(
  painel: PainelTarefasApi,
  modo: ModoTarefas,
  rotuloDe: (ambiente: string) => string,
  contexto: ContextoTela,
  opcoes: OpcoesTelaTarefas,
): HTMLElement {
  const secao = document.createElement("section");
  secao.className = "karu-tarefas-grupo karu-tarefas-grupo--cronograma";
  secao.dataset["grupo"] = "cronograma";
  const cabecalho = document.createElement("div");
  cabecalho.className = "karu-tarefas-grupo-cabecalho";
  const titulo = document.createElement("h2");
  titulo.className = "karu-tarefas-grupo-titulo";
  titulo.textContent = VOZ.tarefasGrupoCronograma;
  const dias = Object.entries(painel.cronograma)
    .map(([dia, itens]) => [dia, itens.filter((item) =>
      modo === "tarefas" ? item.origem !== "compra" :
        modo === "compras" ? item.origem === "compra" :
          item.origem === (modo === "projetos" ? "projeto" : "area"),
    )] as const)
    .filter(([, itens]) => itens.length > 0)
    .sort(([a], [b]) => a.localeCompare(b));
  const contagem = document.createElement("span");
  contagem.className = "karu-tarefas-grupo-contagem";
  contagem.textContent = String(dias.length);
  cabecalho.append(titulo, contagem);
  secao.append(cabecalho);
  if (dias.length === 0) {
    const vazio = document.createElement("p");
    vazio.className = "karu-tarefas-grupo-vazio";
    vazio.textContent = VOZ.tarefasGrupoVazio;
    secao.append(vazio);
  }
  for (const [dia, itens] of dias) {
    const bloco = document.createElement("div");
    bloco.className = "karu-tarefas-cronograma-dia";
    bloco.dataset["dia"] = dia;
    const cabecalhoDia = document.createElement("h3");
    cabecalhoDia.textContent = formatarData(dia);
    const lista = document.createElement("ul");
    lista.className = "karu-tarefas-lista";
    for (const item of itens) {
      lista.append(criarItemTarefa(item, rotuloDe(item.ambiente), contexto, opcoes));
    }
    bloco.append(cabecalhoDia, lista);
    secao.append(bloco);
  }
  return secao;
}

function criarPainel(
  painel: PainelTarefasApi,
  contexto: ContextoTela,
  opcoes: OpcoesTelaTarefas,
): HTMLElement {
  const raiz = document.createElement("div");
  raiz.className = "karu-tarefas-painel";

  const resumo = document.createElement("p");
  resumo.className = "karu-tarefas-resumo karu-visualmente-oculto";
  resumo.textContent = `${painel.total_pendentes} ${
    painel.total_pendentes === 1 ? VOZ.tarefasPendente : VOZ.tarefasPendentes
  }`;
  raiz.append(resumo);

  const ambientes = opcoes.obterAmbientes();
  const rotuloDe = (ambiente: string): string =>
    ambientes.find((amb) => amb.id === ambiente)?.rotulo ?? ambiente;

  const tarefas = document.createElement("div");
  tarefas.id = "karu-painel-tarefas";
  tarefas.className = "karu-tarefas-grade";
  tarefas.dataset["modoPainel"] = "tarefas";
  tarefas.setAttribute("role", "tabpanel");
  tarefas.setAttribute("aria-labelledby", "karu-aba-tarefas");
  const projetos = document.createElement("div");
  projetos.id = "karu-painel-projetos";
  projetos.className = "karu-tarefas-grade";
  projetos.dataset["modoPainel"] = "projetos";
  projetos.setAttribute("role", "tabpanel");
  projetos.setAttribute("aria-labelledby", "karu-aba-projetos");
  const areas = document.createElement("div");
  areas.id = "karu-painel-areas";
  areas.className = "karu-tarefas-grade";
  areas.dataset["modoPainel"] = "areas";
  areas.setAttribute("role", "tabpanel");
  areas.setAttribute("aria-labelledby", "karu-aba-areas");
  const grupos: readonly GrupoTarefas[] = [
    { chave: "hoje", titulo: VOZ.tarefasGrupoHoje, variante: "hoje", tarefas: painel.hoje },
    { chave: "atrasadas", titulo: VOZ.tarefasGrupoAtrasadas, variante: "atrasadas", tarefas: painel.atrasadas },
    { chave: "avulsas", titulo: VOZ.tarefasGrupoAvulsas, variante: "avulsas",
      tarefas: painel.avulsas.filter((tarefa) => tarefa.origem === "avulsa") },
  ];
  for (const grupo of grupos) tarefas.append(criarGrupo(grupo, rotuloDe, contexto, opcoes));
  const compras = document.createElement("div");
  compras.id = "karu-painel-compras";
  compras.className = "karu-tarefas-grade";
  compras.dataset["modoPainel"] = "compras";
  compras.setAttribute("role", "tabpanel");
  compras.setAttribute("aria-labelledby", "karu-aba-compras");
  const porAmbiente = new Map<string, TarefaApi[]>();
  for (const item of painel.compras ?? []) {
    const lista = porAmbiente.get(item.ambiente) ?? [];
    lista.push(item);
    porAmbiente.set(item.ambiente, lista);
  }
  for (const [ambiente, itens] of porAmbiente) {
    compras.append(criarGrupo({
      chave: `compras-${ambiente}`, titulo: rotuloDe(ambiente),
      variante: "compras", tarefas: itens,
    }, rotuloDe, contexto, opcoes));
  }
  if (porAmbiente.size === 0) {
    compras.append(criarGrupo({
      chave: "compras", titulo: VOZ.tarefasGrupoCompras,
      variante: "compras", tarefas: [],
    }, rotuloDe, contexto, opcoes));
  }

  const criarSecaoBlocos = (origem: "projeto" | "area"): HTMLElement => {
    const secao = document.createElement("section");
    secao.className = `karu-tarefas-grupo karu-tarefas-grupo--${origem === "projeto" ? "projetos" : "areas"}`;
    secao.dataset["grupo"] = origem === "projeto" ? "projetos" : "areas";
    const titulo = document.createElement("h2");
    titulo.className = "karu-tarefas-grupo-titulo";
    titulo.textContent = origem === "projeto" ? VOZ.tarefasGrupoProjetos : VOZ.tarefasGrupoAreas;
    secao.append(titulo);
    const grupos = ordenarBlocosAtivos(
      origem === "projeto" ? painel.projetos_ativos : painel.areas_ativas,
      painel.data,
    );
    for (const grupo of grupos) {
      const bloco = document.createElement("details");
      bloco.className = "karu-tarefas-projeto";
      bloco.open = (raiz.ownerDocument.defaultView?.innerWidth ?? 1024) > 768;
      const sumario = document.createElement("summary");
      const nome = document.createElement("a");
      nome.href = `#/nota/${codificarCaminhoRotaNota(grupo.caminho)}`;
      nome.textContent = grupo.titulo;
      const pessoa = document.createElement("span");
      pessoa.className = "karu-tarefas-projeto-meta";
      pessoa.textContent = `${rotuloDe(grupo.ambiente)} · ${grupo.abertas} ${grupo.abertas === 1 ? VOZ.tarefasPendente : VOZ.tarefasPendentes}`;
      sumario.append(nome, pessoa);
      bloco.append(sumario);
      if (grupo.tarefas.length === 0) {
        const vazio = document.createElement("p");
        vazio.className = "karu-tarefas-grupo-vazio";
        vazio.textContent = VOZ.tarefasBlocoAtivoVazio;
        bloco.append(vazio);
      } else {
        const lista = document.createElement("ul");
        lista.className = "karu-tarefas-lista";
        for (const tarefa of grupo.tarefas.slice(0, LIMITE_TAREFAS_POR_PROJETO)) {
          lista.append(criarItemTarefa(tarefa, rotuloDe(tarefa.ambiente), contexto, opcoes));
        }
        bloco.append(lista);
        const restantes = grupo.tarefas.length - LIMITE_TAREFAS_POR_PROJETO;
        if (restantes > 0) {
          const resto = document.createElement("a");
          resto.className = "karu-tarefas-ver-resto";
          resto.href = `#/nota/${codificarCaminhoRotaNota(grupo.caminho)}`;
          resto.textContent = VOZ.tarefasVerResto(restantes);
          bloco.append(resto);
        }
      }
      secao.append(bloco);
    }
    if (grupos.length === 0) {
      const vazio = document.createElement("p");
      vazio.className = "karu-tarefas-grupo-vazio";
      vazio.textContent = VOZ.tarefasProjetoVazio;
      secao.append(vazio);
    }
    return secao;
  };
  projetos.append(criarSecaoBlocos("projeto"));
  areas.append(criarSecaoBlocos("area"));
  if (painel.projetos_vencidos.length > 0) projetos.append(criarAvisoProjetos(painel.projetos_vencidos, contexto));
  for (const [modo, destino] of [
    ["tarefas", tarefas], ["compras", compras], ["projetos", projetos], ["areas", areas],
  ] as const) {
    destino.append(criarCronograma(painel, modo, rotuloDe, contexto, opcoes));
  }
  raiz.append(tarefas, compras, projetos, areas);

  return raiz;
}

function criarFiltros(
  ambienteAtivo: string,
  modo: ModoTarefas,
  opcoes: OpcoesTelaTarefas,
): HTMLElement | null {
  if (modo === "compras") {
    return null;
  }

  const filtros = document.createElement("div");
  filtros.className = "karu-tarefas-filtros";
  filtros.setAttribute("role", "group");
  filtros.setAttribute("aria-label", VOZ.tarefasFiltroRotulo);

  const ambientes = opcoes.obterAmbientes();
  const proprio = opcoes.obterAmbienteProprio?.() ?? ambientes.find((amb) => amb.id !== "compartilhado")?.id;
  const pessoas = ambientes.filter((amb) => amb.id !== "compartilhado");
  const eu = pessoas.filter((amb) => amb.id === proprio);
  const demais = pessoas.filter((amb) => amb.id !== proprio)
    .sort((a, b) => a.rotulo.localeCompare(b.rotulo, "pt-BR"));
  const compartilhado = ambientes.find((amb) => amb.id === "compartilhado");
  const opcoesDeFiltro: readonly { id: string; rotulo: string }[] = [
    ...eu, ...demais,
    ...(compartilhado ? [{ id: compartilhado.id, rotulo: VOZ.tarefasCompartilhado }] : []),
    { id: AMBIENTE_TODOS, rotulo: VOZ.tarefasTodos },
  ];

  for (const filtro of opcoesDeFiltro) {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "karu-tarefas-filtro";
    botao.textContent = filtro.rotulo;
    botao.dataset["ambiente"] = filtro.id;
    botao.setAttribute("aria-pressed", filtro.id === ambienteAtivo ? "true" : "false");
    botao.addEventListener("click", () => opcoes.aoFiltrar(filtro.id));
    filtros.append(botao);
  }

  return filtros;
}

/** Cria o montador da rota `/tarefas`. */
export function criarMontadorTelaTarefas(opcoes: OpcoesTelaTarefas): MontadorTela {
  return (raiz, contexto) => {
    let ambiente = opcoes.obterAmbiente();
    let modo = opcoes.obterModo?.() ?? "tarefas";
    const ambienteParaModo = (): string => (modo === "compras" ? AMBIENTE_TODOS : ambiente);

    const artigo = document.createElement("article");
    artigo.className = "karu-artigo karu-tarefas";
    artigo.dataset["tela"] = "tarefas";

    const avisoPropostas = document.createElement("div");
    avisoPropostas.className = "karu-propostas-aviso-lista";
    const cabecalho = document.createElement("header");
    cabecalho.className = "karu-tarefas-cabecalho";
    const controles = document.createElement("div");
    controles.className = "karu-tarefas-controles";
    const envolverBlocoControle = (rotuloTexto: string, conteudo: HTMLElement): HTMLElement => {
      const bloco = document.createElement("div");
      bloco.className = "karu-tarefas-bloco-controle";
      const rotulo = document.createElement("span");
      rotulo.className = "karu-tarefas-controle-rotulo";
      rotulo.textContent = rotuloTexto;
      bloco.append(rotulo, conteudo);
      return bloco;
    };
    const explicacao = document.createElement("div");
    explicacao.className = "karu-tarefas-explicacao";
    const titulo = document.createElement("h1");
    titulo.className = "karu-tarefas-titulo";
    titulo.textContent = VOZ.tarefasTitulo;
    const descricao = document.createElement("p");
    descricao.className = "karu-tarefas-descricao";
    const descricaoModo = (): string => modo === "tarefas" ? VOZ.tarefasDescricao
      : modo === "compras" ? VOZ.tarefasComprasDescricao
      : modo === "projetos" ? VOZ.tarefasProjetosDescricao : VOZ.tarefasAreasDescricao;
    descricao.textContent = descricaoModo();
    const criarBlocoFiltros = (): HTMLElement | null => {
      const barra = criarFiltros(ambiente, modo, opcoes);
      return barra ? envolverBlocoControle(VOZ.tarefasAmbiente, barra) : null;
    };
    let blocoFiltros: HTMLElement | null = criarBlocoFiltros();
    const aplicarModo = (): void => {
      titulo.textContent = VOZ.tarefasTitulo;
      descricao.replaceChildren(document.createTextNode(descricaoModo()));
      const novoBlocoFiltros = criarBlocoFiltros();
      if (blocoFiltros && novoBlocoFiltros) {
        blocoFiltros.replaceWith(novoBlocoFiltros);
      } else if (blocoFiltros) {
        blocoFiltros.remove();
      } else if (novoBlocoFiltros) {
        controles.append(novoBlocoFiltros);
      }
      blocoFiltros = novoBlocoFiltros;
      const estadoPainel = corpo.querySelector<HTMLElement>("[data-estado-painel]");
      estadoPainel?.setAttribute("aria-labelledby", `karu-aba-${modo}`);
      for (const painel of corpo.querySelectorAll<HTMLElement>("[data-modo-painel]")) {
        painel.hidden = painel.dataset["modoPainel"] !== modo;
      }
    };
    const abas = criarAbasTarefas(modo, (novo) => {
      modo = novo;
      const proprio = opcoes.obterAmbienteProprio?.();
      if (novo !== "compras" && proprio) ambiente = proprio;
      aplicarModo();
      opcoes.aoMudarModo?.(novo, ambiente);
      if (ambienteParaModo() !== ambienteCarregado) {
        carregar();
      }
    });
    controles.append(envolverBlocoControle(VOZ.tarefasAtividadeRotulo, abas.elemento));
    if (blocoFiltros) {
      controles.append(blocoFiltros);
    }
    explicacao.append(titulo, descricao);
    cabecalho.append(controles, explicacao);

    const corpo = document.createElement("div");
    corpo.className = "karu-tarefas-corpo";

    let limparBarra: (() => void) | undefined;
    let recarregar = (): void => undefined;
    if (opcoes.aoAdicionarTarefa) {
      const barra = document.createElement("div");
      barra.className = "karu-tarefas-barra-rapida";
      limparBarra = montarFormularioTarefaRapida(
        barra,
        {
          obterAmbientes: opcoes.obterAmbientes,
          obterAmbientePadrao: opcoes.obterAmbienteProprio,
          obterAmbienteSelecionado: () => {
            const proprio = opcoes.obterAmbienteProprio?.();
            return modo === "compras" || ambiente === AMBIENTE_TODOS || !ambiente
              ? proprio ?? "compartilhado" : ambiente;
          },
          obterDestinosTarefa: opcoes.obterDestinosTarefa,
          aposGravar: () => recarregar(),
        },
        opcoes.aoAdicionarTarefa,
      );
      artigo.append(cabecalho, barra, avisoPropostas, corpo);
    } else {
      artigo.append(cabecalho, avisoPropostas, corpo);
    }
    raiz.classList.add("karu-leitura--tarefas");
    raiz.replaceChildren(artigo);

    let cancelado = false;
    let requisicao = 0;
    void listarPropostasApi(contexto.http).then((res) => {
      if (cancelado || !res.ok) return;
      const total = res.propostas.filter((p) => p.pode_aprovar).length;
      if (total === 0) return;
      const aviso = document.createElement("div");
      aviso.className = "org-propostas-banner";
      aviso.setAttribute("role", "status");
      const texto = document.createElement("strong");
      texto.textContent = `📋 ${VOZ.propostaEsperando(total)}`;
      const ver = document.createElement("button");
      ver.type = "button";
      ver.className = "org-propostas-banner-link";
      ver.textContent = VOZ.propostaVerPropostas;
      ver.addEventListener("click", () => contexto.navegar("/inbox"));
      aviso.append(texto, ver);
      avisoPropostas.replaceChildren(aviso);
    });
    let ambienteCarregado: string | null = null;
    const mostrar = (no: HTMLElement): void => {
      if (!cancelado) {
        const temPaineis = no.querySelector("[data-modo-painel]") !== null;
        if (temPaineis) {
          corpo.replaceChildren(no);
        } else {
          const estadoPainel = document.createElement("div");
          estadoPainel.id = "karu-tarefas-estado";
          estadoPainel.dataset["estadoPainel"] = "true";
          estadoPainel.setAttribute("role", "tabpanel");
          estadoPainel.append(no);
          corpo.replaceChildren(estadoPainel);
        }
        for (const botao of abas.elemento.querySelectorAll<HTMLButtonElement>('[role="tab"]')) {
          botao.setAttribute("aria-controls", temPaineis ? botao.id.replace("karu-aba-", "karu-painel-") : "karu-tarefas-estado");
        }
        aplicarModo();
      }
    };

    const carregar = (): void => {
      const alvo = ambienteParaModo();
      ambienteCarregado = alvo;
      const atual = ++requisicao;
      mostrar(criarBlocoCarregando(VOZ.carregandoTarefas, { esqueleto: true }));
      void opcoes
        .carregarPainel(alvo)
        .then((painel) => {
          if (cancelado || atual !== requisicao) return;
          opcoes.aoReceberPainel?.(painel);
          if (painel.total_pendentes === 0 && painel.projetos_vencidos.length === 0
            && painel.projetos_ativos.length === 0 && painel.areas_ativas.length === 0
            && painel.compras.length === 0
            && Object.keys(painel.cronograma).length === 0) {
            mostrar(
              criarCartaoVazio({ titulo: VOZ.tarefasVazioTitulo, texto: VOZ.tarefasVazioTexto }),
            );
            return;
          }
          mostrar(criarPainel(painel, contexto, opcoes));
        })
        .catch(() => {
          if (cancelado || atual !== requisicao) return;
          mostrar(
            criarCartaoErro({
              titulo: VOZ.erroTarefas.titulo,
              texto: VOZ.erroTarefas.descricao,
              rotuloVoltar: VOZ.erroTarefas.acao,
              aoVoltar: carregar,
            }),
          );
        });
    };

    recarregar = carregar;
    carregar();

    return () => {
      cancelado = true;
      limparBarra?.();
      raiz.classList.remove("karu-leitura--tarefas");
    };
  };
}
