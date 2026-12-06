import { ehRespostaGravadaApi, ROTA_API_VINCULOS, ROTA_API_ESCRITA_DESFAZER } from "../../nucleo/api";
import { ErroClienteHttp } from "../../nucleo/cliente-http";
import { codificarCaminhoRotaNota } from "../../nucleo/markdown";
import type { MontadorTela } from "../../nucleo/roteador";
import { VOZ } from "../../voz";

const ROTA = `${ROTA_API_VINCULOS}/reconciliacao`;

interface Pendencia { nota: string; titulo: string }
interface Alvo {
  caminho: string;
  titulo: string;
  tipo: "area" | "projeto";
  secao: string;
  editavel: boolean;
  pendencias: Pendencia[];
}
interface Descarte {
  alvo: string;
  nota: string;
  descartado_por: string;
  descartado_em: string;
}

const objeto = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null;
const texto = (v: unknown): v is string => typeof v === "string";
const ehPendencia = (v: unknown): v is Pendencia => objeto(v) && texto(v.nota) && texto(v.titulo);
const ehAlvo = (v: unknown): v is Alvo =>
  objeto(v) && texto(v.caminho) && texto(v.titulo) && texto(v.secao) && typeof v.editavel === "boolean" &&
  (v.tipo === "area" || v.tipo === "projeto") && Array.isArray(v.pendencias) && v.pendencias.every(ehPendencia);
const ehDescarte = (v: unknown): v is Descarte =>
  objeto(v) && texto(v.alvo) && texto(v.nota) && texto(v.descartado_por) && texto(v.descartado_em);

function elemento<K extends keyof HTMLElementTagNameMap>(
  tag: K, classe = "", conteudo?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.className = classe;
  if (conteudo !== undefined) node.textContent = conteudo;
  return node;
}

function botao(rotulo: string, acao: () => void): HTMLButtonElement {
  const btn = elemento("button", "btn-inbox-card-action", rotulo);
  btn.type = "button";
  btn.addEventListener("click", acao);
  return btn;
}

