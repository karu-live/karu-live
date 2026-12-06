/**
 * Tela de primeiro acesso: o código do convite (uso único) e a nova senha, com confirmação.
 * Mesmo contrato da entrada: o desenho fica aqui, a sessão fica com o `aoEnviar`.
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

export interface DadosPrimeiroAcesso {
  readonly pessoa: string;
  readonly convite: string;
  readonly senha: string;
  readonly lembrar: boolean;
}

/** Falhas possíveis no primeiro acesso (mesmas chaves de `VOZ.erroPrimeiroAcesso`). */
export type FalhaPrimeiroAcesso =
  | "convite"
  | "senhaCurta"
  | "senhasDiferentes"
  | "limite"
  | "demorou"
  | "semResposta"
  | "generica";

export interface OpcoesTelaPrimeiroAcesso {
  readonly aoEnviar?: (dados: DadosPrimeiroAcesso) => Promise<FalhaPrimeiroAcesso | undefined>;
  readonly aoVoltarParaEntrar?: () => void;
}

const TAMANHO_MINIMO_SENHA = 10;

/** Monta a tela de primeiro acesso dentro de `raiz` e devolve a limpeza. */
export function montarTelaPrimeiroAcesso(
  raiz: HTMLElement,
  opcoes: OpcoesTelaPrimeiroAcesso = {},
): () => void {
  const { raiz: pagina, formulario, rodape } = criarCartaoAcesso(
    VOZ.primeiroAcessoTitulo,
    VOZ.primeiroAcessoTexto,
  );
  pagina.dataset["tela"] = "primeiro-acesso";

  const aviso = criarAviso();

  const campoPessoa = criarCampoTexto("primeiro-pessoa", VOZ.campoIdentificador, {
    autocomplete: "username",
  });
  campoPessoa.entrada.name = "pessoa";

  const campoConvite = criarCampoTexto("primeiro-convite", VOZ.campoConvite, {
    autocomplete: "one-time-code",
  });
  campoConvite.entrada.name = "convite";

  const campoSenha = criarCampoTexto("primeiro-senha", VOZ.campoNovaSenha, {
    tipo: "password",
    autocomplete: "new-password",
    ajuda: VOZ.senhaAjuda,
  });
  campoSenha.entrada.name = "senha";

  const campoConfirmar = criarCampoTexto("primeiro-confirmar", VOZ.campoConfirmarSenha, {
    tipo: "password",
    autocomplete: "new-password",
  });
  campoConfirmar.entrada.name = "confirmar";

  const lembrar = criarCampoLembrar("primeiro-lembrar", VOZ.lembrarAparelho);

  const botao = criarBotaoEnviar(VOZ.criarSenhaAcao);

  formulario.append(
    campoPessoa.raiz,
    campoConvite.raiz,
    campoSenha.raiz,
    campoConfirmar.raiz,
    lembrar.raiz,
    aviso.raiz,
    botao,
  );
  rodape.append(
    criarBotaoLink(VOZ.voltarAoEntrar, () => opcoes.aoVoltarParaEntrar?.()),
  );

  const campos = [
    campoPessoa.entrada,
    campoConvite.entrada,
    campoSenha.entrada,
    campoConfirmar.entrada,
    lembrar.caixa,
  ];

  formulario.addEventListener("submit", (evento) => {
    evento.preventDefault();

    const pessoa = campoPessoa.entrada.value.trim();
    const convite = campoConvite.entrada.value.trim();
    const senha = campoSenha.entrada.value;
    const confirmar = campoConfirmar.entrada.value;

    if (pessoa === "" || convite === "") {
      aviso.mostrar(VOZ.erroPrimeiroAcesso.convite.titulo, VOZ.erroPrimeiroAcesso.convite.descricao);
      return;
    }
    if (senha.length < TAMANHO_MINIMO_SENHA) {
      aviso.mostrar(VOZ.erroPrimeiroAcesso.senhaCurta.titulo, VOZ.erroPrimeiroAcesso.senhaCurta.descricao);
      campoSenha.entrada.focus();
      return;
    }
    if (senha !== confirmar) {
      aviso.mostrar(
        VOZ.erroPrimeiroAcesso.senhasDiferentes.titulo,
        VOZ.erroPrimeiroAcesso.senhasDiferentes.descricao,
      );
      campoConfirmar.entrada.focus();
      return;
    }

    if (opcoes.aoEnviar === undefined) {
      return;
    }

    aviso.limpar();
    definirEnviando(campos, botao, VOZ.criarSenhaAcao, VOZ.salvandoSenha, true);

    void opcoes
      .aoEnviar({ pessoa, convite, senha, lembrar: lembrar.caixa.checked })
      .then((falha) => {
        if (falha === undefined) {
          return; // senha criada: o app troca de tela
        }
        const mensagem = VOZ.erroPrimeiroAcesso[falha];
        aviso.mostrar(mensagem.titulo, mensagem.descricao);
        definirEnviando(campos, botao, VOZ.criarSenhaAcao, VOZ.salvandoSenha, false);
      })
      .catch(() => {
        aviso.mostrar(
          VOZ.erroPrimeiroAcesso.generica.titulo,
          VOZ.erroPrimeiroAcesso.generica.descricao,
        );
        definirEnviando(campos, botao, VOZ.criarSenhaAcao, VOZ.salvandoSenha, false);
      });
  });

  raiz.replaceChildren(pagina);

  return () => {
    pagina.remove();
  };
}
