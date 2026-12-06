/**
 * Simulação física force-directed e renderização Canvas 2D do Mapa de Conexões.
 * Clone fiel dos parâmetros de física, desenho e interação de `karu-portal.js` da v1,
 * sem bibliotecas externas e lendo cores dos tokens CSS.
 */

import type { NoGrafoApi, RespostaGrafoApi } from "../../nucleo/grafo";

export interface ControleSimulacaoMapa {
  zoomIn(): void;
  zoomOut(): void;
  centralizar(): void;
  destruir(): void;
}

interface NoFisico {
  readonly id: string;
  readonly titulo: string;
  readonly ambiente: string;
  readonly cor: string;
  raio: number;
  conexoes: number;
  x: number;
  y: number;
  vx: number;
  vy: number;
}

interface ArestaFisica {
  readonly origem: NoFisico;
  readonly destino: NoFisico;
}

const CORES_AMBIENTE_FALLBACK = [
  "#5FA34A",
  "#F19E19",
  "#3AA6D0",
  "#8B5CF6",
] as const;

function lerToken(estilos: CSSStyleDeclaration, nome: string, fallback: string): string {
  const valor = estilos.getPropertyValue(nome).trim();
  return valor !== "" ? valor : fallback;
}

/** Atribui uma cor determinística da paleta oficial para cada ambiente (sem nomes fixos). */
export function resolverCorAmbiente(
  ambiente: string,
  ambientesOrdenados: readonly string[],
  estilos: CSSStyleDeclaration,
): string {
  if (ambiente === "compartilhado") {
    return lerToken(estilos, "--karu-grafo-cor-compartilhado", "#195CA0");
  }
  const pessoas = ambientesOrdenados.filter((a) => a !== "compartilhado");
  const idx = Math.max(0, pessoas.indexOf(ambiente));
  const slot = (idx % CORES_AMBIENTE_FALLBACK.length) + 1;
  return lerToken(
    estilos,
    `--karu-grafo-cor-${slot}`,
    CORES_AMBIENTE_FALLBACK[slot - 1] ?? "#3AA6D0",
  );
}

