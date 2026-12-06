import { baseDoArmazenamento } from "../../nucleo/markdown";
import type { MontadorTela } from "../../nucleo/roteador";
import { VOZ } from "../../voz";

const PREFIXO = "/originais/";
const ESPERA_MS = 2500;
const CHAVE_PRINCIPAL = "karu.armazenamento.respondeu";

/** Este navegador já falou com o servidor local? Então é o dispositivo dos arquivos. */
function jaRespondeuAqui(): boolean {
  try {
    return localStorage.getItem(CHAVE_PRINCIPAL) === "1";
  } catch {
    return false;
  }
}

function lembrarQueRespondeu(): void {
  try {
    localStorage.setItem(CHAVE_PRINCIPAL, "1");
  } catch {
    // sem armazenamento local, o aviso fica na versão genérica
  }
}

/** Caminho relativo do original a partir da rota `/originais/<segmentos codificados>`. */
export function relativoDaRota(caminho: string): string | null {
  if (!caminho.startsWith(PREFIXO)) return caminho === "/originais" ? "" : null;
  try {
    const partes = caminho.slice(PREFIXO.length).split("/").map(decodeURIComponent);
    if (partes.some((p) => p === "." || p === ".." || p.includes("\\"))) return null;
    return partes.filter((p) => p !== "").join("/");
  } catch {
    return null;
  }
}

/** O servidor local responde? Só testa a conexão: o Portal nunca lê o que ele devolve. */
async function servidorLocalResponde(base: string, buscar: typeof fetch): Promise<boolean> {
  const controle = new AbortController();
  const relogio = setTimeout(() => controle.abort(), ESPERA_MS);
  try {
    await buscar(`${base}/`, { mode: "no-cors", cache: "no-store", signal: controle.signal });
    return true;
  } catch {
    return false;
  } finally {
    clearTimeout(relogio);
  }
}

/**
 * Mostra, na área de leitura, a pasta ou o arquivo que está no computador de quem navega.
 * A lista vem do servidor local (`karu armazenamento`) dentro de um quadro: o navegador a exibe,
 * mas o JavaScript do Portal não consegue ler o que há nele.
 */
export function montarTelaOriginais(buscar: typeof fetch = (...a) => fetch(...a)): MontadorTela {
  return (raiz, contexto) => {
    const relativo = relativoDaRota(contexto.caminho);
    const artigo = document.createElement("article");
    artigo.className = "karu-artigo karu-originais";
    artigo.dataset["tela"] = "originais";

    const titulo = document.createElement("h1");
    titulo.className = "karu-nota-titulo";
    titulo.textContent = VOZ.originaisTitulo;
    const caminho = document.createElement("p");
    caminho.className = "karu-originais-caminho";
    caminho.textContent = `/${relativo ?? ""}`;
    const corpo = document.createElement("div");
    corpo.className = "karu-originais-corpo";
    artigo.append(titulo, caminho, corpo);
    raiz.replaceChildren(artigo);

    if (relativo === null) {
      corpo.textContent = VOZ.originaisCaminhoInvalido;
      return;
    }

    corpo.textContent = VOZ.originaisProcurando;
    const base = baseDoArmazenamento();
    let ativo = true;
    void servidorLocalResponde(base, buscar).then((responde) => {
      if (!ativo) return;
      if (!responde) {
        const aviso = document.createElement("div");
        aviso.className = "karu-originais-aviso";
        aviso.setAttribute("role", "status");
        const texto = document.createElement("p");
        const dica = document.createElement("p");
        dica.className = "karu-originais-dica";
        if (jaRespondeuAqui()) {
          // Este navegador já falou com o servidor: ele está desligado, não é outro dispositivo.
          texto.textContent = VOZ.originaisServidorDesligado;
          dica.textContent = VOZ.originaisDicaServidor;
        } else {
          texto.textContent = VOZ.originaisForaDoComputador;
          dica.textContent = VOZ.originaisDicaServidor;
        }
        aviso.append(texto, dica);
        corpo.replaceChildren(aviso);
        return;
      }
      const quadro = document.createElement("iframe");
      lembrarQueRespondeu();
      quadro.className = "karu-originais-quadro";
      quadro.title = VOZ.originaisTitulo;
      quadro.referrerPolicy = "no-referrer";
      quadro.src = `${base}/${relativo.split("/").filter(Boolean).map(encodeURIComponent).join("/")}`;
      corpo.replaceChildren(quadro);
    });
    return () => {
      ativo = false;
    };
  };
}
