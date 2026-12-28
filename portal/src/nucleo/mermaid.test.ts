import { afterEach, describe, expect, it, vi } from "vitest";

const render = vi.fn();
const parse = vi.fn().mockResolvedValue(true);
vi.mock("mermaid", () => ({ default: { initialize: vi.fn(), render, parse } }));

import { renderizarMermaid } from "./mermaid";

function bloco(): HTMLElement {
  const pre = document.createElement("pre");
  pre.textContent = "graph TD; A-->B";
  document.body.append(pre);
  return pre;
}

afterEach(() => {
  document.body.replaceChildren();
  render.mockReset();
});

describe("renderizarMermaid", () => {
  it("troca o bloco pelo svg, sem estilo em linha", async () => {
    render.mockResolvedValue({
      svg: '<svg xmlns="http://www.w3.org/2000/svg"><style>.a{fill:red}</style><g class="a" style="stroke:blue"></g></svg>',
    });
    const pre = bloco();
    await renderizarMermaid(pre, "graph TD; A-->B");
    expect(document.querySelector("figure.karu-diagrama svg")).not.toBeNull();
    expect(document.querySelector("pre")).toBeNull();
    expect(document.querySelector("style")).toBeNull();
    expect(document.querySelector("[style]")?.getAttribute("style") ?? "").not.toContain("{");
  });

  it("desenha o svg com `<br>` nos rótulos, que não é XML bem formado (Mermaid 12)", async () => {
    render.mockResolvedValue({
      svg: '<svg xmlns="http://www.w3.org/2000/svg"><g><foreignObject><p>Passo 1<br>Fundação</p></foreignObject></g></svg>',
    });
    await renderizarMermaid(bloco(), "graph TD; A-->B");
    expect(document.querySelector("figure.karu-diagrama svg")).not.toBeNull();
    expect(document.querySelector("figure svg p")?.textContent).toBe("Passo 1Fundação");
    expect(document.querySelector(".karu-diagrama-erro")).toBeNull();
  });

  it("não deixa script, quadro nem atributo de evento do svg", async () => {
    render.mockResolvedValue({
      svg:
        '<svg xmlns="http://www.w3.org/2000/svg" onload="x()"><script>x()</script>' +
        '<g onclick="x()"><a href="javascript:x()"><text>oi</text></a></g></svg>',
    });
    await renderizarMermaid(bloco(), "graph TD; A-->B");
    const svg = document.querySelector("figure svg");
    expect(svg).not.toBeNull();
    expect(svg?.querySelector("script")).toBeNull();
    expect(svg?.getAttribute("onload")).toBeNull();
    expect(svg?.querySelector("g")?.getAttribute("onclick")).toBeNull();
    expect(svg?.querySelector("a")?.getAttribute("href")).toBeNull();
    expect(svg?.textContent).toContain("oi");
  });

  it("resposta sem svg mantém o código e mostra aviso", async () => {
    render.mockResolvedValue({ svg: "<p>nada</p>" });
    await renderizarMermaid(bloco(), "graph TD; A-->B");
    expect(document.querySelector("pre")).not.toBeNull();
    expect(document.querySelector(".karu-diagrama-erro")).not.toBeNull();
  });

  it("diagrama inválido mantém o código e mostra aviso", async () => {
    render.mockRejectedValue(new Error("sintaxe"));
    await renderizarMermaid(bloco(), "isto não é mermaid");
    expect(document.querySelector("pre")).not.toBeNull();
    expect(document.querySelector(".karu-diagrama-erro")?.textContent).toContain("Não consegui");
  });
});
