import { ehRespostaNotaCofre, ROTA_API_NOTA, type RespostaNotaCofre } from "../../nucleo/api";
import { ErroClienteHttp, mensagemAmigavelErroHttp } from "../../nucleo/cliente-http";
import { calcularLinhaArquivo, textoTarefaDaNota } from "../../nucleo/escrita";
import type { IndiceNotasCofre } from "../../nucleo/indice-cofre";
import { codificarCaminhoRotaNota, renderizarMarkdownParaDom } from "../../nucleo/markdown";
import type { ContextoTela, MontadorTela } from "../../nucleo/roteador";
import { montarNotaChat, type DestinoNotaChat, type ModoInjecao } from "../../componentes/nota-chat";
import { tipoParaArquivar, VOZ } from "../../voz";
import { mostrarAvisoAcao, type OpcoesAvisoAcao } from "../../componentes/aviso-acao";
import { criarBlocoCarregando, criarCartaoErro } from "../../componentes/estados";
import { montarEditorNota, type ResultadoSalvarNota } from "../../componentes/editor-nota";
import type { ObterNotasWikilink } from "../../componentes/autocomplete-wikilink";
import { montarLeitorNota } from "../../componentes/leitor-nota";
import { criarAcoesNota } from "../../componentes/acoes-nota";
import { criarRodapeNota } from "../../componentes/rodape-nota";
import type { ResultadoMarcarTarefa } from "../tarefas";

/**
 * Compatibilidade local caso uma nota de exemplo venha sem `versao`/`conteudo`.
 */
export interface NotaComVersao extends RespostaNotaCofre {
  readonly versao: string;
  readonly conteudo: string;
}

export interface RascunhoNota { readonly conteudo: string; readonly versao: string; }

export interface OpcoesTelaNota {
  readonly aoArquivarNota?: (caminho: string, versao: string) => Promise<{ titulo: string }>;
  readonly aoNotaArquivada?: () => void | Promise<void>;
  /** Ativa ou desativa um projeto ou uma área (`POST /api/v1/cofre/nota/status`). */
  readonly aoDefinirEstado?: (
    caminho: string,
    versao: string,
    status: "ativo" | "inativo",
  ) => Promise<{ readonly recibo: string | null }>;
  /** A árvore da lateral e o "a fazer" precisam reler o cofre depois de ativar ou desativar. */
  readonly aoEstadoMudou?: () => void | Promise<void>;
  readonly obterConversaAtual?: () => Promise<DestinoNotaChat | undefined>;
  readonly injetarNota?: (caminho: string, modo: ModoInjecao, sessao: string | null) => Promise<string>;
  readonly aoAbrirNotaChat?: (id: string, titulo: string, modo: ModoInjecao) => void;
  readonly obterIndice?: () => IndiceNotasCofre | undefined;
  readonly obterNotasWikilink?: ObterNotasWikilink;
  /** Salva a nota editada (`PUT /api/v1/cofre/nota`). Sem ele, o botão "Editar" não aparece. */
  readonly aoSalvarNota?: (
    caminho: string,
    conteudo: string,
    versao: string,
  ) => Promise<ResultadoSalvarNota>;
  /** Cada mudança do rascunho (guardado em memória para o 401 não perder o texto). */
  readonly aoMudarRascunho?: (caminho: string, conteudo: string, versao: string) => void;
  /** Devolve o rascunho em memória quando a pessoa volta após um 401. */
  readonly obterRascunho?: (caminho: string) => RascunhoNota | undefined;
  /** Limpa o rascunho em memória após salvar, cancelar ou ver a versão nova. */
  readonly aoLimparRascunho?: (caminho: string) => void;
  /**
   * Marca uma tarefa que está dentro da nota (`linha` já convertida para o arquivo completo).
   * Sem ele, as checkboxes da nota ficam desabilitadas.
   */
  readonly aoMarcarTarefa?: (
    caminho: string,
    texto: string,
    linhaArquivo: number,
    versao: string,
    concluida: boolean,
  ) => Promise<ResultadoMarcarTarefa> | void;
  /** Desfaz a marcação de tarefa feita dentro da nota. */
  readonly aoDesfazerTarefa?: (recibo: string) => Promise<{ readonly ok: boolean }>;
  /** Recipiente para o aviso discreto com "Desfazer" persistir após recarregar a nota. */
  readonly slotAviso?: HTMLElement;
}

