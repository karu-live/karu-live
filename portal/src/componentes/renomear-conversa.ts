import { VOZ } from "../voz";

export function montarRenomearConversa(
  alvo: HTMLElement,
  botao: HTMLButtonElement,
  titulo: string | null,
  salvar: (titulo: string) => Promise<boolean>,
): void {
  const formulario = document.createElement("form");
  formulario.className = "karu-conversa-confirmar";
  const campo = document.createElement("input");
  campo.setAttribute("aria-label", VOZ.conversaNovoTitulo);
  campo.maxLength = 100;
  campo.required = true;
  campo.value = titulo ?? "";
  const confirmar = document.createElement("button");
  confirmar.type = "submit";
  confirmar.textContent = VOZ.conversaSalvarTitulo;
  const cancelar = document.createElement("button");
  cancelar.type = "button";
  cancelar.textContent = VOZ.conversaArquivarCancelar;
  const erro = document.createElement("span");
  erro.setAttribute("role", "alert");

  const fechar = (): void => {
    formulario.remove();
    botao.hidden = false;
    botao.focus();
  };
  cancelar.addEventListener("click", fechar);
  formulario.addEventListener("keydown", evento => {
    if (evento.key === "Escape") {
      evento.stopPropagation();
      if (!cancelar.disabled) fechar();
    }
  });
  formulario.addEventListener("submit", async evento => {
    evento.preventDefault();
    const novo = campo.value.trim();
    if (!novo || confirmar.disabled) return;
    campo.disabled = confirmar.disabled = cancelar.disabled = true;
    erro.textContent = "";
    if (await salvar(novo).catch(() => false)) {
      fechar();
    } else {
      erro.textContent = VOZ.conversaErroRenomear;
      campo.disabled = confirmar.disabled = cancelar.disabled = false;
      campo.focus();
    }
  });
  formulario.append(campo, confirmar, cancelar, erro);
  botao.hidden = true;
  alvo.append(formulario);
  campo.focus();
  campo.select();
}
