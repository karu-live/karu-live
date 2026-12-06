/**
 * Diálogo "Nova nota": pede o ambiente e os campos do tipo escolhido.
 */

import type { DescricaoAmbiente } from "../nucleo/estado";
import { VOZ } from "../voz";
import { criarAviso } from "./acesso";
import type { FalhaEscrita } from "./editor-nota";

export type DadosNovaNota = { readonly ambiente: string } & (
  | { readonly tipo: "nota" | "projeto" | "area"; readonly titulo: string }
  | { readonly tipo: "fonte"; readonly titulo: string; readonly fonte: string }
  | { readonly tipo: "registro"; readonly data: string }
);

type TipoNovaNota = DadosNovaNota["tipo"];

export type ResultadoCriarNota =
  | { readonly ok: true; readonly caminho: string }
  | { readonly ok: false; readonly falha: FalhaEscrita };

export interface OpcoesNovaNota {
  readonly ambientes: readonly DescricaoAmbiente[];
  readonly aoCriar: (dados: DadosNovaNota) => Promise<ResultadoCriarNota>;
  readonly aoFechar?: () => void;
}

let contador = 0;

const TIPOS: readonly { readonly id: TipoNovaNota; readonly rotulo: string }[] = [
  { id: "nota", rotulo: VOZ.tipoNota },
  { id: "projeto", rotulo: VOZ.tipoProjeto },
  { id: "area", rotulo: VOZ.tipoArea },
  { id: "fonte", rotulo: VOZ.tipoFonte },
  { id: "registro", rotulo: VOZ.tipoRegistro },
];

function criarCampoSeletor(
  id: string,
  rotulo: string,
  opcoes: readonly { readonly id: string; readonly rotulo: string }[],
): { readonly raiz: HTMLElement; readonly seletor: HTMLSelectElement } {
  const raiz = document.createElement("div");
  raiz.className = "karu-campo";
  const label = document.createElement("label");
  label.className = "karu-campo-rotulo";
  label.htmlFor = id;
  label.textContent = rotulo;
  const seletor = document.createElement("select");
  seletor.id = id;
  seletor.className = "karu-seletor";
  for (const item of opcoes) {
    const opt = document.createElement("option");
    opt.value = item.id;
    opt.textContent = item.rotulo;
    seletor.append(opt);
  }
  raiz.append(label, seletor);
  return { raiz, seletor };
}

function criarCampoEntrada(
  id: string,
  rotulo: string,
  tipo: "text" | "date",
): { readonly raiz: HTMLElement; readonly entrada: HTMLInputElement } {
  const raiz = document.createElement("div");
  raiz.className = "karu-campo";
  const label = document.createElement("label");
  label.className = "karu-campo-rotulo";
  label.htmlFor = id;
  label.textContent = rotulo;
  const entrada = document.createElement("input");
  entrada.type = tipo;
  entrada.id = id;
  entrada.className = "karu-campo-entrada";
  entrada.autocomplete = "off";
  raiz.append(label, entrada);
  return { raiz, entrada };
}

