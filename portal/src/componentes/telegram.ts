/**
 * Diálogo "Telegram" (menu da pessoa): sem vínculo, o passo a passo e o "Gerar código" (com a
 * contagem de 10 minutos e a instrução `/vincular CÓDIGO`); com vínculo, o "Desvincular" com
 * confirmação.
 *
 * Só o desenho e a voz: o `conferirVinculo`/`gerarCodigo`/`desvincular` (e o 401) ficam com o Agy.
 * O código nunca vai para `localStorage`, URL nem log.
 */

import { criarAviso } from "./acesso";
import { criarBotaoIcone } from "./icones";
import { VOZ } from "../voz";

/** Falhas possíveis do vínculo (mesmas chaves de `VOZ.erroTelegram`). */
export type FalhaTelegram = "limite" | "demorou" | "semResposta" | "generica";

export type ResultadoVinculo =
  | { readonly ok: true; readonly vinculado: boolean }
  | { readonly ok: false; readonly falha: FalhaTelegram };

export type ResultadoCodigo =
  | { readonly ok: true; readonly codigo: string; readonly expira: string }
  | { readonly ok: false; readonly falha: FalhaTelegram };

export type ResultadoDesvincular =
  | { readonly ok: true }
  | { readonly ok: false; readonly falha: FalhaTelegram };

export interface OpcoesDialogoTelegram {
  readonly conferirVinculo: () => Promise<ResultadoVinculo>;
  readonly gerarCodigo: () => Promise<ResultadoCodigo>;
  readonly desvincular: () => Promise<ResultadoDesvincular>;
  readonly aoFechar?: () => void;
}

let contadorDialogos = 0;

/** `mm:ss` para a contagem do código. */
export function formatarRestante(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const minutos = Math.floor(total / 60)
    .toString()
    .padStart(2, "0");
  const segundos = (total % 60).toString().padStart(2, "0");
  return `${minutos}:${segundos}`;
}

function criarBotao(rotulo: string, classe: string, aoClicar: () => void): HTMLButtonElement {
  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = `karu-botao ${classe}`;
  botao.textContent = rotulo;
  botao.addEventListener("click", aoClicar);
  return botao;
}

