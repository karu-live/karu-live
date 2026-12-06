import { afterEach, expect, it, vi } from "vitest";
import { criarEstado } from "../../nucleo/estado";
import type { ContextoTela } from "../../nucleo/roteador";
import { ErroClienteHttp } from "../../nucleo/cliente-http";
import { VOZ } from "../../voz";
import { criarMontadorTelaNota } from "./index";
const flush = (): Promise<void> => new Promise(resolve => setTimeout(resolve, 0));
const limpezas: (() => void)[] = [];
afterEach(() => { for (const limpar of limpezas.splice(0)) limpar(); vi.restoreAllMocks(); });
async function montar(
  arquivar = vi.fn(async (_caminho: string, _versao: string) => ({ titulo: "ideia" })),
  atualizar = vi.fn<() => void | Promise<void>>(),
) {
  const raiz = document.createElement("div"); const avisos = document.createElement("div"); document.body.replaceChildren(raiz, avisos);
  const navegar = vi.fn();
  const contexto: ContextoTela = { caminho: "/nota/usuario1/notas/ideia.md", estado: criarEstado({ pessoa: { id: "usuario1", ambiente: "usuario1", nome: "Usuario 1" } }), navegar,
    http: { requisitar: vi.fn(), enviar: vi.fn(), obter: vi.fn().mockResolvedValue({ status: 200, dados: {
      caminho: "usuario1/notas/ideia.md", corpo: "# Ideia\n\nTexto.", conteudo: "# Ideia\n\nTexto.", versao: "a".repeat(64),
      frontmatter: { tipo: "nota", ambiente: "usuario1", autor: "usuario1", criado: null, origem: null },
    } }) } };
  const limpar = criarMontadorTelaNota({
    aoArquivarNota: arquivar,
    aoNotaArquivada: atualizar,
    aoSalvarNota: vi.fn(),
    slotAviso: avisos,
  })(raiz, contexto);
  if (limpar) limpezas.push(limpar); await flush();
  return { raiz, avisos, navegar, atualizar, arquivar, botao: raiz.querySelector<HTMLButtonElement>(".karu-nota-arquivar") as HTMLButtonElement };
}
it("reproduz confirmação e cancela sem escrita ou navegação", async () => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false); const t = await montar(); t.botao.click();
  expect(t.botao.title).toBe(VOZ.notaArquivar);
  expect(confirm).toHaveBeenCalledWith('Deseja realmente arquivar a nota "ideia"?\n\n• Ela sairá da árvore lateral ativa e das buscas cotidianas.\n• O arquivo será movido com segurança para a pasta "arquivo/" do cofre.\n• Nada é apagado: o Usuario 1 consegue recuperá-la de lá.');
  expect(t.arquivar).not.toHaveBeenCalled(); expect(t.navegar).not.toHaveBeenCalled();
});
it("arquiva diretamente com versão, atualiza árvore e volta à visão inicial", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true); const t = await montar();
  expect(Array.from(t.raiz.querySelectorAll(".karu-nota-acoes button"), b => b.textContent)).toEqual(["🔊", "✏️", "🗑️"]);
  t.botao.click(); expect(t.avisos.textContent).toContain('Arquivando "ideia"...'); await flush();
  expect(t.arquivar).toHaveBeenCalledWith("usuario1/notas/ideia.md", "a".repeat(64));
  expect(t.atualizar).toHaveBeenCalledOnce(); expect(t.navegar).toHaveBeenCalledWith("/inicio");
  expect(t.avisos.textContent).toContain('🗑️ Nota "ideia" arquivada com sucesso!');
});
it("falha mantém a leitura e não atualiza nem navega", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  const t = await montar(vi.fn().mockRejectedValue(new ErroClienteHttp("conflito", "Conflito", 409, { detail: "A nota mudou." })));
  t.botao.click(); await flush(); expect(t.raiz.querySelector("h1")?.textContent).toBe("Ideia");
  expect(t.atualizar).not.toHaveBeenCalled(); expect(t.navegar).not.toHaveBeenCalled();
  expect(t.avisos.textContent).toContain("❌ Erro ao arquivar nota: A nota mudou.");
});
it("resposta tardia após sair da nota não navega", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  let resolver!: (r: { titulo: string }) => void;
  const t = await montar(vi.fn(() => new Promise(r => { resolver = r; })));
  t.botao.click(); limpezas.at(-1)?.(); resolver({ titulo: "ideia" }); await flush();
  expect(t.navegar).not.toHaveBeenCalled(); expect(t.atualizar).not.toHaveBeenCalled();
});

it("o botão do editor arquiva a nota e espera a árvore antes de navegar", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  let concluir!: () => void;
  const atualizar = vi.fn(() => new Promise<void>(resolve => { concluir = resolve; }));
  const t = await montar(undefined, atualizar);
  t.raiz.querySelector<HTMLButtonElement>(".karu-nota-editar")!.click();
  const arquivar = t.raiz.querySelector<HTMLButtonElement>(".karu-editor-arquivar")!;
  expect(arquivar.textContent).toBe(VOZ.editarArquivar);
  arquivar.click();
  await flush();
  expect(t.arquivar).toHaveBeenCalledWith("usuario1/notas/ideia.md", "a".repeat(64));
  expect(t.atualizar).toHaveBeenCalledOnce();
  expect(t.navegar).not.toHaveBeenCalled();
  concluir();
  await flush();
  expect(t.navegar).toHaveBeenCalledWith("/inicio");
});
