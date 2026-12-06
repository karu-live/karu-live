import type { AmbienteArvoreApi, NotaResumoApi, PastaArvoreApi, RespostaArvoreCofre } from "./api";
import type { ResultadoWikilink } from "./markdown";

export interface IndiceNotasCofre {
  resolverWikilink(alvo: string): ResultadoWikilink;
  caminhoReal(caminho: string): string | undefined;
  listarCaminhos(): string[];
  listarNotas(): readonly NotaResumoApi[];
}

function normalizarChave(texto: string): string {
  return texto
    .trim()
    .replace(/\\/g, "/")
    .replace(/^\/+|\/+$/g, "")
    .replace(/\.md$/i, "")
    .toLowerCase();
}

function coletarNotasPasta(
  pasta: PastaArvoreApi,
  destino: Map<string, string>,
  porNome: Map<string, string>,
  todos: string[],
): void {
  for (const nota of pasta.notas) {
    todos.push(nota.caminho);
    destino.set(normalizarChave(nota.caminho), nota.caminho);
    const nomeBase = nota.caminho.split("/").pop() ?? nota.caminho;
    const chaveBase = normalizarChave(nomeBase);
    if (!porNome.has(chaveBase)) {
      porNome.set(chaveBase, nota.caminho);
    }
    const chaveTitulo = normalizarChave(nota.titulo);
    if (!porNome.has(chaveTitulo)) {
      porNome.set(chaveTitulo, nota.caminho);
    }
  }
  for (const sub of pasta.pastas) {
    coletarNotasPasta(sub, destino, porNome, todos);
  }
}

function coletarNotasAmbiente(
  amb: AmbienteArvoreApi,
  destino: Map<string, string>,
  porNome: Map<string, string>,
  todos: string[],
): void {
  for (const nota of amb.notas) {
    todos.push(nota.caminho);
    destino.set(normalizarChave(nota.caminho), nota.caminho);
    const nomeBase = nota.caminho.split("/").pop() ?? nota.caminho;
    const chaveBase = normalizarChave(nomeBase);
    if (!porNome.has(chaveBase)) {
      porNome.set(chaveBase, nota.caminho);
    }
    const chaveTitulo = normalizarChave(nota.titulo);
    if (!porNome.has(chaveTitulo)) {
      porNome.set(chaveTitulo, nota.caminho);
    }
  }
  for (const pasta of amb.pastas) {
    coletarNotasPasta(pasta, destino, porNome, todos);
  }
}

/** Cria um índice em memória a partir da resposta de `/api/v1/cofre/arvore` para resolver `[[wikilinks]]`. */
export function criarIndiceNotasCofre(arvore: RespostaArvoreCofre): IndiceNotasCofre {
  const porCaminho = new Map<string, string>();
  const porNome = new Map<string, string>();
  const todos: string[] = [];

  for (const amb of arvore.ambientes) {
    coletarNotasAmbiente(amb, porCaminho, porNome, todos);
  }
  const caminhosExatos = new Set(todos);
  const canonicos = new Map<string, Set<string>>();
  const alvos = new Map<string, Set<string>>();
  const registrar = (mapa: Map<string, Set<string>>, chave: string, caminho: string): void => {
    const destinos = mapa.get(chave) ?? new Set<string>(); destinos.add(caminho); mapa.set(chave, destinos);
  };
  for (const caminho of todos) registrar(canonicos, caminho.normalize("NFC"), caminho);
  const notas: NotaResumoApi[] = [];
  const adicionar = (nota: NotaResumoApi): void => {
    notas.push(nota);
    for (const chave of [nota.caminho, nota.caminho.split("/").pop() ?? "", nota.titulo]) {
      registrar(alvos, normalizarChave(chave).normalize("NFC"), nota.caminho);
    }
  };
  const visitar = (pasta: PastaArvoreApi | AmbienteArvoreApi): void => {
    pasta.notas.forEach(adicionar); pasta.pastas.forEach(visitar);
  };
  arvore.ambientes.forEach(visitar);
  const unico = (destinos: Set<string> | undefined): string | undefined =>
    destinos?.size === 1 ? destinos.values().next().value : undefined;

  return {
    caminhoReal(caminho: string): string | undefined {
      let candidato = caminho;
      for (let i = 0; i < 3; i += 1) {
        if (caminhosExatos.has(candidato)) return candidato;
        const canonico = unico(canonicos.get(candidato.normalize("NFC")));
        if (canonico) return canonico;
        if (!/%[0-9a-f]{2}/i.test(candidato)) break;
        try {
          candidato = decodeURIComponent(candidato);
        } catch {
          break;
        }
      }
      return undefined;
    },
    resolverWikilink(alvoBruto: string): ResultadoWikilink {
      const literal = alvoBruto.trim();
      const resolver = (alvo: string): string | undefined => {
        const completo = alvo.endsWith(".md") ? alvo : `${alvo}.md`;
        if (caminhosExatos.has(completo)) return completo;
        const canonico = unico(canonicos.get(completo.normalize("NFC")));
        if (canonico) return canonico;
        return unico(alvos.get(normalizarChave(alvo).normalize("NFC")));
      };
      const direto = resolver(literal);
      if (direto) return { existe: true, caminho: direto };
      const semAncora = literal.split("#")[0] ?? "";
      const nota = resolver(semAncora);
      if (nota) return { existe: true, caminho: nota };
      return { existe: false, caminho: semAncora.endsWith(".md") ? semAncora : `${semAncora}.md` };
    },

    listarNotas(): readonly NotaResumoApi[] {
      return notas;
    },

    listarCaminhos(): string[] {
      return [...todos];
    },
  };
}
