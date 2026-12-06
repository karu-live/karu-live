import type { MontadorTela } from "../../nucleo/roteador";
import { VOZ } from "../../voz";
import { criarCartaoErro } from "../../componentes/estados";

/** Tela exibida quando o hash aponta para uma rota não cadastrada. */
export const montarTelaNaoEncontrada: MontadorTela = (raiz, contexto) => {
  const artigo = document.createElement("article");
  artigo.className = "karu-artigo";

  const cartao = criarCartaoErro({
    titulo: VOZ.naoEncontradaTitulo,
    texto: VOZ.naoEncontradaTexto,
    aoVoltar: () => {
      contexto.navegar("/inicio");
    },
  });
  cartao.dataset["tela"] = "nao-encontrada";

  artigo.append(cartao);
  raiz.replaceChildren(artigo);
};
