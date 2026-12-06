/**
 * Tela "Esqueci a senha": só explica os dois caminhos — pedir a outro usuário do seu Karu, ou ao
 * administrador do seu Karu. **Não** pede nada e **não** revela se o identificador existe.
 */

import { criarBotaoLink, criarCartaoAcesso } from "../../componentes/acesso";
import { VOZ } from "../../voz";

export interface OpcoesTelaEsqueciSenha {
  readonly aoVoltar?: () => void;
}

function criarOpcao(titulo: string, texto: string): HTMLElement {
  const bloco = document.createElement("section");
  bloco.className = "karu-esqueci-opcao";

  const cabecalho = document.createElement("h2");
  cabecalho.className = "karu-esqueci-opcao-titulo";
  cabecalho.textContent = titulo;

  const corpo = document.createElement("p");
  corpo.className = "karu-esqueci-opcao-texto";
  corpo.textContent = texto;

  bloco.append(cabecalho, corpo);
  return bloco;
}

/** Monta a tela de explicação dentro de `raiz` e devolve a limpeza. */
export function montarTelaEsqueciSenha(
  raiz: HTMLElement,
  opcoes: OpcoesTelaEsqueciSenha = {},
): () => void {
  const { raiz: pagina, formulario, rodape } = criarCartaoAcesso(
    VOZ.esqueciSenhaTitulo,
    VOZ.esqueciSenhaTexto,
  );
  pagina.dataset["tela"] = "esqueci-senha";

  const conteudo = document.createElement("div");
  conteudo.className = "karu-esqueci";

  conteudo.append(criarOpcao(VOZ.esqueciSenhaCofreTitulo, VOZ.esqueciSenhaCofreTexto));

  const opcaoTerminal = criarOpcao(
    VOZ.esqueciSenhaTerminalTitulo,
    VOZ.esqueciSenhaTerminalTexto,
  );
  const comando = document.createElement("code");
  comando.className = "karu-esqueci-comando";
  comando.textContent = VOZ.esqueciSenhaComando;
  opcaoTerminal.append(comando);
  conteudo.append(opcaoTerminal);

  const entrega = document.createElement("p");
  entrega.className = "karu-esqueci-entrega";
  entrega.textContent = VOZ.esqueciSenhaEntrega;
  conteudo.append(entrega);

  formulario.replaceWith(conteudo);
  rodape.append(criarBotaoLink(VOZ.esqueciSenhaVoltar, () => opcoes.aoVoltar?.()));

  raiz.replaceChildren(pagina);

  return () => {
    pagina.remove();
  };
}
