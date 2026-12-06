/**
 * Tela de entrada do Portal: identificador digitado (sem lista de nomes), senha e "lembrar este
 * aparelho". Só o desenho e o contrato: quem chama liga a sessão (o `aoEnviar`).
 *
 * As mensagens de erro são genéricas de propósito: nunca revelam se a pessoa existe.
 */

import {
  criarAviso,
  criarBotaoEnviar,
  criarBotaoLink,
  criarCampoLembrar,
  criarCampoTexto,
  criarCartaoAcesso,
  definirEnviando,
} from "../../componentes/acesso";
import { VOZ } from "../../voz";

export interface DadosEntrada {
  readonly pessoa: string;
  readonly senha: string;
  readonly lembrar: boolean;
}

/** Falhas possíveis ao entrar (mesmas chaves do aviso em `VOZ.erroEntrar`). */
export type FalhaEntrar = "credenciais" | "limite" | "demorou" | "semResposta" | "generica";

export interface OpcoesTelaEntrar {
  /** Modo "sessão expirada": volta para a entrada com o aviso, sem perder o caminho já pedido. */
  readonly sessaoExpirada?: boolean;
  /** Lógica de sessão (Agy). Devolve a falha ou `undefined` quando entrou. */
  readonly aoEnviar?: (dados: DadosEntrada) => Promise<FalhaEntrar | undefined>;
  readonly aoAbrirPrimeiroAcesso?: () => void;
  readonly aoAbrirEsqueciSenha?: () => void;
}

/** Monta a tela de entrada dentro de `raiz` e devolve a limpeza. */
export function montarTelaEntrar(raiz: HTMLElement, opcoes: OpcoesTelaEntrar = {}): () => void {
  const titulo = opcoes.sessaoExpirada ? VOZ.sessaoExpiradaTitulo : VOZ.entrarTitulo;
  const texto = opcoes.sessaoExpirada ? VOZ.sessaoExpiradaTexto : VOZ.entrarTexto;

  const { raiz: pagina, formulario, rodape } = criarCartaoAcesso(titulo, texto);
  pagina.dataset["tela"] = opcoes.sessaoExpirada ? "sessao-expirada" : "entrar";

  const aviso = criarAviso();

  const campoPessoa = criarCampoTexto("entrar-pessoa", VOZ.campoIdentificador, {
    autocomplete: "username",
  });
  campoPessoa.entrada.name = "pessoa";

  const campoSenha = criarCampoTexto("entrar-senha", VOZ.campoSenha, {
    tipo: "password",
    autocomplete: "current-password",
  });
  campoSenha.entrada.name = "senha";

  const lembrar = criarCampoLembrar("entrar-lembrar", VOZ.lembrarAparelho);

  const botao = criarBotaoEnviar(VOZ.entrarAcao);

  formulario.append(campoPessoa.raiz, campoSenha.raiz, lembrar.raiz, aviso.raiz, botao);

  const separador = document.createElement("span");
  separador.className = "karu-acesso-rodape-sep";
  separador.setAttribute("aria-hidden", "true");
  separador.textContent = "·";

  rodape.append(
    criarBotaoLink(VOZ.irParaPrimeiroAcesso, () => opcoes.aoAbrirPrimeiroAcesso?.()),
    separador,
    criarBotaoLink(VOZ.esqueciSenhaLink, () => opcoes.aoAbrirEsqueciSenha?.()),
  );

  const campos = [campoPessoa.entrada, campoSenha.entrada, lembrar.caixa];

  formulario.addEventListener("submit", (evento) => {
    evento.preventDefault();
    if (opcoes.aoEnviar === undefined) {
      return;
    }

    const pessoa = campoPessoa.entrada.value.trim();
    const senha = campoSenha.entrada.value;
    if (pessoa === "" || senha === "") {
      aviso.mostrar(VOZ.erroEntrar.credenciais.titulo, VOZ.erroEntrar.credenciais.descricao);
      (pessoa === "" ? campoPessoa.entrada : campoSenha.entrada).focus();
      return;
    }

    aviso.limpar();
    definirEnviando(campos, botao, VOZ.entrarAcao, VOZ.entrando, true);

    void opcoes
      .aoEnviar({ pessoa, senha, lembrar: lembrar.caixa.checked })
      .then((falha) => {
        if (falha === undefined) {
          return; // entrou: o app troca de tela
        }
        const mensagem = VOZ.erroEntrar[falha];
        aviso.mostrar(mensagem.titulo, mensagem.descricao);
        definirEnviando(campos, botao, VOZ.entrarAcao, VOZ.entrando, false);
        campoSenha.entrada.focus();
      })
      .catch(() => {
        aviso.mostrar(VOZ.erroEntrar.generica.titulo, VOZ.erroEntrar.generica.descricao);
        definirEnviando(campos, botao, VOZ.entrarAcao, VOZ.entrando, false);
      });
  });

  raiz.replaceChildren(pagina);

  return () => {
    pagina.remove();
  };
}
