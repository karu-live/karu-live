/**
 * Diálogo "Gerar convite para alguém" (menu da pessoa): escolhe a pessoa, confirma com a **senha de
 * quem gera** (reautenticação, no motor) e mostra o código **uma única vez**, com o botão de copiar
 * e a validade. Só o desenho: a chamada e o tratamento de 401 ficam com o Agy.
 */

import { criarAviso, criarCampoTexto, definirEnviando, formatarDataIso } from "./acesso";
import { criarBotaoIcone } from "./icones";
import { VOZ } from "../voz";

export interface PessoaConvidavel {
  readonly id: string;
  readonly nome: string;
}

/** Falhas possíveis ao gerar (mesmas chaves de `VOZ.erroConvite`). */
export type FalhaConvite =
  | "senhaIncorreta"
  | "propria"
  | "semSenha"
  | "naoEncontrada"
  | "limite"
  | "demorou"
  | "semResposta"
  | "generica";

export type ResultadoConvite =
  | { readonly ok: true; readonly codigo: string; readonly expira: string }
  | { readonly ok: false; readonly falha: FalhaConvite };

export interface OpcoesDialogoConvite {
  /** As pessoas para quem dá para gerar (o Agy tira da árvore/sessão, sem a própria pessoa). */
  readonly pessoas: readonly PessoaConvidavel[];
  readonly aoGerar: (pessoa: string, senhaAtual: string) => Promise<ResultadoConvite>;
  readonly aoFechar?: () => void;
}

let contadorDialogos = 0;

function criarCampoSeletor(
  id: string,
  rotulo: string,
  pessoas: readonly PessoaConvidavel[],
): { readonly raiz: HTMLElement; readonly seletor: HTMLSelectElement } {
  const raiz = document.createElement("div");
  raiz.className = "karu-campo";

  const label = document.createElement("label");
  label.className = "karu-campo-rotulo";
  label.htmlFor = id;
  label.textContent = rotulo;

  const seletor = document.createElement("select");
  seletor.id = id;
  seletor.className = "karu-seletor karu-convite-seletor";

  const vazia = document.createElement("option");
  vazia.value = "";
  vazia.textContent = VOZ.convitePessoaVazia;
  seletor.append(vazia);

  for (const pessoa of pessoas) {
    const opcao = document.createElement("option");
    opcao.value = pessoa.id;
    opcao.textContent = pessoa.nome;
    seletor.append(opcao);
  }

  raiz.append(label, seletor);
  return { raiz, seletor };
}

