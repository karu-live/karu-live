import { afterEach, describe, expect, it, vi } from "vitest";
import type { RespostaArvoreCofre, RespostaNotaCofre } from "../../nucleo/api";
import { criarClienteHttpReal } from "../../nucleo/cliente-http";
import { criarEstado } from "../../nucleo/estado";
import { marcarTarefaEscrita, salvarNotaEscrita } from "../../nucleo/escrita";
import { criarIndiceNotasCofre } from "../../nucleo/indice-cofre";
import { criarMontadorTelaNota } from "./index";

function arvoreCom(caminhos: readonly string[]): RespostaArvoreCofre {
  const pastas = new Map<string, string[]>();
  for (const caminho of caminhos) {
    const pasta = caminho.split("/")[1]!;
    pastas.set(pasta, [...(pastas.get(pasta) ?? []), caminho]);
  }
  return { ambientes: [{
    nome: "usuario1", estado: "pessoa", pessoa: null, notas: [],
    pastas: Array.from(pastas, ([nome, notas]) => ({
      nome, caminho: `usuario1/${nome}`, pastas: [],
      notas: notas.map(caminho => ({ caminho, titulo: "Café — verão" })),
    })),
  }] };
}

const pares = [
  ["usuario1/notas/Café — verão.md", "usuario1/notas/café — verão.md"],
  ["usuario1/Notas/Café — verão.md", "usuario1/notas/Café — verão.md"],
];
const cenarios = pares.flatMap((par, familia) => [false, true].flatMap(inverter =>
  [0, 1, 2].flatMap(escapes => [false, true].map(nfd => ({ familia, inverter, escapes, nfd, caminhos: inverter ? [...par].reverse() : par }))),
));
const aguardar = () => new Promise(resolve => setTimeout(resolve, 0));
const limpezas: (() => void)[] = [];
afterEach(() => { for (const limpar of limpezas.splice(0)) limpar(); document.body.replaceChildren(); });

describe("identidade exata do caminho da nota", () => {
  it.each(cenarios)(
    "abre, marca e edita cada arquivo distinto (família $familia, inversão $inverter, escapes $escapes)",
    async ({ caminhos, escapes, nfd }) => {
      const indice = criarIndiceNotasCofre(arvoreCom(caminhos));
      const notas = new Map<string, RespostaNotaCofre>(caminhos.map((caminho, i) => {
        const corpo = `# Café — verão\n\nTexto exclusivo ${i}.\n\n- [ ] Revisar ${i}`;
        return [caminho, {
          caminho, corpo, versao: String(i + 1).repeat(64),
          conteudo: `---\ntipo: nota\nambiente: usuario1\nautor: usuario1\ncriado: 2026-11-21\norigem: portal\n---\n\n${corpo}`,
          frontmatter: { tipo: "nota", ambiente: "usuario1", autor: "usuario1", criado: "2026-11-21", origem: "portal" },
        }];
      }));
      const lidos: string[] = [];
      const escritos: { metodo: string; caminho: string }[] = [];
      const http = criarClienteHttpReal({ fetchImpl: async (input, init) => {
        const url = new URL(String(input), "http://localhost/");
        if (init?.method === "PUT" || init?.method === "POST") {
          const pedido = JSON.parse(String(init.body)) as { caminho: string; versao: string; conteudo?: string };
          escritos.push({ metodo: init.method, caminho: pedido.caminho });
          const nota = notas.get(pedido.caminho)!;
          expect(pedido.versao).toBe(nota.versao);
          if (pedido.conteudo) notas.set(pedido.caminho, { ...nota, conteudo: pedido.conteudo });
          return Response.json({ caminho: pedido.caminho, versao: nota.versao, recibo: null, alterou: true });
        }
        const caminho = url.searchParams.get("caminho")!;
        lidos.push(caminho);
        return Response.json(notas.get(caminho));
      } });
      const montar = criarMontadorTelaNota({
        obterIndice: () => indice,
        aoMarcarTarefa: (caminho, texto, linha, versao, concluida) =>
          marcarTarefaEscrita(http, { caminho, texto, linha, versao, concluida }),
        aoSalvarNota: (caminho, conteudo, versao) => salvarNotaEscrita(http, caminho, conteudo, versao),
      });
      for (const [i, caminho] of caminhos.entries()) {
        const raiz = document.createElement("main"); document.body.append(raiz);
        const link = indice.resolverWikilink(`${caminho.replace(/\.md$/, "")}#Tarefas`);
        expect(link.caminho).toBe(caminho);
        let rota = nfd ? link.caminho.normalize("NFD") : link.caminho;
        for (let n = 0; n < escapes; n++) rota = rota.split("/").map(encodeURIComponent).join("/");
        const inicioLeituras = lidos.length;
        const limpar = montar(raiz, { caminho: `/nota/${rota}`, estado: criarEstado(), http, navegar: vi.fn() });
        if (limpar) limpezas.push(limpar);
        await aguardar();
        expect(raiz.querySelector('[data-tela="nota"]')?.getAttribute("data-caminho")).toBe(caminho);
        expect(raiz.textContent).toContain(`Texto exclusivo ${i}.`);
        raiz.querySelector<HTMLInputElement>(".karu-item-tarefa-caixa")!.click(); await aguardar();
        raiz.querySelector<HTMLButtonElement>(".karu-nota-editar")!.click();
        const area = raiz.querySelector<HTMLTextAreaElement>("textarea")!;
        expect(area.value).toBe(notas.get(caminho)!.conteudo);
        const outro = caminhos.find(outro => outro !== caminho)!;
        const outroAntes = notas.get(outro)!.conteudo;
        area.value += "\nAlteração humana."; area.dispatchEvent(new Event("input", { bubbles: true }));
        raiz.querySelector<HTMLButtonElement>(".karu-editor-salvar")!.click(); await aguardar();
        expect(lidos.slice(inicioLeituras)).toEqual([caminho, caminho]);
        expect(escritos.slice(-2)).toEqual([{ metodo: "POST", caminho }, { metodo: "PUT", caminho }]);
        expect(notas.get(caminho)!.conteudo).toContain("Alteração humana.");
        expect(notas.get(outro)!.conteudo).toBe(outroAntes);
        if (limpar) limpar(); raiz.remove();
      }
    },
  );

  it("não aproxima a caixa, a extensão nem separadores de uma rota inexistente", () => {
    const caminho = pares[0]![0]!;
    const indice = criarIndiceNotasCofre(arvoreCom([caminho]));
    expect(indice.caminhoReal(caminho)).toBe(caminho);
    for (const inexistente of [caminho.toUpperCase(), caminho.replace(/\.md$/, ""), `/${caminho}`, caminho.replaceAll("/", "\\")]) {
      expect(indice.caminhoReal(inexistente)).toBeUndefined();
    }
    const ambiguo = criarIndiceNotasCofre(arvoreCom(pares[0]!));
    expect(ambiguo.caminhoReal("usuario1/notas/CAFÉ — verão.md")).toBeUndefined();
    expect(ambiguo.caminhoReal("usuario1/notas/CAF%C3%89%20%E2%80%94%20ver%C3%A3o.md")).toBeUndefined();
  });
});
