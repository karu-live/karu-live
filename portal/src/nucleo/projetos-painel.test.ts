import { expect, it } from "vitest";
import contrato from "../../../tests/contrato/fixtures/api-tarefas.json";
import type { BlocoAtivoApi } from "../telas/tarefas";
import { ordenarBlocosAtivos } from "./projetos-painel";

it("ordena blocos por tarefa atrasada, prazo da nota, título e caminho", () => {
  const base: BlocoAtivoApi = {
    caminho: "usuario1/projetos/base.md", titulo: "Base", ambiente: "usuario1",
    origem: "projeto", prazo: null, tarefas: [], abertas: 0,
  };
  const atrasado = {
    ...base, titulo: "Último", prazo: "2027-01-01",
    tarefas: [{
      ...contrato.avulsas[0]!, prazo: "2026-11-17", origem: "projeto", caminho: base.caminho,
    }],
    abertas: 1,
  };
  const cedo = { ...base, titulo: "Zebra", prazo: "2026-12-01" };
  const outro = { ...base, titulo: "Água", prazo: "2026-12-01" };
  const empate = { ...outro, caminho: "usuario1/projetos/agua.md" };
  expect(ordenarBlocosAtivos([base, cedo, outro, atrasado, empate], contrato.data))
    .toEqual([atrasado, empate, outro, cedo, base]);
});