/** Monta o diálogo dentro de `raiz` e devolve a limpeza. */
export function montarDialogoConvite(raiz: HTMLElement, opcoes: OpcoesDialogoConvite): () => void {
  const documento = raiz.ownerDocument;
  const focoAnterior = documento.activeElement;

  const fundo = document.createElement("div");
  fundo.className = "karu-dialogo-fundo";

  const dialogo = document.createElement("section");
  dialogo.className = "karu-dialogo";
  dialogo.setAttribute("role", "dialog");
  dialogo.setAttribute("aria-modal", "true");
  const idTitulo = `karu-convite-titulo-${(contadorDialogos += 1)}`;
  dialogo.setAttribute("aria-labelledby", idTitulo);

  const cabecalho = document.createElement("div");
  cabecalho.className = "karu-dialogo-cabecalho";
  const titulo = document.createElement("h2");
  titulo.className = "karu-dialogo-titulo";
  titulo.id = idTitulo;
  titulo.textContent = VOZ.conviteTitulo;
  const fecharTopo = criarBotaoIcone("fechar", VOZ.conviteFechar, {
    classe: "karu-icone-botao--quadrado karu-convite-fechar",
    aoClicar: () => fechar(),
  });
  cabecalho.append(titulo, fecharTopo);

  const corpo = document.createElement("div");
  corpo.className = "karu-dialogo-corpo";

  const explicacao = document.createElement("p");
  explicacao.className = "karu-dialogo-texto";
  explicacao.textContent = VOZ.conviteTexto;

  const formulario = document.createElement("form");
  formulario.className = "karu-convite-form";

  const campoPessoa = criarCampoSeletor("convite-pessoa", VOZ.conviteCampoPessoa, opcoes.pessoas);
  const campoSenha = criarCampoTexto("convite-senha", VOZ.conviteCampoSenha, {
    tipo: "password",
    autocomplete: "current-password",
  });

  const aviso = criarAviso();

  const botao = document.createElement("button");
  botao.type = "submit";
  botao.className = "karu-botao karu-botao--ambar karu-convite-gerar";
  botao.textContent = VOZ.conviteConfirmar;

  formulario.append(campoPessoa.raiz, campoSenha.raiz, aviso.raiz, botao);
  corpo.append(explicacao, formulario);
  dialogo.append(cabecalho, corpo);
  fundo.append(dialogo);

  let cancelado = false;
  let limpar = (): void => undefined;

  const fechar = (): void => {
    if (cancelado) return;
    cancelado = true;
    documento.removeEventListener("keydown", aoTeclar);
    fundo.remove();
    if (focoAnterior instanceof HTMLElement) {
      focoAnterior.focus();
    }
    opcoes.aoFechar?.();
  };

  const aoTeclar = (evento: KeyboardEvent): void => {
    if (evento.key === "Escape") {
      evento.preventDefault();
      fechar();
    }
  };

  fundo.addEventListener("click", (evento) => {
    if (evento.target === fundo) {
      fechar();
    }
  });
  documento.addEventListener("keydown", aoTeclar);

  formulario.addEventListener("submit", (evento) => {
    evento.preventDefault();
    const pessoa = campoPessoa.seletor.value;
    const senha = campoSenha.entrada.value;

    if (pessoa === "") {
      aviso.mostrar(VOZ.conviteCampoPessoa, VOZ.convitePessoaVazia);
      campoPessoa.seletor.focus();
      return;
    }
    if (senha === "") {
      aviso.mostrar(VOZ.conviteCampoSenha, VOZ.conviteSenhaVazia);
      campoSenha.entrada.focus();
      return;
    }

    aviso.limpar();
    definirEnviando(
      [campoSenha.entrada],
      botao,
      VOZ.conviteConfirmar,
      VOZ.conviteGerando,
      true,
    );

    void opcoes
      .aoGerar(pessoa, senha)
      .then((resultado) => {
        if (cancelado) return;
        if (!resultado.ok) {
          const mensagem = VOZ.erroConvite[resultado.falha];
          aviso.mostrar(mensagem.titulo, mensagem.descricao);
          definirEnviando(
            [campoSenha.entrada],
            botao,
            VOZ.conviteConfirmar,
            VOZ.conviteGerando,
            false,
          );
          campoSenha.entrada.focus();
          return;
        }
        const nome = opcoes.pessoas.find((p) => p.id === pessoa)?.nome ?? pessoa;
        limpar = mostrarCodigo(corpo, nome, resultado.codigo, resultado.expira, fechar, documento);
      })
      .catch(() => {
        if (cancelado) return;
        aviso.mostrar(VOZ.erroConvite.generica.titulo, VOZ.erroConvite.generica.descricao);
        definirEnviando(
          [campoSenha.entrada],
          botao,
          VOZ.conviteConfirmar,
          VOZ.conviteGerando,
          false,
        );
      });
  });

  raiz.append(fundo);
  campoPessoa.seletor.focus();

  return () => {
    limpar();
    fechar();
  };
}

function mostrarCodigo(
  corpo: HTMLElement,
  nome: string,
  codigo: string,
  expira: string,
  fechar: () => void,
  documento: Document,
): () => void {
  const bloco = document.createElement("div");
  bloco.className = "karu-convite-codigo";

  const titulo = document.createElement("p");
  titulo.className = "karu-convite-codigo-titulo";
  titulo.textContent = `${VOZ.conviteCodigoTitulo} ${nome}:`;

  const linha = document.createElement("div");
  linha.className = "karu-convite-codigo-linha";

  const valor = document.createElement("code");
  valor.className = "karu-convite-codigo-valor";
  valor.textContent = codigo;

  const copiar = document.createElement("button");
  copiar.type = "button";
  copiar.className = "karu-botao karu-convite-copiar";
  copiar.textContent = VOZ.conviteCopiar;
  copiar.addEventListener("click", () => {
    const area = documento.defaultView?.navigator.clipboard;
    if (area) {
      void area.writeText(codigo).then(
        () => {
          copiar.textContent = VOZ.conviteCopiado;
        },
        () => undefined,
      );
    }
  });

  linha.append(valor, copiar);

  const validade = document.createElement("p");
  validade.className = "karu-convite-validade";
  validade.textContent = `${VOZ.conviteValidade} ${formatarDataIso(expira)}.`;

  const entrega = document.createElement("p");
  entrega.className = "karu-convite-entrega";
  entrega.textContent = VOZ.conviteEntrega;

  const fecharBaixo = document.createElement("button");
  fecharBaixo.type = "button";
  fecharBaixo.className = "karu-botao karu-convite-fechar-baixo";
  fecharBaixo.textContent = VOZ.conviteFechar;
  fecharBaixo.addEventListener("click", fechar);

  bloco.append(titulo, linha, validade, entrega, fecharBaixo);
  corpo.replaceChildren(bloco);
  copiar.focus();

  return () => {
    bloco.remove();
  };
}
