// @vitest-environment jsdom
// Usa a biblioteca de verdade (sem mock): barra uma atualização do mermaid que deixe de aceitar
// os diagramas que as notas usam. O desenho em si (SVG) precisa de navegador e não é coberto aqui.
import { describe, expect, it } from "vitest";

describe("mermaid real", () => {
  it("aceita os tipos de diagrama comuns e rejeita texto que não é diagrama", async () => {
    const { default: mermaid } = await import("mermaid");
    mermaid.initialize({ startOnLoad: false, securityLevel: "strict" });
    const validos = [
      "graph TD; A-->B",
      "flowchart LR\nX-->Y",
      "sequenceDiagram\nA->>B: oi",
      'pie\n"a": 1\n"b": 2',
    ];
    for (const diagrama of validos) {
      expect(await mermaid.parse(diagrama)).toBeTruthy();
    }
    await expect(mermaid.parse("isto não é mermaid")).rejects.toBeDefined();
  });
});
