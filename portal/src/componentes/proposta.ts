/**
 * O cartão de uma proposta do Karu: o arquivo e as mudanças em palavras (sem diff de programador), com "Aprovar" e "Recusar".
 * No 409, diz na voz que **a nota mudou desde a proposta** e não aplica nada. Só o desenho: a
 * aprovação (e o 401) é do Agy.
 */

import { VOZ } from "../voz";

export interface PropostaApi {
  readonly id: string;
  readonly caminho: string;
  readonly diff: readonly string[];
  readonly pediu_por: string | null;
  readonly quando: string;
  readonly pode_aprovar: boolean;
  readonly origem_inbox?: string | null;
  readonly justificativa?: string | null;
  readonly depois?: string;
  readonly versao?: string;
  readonly grupo_total?: number;
  readonly classe_inbox?: "acao" | "conhecimento";
  readonly id_captura?: string;
}

export type FalhaProposta =
  | "mudou"
  | "generica"
  | "demorou"
  | "semResposta"
  | "sessao"
  | "custo";

export type ResultadoAcaoProposta =
  | { readonly ok: true; readonly recibo?: string; readonly inboxArquivamentoPendente?: boolean }
  | { readonly ok: false; readonly falha: FalhaProposta };

type DadosCartao = Pick<PropostaApi, "id" | "caminho" | "diff" | "justificativa" | "origem_inbox">;

export interface OpcoesPropostaPendente {
  readonly proposta: PropostaApi;
  readonly edicao?: { readonly painel: HTMLElement; readonly campo: HTMLElement };
  readonly aoAprovar: (id: string) => Promise<ResultadoAcaoProposta>;
  readonly aoRecusar: (id: string) => Promise<ResultadoAcaoProposta>;
}

type OpcoesCartaoProposta = OpcoesPropostaPendente
  | { readonly proposta: DadosCartao; readonly estado: string };

function classeDaLinha(linha: string): string {
  if (linha.startsWith("+")) return "diff-line diff-line-add";
  if (linha.startsWith("-")) return "diff-line diff-line-del";
  if (linha.startsWith("@@")) return "diff-line diff-line-hunk";
  return "diff-line diff-line-ctx";
}

/** Como na v1: um bloco por arquivo, com a contagem de linhas acrescentadas e removidas. */
function montarMudancas(caminho: string, diff: readonly string[]): HTMLElement {
  const unificado = diff.some((linha) => linha.startsWith("--- "));
  const linhas = unificado ? diff.filter((l) => !l.startsWith("--- ") && !l.startsWith("+++ ")) : [...diff];
  const adds = unificado ? linhas.filter((l) => l.startsWith("+")).length : 0;
  const dels = unificado ? linhas.filter((l) => l.startsWith("-")).length : 0;
  const caixa = document.createElement("div");
  caixa.className = "karu-proposta-diff-container";
  if (!linhas.length) {
    const vazio = document.createElement("div");
    vazio.className = "karu-diff-vazio";
    vazio.textContent = VOZ.propostaSemMudanca;
    caixa.append(vazio);
    return caixa;
  }
  const arquivo = document.createElement("details");
  arquivo.className = "karu-diff-arquivo";
  arquivo.open = linhas.length <= 15;
  const resumo = document.createElement("summary");
  resumo.className = "karu-diff-summary";
  const nome = document.createElement("span");
  nome.textContent = `📄 ${caminho}`;
  resumo.append(nome);
  if (unificado) {
    const selo = document.createElement("span");
    selo.className = "karu-diff-badge";
    selo.textContent = `+${adds} -${dels}`;
    resumo.append(selo);
  }
  const codigo = document.createElement("div");
  codigo.className = "karu-diff-code";
  for (const linha of linhas) {
    const div = document.createElement("div");
    div.className = classeDaLinha(linha);
    div.textContent = linha;
    codigo.append(div);
  }
  arquivo.append(resumo, codigo);
  caixa.append(arquivo);
  return caixa;
}

function tituloDoCaminho(caminho: string): string {
  return (caminho.split("/").pop() ?? caminho).replace(/\.md$/, "");
}

