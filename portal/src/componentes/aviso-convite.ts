/**
 * O aviso de convite para a pessoa-alvo, depois de entrar: quem gerou, quando, e o que fazer se não
 * foi ela que pediu. O botão "Entendi" marca como visto (o `aoDispensar` é o Agy que liga).
 */

import { formatarDataIso } from "./acesso";
import { VOZ } from "../voz";

/** O `aviso_convite` que o `GET /api/v1/sessao` devolve. */
export interface AvisoConviteApi {
  readonly id: string;
  readonly por: string;
  readonly por_nome: string;
  readonly em: string;
  readonly expira: string;
}

export interface OpcoesAvisoConvite {
  readonly aviso: AvisoConviteApi;
  /** Marca o aviso como visto (`POST /api/v1/sessao/convites/visto`). */
  readonly aoDispensar?: () => void;
}

/** Monta o aviso dentro de `container` e devolve a limpeza. */
export function montarAvisoConvite(
  container: HTMLElement,
  opcoes: OpcoesAvisoConvite,
): () => void {
  const aviso = document.createElement("aside");
  aviso.className = "karu-aviso-convite";
  aviso.dataset["aviso"] = "convite";
  aviso.setAttribute("role", "status");
  aviso.setAttribute("aria-live", "polite");

  const texto = document.createElement("div");
  texto.className = "karu-aviso-convite-texto";

  const titulo = document.createElement("strong");
  titulo.className = "karu-aviso-convite-titulo";
  titulo.textContent = VOZ.avisoConviteTitulo;

  const corpo = document.createElement("p");
  corpo.className = "karu-aviso-convite-corpo";
  const quem = document.createElement("strong");
  quem.textContent = opcoes.aviso.por_nome;
  corpo.append(
    quem,
    document.createTextNode(
      ` ${VOZ.avisoConviteGerou} ${formatarDataIso(opcoes.aviso.em)}. ${VOZ.avisoConviteAlerta}`,
    ),
  );

  texto.append(titulo, corpo);

  const ok = document.createElement("button");
  ok.type = "button";
  ok.className = "karu-botao karu-aviso-convite-ok";
  ok.textContent = VOZ.avisoConviteOk;
  const dispensar = (): void => {
    aviso.remove();
    opcoes.aoDispensar?.();
  };
  ok.addEventListener("click", dispensar);

  aviso.append(texto, ok);
  container.append(aviso);

  return () => {
    aviso.remove();
  };
}