/** Inicia a simulação interativa do grafo dentro de `canvas` e devolve os controles. */
export function iniciarSimulacaoMapa(
  canvas: HTMLCanvasElement,
  grafo: RespostaGrafoApi,
  aoAbrirNota: (caminho: string) => void,
): ControleSimulacaoMapa {
  const documento = canvas.ownerDocument;
  const janela = documento.defaultView ?? window;
  const estilosRaiz = janela.getComputedStyle(documento.documentElement);
  const dpr = janela.devicePixelRatio || 1;
  const rectInicial = canvas.getBoundingClientRect();
  const larguraBase = rectInicial.width > 0 ? rectInicial.width : 800;
  const alturaBase = rectInicial.height > 0 ? rectInicial.height : 500;
  canvas.width = larguraBase * dpr;
  canvas.height = alturaBase * dpr;

  const ambientesOrdenados = Array.from(new Set(grafo.nos.map((n) => n.ambiente))).sort((a, b) =>
    a.localeCompare(b, "pt-BR"),
  );

  // 1. Nós físicos (distribuição determinística em espiral suave para evitar aglomeração)
  const nos: NoFisico[] = [];
  const mapaNos = new Map<string, NoFisico>();
  const raioMaxInit = Math.min(larguraBase, alturaBase) * 0.35;

  grafo.nos.forEach((item: NoGrafoApi, indice: number) => {
    const angulo = indice * 2.399963229728653; // ângulo áureo
    const fracao = grafo.nos.length > 1 ? Math.sqrt((indice + 1) / grafo.nos.length) : 0;
    const distInit = 30 + fracao * raioMaxInit;
    const no: NoFisico = {
      id: item.caminho,
      titulo: item.titulo || item.caminho.split("/").pop() || item.caminho,
      ambiente: item.ambiente,
      cor: resolverCorAmbiente(item.ambiente, ambientesOrdenados, estilosRaiz),
      raio: 2.8,
      conexoes: 0,
      x: Math.cos(angulo) * distInit,
      y: Math.sin(angulo) * distInit,
      vx: 0,
      vy: 0,
    };
    nos.push(no);
    mapaNos.set(no.id, no);
  });

  // 2. Arestas deduplicadas (mesmas medidas da v1: +0.22px por conexão até 6.5px)
  const arestas: ArestaFisica[] = [];
  const vistas = new Set<string>();
  for (const aresta of grafo.arestas) {
    const origem = mapaNos.get(aresta.origem);
    const destino = mapaNos.get(aresta.destino);
    if (!origem || !destino || origem === destino) continue;
    const chave = origem.id < destino.id ? `${origem.id}--${destino.id}` : `${destino.id}--${origem.id}`;
    if (vistas.has(chave)) continue;
    vistas.add(chave);
    arestas.push({ origem, destino });
    origem.raio = Math.min(origem.raio + 0.22, 6.5);
    destino.raio = Math.min(destino.raio + 0.22, 6.5);
    origem.conexoes += 1;
    destino.conexoes += 1;
  }

  let transform = {
    x: canvas.width / 2,
    y: canvas.height / 2,
    k: 0.95 * dpr,
  };

  let ctx: CanvasRenderingContext2D | null = null;
  try {
    ctx = canvas.getContext("2d");
  } catch {
    ctx = null;
  }

  let noSobCursor: NoFisico | null = null;
  let noArrastado: NoFisico | null = null;
  let arrastandoFundo = false;
  let inicioPan = { x: 0, y: 0 };
  let tempoInicioArraste = 0;
  let posInicioArraste = { x: 0, y: 0 };
  let rodando = true;
  let quadroId = 0;

  const agendar = (fn: () => void): number => {
    if (typeof janela.requestAnimationFrame === "function") {
      return janela.requestAnimationFrame(fn);
    }
    return 0;
  };

  const cancelarQuadro = (id: number): void => {
    if (id && typeof janela.cancelAnimationFrame === "function") {
      janela.cancelAnimationFrame(id);
    }
  };

  const tick = (): void => {
    if (!rodando) return;

    // Física idêntica à v1
    const repulsao = 1400;
    const comprimentoMola = 110;
    const kMola = 0.035;
    const gravidadeCentro = 0.005;

    for (const n of nos) {
      n.vx -= n.x * gravidadeCentro;
      n.vy -= n.y * gravidadeCentro;
    }

    for (let i = 0; i < nos.length; i += 1) {
      const n1 = nos[i]!;
      for (let j = i + 1; j < nos.length; j += 1) {
        const n2 = nos[j]!;
        const dx = n2.x - n1.x;
        const dy = n2.y - n1.y;
        const distSq = dx * dx + dy * dy;
        const dist = Math.sqrt(distSq) || 0.1;

        const distMin = n1.raio + n2.raio + 18;
        if (dist < distMin) {
          const sobreposicao = (distMin - dist) * 0.5;
          const nx = dx / dist;
          const ny = dy / dist;
          n1.vx -= nx * sobreposicao * 0.35;
          n1.vy -= ny * sobreposicao * 0.35;
          n2.vx += nx * sobreposicao * 0.35;
          n2.vy += ny * sobreposicao * 0.35;
          if (n1 !== noArrastado) {
            n1.x -= nx * sobreposicao * 0.5;
            n1.y -= ny * sobreposicao * 0.5;
          }
          if (n2 !== noArrastado) {
            n2.x += nx * sobreposicao * 0.5;
            n2.y += ny * sobreposicao * 0.5;
          }
        }

        if (distSq < 160000) {
          const forca = repulsao / (distSq + 120);
          const fx = (dx / dist) * forca;
          const fy = (dy / dist) * forca;
          n1.vx -= fx;
          n1.vy -= fy;
          n2.vx += fx;
          n2.vy += fy;
        }
      }
    }

    for (const e of arestas) {
      const dx = e.destino.x - e.origem.x;
      const dy = e.destino.y - e.origem.y;
      const dist = Math.sqrt(dx * dx + dy * dy) || 1;
      const forca = (dist - comprimentoMola) * kMola;
      const fx = (dx / dist) * forca;
      const fy = (dy / dist) * forca;
      e.origem.vx += fx;
      e.origem.vy += fy;
      e.destino.vx -= fx;
      e.destino.vy -= fy;
    }

    for (const n of nos) {
      if (n === noArrastado) continue;
      n.x += n.vx;
      n.y += n.vy;
      n.vx *= 0.85;
      n.vy *= 0.85;
    }

    if (ctx) {
      const estilos = janela.getComputedStyle(documento.documentElement);
      const corLinha = lerToken(estilos, "--karu-grafo-linha", "rgba(25, 92, 160, 0.16)");
      const corLinhaDestaque = lerToken(
        estilos,
        "--karu-grafo-linha-destaque",
        "rgba(16, 27, 56, 0.85)",
      );
      const corLinhaSuave = lerToken(
        estilos,
        "--karu-grafo-linha-suave",
        "rgba(100, 120, 150, 0.05)",
      );
      const corHaloAtivo = lerToken(estilos, "--karu-grafo-halo-ativo", "rgba(241, 158, 25, 0.35)");
      const corHaloVizinho = lerToken(
        estilos,
        "--karu-grafo-halo-vizinho",
        "rgba(58, 166, 208, 0.25)",
      );
      const corBordaNo = lerToken(estilos, "--karu-grafo-borda-no", "#ffffff");
      const corTooltipFundo = lerToken(estilos, "--karu-grafo-tooltip-fundo", "#ffffff");

      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.save();
      ctx.translate(transform.x, transform.y);
      ctx.scale(transform.k, transform.k);

      const vizinhos = new Set<string>();
      if (noSobCursor) {
        vizinhos.add(noSobCursor.id);
        for (const e of arestas) {
          if (e.origem === noSobCursor) vizinhos.add(e.destino.id);
          if (e.destino === noSobCursor) vizinhos.add(e.origem.id);
        }
      }

      for (const e of arestas) {
        const destaque = noSobCursor !== null && (e.origem === noSobCursor || e.destino === noSobCursor);
        const esmaecido = noSobCursor !== null && !destaque;
        ctx.beginPath();
        ctx.moveTo(e.origem.x, e.origem.y);
        ctx.lineTo(e.destino.x, e.destino.y);
        ctx.strokeStyle = destaque ? corLinhaDestaque : esmaecido ? corLinhaSuave : corLinha;
        ctx.lineWidth = destaque ? 2.5 : 1.2;
        ctx.stroke();
      }

      for (const n of nos) {
        const ativo = n === noSobCursor;
        const vizinho = vizinhos.has(n.id);
        const esmaecido = noSobCursor !== null && !ativo && !vizinho;

        ctx.save();
        ctx.globalAlpha = esmaecido ? 0.25 : 1.0;

        if (ativo || vizinho) {
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.raio + (4 * dpr) / transform.k, 0, Math.PI * 2);
          ctx.fillStyle = ativo ? corHaloAtivo : corHaloVizinho;
          ctx.fill();
        }

        ctx.beginPath();
        ctx.arc(n.x, n.y, n.raio, 0, Math.PI * 2);
        ctx.fillStyle = n.cor;
        ctx.fill();
        ctx.strokeStyle = corBordaNo;
        ctx.lineWidth = Math.max(1, (1.5 * dpr) / transform.k);
        ctx.stroke();
        ctx.restore();
      }

      if (noSobCursor) {
        ctx.save();
        const tamanhoFonte = (11.5 * dpr) / transform.k;
        ctx.font = `600 ${tamanhoFonte}px Inter, sans-serif`;
        ctx.textAlign = "center";
        ctx.textBaseline = "top";

        const deslocY = noSobCursor.raio + (5 * dpr) / transform.k;
        const larguraTexto = ctx.measureText(noSobCursor.titulo).width;
        const padX = (6 * dpr) / transform.k;
        const padY = (3 * dpr) / transform.k;
        const boxW = larguraTexto + padX * 2;
        const boxH = tamanhoFonte + padY * 2;

        ctx.fillStyle = corTooltipFundo;
        ctx.fillRect(noSobCursor.x - boxW / 2, noSobCursor.y + deslocY - padY, boxW, boxH);
        ctx.strokeStyle = noSobCursor.cor;
        ctx.lineWidth = Math.max(1, (1 * dpr) / transform.k);
        ctx.strokeRect(noSobCursor.x - boxW / 2, noSobCursor.y + deslocY - padY, boxW, boxH);
        ctx.fillStyle = noSobCursor.cor;
        ctx.fillText(noSobCursor.titulo, noSobCursor.x, noSobCursor.y + deslocY);
        ctx.restore();
      }

      ctx.restore();
    }

    quadroId = agendar(tick);
  };

  if (ctx) {
    quadroId = agendar(tick);
  }

  const telaParaMundo = (clientX: number, clientY: number): { x: number; y: number } => {
    const cRect = canvas.getBoundingClientRect();
    const canvasX = (clientX - cRect.left) * dpr;
    const canvasY = (clientY - cRect.top) * dpr;
    return {
      x: (canvasX - transform.x) / transform.k,
      y: (canvasY - transform.y) / transform.k,
    };
  };

  const encontrarNo = (mundoX: number, mundoY: number): NoFisico | null => {
    for (let i = nos.length - 1; i >= 0; i -= 1) {
      const n = nos[i]!;
      const dx = n.x - mundoX;
      const dy = n.y - mundoY;
      const raioAcerto = Math.max(n.raio + 4, (8 * dpr) / Math.max(transform.k, 0.2));
      if (dx * dx + dy * dy <= raioAcerto * raioAcerto) {
        return n;
      }
    }
    return null;
  };

  const aoMover = (e: MouseEvent): void => {
    const mundo = telaParaMundo(e.clientX, e.clientY);
    if (noArrastado) {
      noArrastado.x = mundo.x;
      noArrastado.y = mundo.y;
      noArrastado.vx = 0;
      noArrastado.vy = 0;
      return;
    }
    if (arrastandoFundo) {
      transform.x += (e.clientX - inicioPan.x) * dpr;
      transform.y += (e.clientY - inicioPan.y) * dpr;
      inicioPan = { x: e.clientX, y: e.clientY };
      return;
    }
    const encontrado = encontrarNo(mundo.x, mundo.y);
    if (encontrado !== noSobCursor) {
      noSobCursor = encontrado;
      canvas.style.cursor = noSobCursor ? "pointer" : "grab";
    }
  };

  const aoPressionar = (e: MouseEvent): void => {
    const mundo = telaParaMundo(e.clientX, e.clientY);
    const clicado = encontrarNo(mundo.x, mundo.y);
    tempoInicioArraste = Date.now();
    posInicioArraste = { x: e.clientX, y: e.clientY };
    if (clicado) {
      noArrastado = clicado;
      canvas.style.cursor = "grabbing";
    } else {
      arrastandoFundo = true;
      inicioPan = { x: e.clientX, y: e.clientY };
      canvas.style.cursor = "grabbing";
    }
  };

  const aoSoltar = (e: MouseEvent): void => {
    const dt = Date.now() - tempoInicioArraste;
    const dist = Math.hypot(e.clientX - posInicioArraste.x, e.clientY - posInicioArraste.y);
    if (noArrastado && dt < 350 && dist < 6) {
      const caminho = noArrastado.id;
      noArrastado = null;
      arrastandoFundo = false;
      aoAbrirNota(caminho);
      return;
    }
    noArrastado = null;
    arrastandoFundo = false;
    canvas.style.cursor = noSobCursor ? "pointer" : "grab";
  };

  const aoRolar = (e: WheelEvent): void => {
    e.preventDefault();
    const fator = e.deltaY < 0 ? 1.15 : 0.88;
    const cRect = canvas.getBoundingClientRect();
    const mouseX = (e.clientX - cRect.left) * dpr;
    const mouseY = (e.clientY - cRect.top) * dpr;
    const novoK = Math.min(Math.max(transform.k * fator, 0.25 * dpr), 4.5 * dpr);
    transform.x = mouseX - (mouseX - transform.x) * (novoK / transform.k);
    transform.y = mouseY - (mouseY - transform.y) * (novoK / transform.k);
    transform.k = novoK;
  };

  canvas.addEventListener("mousemove", aoMover);
  canvas.addEventListener("mousedown", aoPressionar);
  janela.addEventListener("mouseup", aoSoltar);
  canvas.addEventListener("wheel", aoRolar, { passive: false });

  let observador: ResizeObserver | undefined;
  if (typeof ResizeObserver !== "undefined") {
    observador = new ResizeObserver(() => {
      const nRect = canvas.getBoundingClientRect();
      if (nRect.width > 0 && nRect.height > 0) {
        canvas.width = nRect.width * dpr;
        canvas.height = nRect.height * dpr;
      }
    });
    observador.observe(canvas);
  }

  return {
    zoomIn(): void {
      transform.k = Math.min(transform.k * 1.25, 4.5 * dpr);
    },
    zoomOut(): void {
      transform.k = Math.max(transform.k * 0.8, 0.25 * dpr);
    },
    centralizar(): void {
      transform = {
        x: canvas.width / 2,
        y: canvas.height / 2,
        k: 0.95 * dpr,
      };
    },
    destruir(): void {
      rodando = false;
      cancelarQuadro(quadroId);
      observador?.disconnect();
      canvas.removeEventListener("mousemove", aoMover);
      canvas.removeEventListener("mousedown", aoPressionar);
      janela.removeEventListener("mouseup", aoSoltar);
      canvas.removeEventListener("wheel", aoRolar);
    },
  };
}
