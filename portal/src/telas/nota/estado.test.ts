import { afterEach, expect, it, vi } from "vitest";
import { criarEstado } from "../../nucleo/estado";
import type { ContextoTela } from "../../nucleo/roteador";
import { ErroClienteHttp } from "../../nucleo/cliente-http";
import { VOZ } from "../../voz";
import { criarMontadorTelaNota } from "./index";

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));
const limpezas: (() => void)[] = [];
afterEach(() => { for (const limpar of limpezas.splice(0)) limpar(); vi.restoreAllMocks(); });

const VERSAO = "a".repeat(64);

async function montar(opcoes: {
  caminho?: string;
  status?: string | null;
  definir?: (caminho: string, versao: string, status: "ativo" | "inativo") => Promise<{ recibo: string | null }>;
  desfazer?: (recibo: string) => Promise<{ ok: boolean }>;
} = {}) {
  const caminho = opcoes.caminho ?? "usuario1/projetos/reforma.md";
  const raiz = document.createElement("div");
  const avisos = document.createElement("div");
  document.body.replaceChildren(raiz, avisos);
  const definir = vi.fn(opcoes.definir ?? (async () => ({ recibo: "r1" })));
  const mudou = vi.fn<() => void | Promise<void>>();
  const desfazer = vi.fn(opcoes.desfazer ?? (async () => ({ ok: true })));
  const obter = vi.fn().mockResolvedValue({ status: 200, dados: {
    caminho, corpo: "# Reforma\n\nTexto.", conteudo: "# Reforma\n\nTexto.", versao: VERSAO,
    frontmatter: { tipo: "projeto", ambiente: "usuario1", autor: "usuario1", criado: null, origem: null,
      ...(opcoes.status === undefined ? {} : { status: opcoes.status }) },
  } });
  const contexto: ContextoTela = { caminho: `/nota/${caminho}`, navegar: vi.fn(),
    estado: criarEstado({ pessoa: { id: "usuario1", ambiente: "usuario1", nome: "Usuario 1" } }),
    http: { requisitar: vi.fn(), enviar: vi.fn(), obter } };
  const limpar = criarMontadorTelaNota({
    aoDefinirEstado: definir, aoEstadoMudou: mudou, aoDesfazerTarefa: desfazer,
    aoSalvarNota: vi.fn(), slotAviso: avisos,
  })(raiz, contexto);
  if (limpar) limpezas.push(limpar);
  await flush();
  return { raiz, avisos, definir, mudou, desfazer, obter,
    botao: () => raiz.querySelector<HTMLButtonElement>(".karu-nota-estado") };
}

it("projeto ativo mostra o botão de desativar e manda o pedido com a versão lida", async () => {
  const t = await montar({ status: "ativo" });
  expect(t.botao()?.title).toBe(VOZ.notaDesativar);
  expect(t.botao()?.dataset["estado"]).toBe("ativo");
  t.botao()?.click();
  await flush();
  expect(t.definir).toHaveBeenCalledWith("usuario1/projetos/reforma.md", VERSAO, "inativo");
  expect(t.mudou).toHaveBeenCalledOnce();
  expect(t.avisos.textContent).toContain(VOZ.notaDesativada("reforma"));
  expect(t.obter).toHaveBeenCalledTimes(2); // recarrega a nota depois de mudar
});

it("sem status no cabeçalho o projeto conta como ativo", async () => {
  const t = await montar({});
  expect(t.botao()?.dataset["estado"]).toBe("ativo");
});

it.each(["inativo", "Inativo", "pausado", "Concluído"])(
  "projeto %s mostra o botão de reativar",
  async (status) => {
    const t = await montar({ status });
    expect(t.botao()?.title).toBe(VOZ.notaReativar);
    t.botao()?.click();
    await flush();
    expect(t.definir).toHaveBeenCalledWith("usuario1/projetos/reforma.md", VERSAO, "ativo");
    expect(t.avisos.textContent).toContain(VOZ.notaReativada("reforma"));
  },
);

it("área também tem o botão", async () => {
  const t = await montar({ caminho: "usuario1/areas/saude.md", status: "ativo" });
  expect(t.botao()).not.toBeNull();
});

it.each([
  ["usuario1/notas/ideia.md", "ativo"],
  ["usuario1/projetos.md", "ativo"],
  ["usuario1/projetos/reforma.md", "arquivado"],
])("%s (%s) não tem o botão", async (caminho, status) => {
  const t = await montar({ caminho, status });
  expect(t.botao()).toBeNull();
});

it("o aviso oferece desfazer e o desfazer recarrega árvore e nota", async () => {
  const t = await montar({ status: "ativo" });
  t.botao()?.click();
  await flush();
  const desfazer = Array.from(t.avisos.querySelectorAll("button")).find((b) => b.textContent === VOZ.marcarDesfazer);
  expect(desfazer).toBeDefined();
  desfazer?.click();
  await flush();
  expect(t.desfazer).toHaveBeenCalledWith("r1");
  expect(t.mudou).toHaveBeenCalledTimes(2);
  expect(t.avisos.textContent).toContain(VOZ.marcarDesfeito);
});

it("erro do servidor aparece no aviso e não recarrega a árvore", async () => {
  const t = await montar({
    status: "ativo",
    definir: async () => { throw new ErroClienteHttp("conflito", "Conflito", 409, { detail: "A nota mudou." }); },
  });
  t.botao()?.click();
  await flush();
  expect(t.avisos.textContent).toContain(VOZ.notaEstadoErro("A nota mudou."));
  expect(t.mudou).not.toHaveBeenCalled();
});