/** Extrai e decodifica o caminho da nota a partir de uma rota `#/nota/<caminho>`. */
export function extrairCaminhoNotaDaRota(caminhoRota: string): string {
  const prefixo = "/nota/";
  if (!caminhoRota.startsWith(prefixo)) {
    return "";
  }
  const bruto = caminhoRota.slice(prefixo.length);
  try {
    return bruto.split("/").map((seg) => decodeURIComponent(seg)).join("/");
  } catch {
    return "";
  }
}

/**
 * Separa o título do corpo: o `# Título` do começo da nota vira o cabeçalho da leitura e sai do
 * corpo, para o título não aparecer duas vezes. Sem `#` no começo, o título vem do nome do arquivo.
 */
export function separarTituloECorpo(nota: RespostaNotaCofre): { titulo: string; corpo: string } {
  const linhas = nota.corpo.replace(/\r\n?/g, "\n").split("\n");
  let indice = 0;
  while (indice < linhas.length && (linhas[indice] ?? "").trim() === "") {
    indice += 1;
  }
  const primeira = linhas[indice] ?? "";
  const cabecalho = /^#\s+(.+)$/.exec(primeira);

  if (cabecalho && cabecalho[1]) {
    const semTitulo = [...linhas.slice(0, indice), ...linhas.slice(indice + 1)].join("\n");
    return { titulo: cabecalho[1].trim(), corpo: semTitulo.replace(/^\n+/, "") };
  }

  const nome = nota.caminho.split("/").pop() ?? nota.caminho;
  return { titulo: nome.replace(/\.md$/i, ""), corpo: nota.corpo };
}

function renderizarErroNota(
  raiz: HTMLElement,
  caminhoNota: string,
  tituloTexto: string,
  mensagem: string,
  contexto: ContextoTela,
): void {
  const artigo = document.createElement("article");
  artigo.className = "karu-artigo";

  const cartao = criarCartaoErro({
    titulo: tituloTexto,
    texto: mensagem,
    detalhe: caminhoNota === "" ? undefined : caminhoNota,
    aoVoltar: () => {
      contexto.navegar("/inicio");
    },
  });
  cartao.dataset["tela"] = "nota-erro";

  artigo.append(cartao);
  raiz.replaceChildren(artigo);
}

function criarCabecalhoNota(titulo: string): HTMLElement {
  const header = document.createElement("header");
  header.className = "karu-nota-cabecalho";
  const h1 = document.createElement("h1");
  h1.className = "karu-nota-titulo";
  h1.textContent = titulo;
  header.append(h1);
  return header;
}

/** Cria o montador da tela de leitura de nota (`#/nota/<caminho>`). */
const STATUS_FORA_DO_A_FAZER: ReadonlySet<string> = new Set(["inativo", "pausado", "concluido", "arquivado"]);

/** Minúsculas e sem acento, como o servidor compara o `status`. */
function normalizarStatus(valor: string): string {
  return valor.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
}

/** `<ambiente>/projetos/...md` ou `<ambiente>/areas/...md`. */
function ehProjetoOuArea(caminho: string): boolean {
  return /^[^/]+\/(projetos|areas)\/.+\.md$/.test(caminho);
}

