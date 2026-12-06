import type { MontadorTela } from "../../nucleo/roteador";
import { saudacao } from "../../saudacao";
import { VOZ } from "../../voz";

/** Tela de boas-vindas do Portal. */
export const montarTelaInicio: MontadorTela = (raiz, contexto) => {
  const artigo = document.createElement("article");
  artigo.className = "karu-artigo";
  artigo.dataset["tela"] = "inicio";

  const cartao = document.createElement("section");
  cartao.className = "karu-cartao karu-boas-vindas";

  const mascote = document.createElement("img");
  mascote.className = "karu-boas-vindas-mascote";
  mascote.src = "/marca/mascote.png";
  mascote.alt = "";
  mascote.setAttribute("aria-hidden", "true");

  const corpo = document.createElement("div");

  const titulo = document.createElement("h1");
  titulo.className = "karu-boas-vindas-titulo";

  const chamada = document.createElement("p");
  chamada.className = "karu-texto-suave";
  chamada.textContent = VOZ.inicioTitulo;

  const texto = document.createElement("p");
  texto.className = "karu-texto-suave";
  texto.textContent = VOZ.inicioTexto;

  corpo.append(titulo, chamada, texto);
  cartao.append(mascote, corpo);
  artigo.append(cartao);
  raiz.replaceChildren(artigo);

  const nomeDaPessoa = (): string => {
    const nome = contexto.estado.obter().pessoa?.nome.trim();
    return nome && nome !== "" ? nome : VOZ.nome;
  };

  const sincronizar = (): void => {
    titulo.textContent = saudacao(nomeDaPessoa());
  };

  sincronizar();
  const cancelarAssinatura = contexto.estado.assinar(sincronizar);

  return () => {
    cancelarAssinatura();
  };
};
