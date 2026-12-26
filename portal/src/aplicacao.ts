import {
  criarAbasApoioPadrao,
  criarHistoricoDocumentosRecentes,
  type DestinoTarefa,
} from "./componentes/abas-apoio";
import { montarDialogoAlteracoes } from "./componentes/alteracoes";
import { mostrarAvisoAcao } from "./componentes/aviso-acao";
import { montarAvisoConvite, type AvisoConviteApi } from "./componentes/aviso-convite";
import { montarBarraControle } from "./componentes/barra-controle";
import { montarHistoricoConversas } from "./componentes/historico-conversas";
import { montarBarraKaru } from "./componentes/barra-karu";
import { montarLateralResponsiva } from "./componentes/lateral-responsiva";
import { montarBarraLateral } from "./componentes/barra-lateral";
import { montarDialogoConvite, type PessoaConvidavel } from "./componentes/convite";
import { criarCartaoErro } from "./componentes/estados";
import { montarDialogoNovaNota } from "./componentes/nova-nota";
import { montarPainelApoio } from "./componentes/painel-apoio";
import { montarDialogoTelegram } from "./componentes/telegram";
import {
  ROTA_API_INBOX_ITENS,
  ROTA_API_NOTA_STATUS,
  ROTA_API_TAREFAS_DESTINOS,
  ehRespostaArvoreCofre,
  ROTA_API_ARVORE,
  type PessoaLogadaApi,
  type RespostaArvoreCofre,
} from "./nucleo/api";
import {
  criarClienteHttpReal,
  ErroClienteHttp,
  mensagemAmigavelErroHttp,
  type ClienteHttp,
} from "./nucleo/cliente-http";
import {
  injetarNotaApi,
  arquivarConversaApi,
  aprovarPropostaApi,
  carregarConversaApi,
  criarConversaApi,
  desfazerComandoConversaApi,
  enviarMensagemSse,
  listarConversasApi,
  listarPropostasApi,
  recusarPropostaApi,
  renomearConversaApi,
  restaurarConversaApi,
} from "./nucleo/conversa";
import { adicionarTarefaRapida } from "./nucleo/tarefa-rapida";
import { criarEstado, type Tema } from "./nucleo/estado";
import {
  criarNotaEscrita,
  desfazerEscrita,
  listarRecibosEscrita,
  mapearFalhaEscrita,
  marcarTarefaEscrita,
  salvarNotaEscrita,
} from "./nucleo/escrita";
import { GRAFO_EXEMPLO } from "./dados/grafo-exemplo";
import { carregarGrafoApi, criarCacheGrafo } from "./nucleo/grafo";
import { criarIndiceNotasCofre, type IndiceNotasCofre } from "./nucleo/indice-cofre";
import { codificarCaminhoRotaNota } from "./nucleo/markdown";
import { criarRoteadorHash, normalizarCaminhoHash } from "./nucleo/roteador";
import {
  caminhoBuscaComConsulta,
  executarBusca,
  extrairConsultaBuscaDaRota,
} from "./nucleo/busca";
import {
  criarHttpComSessao,
  entrarSessao,
  gerarConviteSessao,
  marcarAvisoConviteVisto,
  obterSessao,
  primeiroAcessoSessao,
  sairSessao,
} from "./nucleo/sessao";
import {
  caminhoComFiltroAmbiente,
  carregarPainelTarefas,
  extrairAmbienteDaRota,
  extrairModoTarefas,
} from "./nucleo/tarefas";
import { criarMontadorTelaConversa } from "./telas/conversa";
import { criarMontadorTelaInbox } from "./telas/inbox";
import {
  conferirVinculoTelegram,
  desvincularTelegram,
  gerarCodigoTelegram,
} from "./nucleo/telegram";
import { montarTelaEntrar } from "./telas/entrar";
import { montarTelaEsqueciSenha } from "./telas/esqueci-senha";
import { criarMontadorTelaMapa } from "./telas/mapa";
import { criarMontadorTelaVinculos } from "./telas/vinculos";
import { montarTelaInicio } from "./telas/inicio";
import { montarTelaNaoEncontrada } from "./telas/nao-encontrada";
import { criarMontadorTelaNota, extrairCaminhoNotaDaRota } from "./telas/nota";
import { montarTelaPrimeiroAcesso } from "./telas/primeiro-acesso";
import { montarTelaFontes } from "./telas/fontes";
import { montarTelaOriginais } from "./telas/originais";
import { montarTelaSobre } from "./telas/sobre";
import { criarMontadorTelaTarefas } from "./telas/tarefas";
import { VOZ } from "./voz";

export interface OpcoesPortal {
  readonly http?: ClienteHttp;
  readonly janela?: Window;
  readonly documento?: Document;
}

const CHAVE_TEMA = "karu-tema";