export function criarMontadorTelaNota(opcoes: OpcoesTelaNota = {}): MontadorTela {
  return (raiz, contexto) => {
    const caminhoDaRota = extrairCaminhoNotaDaRota(contexto.caminho);
    const indiceInicial = opcoes.obterIndice?.();
    const caminhoNota = indiceInicial?.caminhoReal(caminhoDaRota) ?? caminhoDaRota;
    // Um escape que sobrou após a decodificação indica rota dupla ou mal codificada.
    // Sem uma correspondência na árvore, não envie esse identificador à API.
    const rotaCodificadaSemNota = /%[0-9a-f]{2}/i.test(caminhoNota)
      && indiceInicial?.caminhoReal(caminhoDaRota) === undefined;
    if (caminhoNota === "" || rotaCodificadaSemNota) {
      renderizarErroNota(raiz, "", VOZ.erro.notaNaoEncontrada.titulo, VOZ.erro.notaNaoEncontrada.descricao, contexto);
      return;
    }

    let cancelado = false;
    let geracaoLeitura = 0;
    const limpezasAvisos = new Set<() => void>();
    const avisar = (opcoesAviso: OpcoesAvisoAcao): void => {
      if (cancelado) return;
      limpezasAvisos.add(mostrarAvisoAcao(opcoes.slotAviso ?? raiz, { ...opcoesAviso, aparencia: "toast" }));
    };
    let leitor: ReturnType<typeof montarLeitorNota> | undefined;
    let limparModal: (() => void) | undefined;
    let limpezaEditor: (() => void) | undefined;

    const limparEditor = (): void => {
      limpezaEditor?.();
      limpezaEditor = undefined;
    };

    const arquivarNota = (nota: RespostaNotaCofre, versao: string, viva: () => boolean): void => {
      leitor?.parar();
      const nome = (nota.caminho.split("/").pop() ?? "").replace(/\.md$/, "");
      const pessoa = contexto.estado.obter().pessoa?.nome ?? VOZ.arquivoPessoa;
      const tipo = tipoParaArquivar(nota.caminho);
      const ambiente = nota.caminho.split("/")[0] ?? "";
      if (!window.confirm(VOZ.notaArquivarConfirmar(nome, pessoa, tipo, ambiente))) return;
      avisar({ texto: VOZ.notaArquivando(nome), tipo: "info" });
      void opcoes.aoArquivarNota?.(nota.caminho, versao).then(async resultado => {
        if (!viva()) return;
        mostrarAvisoAcao(opcoes.slotAviso ?? raiz, { texto: VOZ.notaArquivada(resultado.titulo, tipo), tipo: "sucesso", aparencia: "toast" });
        opcoes.aoLimparRascunho?.(nota.caminho);
        await opcoes.aoNotaArquivada?.();
        if (viva()) contexto.navegar("/inicio");
      }).catch((erro: unknown) => {
        if (!viva()) return;
        const dados = erro instanceof ErroClienteHttp ? erro.dados : undefined;
        const detalhe = typeof dados === "object" && dados !== null && "detail" in dados && typeof dados.detail === "string"
          ? dados.detail : erro instanceof Error ? erro.message : VOZ.notaArquivarFalha;
        avisar({ texto: VOZ.notaArquivarErro(detalhe), tipo: "erro" });
      });
    };

    const abrirEditor = (nota: NotaComVersao, rascunho?: RascunhoNota): void => {
      geracaoLeitura++;
      leitor?.parar();
      limparEditor();
      const artigo = document.createElement("article");
      artigo.className = "karu-artigo karu-artigo--edicao";
      raiz.replaceChildren(artigo);
      const conteudoEditor = rascunho?.conteudo ?? nota.conteudo;
      const versaoEditor = rascunho?.versao ?? nota.versao;
      opcoes.aoMudarRascunho?.(nota.caminho, conteudoEditor, versaoEditor);
      limpezaEditor = montarEditorNota(artigo, {
        obterNotasWikilink: opcoes.obterNotasWikilink,
        aoArquivar: opcoes.aoArquivarNota
          ? versao => arquivarNota(nota, versao, () => !cancelado && raiz.contains(artigo)) : undefined,
        conteudo: conteudoEditor,
        conteudoOriginal: nota.conteudo,
        versao: versaoEditor,
        titulo: separarTituloECorpo(nota).titulo,
        caminho: nota.caminho,
        conflitoInicial: versaoEditor !== nota.versao
          ? { conteudoAtual: nota.conteudo, versaoAtual: nota.versao } : undefined,
        aoSalvar: async (conteudo, versao) => {
          const salvar = opcoes.aoSalvarNota;
          if (!salvar) {
            return { ok: false, falha: "generica" };
          }
          const resultado = await salvar(nota.caminho, conteudo, versao);
          if (resultado.ok && !cancelado) {
            opcoes.aoLimparRascunho?.(nota.caminho);
            if (!resultado.versao) carregar();
          }
          return resultado;
        },
        aoCancelar: () => {
          opcoes.aoLimparRascunho?.(nota.caminho);
          carregar();
        },
        aoMudarRascunho: (conteudo, versao) => {
          opcoes.aoMudarRascunho?.(nota.caminho, conteudo, versao);
        },
        aoVerVersaoNova: () => {
          opcoes.aoLimparRascunho?.(nota.caminho);
          carregar();
        },
      });
    };

    const renderizar = (nota: RespostaNotaCofre): void => {
      const temVersao = typeof nota.versao === "string" && typeof nota.conteudo === "string";
      const podeEscrever = temVersao && !nota.caminho.startsWith("fontes/");
      const rascunho = opcoes.obterRascunho?.(nota.caminho);
      if (rascunho !== undefined && podeEscrever && opcoes.aoSalvarNota) {
        abrirEditor(nota as NotaComVersao, rascunho);
        return;
      }

      const { titulo, corpo: corpoSemTitulo } = separarTituloECorpo(nota);

      const notaEl = document.createElement("article");
      notaEl.className = "karu-artigo";
      notaEl.dataset["tela"] = "nota";
      notaEl.dataset["caminho"] = nota.caminho;

      const editar =
        opcoes.aoSalvarNota && podeEscrever ? () => abrirEditor(nota as NotaComVersao) : undefined;
      const cabecalho = criarCabecalhoNota(titulo);
      const corpo = document.createElement("div");
      corpo.className = "karu-nota-corpo";

      const indice = opcoes.obterIndice?.();
      const marcar = opcoes.aoMarcarTarefa;
      let marcando = false;
      const viva = (): boolean => !cancelado && raiz.contains(notaEl);
      const frag = renderizarMarkdownParaDom(corpoSemTitulo, {
        resolverWikilink: indice ? (alvo) => indice.resolverWikilink(alvo) : undefined,
        aoNavegarNota: (destino) => {
          contexto.navegar(`/nota/${codificarCaminhoRotaNota(destino)}`);
        },
        aoMarcarTarefa:
          marcar && podeEscrever
            ? async ({ texto, linha, concluida }) => {
                if (marcando || !viva()) return false;
                marcando = true;
                const controles = Array.from(notaEl.querySelectorAll<HTMLInputElement | HTMLButtonElement>(
                  ".karu-item-tarefa-caixa, .karu-nota-acao",
                ));
                for (const controle of controles) controle.disabled = true;
                const estadoAlvo = concluida ?? false;
                try {
                  const linhaArquivo = calcularLinhaArquivo(nota.conteudo as string, corpoSemTitulo, linha);
                  const res = await marcar(nota.caminho, textoTarefaDaNota(texto), linhaArquivo, nota.versao as string, estadoAlvo);
                  if (!viva()) return false;
                  if (!res?.ok) {
                    avisar({ texto: res ? VOZ.erroEscrita[res.falha].titulo : VOZ.tarefaErroNota, tipo: "erro" });
                    return false;
                  }
                  // O servidor pode acrescentar a data de conclusão e mudar metadados.
                  // Recarrega os bytes e a versão sem substituir a leitura por um esqueleto.
                  await carregar(true);
                  if (cancelado) return false;
                  avisar({
                    texto: estadoAlvo ? VOZ.tarefaConcluidaNota : VOZ.tarefaReabertaNota,
                    tipo: "sucesso",
                    acao: res.recibo !== "" && opcoes.aoDesfazerTarefa ? VOZ.marcarDesfazer : undefined,
                    aoAcao: res.recibo !== "" && opcoes.aoDesfazerTarefa ? () => {
                      const geracaoUndo = geracaoLeitura;
                      void opcoes.aoDesfazerTarefa?.(res.recibo).then(desfez => {
                        if (cancelado || geracaoUndo !== geracaoLeitura) return;
                        if (desfez?.ok) { avisar({ texto: VOZ.marcarDesfeito, tipo: "sucesso" }); void carregar(true); }
                        else avisar({ texto: VOZ.tarefaErroNota, tipo: "erro" });
                      }).catch(() => { if (!cancelado) avisar({ texto: VOZ.tarefaErroConexao, tipo: "erro" }); });
                    } : undefined,
                  });
                  return true;
                } catch {
                  if (viva()) avisar({ texto: VOZ.tarefaErroConexao, tipo: "erro" });
                  return false;
                } finally {
                  marcando = false;
                  if (viva()) for (const controle of controles) controle.disabled = false;
                }
              }
            : undefined,
      });
      corpo.append(frag);

      const injetarNota = opcoes.injetarNota;
      const conversar = injetarNota ? () => {
        void (opcoes.obterConversaAtual?.() ?? Promise.resolve(undefined)).then(atual => {
          if (!viva()) return;
          limparModal?.();
          limparModal = montarNotaChat({ titulo, atual,
            injetar: (modo, sessao) => injetarNota(nota.caminho, modo, sessao),
            aoAbrir: (id, nome, modo) => opcoes.aoAbrirNotaChat?.(id, nome, modo),
            aoErro: texto => avisar({ texto, tipo: "erro" }),
          });
        });
      } : undefined;
      const arquivar = opcoes.aoArquivarNota && podeEscrever
        ? () => arquivarNota(nota, nota.versao as string, viva) : undefined;
      const estadoAtual = normalizarStatus(nota.frontmatter.status ?? "");
      const alterarEstado = (estavaInativo: boolean): void => {
        const nome = (nota.caminho.split("/").pop() ?? "").replace(/\.md$/, "");
        const alvo = estavaInativo ? "ativo" : "inativo";
        avisar({ texto: estavaInativo ? VOZ.notaReativando(nome) : VOZ.notaDesativando(nome), tipo: "info" });
        void opcoes.aoDefinirEstado?.(nota.caminho, nota.versao as string, alvo).then(async res => {
          if (cancelado) return;
          await opcoes.aoEstadoMudou?.();
          await carregar(true);
          if (cancelado) return;
          const recibo = res.recibo ?? "";
          const podeDesfazer = recibo !== "" && opcoes.aoDesfazerTarefa !== undefined;
          avisar({
            texto: estavaInativo ? VOZ.notaReativada(nome) : VOZ.notaDesativada(nome),
            tipo: "sucesso",
            acao: podeDesfazer ? VOZ.marcarDesfazer : undefined,
            aoAcao: podeDesfazer ? () => {
              void opcoes.aoDesfazerTarefa?.(recibo).then(async desfez => {
                if (cancelado) return;
                if (!desfez?.ok) { avisar({ texto: VOZ.notaEstadoFalha, tipo: "erro" }); return; }
                await opcoes.aoEstadoMudou?.();
                await carregar(true);
                if (!cancelado) avisar({ texto: VOZ.marcarDesfeito, tipo: "sucesso" });
              }).catch(() => { if (!cancelado) avisar({ texto: VOZ.notaEstadoFalha, tipo: "erro" }); });
            } : undefined,
          });
        }).catch((erro: unknown) => {
          if (cancelado) return;
          const dados = erro instanceof ErroClienteHttp ? erro.dados : undefined;
          const detalhe = typeof dados === "object" && dados !== null && "detail" in dados && typeof dados.detail === "string"
            ? dados.detail : erro instanceof Error ? erro.message : VOZ.notaEstadoFalha;
          avisar({ texto: VOZ.notaEstadoErro(detalhe), tipo: "erro" });
        });
      };
      // Só projeto e área têm estado; um arquivado já saiu de `projetos/` e não volta por aqui.
      const estado = opcoes.aoDefinirEstado && podeEscrever && ehProjetoOuArea(nota.caminho)
        && estadoAtual !== "arquivado"
        ? { inativo: STATUS_FORA_DO_A_FAZER.has(estadoAtual), aoAlternar: () => alterarEstado(STATUS_FORA_DO_A_FAZER.has(estadoAtual)) }
        : undefined;
      const acoes = criarAcoesNota(editar, arquivar, conversar, estado, tipoParaArquivar(nota.caminho));
      notaEl.append(acoes.barra);
      notaEl.append(cabecalho, corpo, criarRodapeNota(nota));
      leitor?.destruir();
      raiz.replaceChildren(notaEl);
      leitor = montarLeitorNota(notaEl, titulo, acoes.audio, (texto, tipo, duracaoMs) => {
        avisar({ texto, tipo, duracaoMs });
      });
    };

    async function carregar(preservarLeitura = false): Promise<void> {
      const geracao = ++geracaoLeitura;
      limparEditor();
      if (!preservarLeitura) {
        const artigo = document.createElement("article");
        artigo.className = "karu-artigo";
        const carregando = criarBlocoCarregando(VOZ.carregandoNota, { esqueleto: true });
        carregando.dataset["tela"] = "nota-carregando";
        artigo.append(carregando);
        raiz.replaceChildren(artigo);
      }

      const url = `${ROTA_API_NOTA}?caminho=${encodeURIComponent(caminhoNota)}`;
      await contexto.http
        .obter<RespostaNotaCofre>(url)
        .then((resp) => {
          if (cancelado || geracao !== geracaoLeitura) return;
          if (!ehRespostaNotaCofre(resp.dados)) {
            throw new ErroClienteHttp("formato_invalido", "Resposta fora do formato esperado.");
          }
          renderizar(resp.dados as NotaComVersao);
        })
        .catch((erro: unknown) => {
          if (cancelado || geracao !== geracaoLeitura) return;
          const amigavel = mensagemAmigavelErroHttp(erro, "nota");
          renderizarErroNota(raiz, caminhoNota, amigavel.titulo, amigavel.descricao, contexto);
        });
    }

    carregar();

    return () => {
      cancelado = true;
      leitor?.destruir();
      limparModal?.();
      limparEditor();
      for (const limpar of limpezasAvisos) limpar();
      limpezasAvisos.clear();
    };
  };
}
