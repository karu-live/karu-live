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

  it("não executa scripts do svg", async () => {
    render.mockResolvedValue({
      svg: '<svg xmlns="http://www.w3.org/2000/svg"><g onclick="x()"></g></svg>',
    });
    await renderizarMermaid(bloco(), "graph TD; A-->B");
    expect(document.querySelector("figure svg")).not.toBeNull();
  });

  it("diagrama inválido mantém o código e mostra aviso", async () => {
    render.mockRejectedValue(new Error("sintaxe"));
    await renderizarMermaid(bloco(), "isto não é mermaid");
    expect(document.querySelector("pre")).not.toBeNull();
    expect(document.querySelector(".karu-diagrama-erro")?.textContent).toContain("Não consegui");
  });
});