/** Monta o diálogo dentro de `container` e devolve a limpeza. */
export function montarDialogoNovaNota(
  container: HTMLElement,
  opcoes: OpcoesNovaNota,
): () => void {
  const documento = container.ownerDocument;
  const focoAnterior = documento.activeElement;

  const fundo = document.createElement("div");
  fundo.className = "karu-dialogo-fundo";

  const dialogo = document.createElement("section");
  dialogo.className = "karu-dialogo";
  dialogo.setAttribute("role", "dialog");
  dialogo.setAttribute("aria-modal", "true");
  const idTitulo = `karu-nova-nota-${(contador += 1)}`;
  dialogo.setAttribute("aria-labelledby", idTitulo);

  const cabecalho = document.createElement("div");
  cabecalho.className = "karu-dialogo-cabecalho";
  const titulo = document.createElement("h2");
  titulo.className = "karu-dialogo-titulo";
  titulo.id = idTitulo;
  titulo.textContent = VOZ.novaNotaTitulo;
  cabecalho.append(titulo);

  const corpo = document.createElement("div");
  corpo.className = "karu-dialogo-corpo";

  const campoOnde = criarCampoSeletor(
    "nova-nota-onde",
    VOZ.novaNotaOnde,
    opcoes.ambientes.map((amb) => ({ id: amb.id, rotulo: amb.rotulo })),
  );
  const campoTipo = criarCampoSeletor("nova-nota-tipo", VOZ.novaNotaTipo, TIPOS);

  const campoTitulo = criarCampoEntrada("nova-nota-titulo", VOZ.novaNotaTituloCampo, "text");
  const campoFonte = criarCampoEntrada("nova-nota-fonte", VOZ.novaNotaFonte, "text");
  const campoData = criarCampoEntrada("nova-nota-data", VOZ.novaNotaData, "date");
  campoFonte.entrada.maxLength = 4096;

  const aviso = criarAviso();
  const tipoEscolhido = (): TipoNovaNota => campoTipo.seletor.value as TipoNovaNota;
  const atualizarCampos = (): void => {
    const tipo = tipoEscolhido();
    campoTitulo.raiz.classList.toggle("karu-oculto", tipo === "registro");
    campoFonte.raiz.classList.toggle("karu-oculto", tipo !== "fonte");
    campoData.raiz.classList.toggle("karu-oculto", tipo !== "registro");
    aviso.limpar();
  };
  campoTipo.seletor.addEventListener("change", atualizarCampos);
  atualizarCampos();

  const criar = document.createElement("button");
  criar.type = "button";
  criar.className = "karu-botao karu-botao--ambar karu-nova-nota-criar";
  criar.textContent = VOZ.novaNotaCriar;
  const cancelar = document.createElement("button");
  cancelar.type = "button";
  cancelar.className = "karu-botao karu-nova-nota-cancelar";
  cancelar.textContent = VOZ.novaNotaCancelar;

  const acoes = document.createElement("div");
  acoes.className = "karu-dialogo-acoes";
  acoes.append(criar, cancelar);

  corpo.append(
    campoOnde.raiz, campoTipo.raiz, campoTitulo.raiz, campoFonte.raiz, campoData.raiz, aviso.raiz, acoes,
  );
  dialogo.append(cabecalho, corpo);
  fundo.append(dialogo);

  let cancelado = false;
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
  cancelar.addEventListener("click", fechar);

  const definirOcupado = (valor: boolean): void => {
    criar.disabled = valor;
    cancelar.disabled = valor;
    campoOnde.seletor.disabled = valor;
    campoTipo.seletor.disabled = valor;
    campoTitulo.entrada.disabled = valor;
    campoFonte.entrada.disabled = valor;
    campoData.entrada.disabled = valor;
    criar.textContent = valor ? VOZ.novaNotaCriando : VOZ.novaNotaCriar;
  };

  criar.addEventListener("click", () => {
    const tipo = tipoEscolhido();
    const ambiente = campoOnde.seletor.value;
    const ehRegistro = tipo === "registro";
    const campoPrincipal = ehRegistro ? campoData.entrada : campoTitulo.entrada;
    const valor = campoPrincipal.value.trim();
    if (!valor || !campoPrincipal.validity.valid) {
      aviso.mostrar(
        ehRegistro ? VOZ.novaNotaData : VOZ.novaNotaTituloCampo,
        ehRegistro ? VOZ.novaNotaSemData : VOZ.novaNotaSemTitulo,
      );
      campoPrincipal.focus();
      return;
    }

    let dados: DadosNovaNota;
    if (tipo === "registro") {
      dados = { ambiente, tipo, data: valor };
    } else if (tipo === "fonte") {
      dados = { ambiente, tipo, titulo: valor, fonte: campoFonte.entrada.value.trim() };
    } else {
      dados = { ambiente, tipo, titulo: valor };
    }
    aviso.limpar();
    definirOcupado(true);
    void opcoes
      .aoCriar(dados)
      .then((resultado) => {
        if (cancelado) return;
        if (resultado.ok) {
          fechar(); // o app abre a nota criada
          return;
        }
        definirOcupado(false);
        const mensagem = ehRegistro && resultado.falha === "repetida"
          ? VOZ.novaNotaRegistroRepetido
          : VOZ.erroEscrita[resultado.falha];
        aviso.mostrar(mensagem.titulo, mensagem.descricao);
        campoPrincipal.focus();
      })
      .catch(() => {
        if (cancelado) return;
        definirOcupado(false);
        aviso.mostrar(VOZ.erroEscrita.generica.titulo, VOZ.erroEscrita.generica.descricao);
      });
  });

  container.append(fundo);
  campoTitulo.entrada.focus();

  return () => {
    fechar();
  };
}
