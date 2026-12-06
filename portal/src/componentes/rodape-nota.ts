/** Rodapé da leitura: informações da nota recolhidas e assinatura do Karu. */
import type { RespostaNotaCofre } from "../nucleo/api";
import { VOZ } from "../voz";

export function criarRodapeNota(nota: RespostaNotaCofre): HTMLElement {
  const rodape = document.createElement("footer");
  rodape.className = "karu-nota-rodape";

  const informacoes = document.createElement("details");
  informacoes.className = "karu-nota-informacoes";
  const resumo = document.createElement("summary");
  resumo.textContent = VOZ.notaInformacoes;
  const meta = document.createElement("dl");
  meta.className = "karu-nota-meta";
  const campos = [
    ["ambiente", VOZ.notaAmbiente, nota.frontmatter.ambiente],
    ["autor", VOZ.notaAutor, nota.frontmatter.autor],
  ] as const;
  for (const [campo, rotulo, valor] of campos) {
    const grupo = document.createElement("div");
    grupo.className = "karu-nota-meta-item";
    grupo.dataset["campo"] = campo;
    const dt = document.createElement("dt");
    dt.textContent = rotulo;
    const dd = document.createElement("dd");
    dd.textContent = valor ?? VOZ.notaSemValor;
    grupo.append(dt, dd);
    meta.append(grupo);
  }
  const caminho = document.createElement("p");
  caminho.className = "karu-nota-caminho";
  const codigo = document.createElement("code");
  codigo.textContent = nota.caminho;
  caminho.append(codigo);
  informacoes.append(resumo, meta, caminho);

  const assinatura = document.createElement("div");
  assinatura.className = "karu-nota-assinatura";
  const marca = document.createElement("img");
  marca.className = "karu-nota-rodape-marca";
  marca.src = "/marca/simbolo.png";
  marca.alt = "";
  marca.setAttribute("aria-hidden", "true");
  const texto = document.createElement("span");
  texto.textContent = VOZ.notaRodape;
  assinatura.append(marca, texto);
  rodape.append(assinatura, informacoes);
  return rodape;
}