/** Monta o cartão dentro de `container` e devolve a limpeza. */
export function montarCartaoProposta(
  container: HTMLElement,
  opcoes: OpcoesCartaoProposta,
): () => void {
  const proposta = opcoes.proposta;

  const cartao = document.createElement("section");
  cartao.className = "karu-proposta";
  cartao.dataset["proposta"] = proposta.id;

  const cabecalho = document.createElement("div");
  cabecalho.className = "karu-proposta-cabecalho";
  const etiqueta = document.createElement("span");
  etiqueta.className = "karu-proposta-tag";
  etiqueta.textContent = VOZ.propostaTag;
  cabecalho.append(etiqueta);
  if ("estado" in opcoes) {
    const estado = document.createElement("span");
    estado.className = "karu-proposta-status";
    estado.textContent = VOZ.propostaEstados[opcoes.estado] ?? opcoes.estado;
    cabecalho.append(estado);
    cartao.classList.add("karu-proposta-historico-item");
  }

  const titulo = document.createElement("h4");
  titulo.className = "karu-proposta-titulo";
  titulo.textContent = tituloDoCaminho(proposta.caminho);

  const justificativa = document.createElement("p");
  justificativa.className = "karu-proposta-justificativa";
  justificativa.textContent = proposta.justificativa ?? "";

  const arquivos = document.createElement("div");
  arquivos.className = "karu-proposta-arquivos";
  const rotuloArquivos = document.createElement("strong");
  rotuloArquivos.textContent = `${VOZ.propostaArquivo}:`;
  const arquivo = document.createElement("code");
  arquivo.className = "karu-proposta-arquivo";
  arquivo.textContent = `📄 ${proposta.caminho}`;
  arquivos.append(rotuloArquivos, " ", arquivo);

  cartao.append(cabecalho, titulo);
  if (proposta.justificativa) cartao.append(justificativa);
  cartao.append(arquivos);
  container.append(cartao);

  const mudancas = montarMudancas(proposta.caminho, proposta.diff);
  mudancas.hidden = true;

  const alternar = document.createElement("button");
  alternar.type = "button";
  alternar.className = "karu-botao karu-proposta-ver";
  alternar.textContent = VOZ.propostaVerMudancas;
  alternar.setAttribute("aria-expanded", "false");
  alternar.addEventListener("click", () => {
    mudancas.hidden = !mudancas.hidden;
    alternar.textContent = mudancas.hidden ? VOZ.propostaVerMudancas : VOZ.propostaOcultarMudancas;
    alternar.setAttribute("aria-expanded", String(!mudancas.hidden));
  });

  cartao.append(mudancas);
  if ("estado" in opcoes) {
    cartao.append(alternar);
    return () => cartao.remove();
  }

  const aviso = document.createElement("p");
  aviso.className = "karu-proposta-aviso karu-oculto";
  aviso.setAttribute("role", "alert");

  const acoes = document.createElement("div");
  acoes.className = "karu-proposta-acoes";

  const aprovar = document.createElement("button");
  aprovar.type = "button";
  aprovar.className = "karu-botao karu-botao--ambar karu-proposta-aprovar";
  aprovar.textContent = VOZ.propostaAprovar;

  const recusar = document.createElement("button");
  recusar.type = "button";
  recusar.className = "karu-botao karu-proposta-recusar";
  recusar.textContent = VOZ.propostaRecusar;

  const naoSua = !opcoes.proposta.pode_aprovar;
  aprovar.disabled = naoSua;
  recusar.disabled = naoSua;
  if (naoSua) {
    aprovar.title = VOZ.propostaNaoSua;
    recusar.title = VOZ.propostaNaoSua;
  }

  acoes.append(aprovar, alternar, recusar);
  const edicao = opcoes.edicao;
  if (edicao && !naoSua) {
    const editar = document.createElement("button");
    editar.type = "button";
    editar.className = "karu-botao karu-proposta-editar";
    editar.textContent = VOZ.inboxEditar;
    editar.addEventListener("click", () => {
      edicao.painel.hidden = !edicao.painel.hidden;
      if (!edicao.painel.hidden) edicao.campo.focus();
    });
    acoes.append(editar);
    cartao.append(edicao.painel);
  }
  cartao.append(aviso, acoes);

  let encerrado = false;

  const mostrarAviso = (texto: string): void => {
    aviso.textContent = texto;
    aviso.classList.remove("karu-oculto");
  };

  const concluir = (okTexto: string): void => {
    aprovar.disabled = true;
    recusar.disabled = true;
    aprovar.textContent = VOZ.propostaAprovar;
    recusar.textContent = VOZ.propostaRecusar;
    aviso.textContent = okTexto;
    aviso.classList.remove("karu-oculto");
  };

  const executar = (
    acao: (id: string) => Promise<ResultadoAcaoProposta>,
    rotulo: string,
    sucesso: string,
    botao: HTMLButtonElement,
  ): void => {
    if (encerrado || naoSua || aprovar.disabled) return;
    aprovar.disabled = true;
    recusar.disabled = true;
    botao.textContent = rotulo;
    void acao(proposta.id)
      .then((resultado) => {
        if (encerrado) return;
        if (resultado.ok) {
          concluir(sucesso);
          return;
        }
        if (resultado.falha === "mudou") {
          mostrarAviso(`${VOZ.propostaMudou}. ${VOZ.propostaMudouTexto}`);
        } else {
          const mensagem = VOZ.erroConversa[resultado.falha];
          mostrarAviso(`${mensagem.titulo} ${mensagem.descricao}`);
        }
        aprovar.disabled = naoSua;
        recusar.disabled = naoSua;
        aprovar.textContent = VOZ.propostaAprovar;
        recusar.textContent = VOZ.propostaRecusar;
      })
      .catch(() => {
        if (encerrado) return;
        mostrarAviso(`${VOZ.erroConversa.generica.titulo} ${VOZ.erroConversa.generica.descricao}`);
        aprovar.disabled = naoSua;
        recusar.disabled = naoSua;
        aprovar.textContent = VOZ.propostaAprovar;
        recusar.textContent = VOZ.propostaRecusar;
      });
  };

  aprovar.addEventListener("click", () => {
    executar(opcoes.aoAprovar, VOZ.propostaAprovando, VOZ.propostaAprovada, aprovar);
  });
  recusar.addEventListener("click", () => {
    executar(opcoes.aoRecusar, VOZ.propostaRecusando, VOZ.propostaRecusada, recusar);
  });

  return () => {
    encerrado = true;
    cartao.remove();
  };
}