export function criarMontadorTelaVinculos(aoGravar: () => void = () => undefined): MontadorTela {
  return (raiz, { http }) => {
    let encerrado = false;
    let ocupado = false;
    let consultaDescartados = 0;
    const lista = elemento("div", "reconciliacao-lista");
    const acoes = elemento("fieldset", "reconciliacao-acoes");
    const atividade = elemento("p", "reconciliacao-carregando");
    atividade.setAttribute("role", "status");
    const erro = elemento("p");
    erro.setAttribute("role", "alert");
    const recibos = elemento("ul", "reconciliacao-pendencias reconciliacao-recibos");
    const atualizar = botao(VOZ.vinculosAtualizar, () => executar(VOZ.vinculosCarregando, carregar));
    atualizar.id = "btn-recarregar-reconciliacao";
    const cabecalho = elemento("header", "karu-inbox-header-box reconciliacao-header-linha");
    const chamada = elemento("div");
    const descricao = elemento("p", "reconciliacao-descricao");
    descricao.append(VOZ.vinculosDescricaoInicio, elemento("code", "", "[[wikilink]]"), VOZ.vinculosDescricaoFim);
    chamada.append(elemento("h2", "reconciliacao-titulo", VOZ.vinculosVoltaTitulo), descricao);
    cabecalho.append(chamada, atualizar);

    const descartados = elemento("details", "reconciliacao-descartados-box");
    const resumo = elemento("summary", "reconciliacao-descartados-summary");
    const listaDescartados = elemento("div", "reconciliacao-descartados-lista");
    listaDescartados.append(elemento("p", "karu-proposta-historico-vazio", VOZ.vinculosDescartadosAbrir));
    descartados.append(resumo, listaDescartados);
    descartados.hidden = true;
    descartados.addEventListener("toggle", () => {
      if (descartados.open && !ocupado) void carregarDescartados();
    });

    acoes.append(recibos, lista, descartados);
    raiz.replaceChildren(cabecalho, atividade, erro, acoes);
    raiz.classList.add("karu-reconciliacao-v1");
    raiz.dataset.tela = "vinculos";

    function executar(mensagem: string, acao: () => Promise<void>): void {
      if (ocupado || encerrado) return;
      ocupado = true;
      acoes.disabled = atualizar.disabled = true;
      erro.textContent = "";
      atividade.textContent = mensagem;
      void acao().catch(e => {
        if (!encerrado && !(e instanceof ErroClienteHttp && e.tipo === "nao_autorizado")) {
          erro.textContent = VOZ.vinculosErroAcao;
        }
      }).finally(() => {
        if (encerrado) return;
        atividade.textContent = "";
        ocupado = false;
        acoes.disabled = atualizar.disabled = false;
      });
    }

    function oferecerDesfazer(caminho: string, recibo: string): void {
      const linha = elemento("li", "reconciliacao-pendencia-item");
      const desfazer = botao(VOZ.vinculosDesfazer, () => executar(VOZ.vinculosDesfazendo, async () => {
        const { dados } = await http.enviar(ROTA_API_ESCRITA_DESFAZER, { recibo });
        if (!ehRespostaGravadaApi(dados) || !dados.alterou || !dados.recibo || dados.caminho !== caminho) {
          throw new Error();
        }
        if (encerrado) return;
        linha.remove();
        aoGravar();
        await carregar();
      }));
      linha.append(elemento("span", "", VOZ.vinculosGravado(caminho)), desfazer);
      recibos.prepend(linha);
    }

    async function adicionar(alvo: Alvo, nota?: string): Promise<void> {
      const rota = nota === undefined ? "adicionar-todos" : "adicionar";
      const { dados } = await http.enviar(`${ROTA}/${rota}`,
        nota === undefined ? { caminho: alvo.caminho } : { alvo: alvo.caminho, nota });
      if (!ehRespostaGravadaApi(dados) || dados.caminho !== alvo.caminho || dados.alterou !== Boolean(dados.recibo)) {
        throw new Error();
      }
      if (encerrado) return;
      if (dados.recibo) {
        aoGravar();
        oferecerDesfazer(dados.caminho, dados.recibo);
      }
      await carregar();
    }

    function mostrarAlvo(alvo: Alvo): HTMLElement {
      const cartao = elemento("section", "karu-destilacao-card reconciliacao-alvo");
      const topo = elemento("header", "card-prop-header");
      const detalhe = elemento("div");
      const tipo = alvo.tipo === "area" ? VOZ.vinculosTipoArea : VOZ.vinculosTipoProjeto;
      const titulo = elemento("h3");
      const link = elemento("a", "link-alvo-doc", alvo.titulo);
      link.href = `#/nota/${codificarCaminhoRotaNota(alvo.caminho)}`;
      titulo.append(link);
      const meta = elemento("div", "reconciliacao-meta");
      meta.append(VOZ.vinculosArquivo, elemento("code", "", alvo.caminho),
        VOZ.vinculosSecao, elemento("em", "", alvo.secao.replace(/^#+\s*/, "")));
      detalhe.append(elemento("span", "tag-tipo", tipo), titulo, meta);
      const todos = botao(VOZ.vinculosAdicionarTodos(alvo.pendencias.length), () => {
        if (window.confirm(VOZ.vinculosConfirmarTodos(alvo.pendencias.length, alvo.titulo))) {
          executar(VOZ.vinculosAdicionando, () => adicionar(alvo));
        }
      });
      todos.classList.add("btn-adicionar-todos-alvo");
      todos.disabled = !alvo.editavel;
      topo.append(detalhe, todos);

      const corpo = elemento("div", "card-prop-body");
      const notas = elemento("ul", "reconciliacao-pendencias");
      for (const nota of alvo.pendencias) {
        const linha = elemento("li", "reconciliacao-pendencia-item");
        const info = elemento("div", "reconciliacao-pendencia-info");
        const caminho = elemento("div", "reconciliacao-pendencia-caminho");
        caminho.append(elemento("code", "", nota.nota));
        info.append(elemento("div", "reconciliacao-pendencia-titulo", `📄 ${nota.titulo}`), caminho);
        const botoes = elemento("div", "reconciliacao-pendencia-acoes");
        const aceitar = botao(VOZ.vinculosAdicionar, () =>
          executar(VOZ.vinculosAdicionando, () => adicionar(alvo, nota.nota)));
        aceitar.disabled = !alvo.editavel;
        const descartar = botao(VOZ.vinculosDescartar, () => {
          if (!window.confirm(VOZ.vinculosConfirmarDescartar)) return;
          executar(VOZ.vinculosDescartando, async () => {
            await http.enviar(`${ROTA}/descartar`, { alvo: alvo.caminho, nota: nota.nota });
            await carregar();
          });
        });
        botoes.append(aceitar, descartar);
        linha.append(info, botoes);
        notas.append(linha);
      }
      corpo.append(elemento("div", "reconciliacao-notas-rotulo", VOZ.vinculosPendencias), notas);
      cartao.append(topo, corpo);
      return cartao;
    }

    async function carregarDescartados(): Promise<void> {
      const consulta = ++consultaDescartados;
      listaDescartados.replaceChildren(elemento("p", "karu-proposta-historico-vazio", VOZ.vinculosDescartadosCarregando));
      try {
        const { dados } = await http.obter<unknown>(`${ROTA}/descartados`);
        if (encerrado || consulta !== consultaDescartados) return;
        if (!objeto(dados) || !Array.isArray(dados.descartados) || !dados.descartados.every(ehDescarte)) throw new Error();
        resumo.textContent = VOZ.vinculosDescartados(dados.descartados.length);
        listaDescartados.replaceChildren();
        if (!dados.descartados.length) {
          listaDescartados.append(elemento("p", "karu-proposta-historico-vazio", VOZ.vinculosDescartadosVazio));
        }
        for (const item of dados.descartados) {
          const linha = elemento("div", "reconciliacao-descartado-item");
          const info = elemento("div", "reconciliacao-descartado-info");
          const par = elemento("div");
          par.append(elemento("strong", "", item.alvo), " ← ", elemento("code", "", item.nota));
          const data = item.descartado_em.slice(0, 10);
          info.append(par, elemento("small", "", [item.descartado_por, data].filter(Boolean).join(" · ")));
          linha.append(info, botao(VOZ.vinculosRestaurar, () =>
            executar(VOZ.vinculosRestaurando, async () => {
              await http.enviar(`${ROTA}/restaurar`, { alvo: item.alvo, nota: item.nota });
              await carregar();
            })));
          listaDescartados.append(linha);
        }
      } catch {
        if (!encerrado && consulta === consultaDescartados)
          listaDescartados.replaceChildren(elemento("p", "karu-proposta-historico-vazio", VOZ.vinculosDescartadosErro));
      }
    }

    async function carregar(): Promise<void> {
      try {
        const { dados } = await http.obter<unknown>(ROTA);
        if (encerrado) return;
        if (!objeto(dados) || !Array.isArray(dados.alvos) || !dados.alvos.every(ehAlvo) ||
            typeof dados.total_descartados !== "number") throw new Error();
        lista.replaceChildren(...dados.alvos.filter(alvo => alvo.pendencias.length > 0).map(mostrarAlvo));
        if (!lista.childElementCount) {
          const vazio = elemento("section", "org-card card-ok reconciliacao-vazio");
          vazio.append(elemento("h3", "", VOZ.vinculosVazio), elemento("p", "", VOZ.vinculosVazioDescricao));
          lista.append(vazio);
        }
        resumo.textContent = VOZ.vinculosDescartados(dados.total_descartados);
        descartados.hidden = false;
        if (descartados.open) await carregarDescartados();
      } catch (e) {
        if (!encerrado && !(e instanceof ErroClienteHttp && e.tipo === "nao_autorizado"))
          erro.textContent = VOZ.vinculosErroCarregar;
      }
    }

    executar(VOZ.vinculosCarregando, carregar);
    return () => {
      encerrado = true;
      raiz.classList.remove("karu-reconciliacao-v1");
      delete raiz.dataset.tela;
    };
  };
}

export const montarTelaVinculos = criarMontadorTelaVinculos();
