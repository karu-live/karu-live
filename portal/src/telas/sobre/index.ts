import { criarAcoesNota } from "../../componentes/acoes-nota";
import { mostrarAvisoAcao } from "../../componentes/aviso-acao";
import { montarLeitorNota } from "../../componentes/leitor-nota";
import { renderizarMarkdownParaDom } from "../../nucleo/markdown";
import type { MontadorTela } from "../../nucleo/roteador";
import { VOZ } from "../../voz";

export const montarTelaSobre: MontadorTela = (raiz) => {
  const artigo = document.createElement("article");
  artigo.className = "karu-artigo";
  artigo.dataset.tela = "sobre";

  const cabecalho = document.createElement("header");
  cabecalho.className = "karu-nota-cabecalho karu-sobre-cabecalho";
  const mascote = document.createElement("img");
  mascote.className = "karu-sobre-mascote";
  mascote.src = "/marca/mascote.png";
  mascote.alt = "";
  mascote.setAttribute("aria-hidden", "true");
  const titulo = document.createElement("h1");
  titulo.className = "karu-nota-titulo";
  titulo.textContent = VOZ.sobreCabecalho;
  cabecalho.append(mascote, titulo);

  const corpo = document.createElement("div");
  corpo.className = "karu-nota-corpo";
  corpo.append(renderizarMarkdownParaDom(VOZ.sobreTexto));

  const rodape = document.createElement("footer");
  rodape.className = "karu-nota-rodape";
  const voltar = document.createElement("a");
  voltar.href = "#/inicio";
  voltar.textContent = VOZ.voltarAoInicio;
  rodape.append(voltar);

  const acoes = criarAcoesNota();
  const avisos = document.createElement("div");
  artigo.append(acoes.barra, cabecalho, corpo, rodape, avisos);
  raiz.replaceChildren(artigo);

  let limparAviso: (() => void) | undefined;
  const leitor = montarLeitorNota(artigo, VOZ.sobreTitulo, acoes.audio, (texto, tipo, duracaoMs) => {
    limparAviso?.();
    limparAviso = mostrarAvisoAcao(avisos, { texto, tipo, duracaoMs });
  });

  return () => {
    leitor.destruir();
    limparAviso?.();
  };
};