function lerTemaSalvo(janela: Window): Tema | undefined {
  try {
    const salvo = janela.localStorage.getItem(CHAVE_TEMA);
    return salvo === "light" || salvo === "dark" ? salvo : undefined;
  } catch {
    return undefined;
  }
}

/**
 * Inicializa o fluxo completo do Portal: verifica sessão, exibe entrada/primeiro acesso quando
 * necessário, guarda a rota pedida em caso de 401 e monta o workspace autenticado.
 */
export function iniciarPortal(app: HTMLElement, opcoes: OpcoesPortal = {}): () => void {
  const janela = opcoes.janela ?? window;
  const documento = opcoes.documento ?? document;
  const httpBase = opcoes.http ?? criarClienteHttpReal();

  const temaSalvo = lerTemaSalvo(janela);
  const estado = criarEstado(temaSalvo ? { tema: temaSalvo } : {});
  documento.documentElement.setAttribute("data-theme", estado.obter().tema);

  let ultimoTema: Tema = estado.obter().tema;
  const cancelarTema = estado.assinar((est) => {
    if (est.tema === ultimoTema) return;
    ultimoTema = est.tema;
    documento.documentElement.setAttribute("data-theme", est.tema);
    try {
      janela.localStorage.setItem(CHAVE_TEMA, est.tema);
    } catch {
      // sem localStorage (modo privado), o tema volta ao padrão na próxima visita
    }
  });

  app.className = "karu-app";

  let rotaPendente: string | undefined;
  let rascunhoPendente: { caminho: string; conteudo: string; versao: string } | undefined;
  let notaChatPendente: { id: string; titulo: string; modo: "completo" | "compact_generoso" } | undefined;
  let conversaAtivaId: string | null = null;
  let rascunhoConversa = "";
  let mensagemPendenteConversa: string | undefined;
  let limpezaAtual: (() => void) | undefined;
  let aoFalharSairAtual: (() => void) | undefined;
  let emTelaAcesso = false;
  let destruido = false;

  const limparTelaAtual = (): void => {
    aoFalharSairAtual = undefined;
    if (limpezaAtual) {
      limpezaAtual();
      limpezaAtual = undefined;
    }
  };

  const mostrarPrimeiroAcesso = (): void => {
    if (destruido) return;
    limparTelaAtual();
    emTelaAcesso = true;
    limpezaAtual = montarTelaPrimeiroAcesso(app, {
      aoEnviar: async (dados) => {
        const res = await primeiroAcessoSessao(httpBase, dados);
        if (res.ok) {
          entrarNoWorkspace(res.pessoa);
          return undefined;
        }
        return res.falha;
      },
      aoVoltarParaEntrar: () => {
        mostrarEntrar(false);
      },
    });
  };

  const mostrarEsqueciSenha = (sessaoExpirada: boolean): void => {
    if (destruido) return;
    limparTelaAtual();
    emTelaAcesso = true;
    limpezaAtual = montarTelaEsqueciSenha(app, {
      aoVoltar: () => {
        mostrarEntrar(sessaoExpirada);
      },
    });
  };

  const mostrarEntrar = (sessaoExpirada: boolean): void => {
    if (destruido) return;
    limparTelaAtual();
    emTelaAcesso = true;
    limpezaAtual = montarTelaEntrar(app, {
      sessaoExpirada,
      aoEnviar: async (dados) => {
        const res = await entrarSessao(httpBase, dados);
        if (res.ok) {
          entrarNoWorkspace(res.pessoa);
          return undefined;
        }
        return res.falha;
      },
      aoAbrirPrimeiroAcesso: () => {
        mostrarPrimeiroAcesso();
      },
      aoAbrirEsqueciSenha: () => {
        mostrarEsqueciSenha(sessaoExpirada);
      },
    });
  };

  const aoSessaoExpirada = (): void => {
    if (destruido || emTelaAcesso) return;
    rotaPendente = normalizarCaminhoHash(janela.location.hash, "/inicio");
    estado.atualizar({ pessoa: null });
    mostrarEntrar(true);
  };

  const aoSair = (): void => {
    void sairSessao(httpBase).then((res) => {
      if (destruido) return;
      if (res.ok) {
        rotaPendente = undefined;
        rascunhoPendente = undefined;
        conversaAtivaId = null;
        notaChatPendente = undefined;
        rascunhoConversa = "";
        mensagemPendenteConversa = undefined;
        estado.atualizar({ pessoa: null });
        mostrarEntrar(false);
        return;
      }
      aoFalharSairAtual?.();
    });
  };

  const entrarNoWorkspace = (pessoa: PessoaLogadaApi): void => {
    if (destruido) return;
    limparTelaAtual();
    emTelaAcesso = false;
    estado.atualizar({ pessoa });
    const chaveConversaAtiva = `karu:conversa-ativa:${pessoa.id}`;

    const destino = rotaPendente ?? normalizarCaminhoHash(janela.location.hash, "/inicio");
    rotaPendente = undefined;
    const hashDestino = `#${destino}`;
    if (janela.location.hash !== hashDestino) {
      janela.location.hash = hashDestino;
    }

    const layout = documento.createElement("div");
    layout.className = "karu-layout";

    const barraLateral = documento.createElement("aside");
    barraLateral.className = "karu-barra-lateral";
    barraLateral.setAttribute("aria-label", VOZ.arvoreRotulo);

    const principal = documento.createElement("main");
    principal.className = "karu-principal";

    const topo = documento.createElement("div");
    const slotAviso = documento.createElement("div");
    const leitura = documento.createElement("div");
    leitura.className = "karu-leitura";
    const rodape = documento.createElement("div");
    const slotApoio = documento.createElement("div");

    principal.append(topo, slotAviso, leitura, slotApoio, rodape);
    layout.append(barraLateral, principal);
    app.replaceChildren(layout);

    const httpProtegido = criarHttpComSessao(httpBase, aoSessaoExpirada, texto => {
      mostrarAvisoAcao(slotAviso, { texto, aparencia: "toast", tipo: "info", duracaoMs: 5000 });
    });
    let ultimaRotaLeitura = destino.startsWith("/conversa") ? "/tarefas" : destino;
    let indiceAtual: IndiceNotasCofre | undefined;
    let carregamentoCofre: Promise<void> | undefined;
    const obterNotasWikilink = async () => {
      if (!indiceAtual) await (carregamentoCofre ?? carregarCofre());
      return indiceAtual?.listarNotas() ?? [];
    };
    let pessoasConvidaveis: PessoaConvidavel[] = [];
    let limpezaDialogoConvite: (() => void) | undefined;
    let limpezaDialogoNovaNota: (() => void) | undefined;
    let limpezaDialogoAlteracoes: (() => void) | undefined;
    let limpezaAvisoConvite: (() => void) | undefined;
    let limpezaDialogoTelegram: (() => void) | undefined;
    let atualizarMapaAberto: (() => void) | undefined;
    const cacheGrafo = criarCacheGrafo({
      buscar: (opcoesGrafo) => carregarGrafoApi(httpProtegido, opcoesGrafo),
      exemplo: GRAFO_EXEMPLO,
    });

    const desfazerEAtualizar = async (recibo: string) => {
      const res = await desfazerEscrita(httpProtegido, recibo);
      if (res.ok && !destruido && !emTelaAcesso) {
        cacheGrafo.invalidar();
        carregarCofre();
        roteador.renderizarAtual();
      }
      return res;
    };

    const atualizarContagemInbox = (): void => {
      void httpProtegido.obter<{ total: number }>(ROTA_API_INBOX_ITENS).then((res) => {
        if (!destruido && !emTelaAcesso) controleLateral.mostrarTotalInbox(res.dados.total);
      }).catch(() => undefined);
    };

    let aoRenomearConversa: ((id: string, titulo: string) => void) | undefined;
    const renomearConversa = (id: string, titulo: string) => renomearConversaApi(httpProtegido, id, titulo);
    const roteador = criarRoteadorHash({
      alvo: leitura,
      estado,
      http: httpProtegido,
      janela,
      documento,
      rotaPadrao: "/inicio",
      rotas: [
        { caminho: "/inicio", titulo: VOZ.trilhaRaiz, montar: montarTelaInicio },
        {
          caminho: "/originais",
          titulo: VOZ.originaisTitulo,
          aceitaSubrotas: true,
          montar: montarTelaOriginais(),
        },
        { caminho: "/fontes", titulo: VOZ.fontesTitulo, montar: montarTelaFontes },
        { caminho: "/sobre-o-karu", titulo: VOZ.sobreTitulo, montar: montarTelaSobre },
        { caminho: "/busca", titulo: VOZ.buscaRotulo, montar: montarTelaInicio },
        {
          caminho: "/inbox",
          titulo: VOZ.inboxTitulo,
          montar: criarMontadorTelaInbox({
            aoAprovar: async (id) => {
              const res = await aprovarPropostaApi(httpProtegido, id);
              if (res.ok) { cacheGrafo.invalidar(); carregarCofre(); }
              return res;
            },
            aoRecusar: (id) => recusarPropostaApi(httpProtegido, id),
            aoDesfazer: async (recibo) => {
              const res = await desfazerEscrita(httpProtegido, recibo);
              if (res.ok) { cacheGrafo.invalidar(); carregarCofre(); }
              return res;
            },
            aoAtualizarContagem: atualizarContagemInbox,
          }),
        },
        {
          caminho: "/nota",
          titulo: "Nota",
          aceitaSubrotas: true,
          montar: criarMontadorTelaNota({
            aoArquivarNota: async (caminho, versao) => {
              const resposta = await httpProtegido.enviar<{ sucesso: boolean; titulo: string }>(
                "/api/v1/cofre/nota/arquivar", { caminho, versao },
              );
              if (!resposta.dados.sucesso || typeof resposta.dados.titulo !== "string") throw new Error(VOZ.notaArquivarFalha);
              return resposta.dados;
            },
            obterConversaAtual: async () => {
              const lista = await listarConversasApi(httpProtegido);
              let salva: string | null = null;
              try {
                salva = janela.localStorage.getItem(chaveConversaAtiva);
              } catch {
                // O Portal também funciona sem acesso ao armazenamento local.
              }
              const id = conversaAtivaId ?? salva;
              if (!lista.ok) return id ? { id, titulo: null } : undefined;
              return lista.conversas.find(conversa => conversa.id === id) ?? lista.conversas[0];
            },
            injetarNota: (caminho, modo, sessao) => injetarNotaApi(httpProtegido, caminho, modo, sessao),
            aoAbrirNotaChat: (id, titulo, modo) => {
              notaChatPendente = { id, titulo, modo };
              selecionarConversa(id);
              controleHistorico.atualizar();
            },
            aoNotaArquivada: () => {
              cacheGrafo.invalidar();
              return carregarCofre(false);
            },
            aoDefinirEstado: async (caminho, versao, status) => {
              const resposta = await httpProtegido.enviar<{ recibo: string | null }>(
                ROTA_API_NOTA_STATUS, { caminho, versao, status },
              );
              return { recibo: resposta.dados.recibo ?? null };
            },
            aoEstadoMudou: () => {
              cacheGrafo.invalidar();
              return carregarCofre(false);
            },
            obterIndice: () => indiceAtual,
            obterNotasWikilink,
            aoSalvarNota: async (caminho, conteudo, versao) => {
              const res = await salvarNotaEscrita(httpProtegido, caminho, conteudo, versao);
              if (res.ok && !destruido && !emTelaAcesso) {
                cacheGrafo.invalidar();
                carregarCofre();
              }
              return res;
            },
            aoMudarRascunho: (caminho, conteudo, versao) => {
              rascunhoPendente = { caminho, conteudo, versao };
            },
            obterRascunho: (caminho) =>
              rascunhoPendente?.caminho === caminho ? rascunhoPendente : undefined,
            aoLimparRascunho: (caminho) => {
              if (rascunhoPendente?.caminho === caminho) {
                rascunhoPendente = undefined;
              }
            },
            aoMarcarTarefa: async (caminho, texto, linha, versao, concluida) => {
              const res = await marcarTarefaEscrita(httpProtegido, {
                caminho,
                texto,
                linha,
                versao,
                concluida,
              });
              if (res.ok) cacheGrafo.invalidar();
              return res;
            },
            aoDesfazerTarefa: desfazerEAtualizar,
            slotAviso,
          }),
        },
        {
          caminho: "/tarefas",
          titulo: VOZ.ferramentaTarefas,
          montar: criarMontadorTelaTarefas({
            obterDestinosTarefa: async () => {
              const { dados } = await httpProtegido.obter<{ destinos?: DestinoTarefa[] }>(
                ROTA_API_TAREFAS_DESTINOS,
              );
              return Array.isArray(dados?.destinos) ? dados.destinos : [];
            },
            aoAdicionarTarefa: async (pedido) => {
              const resultado = await adicionarTarefaRapida(httpProtegido, pedido);
              if (resultado.ok && layout.isConnected) cacheGrafo.invalidar();
              return resultado;
            },
            obterAmbiente: () => extrairAmbienteDaRota(estado.obter().rotaAtual),
            obterAmbientes: () => estado.obter().ambientes,
            obterAmbienteProprio: () => pessoa.ambiente,
            obterModo: () => extrairModoTarefas(estado.obter().rotaAtual),
            aoMudarModo: (modo, ambiente) => {
              const destino = caminhoComFiltroAmbiente(
                modo === "compras" ? extrairAmbienteDaRota(estado.obter().rotaAtual) : ambiente, modo);
              janela.history.replaceState(null, "", `#${destino}`);
              estado.atualizar({ rotaAtual: destino });
            },
            aoFiltrar: (ambiente) => roteador.navegar(caminhoComFiltroAmbiente(ambiente, extrairModoTarefas(estado.obter().rotaAtual))),
            carregarPainel: (ambiente) => carregarPainelTarefas(httpProtegido, ambiente),
            aoReceberPainel: (painel) => {
              if (!destruido && !emTelaAcesso) controleLateral.mostrarTotalTarefas(painel.total_pendentes);
            },
            aoAtualizar: () => {
              if (!destruido && !emTelaAcesso && estado.obter().rotaAtual.split("?")[0] === "/tarefas") roteador.renderizarAtual();
            },
            resolverWikilink: (alvo) =>
              indiceAtual ? indiceAtual.resolverWikilink(alvo) : { existe: false, caminho: alvo },
            aoMarcar: async (tarefa, concluida) => {
              const res = await marcarTarefaEscrita(httpProtegido, {
                caminho: tarefa.caminho,
                linha: tarefa.linha,
                texto: tarefa.texto,
                concluida,
                id: tarefa.id,
              });
              if (res.ok) cacheGrafo.invalidar();
              return res;
            },
            aoDesfazer: async (recibo) => {
              const res = await desfazerEscrita(httpProtegido, recibo);
              if (res.ok) cacheGrafo.invalidar();
              return res;
            },
          }),
        },
        {
          caminho: "/mapa",
          titulo: VOZ.ferramentaMapa,
          montar: criarMontadorTelaMapa({
            obterAmbientes: () => estado.obter().ambientes,
            carregarGrafo: (ambiente, opcoesGrafo) => cacheGrafo.obter(ambiente, opcoesGrafo),
            registrarAtualizacao: (aoAtualizar) => {
              atualizarMapaAberto = aoAtualizar;
              return () => {
                if (atualizarMapaAberto === aoAtualizar) {
                  atualizarMapaAberto = undefined;
                }
              };
            },
          }),
        },
        { caminho: "/vinculos", titulo: VOZ.vinculosTitulo, montar: criarMontadorTelaVinculos(() => cacheGrafo.invalidar()) },
        {
          caminho: "/conversa",
          titulo: VOZ.conversasRotulo,
          montar: criarMontadorTelaConversa({
            historicoNaTela: false,
            aoAbrirHistorico: () => { lateralResponsiva.expandir(); controleHistorico.abrir(); },
            aoAtualizarHistorico: () => controleHistorico.atualizar(),
            aoFechar: () => roteador.navegar(ultimaRotaLeitura),
            listarConversas: (arquivadas, termo) => listarConversasApi(httpProtegido, arquivadas, termo),
            restaurarConversa: (id) => restaurarConversaApi(httpProtegido, id),
            renomearConversa,
            observarRenomeacao: (ouvinte) => {
              aoRenomearConversa = ouvinte;
              return () => { aoRenomearConversa = undefined; };
            },
            desfazerComando: (id, mensagem) => desfazerComandoConversaApi(httpProtegido, id, mensagem),
            carregarConversa: (id) => carregarConversaApi(httpProtegido, id),
            criarConversa: () => criarConversaApi(httpProtegido),
            arquivarConversa: (id) => arquivarConversaApi(httpProtegido, id),
            enviarMensagem: (id, texto, aoEvento, sinal) =>
              enviarMensagemSse(id, texto, aoEvento, sinal, {
                fetchImpl: httpBase.fetchImpl,
                aoNaoAutorizado: aoSessaoExpirada,
              }),
            obterConversaInicial: () => conversaAtivaId,
            obterNotaInjetada: () => notaChatPendente,
            aoConsumirNotaInjetada: () => {
              const injetada = notaChatPendente;
              notaChatPendente = undefined;
              if (injetada) {
                mostrarAvisoAcao(slotAviso, {
                  texto: injetada.modo === "completo" ? VOZ.notaChatSucessoIntegral : VOZ.notaChatSucessoCompact,
                  aparencia: "toast",
                  tipo: "sucesso",
                });
              }
            },
            aoMudarConversa: (id) => {
              conversaAtivaId = id;
              try {
                if (id) janela.localStorage.setItem(chaveConversaAtiva, id);
                else janela.localStorage.removeItem(chaveConversaAtiva);
              } catch {
                // A seleção fica disponível em memória.
              }
              controleHistorico.atualizarSelecao();
            },
            obterRascunhoInicial: () => rascunhoConversa,
            aoMudarRascunho: (texto) => {
              rascunhoConversa = texto;
            },
            obterMensagemInicial: () => mensagemPendenteConversa,
            aoConsumirMensagemInicial: () => {
              mensagemPendenteConversa = undefined;
            },
            aoMudarProposta: () => {
              if (!destruido && !emTelaAcesso) {
                cacheGrafo.invalidar();
                carregarCofre();
              }
            },
            aoAlternarApoio: () => alternarPainelApoio(),
            resolverWikilink: (alvo) =>
              indiceAtual ? indiceAtual.resolverWikilink(alvo) : { existe: false, caminho: alvo },
          }),
        },
      ],
      naoEncontrada: montarTelaNaoEncontrada,
    });

    const abrirNota = (caminho: string): void => {
      roteador.navegar(`/nota/${codificarCaminhoRotaNota(caminho)}`);
      lateralResponsiva.aposNavegar();
    };

    const lateralResponsiva = montarLateralResponsiva(layout, barraLateral, janela);
    const recolherLateral = (): void => lateralResponsiva.recolher();
    const expandirLateral = (): void => lateralResponsiva.expandir();

    const carregarCofre = (recarregarNota = true): Promise<void> => {
      atualizarContagemInbox();
      const carregamento = httpProtegido
        .obter<RespostaArvoreCofre>(ROTA_API_ARVORE)
        .then((resp) => {
          if (destruido || emTelaAcesso) return;
          if (!ehRespostaArvoreCofre(resp.dados)) {
            throw new ErroClienteHttp("formato_invalido", "Resposta fora do formato esperado.");
          }
          const arvore = resp.dados;
          indiceAtual = criarIndiceNotasCofre(arvore);
          const caminhoRotaNota = extrairCaminhoNotaDaRota(estado.obter().rotaAtual);
          if (recarregarNota && /%[0-9a-f]{2}/i.test(caminhoRotaNota)) {
            roteador.renderizarAtual();
          }
          const vistas = new Set<string>();
          const outras: PessoaConvidavel[] = [];
          for (const amb of arvore.ambientes) {
            if (amb.pessoa && amb.pessoa.id !== pessoa.id && !vistas.has(amb.pessoa.id)) {
              vistas.add(amb.pessoa.id);
              outras.push({ id: amb.pessoa.id, nome: amb.pessoa.nome });
            }
          }
          pessoasConvidaveis = outras;
          estado.atualizar({
            ambientes: arvore.ambientes.map((amb) => ({
              id: amb.nome,
              rotulo: amb.pessoa?.nome ?? amb.nome,
            })),
          });
          controleLateral.mostrarArvore(
            arvore,
            extrairCaminhoNotaDaRota(estado.obter().rotaAtual),
          );
          if ((estado.obter().rotaAtual.split("?")[0] ?? "") === "/tarefas") {
            roteador.renderizarAtual();
          }
        })
        .catch((erro: unknown) => {
          if (destruido || emTelaAcesso) return;
          if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") return;
          const amigavel = mensagemAmigavelErroHttp(erro, "arvore");
          controleLateral.mostrarErro(amigavel.titulo, amigavel.descricao);
        })
        .finally(() => {
          if (carregamentoCofre === carregamento) carregamentoCofre = undefined;
        });
      carregamentoCofre = carregamento;
      return carregamento;
    };

    const controleLateral = montarBarraLateral(barraLateral, {
      estado,
      aoSair,
      site: pessoa.site,
      aoSelecionarNota: abrirNota,
      aoNavegar: (caminho) => {
        roteador.navegar(caminho);
        lateralResponsiva.aposNavegar();
      },
      aoRecolher: recolherLateral,
      aoSincronizar: () => {
        carregarCofre();
        cacheGrafo.invalidar();
        if (atualizarMapaAberto) {
          atualizarMapaAberto();
        } else {
          void cacheGrafo.obter(undefined, { atualizar: true }).catch(() => undefined);
        }
      },
      aoCriarNota: () => {
        limpezaDialogoNovaNota?.();
        limpezaDialogoNovaNota = montarDialogoNovaNota(app, {
          ambientes: estado.obter().ambientes,
          aoCriar: async (dados) => {
            const res = await criarNotaEscrita(httpProtegido, dados);
            if (res.ok && !destruido && !emTelaAcesso) {
              cacheGrafo.invalidar();
              carregarCofre();
              abrirNota(res.caminho);
            }
            return res;
          },
          aoFechar: () => {
            limpezaDialogoNovaNota = undefined;
          },
        });
      },
      aoAbrirConversas: () => controleHistorico.alternar(),
      aoNovaConversa: () => { void controleHistorico.nova(); },
    });

    const selecionarConversa = (id: string | null): void => {
      conversaAtivaId = id;
      mensagemPendenteConversa = undefined;
      if (estado.obter().rotaAtual.split("?")[0] === "/conversa") roteador.renderizarAtual();
      else roteador.navegar("/conversa");
      lateralResponsiva.aposNavegar();
    };
    const controleHistorico = montarHistoricoConversas(barraLateral, {
      popup: true,
      botao: barraLateral.querySelector<HTMLButtonElement>(".karu-conversas-rodape") ?? undefined,
      listar: (arquivadas, termo) => listarConversasApi(httpProtegido, arquivadas, termo),
      criar: () => criarConversaApi(httpProtegido),
      arquivar: (id) => arquivarConversaApi(httpProtegido, id),
      restaurar: (id) => restaurarConversaApi(httpProtegido, id),
      renomear: renomearConversa,
      aoRenomear: (id, titulo) => aoRenomearConversa?.(id, titulo),
      obterAtiva: () => conversaAtivaId, aoSelecionar: selecionarConversa,
      aoArquivarAtiva: () => { selecionarConversa(null); },
    });

    const limparBarraControle = montarBarraControle(topo, {
      estado,
      obterPessoa: () => estado.obter().pessoa ?? undefined,
      aoNavegar: (caminho) => roteador.navegar(caminho),
      aoExpandirLateral: expandirLateral,
      aoGerarConvite: () => {
        limpezaDialogoConvite?.();
        limpezaDialogoConvite = montarDialogoConvite(app, {
          pessoas: pessoasConvidaveis,
          aoGerar: (alvo, senhaAtual) => gerarConviteSessao(httpProtegido, alvo, senhaAtual),
          aoFechar: () => {
            limpezaDialogoConvite = undefined;
          },
        });
      },
      aoAbrirAlteracoes: () => {
        void listarRecibosEscrita(httpProtegido)
          .then((alteracoes) => {
            if (destruido || emTelaAcesso) return;
            limpezaDialogoAlteracoes?.();
            limpezaDialogoAlteracoes = montarDialogoAlteracoes(app, {
              alteracoes,
              aoDesfazer: desfazerEAtualizar,
              aoAbrirNota: (caminho) => {
                limpezaDialogoAlteracoes?.();
                limpezaDialogoAlteracoes = undefined;
                abrirNota(caminho);
              },
              aoFechar: () => {
                limpezaDialogoAlteracoes = undefined;
              },
            });
          })
          .catch((erro: unknown) => {
            if (destruido || emTelaAcesso) return;
            if (erro instanceof ErroClienteHttp && erro.tipo === "nao_autorizado") return;
            mostrarAvisoAcao(slotAviso, {
              texto: VOZ.erroEscrita[mapearFalhaEscrita(erro, "desfazer")].titulo,
            });
          });
      },
      aoAbrirTelegram: () => {
        limpezaDialogoTelegram?.();
        limpezaDialogoTelegram = montarDialogoTelegram(app, {
          conferirVinculo: () => conferirVinculoTelegram(httpProtegido),
          gerarCodigo: () => gerarCodigoTelegram(httpProtegido),
          desvincular: () => desvincularTelegram(httpProtegido),
          aoFechar: () => {
            limpezaDialogoTelegram = undefined;
          },
        });
      },
      aoSair,
      busca: {
        buscar: (consulta, sinal) => executarBusca(httpProtegido, consulta, sinal),
        obterAmbientes: () => estado.obter().ambientes,
        aoAbrirNota: abrirNota,
        consultaInicial: extrairConsultaBuscaDaRota(destino),
        aoMudarConsulta: (q) => {
          const limpa = q.trim();
          const rotaBase = estado.obter().rotaAtual.split("?")[0] ?? "";
          if (limpa === "" && rotaBase !== "/busca") {
            return;
          }
          const alvo = `#${caminhoBuscaComConsulta(q)}`;
          if (janela.location.hash !== alvo) {
            janela.location.hash = alvo;
          }
        },
      },
      janela,
    });

    const exibirAvisoConvite = (aviso: AvisoConviteApi): void => {
      limpezaAvisoConvite?.();
      limpezaAvisoConvite = montarAvisoConvite(slotAviso, {
        aviso,
        aoDispensar: () => {
          limpezaAvisoConvite = undefined;
          void marcarAvisoConviteVisto(httpProtegido, aviso.id).catch(() => undefined);
        },
      });
    };

    if (pessoa.aviso_convite) {
      exibirAvisoConvite(pessoa.aviso_convite);
    } else if (pessoa.aviso_convite === undefined) {
      void obterSessao(httpProtegido)
        .then((atual) => {
          if (destruido || emTelaAcesso) return;
          if (atual?.aviso_convite) {
            exibirAvisoConvite(atual.aviso_convite);
          }
        })
        .catch(() => undefined);
    }

    const controleBarraKaru = montarBarraKaru(rodape, {
      aoEnviar: (texto) => {
        rascunhoConversa = texto;
        mensagemPendenteConversa = texto;
        roteador.navegar("/conversa");
      },
      aoMudarRascunho: (texto) => {
        rascunhoConversa = texto;
      },
      aoAlternarApoio: () => alternarPainelApoio(),
      rascunhoInicial: rascunhoConversa,
    });

    const historicoRecentes = criarHistoricoDocumentosRecentes(10);
    const controlePainelApoio = montarPainelApoio(slotApoio, {
      abas: criarAbasApoioPadrao({
        obterRecentes: () => historicoRecentes.listar(),
        aoAbrirNota: abrirNota,
        obterAmbientes: () => {
          const ambientes = estado.obter().ambientes;
          return ambientes.some((amb) => amb.id === pessoa.ambiente) ? ambientes : [
            { id: pessoa.ambiente, rotulo: pessoa.nome }, ...ambientes,
          ];
        },
        obterAmbientePadrao: () => pessoa.ambiente,
        obterDestinosTarefa: async () => {
          const { dados } = await httpProtegido.obter<{ destinos?: DestinoTarefa[] }>(
            ROTA_API_TAREFAS_DESTINOS,
          );
          return Array.isArray(dados?.destinos) ? dados.destinos : [];
        },
        aoAdicionarTarefa: async (pedido) => {
          const resultado = await adicionarTarefaRapida(httpProtegido, pedido);
          if (resultado.ok && layout.isConnected) {
            cacheGrafo.invalidar();
            if (estado.obter().rotaAtual.split("?")[0] === "/tarefas") roteador.renderizarAtual();
          }
          return resultado;
        },
      }),
      acaoDireita: {
        rotulo: VOZ.sair,
        aoClicar: aoSair,
      },
      aoMudarAbertura: (aberta) => {
        controleBarraKaru.definirApoioAberto?.(aberta);
        const botaoConversa = leitura.querySelector<HTMLButtonElement>(".karu-barra-karu-apoio");
        botaoConversa?.setAttribute("aria-expanded", aberta ? "true" : "false");
      },
    });
    const alternarPainelApoio = (): void => {
      if (controlePainelApoio.estaAberto()) {
        controlePainelApoio.fechar();
      } else {
        controlePainelApoio.abrir();
      }
    };

    const registrarNotaRecente = (rota: string): void => {
      const caminhoNota = extrairCaminhoNotaDaRota(rota);
      if (!caminhoNota) return;
      const nomeBase = (caminhoNota.split("/").pop() ?? caminhoNota).replace(/\.md$/i, "");
      historicoRecentes.registrar({ caminho: caminhoNota, titulo: nomeBase });
      if (controlePainelApoio.obterAbaAtiva() === "recentes") {
        controlePainelApoio.atualizar();
      }
    };

    const atualizarVisibilidadeRodape = (rota: string): void => {
      const rotaBase = rota.split("?")[0] ?? "";
      rodape.classList.toggle("karu-oculto", rotaBase === "/conversa");
      if (rotaBase !== "/conversa") {
        ultimaRotaLeitura = rota;
        controleBarraKaru.definirRascunho(rascunhoConversa);
      }
    };
    atualizarVisibilidadeRodape(estado.obter().rotaAtual);
    registrarNotaRecente(estado.obter().rotaAtual);

    const cancelarAtiva = estado.assinar((est) => {
      controleLateral.atualizarNotaAtiva(extrairCaminhoNotaDaRota(est.rotaAtual));
      atualizarVisibilidadeRodape(est.rotaAtual);
      registrarNotaRecente(est.rotaAtual);
    });

    aoFalharSairAtual = () => {
      const aviso = criarCartaoErro({
        titulo: VOZ.erroSair.titulo,
        texto: VOZ.erroSair.descricao,
        rotuloVoltar: VOZ.erroSair.acao,
        aoVoltar: aoSair,
      });
      aviso.setAttribute("role", "alert");
      aviso.dataset["avisoSair"] = "true";
      leitura.replaceChildren(aviso);
    };

    roteador.iniciar();
    carregarCofre();

    limpezaAtual = () => {
      limpezaDialogoConvite?.();
      limpezaDialogoConvite = undefined;
      limpezaDialogoNovaNota?.();
      limpezaDialogoNovaNota = undefined;
      limpezaDialogoAlteracoes?.();
      limpezaDialogoAlteracoes = undefined;
      limpezaAvisoConvite?.();
      limpezaAvisoConvite = undefined;
      limpezaDialogoTelegram?.();
      limpezaDialogoTelegram = undefined;
      cancelarAtiva();
      cacheGrafo.invalidar();
      atualizarMapaAberto = undefined;
      controlePainelApoio.destruir();
      historicoRecentes.limpar();
      controleBarraKaru.destruir();
      limparBarraControle();
      controleHistorico.destruir();
      controleLateral.destruir();
      lateralResponsiva.destruir();
      roteador.destruir();
      layout.remove();
    };
  };

  const rotaInicial = normalizarCaminhoHash(janela.location.hash, "/inicio");
  void obterSessao(httpBase)
    .then((pessoa) => {
      if (destruido) return;
      if (pessoa !== null) {
        entrarNoWorkspace(pessoa);
      } else {
        rotaPendente = rotaInicial;
        mostrarEntrar(false);
      }
    })
    .catch(() => {
      if (destruido) return;
      rotaPendente = rotaInicial;
      mostrarEntrar(false);
    });

  return () => {
    destruido = true;
    limparTelaAtual();
    cancelarTema();
  };
}
