import { beforeEach, describe, expect, it, vi } from "vitest";
import { VOZ } from "../voz";
import { montarAvisoConvite, type AvisoConviteApi } from "./aviso-convite";

const AVISO: AvisoConviteApi = {
  id: "a".repeat(32),
  por: "usuario1",
  por_nome: "Usuário 1",
  em: "2026-11-19T12:00:00Z",
  expira: "2026-11-26T12:00:00Z",
};

function preparar(): HTMLElement {
  document.body.innerHTML = '<div id="topo"></div>';
  return document.getElementById("topo") as HTMLElement;
}

describe("montarAvisoConvite", () => {
  beforeEach(() => {
    preparar();
  });

  it("diz quem gerou, quando, e o que fazer se não pediu", () => {
    const topo = preparar();
    const limpar = montarAvisoConvite(topo, { aviso: AVISO });

    const aviso = topo.querySelector(".karu-aviso-convite") as HTMLElement;
    expect(aviso).not.toBeNull();
    expect(aviso.getAttribute("role")).toBe("status");
    expect(topo.querySelector(".karu-aviso-convite-titulo")?.textContent).toBe(
      VOZ.avisoConviteTitulo,
    );
    expect(aviso.textContent).toContain("Usuário 1");
    expect(aviso.textContent).toContain("19/11/2026");
    expect(aviso.textContent).toContain(VOZ.avisoConviteAlerta);

    limpar();
    expect(topo.querySelector(".karu-aviso-convite")).toBeNull();
  });

  it('"Entendi" some com o aviso e marca como visto', () => {
    const topo = preparar();
    const aoDispensar = vi.fn();
    montarAvisoConvite(topo, { aviso: AVISO, aoDispensar });

    const ok = topo.querySelector(".karu-aviso-convite-ok") as HTMLButtonElement;
    expect(ok.textContent).toBe(VOZ.avisoConviteOk);
    ok.click();

    expect(topo.querySelector(".karu-aviso-convite")).toBeNull();
    expect(aoDispensar).toHaveBeenCalledTimes(1);
  });
});
