import { expect, it, vi } from "vitest";
import { montarBarraLateral } from "../../componentes/barra-lateral";
import { criarClienteHttpReal } from "../../nucleo/cliente-http";
import { criarEstado } from "../../nucleo/estado";
import { criarRoteadorHash } from "../../nucleo/roteador";
import { montarTelaFontes } from "../fontes";
import { criarMontadorTelaVinculos } from "../vinculos";
import { criarMontadorTelaInbox } from ".";

const flush = async (): Promise<void> => {
  await new Promise(resolve => setTimeout(resolve, 0));
  await new Promise(resolve => setTimeout(resolve, 0));
};

it("os dois controles do topo abrem as rotas e mostram dados com o cliente HTTP real", async () => {
  document.body.innerHTML = '<aside id="lateral"></aside><main id="leitura"></main>';
  window.location.hash = "#/inicio";
  const estado = criarEstado();
  const http = criarClienteHttpReal({ fetchImpl: async (input) => {
    const rota = String(input);
    if (rota === "/api/v1/inbox/itens") return new Response(JSON.stringify({ total: 1, itens: [{
      caminho: "inbox/captura.md", titulo: "Captura", texto: "Ideia de receita",
      origem: "telegram", criado: "2026-11-22T20:10:00", autor: "usuario1", em_proposta: false,
      versao: "a".repeat(64),
    }] }));
    if (rota === "/api/v1/propostas") return new Response(JSON.stringify({ propostas: [] }));
    if (rota.startsWith("/api/v1/recentes")) return new Response(JSON.stringify({ resultados: [{
      caminho: "fontes/Relatório.md", titulo: "Relatório", ambiente: "fontes", tipo: "fonte",
      criado: "2026-12-14T13:39", origem: "telegram",
    }] }));
    if (rota === "/api/v1/vinculos/reconciliacao") return new Response(JSON.stringify({ total_descartados: 0, alvos: [{
      caminho: "usuario1/areas/cozinha.md", titulo: "Cozinha", tipo: "area", editavel: true,
      secao: "## Referências e notas principais",
      pendencias: [{ nota: "usuario1/notas/receita.md", titulo: "Receita" }],
    }] }));
    if (rota.endsWith("/descartados")) return new Response(JSON.stringify({ descartados: [] }));
    throw new Error(rota);
  } });
  const leitura = document.getElementById("leitura") as HTMLElement;
  const roteador = criarRoteadorHash({
    estado, http, alvo: leitura,
    rotas: [
      { caminho: "/inicio", titulo: "Início", montar: (raiz) => { raiz.textContent = "Início"; } },
      { caminho: "/inbox", titulo: "Caixa de Entrada", montar: criarMontadorTelaInbox({
        aoAprovar: vi.fn(), aoRecusar: vi.fn(), aoDesfazer: vi.fn(), aoAtualizarContagem: vi.fn(),
      }) },
      { caminho: "/fontes", titulo: "Fontes", montar: montarTelaFontes },
      { caminho: "/vinculos", titulo: "Reconciliar Vínculos", montar: criarMontadorTelaVinculos(() => undefined) },
    ],
    naoEncontrada: vi.fn(),
  });
  const lateral = document.getElementById("lateral") as HTMLElement;
  const controle = montarBarraLateral(lateral, {
    estado, aoSelecionarNota: vi.fn(), aoNavegar: roteador.navegar,
  });
  roteador.iniciar();
  const botoes = lateral.querySelectorAll<HTMLButtonElement>(".karu-lateral-paineis button");
  expect(Array.from(botoes).map(b => b.id)).toEqual([
    "btn-sidebar-inbox", "btn-sidebar-fontes", "btn-sidebar-reconciliacao",
  ]);
  botoes[0]?.click();
  window.dispatchEvent(new HashChangeEvent("hashchange"));
  await flush();
  expect(leitura.querySelector("[data-tela='inbox']")?.textContent).toContain("Ideia de receita");
  botoes[1]?.click();
  window.dispatchEvent(new HashChangeEvent("hashchange"));
  await flush();
  expect(location.hash).toBe("#/fontes");
  expect(leitura.querySelector("[data-tela='fontes']")?.textContent).toContain("Relatório");
  botoes[2]?.click();
  window.dispatchEvent(new HashChangeEvent("hashchange"));
  await flush();
  expect(location.hash).toBe("#/vinculos");
  expect(leitura.querySelector(".reconciliacao-alvo")?.textContent).toContain("Receita");
  roteador.destruir();
  controle.destruir();
});
