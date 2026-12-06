import type { MontadorTela } from "../../nucleo/roteador";
import { VOZ } from "../../voz";
import { criarCartaoEmBreve } from "../../componentes/estados";

/** Tela de funcionalidade que ainda não chegou, com a voz do Karu. */
export function montarTelaEmBreve(opcoes: { readonly titulo: string; readonly texto: string }): MontadorTela {
  return (raiz) => {
    const artigo = document.createElement("article");
    artigo.className = "karu-artigo";

    const cartao = criarCartaoEmBreve(opcoes);
    cartao.dataset["tela"] = "em-breve";

    artigo.append(cartao);
    raiz.replaceChildren(artigo);
  };
}