/** Monta o diálogo dentro de `raiz` e devolve a limpeza. */
export function montarDialogoTelegram(
  raiz: HTMLElement,
  opcoes: OpcoesDialogoTelegram,
): () => void {
  const documento = raiz.ownerDocument;
  const focoAnterior = documento.activeElement;

  const fundo = document.createElement("div");
  fundo.className = "karu-dialogo-fundo";

  const dialogo = document.createElement("section");
  dialogo.className = "karu-dialogo karu-dialogo--telegram";
  dialogo.setAttribute("role", "dialog");
  dialogo.setAttribute("aria-modal", "true");
  dialogo.tabIndex = -1;
  const idTitulo = `karu-telegram-titulo-${(contadorDialogos += 1)}`;
  dialogo.setAttribute("aria-labelledby", idTitulo);
  const idDescricao = `karu-telegram-descricao-${contadorDialogos}`;
  dialogo.setAttribute("aria-describedby", idDescricao);

  const cabecalho = document.createElement("div");
  cabecalho.className = "karu-dialogo-cabecalho";
  const titulo = document.createElement("h2");
  titulo.className = "karu-dialogo-titulo";
  titulo.id = idTitulo;
  titulo.textContent = VOZ.telegramTitulo;
  // Como no convite: o X no cabeçalho fecha; o rodapé fica só com a ação principal.
  const fecharTopo = criarBotaoIcone("fechar", VOZ.telegramFechar, {
    classe: "karu-icone-botao--quadrado karu-telegram-fechar",
    aoClicar: () => fechar(),
  });
  cabecalho.append(titulo, fecharTopo);

  const corpo = document.createElement("div");
  corpo.className = "karu-dialogo-corpo";
  corpo.id = idDescricao;

  dialogo.append(cabecalho, corpo);
  fundo.append(dialogo);

  let cancelado = false;
  let geracaoConsulta = 0;
  let consulta: ReturnType<typeof setTimeout> | undefined;
  let intervalo: ReturnType<typeof setInterval> | undefined;

  const pararContagem = (): void => {
    geracaoConsulta += 1;
    clearTimeout(consulta);
    consulta = undefined;
    if (intervalo !== undefined) {
      clearInterval(intervalo);
      intervalo = undefined;
    }
  };

  const fechar = (): void => {
    if (cancelado) return;
    cancelado = true;
    pararContagem();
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
      return;
    }
    if (evento.key === "Tab") prenderFoco(evento);
  };

  const prenderFoco = (evento: KeyboardEvent): void => {
    const focaveis = Array.from(
      dialogo.querySelectorAll<HTMLElement>("button:not([disabled]), [href], [tabindex]:not([tabindex='-1'])"),
    );
    const primeiro = focaveis[0];
    const ultimo = focaveis[focaveis.length - 1];
    if (primeiro === undefined || ultimo === undefined) return;
    const atual = documento.activeElement;
    const foraDosControles = !focaveis.includes(atual as HTMLElement);
    if (evento.shiftKey && (atual === primeiro || foraDosControles)) {
      evento.preventDefault();
      ultimo.focus();
    } else if (!evento.shiftKey && (atual === ultimo || foraDosControles)) {
      evento.preventDefault();
      primeiro.focus();
    }
  };

  const trocarCorpo = (no: HTMLElement): void => {
    corpo.replaceChildren(no);
    if (!cancelado && dialogo.isConnected) {
      const controle = corpo.querySelector<HTMLElement>("button:not([disabled]), [href], [tabindex]:not([tabindex='-1'])");
      (controle ?? fecharTopo).focus();
    }
  };

  const acoes = (...botoes: HTMLButtonElement[]): HTMLElement => {
    const caixa = document.createElement("div");
    caixa.className = "karu-dialogo-acoes";
    caixa.append(...botoes);
    return caixa;
  };

  const mostrarCarregando = (): void => {
    pararContagem();
    const p = document.createElement("p");
    p.className = "karu-dialogo-texto";
    p.dataset["estado"] = "carregando";
    p.setAttribute("role", "status");
    p.textContent = VOZ.telegramCarregando;
    trocarCorpo(p);
  };

  const mostrarErro = (falha: FalhaTelegram, tentarDeNovo: () => void): void => {
    pararContagem();
    const mensagem = VOZ.erroTelegram[falha];
    const aviso = criarAviso();
    aviso.mostrar(mensagem.titulo, mensagem.descricao);
    const bloco = document.createElement("div");
    bloco.className = "karu-telegram-bloco";
    bloco.dataset["estado"] = "erro";
    bloco.append(aviso.raiz, acoes(criarBotao(VOZ.telegramTentarDeNovo, "karu-telegram-tentar", tentarDeNovo)));
    trocarCorpo(bloco);
  };

  const mostrarSemVinculo = (): void => {
    pararContagem();
    const bloco = document.createElement("div");
    bloco.className = "karu-telegram-bloco";
    bloco.dataset["estado"] = "sem-vinculo";

    const tituloEstado = document.createElement("strong");
    tituloEstado.className = "karu-telegram-titulo";
    tituloEstado.textContent = VOZ.telegramSemVinculoTitulo;

    const texto = document.createElement("p");
    texto.className = "karu-dialogo-texto";
    texto.textContent = VOZ.telegramSemVinculoTexto;

    const passos = document.createElement("ol");
    passos.className = "karu-telegram-passos";
    const passo1 = document.createElement("li");
    passo1.textContent = VOZ.telegramPasso1;
    const passo2 = document.createElement("li");
    passo2.append(document.createTextNode(`${VOZ.telegramPasso2} `));
    const comando = document.createElement("code");
    comando.className = "karu-telegram-comando";
    comando.textContent = "/vincular CÓDIGO";
    passo2.append(comando);
    const passo3 = document.createElement("li");
    passo3.textContent = VOZ.telegramPasso3;
    passos.append(passo1, passo2, passo3);

    const gerar = criarBotao(VOZ.telegramGerar, "karu-botao--ambar karu-telegram-gerar", () => {
      void gerarCodigo(gerar);
    });

    bloco.append(tituloEstado, texto, passos, acoes(gerar));
    trocarCorpo(bloco);
  };

  const mostrarVinculado = (): void => {
    pararContagem();
    const bloco = document.createElement("div");
    bloco.className = "karu-telegram-bloco";
    bloco.dataset["estado"] = "vinculado";

    const selo = document.createElement("strong");
    selo.className = "karu-telegram-selo";
    selo.textContent = VOZ.telegramVinculadoTitulo;

    const texto = document.createElement("p");
    texto.className = "karu-dialogo-texto";
    texto.textContent = VOZ.telegramVinculadoTexto;

    const desvincular = criarBotao(VOZ.telegramDesvincular, "karu-telegram-desvincular", () => {
      confirmarDesvincular();
    });

    bloco.append(selo, texto, acoes(desvincular));
    trocarCorpo(bloco);
  };

  const confirmarDesvincular = (): void => {
    pararContagem();
    const bloco = document.createElement("div");
    bloco.className = "karu-telegram-bloco";
    bloco.dataset["estado"] = "confirmar-desvincular";

    const tituloConfirmacao = document.createElement("strong");
    tituloConfirmacao.className = "karu-telegram-titulo";
    tituloConfirmacao.textContent = VOZ.telegramDesvincularTitulo;

    const texto = document.createElement("p");
    texto.className = "karu-dialogo-texto";
    texto.textContent = VOZ.telegramDesvincularTexto;

    const confirmar: HTMLButtonElement = criarBotao(
      VOZ.telegramDesvincularConfirmar,
      "karu-botao--ambar karu-telegram-desvincular-confirmar",
      () => {
        void desvincular(confirmar);
      },
    );
    const cancelar = criarBotao(VOZ.telegramCancelar, "karu-telegram-cancelar", () => {
      mostrarVinculado();
    });

    bloco.append(tituloConfirmacao, texto, acoes(cancelar, confirmar));
    trocarCorpo(bloco);
  };

  const mostrarCodigo = (codigo: string, expira: string): void => {
    pararContagem();
    const bloco = document.createElement("div");
    bloco.className = "karu-telegram-bloco";
    bloco.dataset["estado"] = "codigo";

    const texto = document.createElement("p");
    texto.className = "karu-dialogo-texto";
    texto.textContent = VOZ.telegramCodigoTitulo;

    const linha = document.createElement("div");
    linha.className = "karu-telegram-codigo";
    linha.setAttribute("role", "group");
    linha.setAttribute("aria-label", VOZ.telegramCodigoRotulo);

    const valor = document.createElement("code");
    valor.className = "karu-telegram-codigo-valor";
    valor.textContent = codigo;

    const copiar = document.createElement("button");
    copiar.type = "button";
    copiar.className = "karu-botao karu-telegram-copiar";
    copiar.textContent = VOZ.telegramCopiar;
    copiar.setAttribute("aria-live", "polite");
    copiar.addEventListener("click", () => {
      const area = documento.defaultView?.navigator.clipboard;
      if (area) {
        void area.writeText(`${VOZ.telegramInstrucao} ${codigo}`).then(
          () => {
            copiar.textContent = VOZ.telegramCopiado;
          },
          () => undefined,
        );
      }
    });
    linha.append(valor, copiar);

    const instrucao = document.createElement("p");
    instrucao.className = "karu-telegram-instrucao";
    const instrucaoTexto = document.createElement("span");
    instrucaoTexto.textContent = `${VOZ.telegramPasso2} `;
    const instrucaoCodigo = document.createElement("code");
    instrucaoCodigo.className = "karu-telegram-comando";
    instrucaoCodigo.textContent = `${VOZ.telegramInstrucao} ${codigo}`;
    instrucao.append(instrucaoTexto, instrucaoCodigo);

    const validade = document.createElement("p");
    validade.className = "karu-telegram-validade";
    validade.dataset["papel"] = "validade";
    validade.setAttribute("aria-live", "polite");
    const restante = document.createElement("span");
    restante.className = "karu-telegram-restante";
    restante.textContent = VOZ.telegramRestam;
    validade.append(restante);

    // Uma barrinha fina dá a noção do tempo sem número piscando (o texto continua para o leitor).
    const barra = document.createElement("div");
    barra.className = "karu-telegram-tempo";
    barra.setAttribute("aria-hidden", "true");
    const preenchimento = document.createElement("div");
    preenchimento.className = "karu-telegram-tempo-preenchimento";
    barra.append(preenchimento);

    bloco.append(texto, linha, barra, instrucao, validade);
    trocarCorpo(bloco);

    const limite = Date.parse(expira);
    if (Number.isNaN(limite)) return;
    const duracao = Math.max(1, limite - Date.now());
    const atualizar = (): void => {
      const ms = limite - Date.now();
      preenchimento.style.width = `${Math.max(0, Math.min(100, (ms / duracao) * 100))}%`;
      if (ms <= 0) {
        pararContagem();
        validade.replaceChildren(document.createTextNode(VOZ.telegramExpirou));
        return;
      }
      restante.textContent = `${VOZ.telegramRestam} ${formatarRestante(ms)}`;
    };
    atualizar();
    if (limite <= Date.now()) return;
    intervalo = setInterval(atualizar, 1000);
    const geracao = geracaoConsulta;
    const consultar = async (): Promise<void> => {
      try {
        const resultado = await opcoes.conferirVinculo();
        if (cancelado || geracao !== geracaoConsulta || Date.now() >= limite) return;
        if (resultado.ok && resultado.vinculado) {
          mostrarVinculado();
          return;
        }
      } catch {
        // Uma falha transitória preserva o código e permite consultar novamente.
      }
      if (!cancelado && geracao === geracaoConsulta && Date.now() < limite) {
        consulta = setTimeout(() => void consultar(), 2000);
      }
    };
    consulta = setTimeout(() => void consultar(), 2000);
  };

  async function carregar(): Promise<void> {
    mostrarCarregando();
    let resultado: ResultadoVinculo;
    try {
      resultado = await opcoes.conferirVinculo();
    } catch {
      if (!cancelado) mostrarErro("generica", () => void carregar());
      return;
    }
    if (cancelado) return;
    if (!resultado.ok) {
      mostrarErro(resultado.falha, () => void carregar());
      return;
    }
    if (resultado.vinculado) {
      mostrarVinculado();
    } else {
      mostrarSemVinculo();
    }
  }

  async function gerarCodigo(botao: HTMLButtonElement): Promise<void> {
    botao.disabled = true;
    botao.textContent = VOZ.telegramGerando;
    let resultado: ResultadoCodigo;
    try {
      resultado = await opcoes.gerarCodigo();
    } catch {
      if (!cancelado) mostrarErro("generica", () => void carregar());
      return;
    }
    if (cancelado) return;
    if (!resultado.ok) {
      mostrarErro(resultado.falha, () => void carregar());
      return;
    }
    mostrarCodigo(resultado.codigo, resultado.expira);
  }

  async function desvincular(botao: HTMLButtonElement): Promise<void> {
    botao.disabled = true;
    botao.textContent = VOZ.telegramDesvinculando;
    let resultado: ResultadoDesvincular;
    try {
      resultado = await opcoes.desvincular();
    } catch {
      if (!cancelado) mostrarErro("generica", () => void carregar());
      return;
    }
    if (cancelado) return;
    if (!resultado.ok) {
      mostrarErro(resultado.falha, () => void carregar());
      return;
    }
    mostrarSemVinculo();
  }

  fundo.addEventListener("click", (evento) => {
    if (evento.target === fundo) {
      fechar();
    }
  });
  documento.addEventListener("keydown", aoTeclar);

  raiz.append(fundo);
  void carregar();
  dialogo.focus();

  return () => {
    fechar();
  };
}
