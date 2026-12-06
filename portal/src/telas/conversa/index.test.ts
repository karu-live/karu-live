import { beforeEach, describe, expect, it, vi } from "vitest";
import { criarEstado } from "../../nucleo/estado";
import type { ContextoTela } from "../../nucleo/roteador";
import { VOZ } from "../../voz";
import {
  criarMontadorTelaConversa,
  type ConversaApi,
  type EventoConversa,
  type MensagemApi,
  type OpcoesTelaConversa,
} from "./index";

const CONVERSA: ConversaApi = {
  id: "c1",
  titulo: "Fermentação",
  criada: "2026-11-19T12:00:00+00:00",
  atualizada: "2026-11-19T12:00:00+00:00",
  mensagens: [
    { id: 1, papel: "user", conteudo: "O que é fermentação?", acoes: [], quando: "" },
    {
      id: 2,
      papel: "assistant",
      conteudo: "Usa <b>leveduras</b>. 🦜",
      acoes: ["buscar: fermentacao"],
      quando: "",
    },
  ],
};

const PROPOSTA = {
  id: "p1",
  caminho: "usuario1/notas/X.md",
  diff: ["+a"],
  pediu_por: "usuario1",
  quando: "",
  pode_aprovar: true,
};

const REFERENCIA_PROPOSTA = { id: PROPOSTA.id, caminho: PROPOSTA.caminho };

function preparar(): { raiz: HTMLElement; contexto: ContextoTela } {
  document.body.innerHTML = '<div id="leitura"></div>';
  const raiz = document.getElementById("leitura") as HTMLElement;
  return {
    raiz,
    contexto: {
      caminho: "/conversa",
      estado: criarEstado(),
      http: {
        requisitar: async () => {
          throw new Error("não usado");
        },
        obter: async () => {
          throw new Error("não usado");
        },
        enviar: async () => {
          throw new Error("não usado");
        },
      },
      navegar: () => undefined,
    },
  };
}

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

function opcoes(parcial: Partial<OpcoesTelaConversa> = {}): OpcoesTelaConversa {
  return {
    listarConversas: async () => ({
      ok: true,
      conversas: [{ id: "c1", titulo: "Fermentação", criada: "", atualizada: "" }],
    }),
    carregarConversa: async () => ({ ok: true, conversa: CONVERSA }),
    criarConversa: async () => ({ ok: true, conversa: { ...CONVERSA, mensagens: [] } }),
    arquivarConversa: async () => ({ ok: true }),
    restaurarConversa: async () => ({ ok: true }),
    renomearConversa: async (_id, titulo) => titulo,
    desfazerComando: async () => null,
    enviarMensagem: async () => undefined,
    conversaInicial: "c1",
    ...parcial,
  };
}

async function montar(config: Partial<OpcoesTelaConversa> = {}): Promise<HTMLElement> {
  const { raiz, contexto } = preparar();
  criarMontadorTelaConversa(opcoes(config))(raiz, contexto);
  await flush();
  return raiz;
}

function enviar(raiz: HTMLElement, texto: string): void {
  const campo = raiz.querySelector(".karu-conversa-campo") as HTMLTextAreaElement;
  campo.value = texto;
  campo.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
}

describe("tela de conversa", () => {
  beforeEach(() => {
    preparar();
  });

  it("mostra a lista e as mensagens; HTML da IA aparece como texto", async () => {
    const raiz = await montar();

    expect(raiz.querySelectorAll(".karu-conversa-item")).toHaveLength(1);
    expect(raiz.querySelector(".karu-mensagem--user .karu-mensagem-corpo")?.textContent).toContain(
      "fermentação",
    );
    const resposta = raiz.querySelector(".karu-mensagem--assistant .karu-mensagem-corpo");
    expect(resposta?.textContent).toContain("<b>leveduras</b>");
    expect(resposta?.querySelector("b")).toBeNull();
    expect(raiz.querySelector(".karu-mensagem-acoes")?.textContent).toContain("buscar");
  });

  it("o texto aparece enquanto chega e o Parar cancela", async () => {
    let sinal: AbortSignal | undefined;
    let resolver: () => void = () => undefined;
    const enviarMensagem = vi.fn(
      (_id: string, _texto: string, aoEvento: (evento: EventoConversa) => void, s: AbortSignal) => {
        sinal = s;
        aoEvento({ tipo: "texto", delta: "A resposta " });
        aoEvento({ tipo: "texto", delta: "chegou." });
        return new Promise<void>((r) => {
          resolver = r;
        });
      },
    );

    const raiz = await montar({ enviarMensagem });
    enviar(raiz, "Oi");
    await flush();

    const bolhas = raiz.querySelectorAll(".karu-mensagem--assistant .karu-mensagem-corpo");
    expect(bolhas[bolhas.length - 1]?.textContent).toBe("A resposta chegou.");

    const parar = raiz.querySelector(".karu-conversa-parar") as HTMLButtonElement;
    expect(parar.classList.contains("karu-oculto")).toBe(false);
    parar.click();
    expect(sinal?.aborted).toBe(true);

    resolver();
    await flush();
  });

  it("no teto de custo, avisa com clareza", async () => {
    const enviarMensagem = vi.fn(
      async (_id: string, _texto: string, aoEvento: (evento: EventoConversa) => void) => {
        aoEvento({ tipo: "erro", falha: "custo" });
      },
    );
    const raiz = await montar({ enviarMensagem });
    enviar(raiz, "Oi");
    await flush();

    expect(raiz.querySelector(".karu-conversa-aviso--erro")?.textContent).toContain(VOZ.conversaCusto);
  });

  it("mostra o limite por pessoa e devolve o rascunho à barra", async () => {
    const mensagem = "Dê um instante para eu terminar. Depois, tente de novo.";
    const enviarMensagem = vi.fn(
      async (_id: string, _texto: string, aoEvento: (evento: EventoConversa) => void) => {
        aoEvento({ tipo: "limite", mensagem });
      },
    );
    const raiz = await montar({ enviarMensagem });
    enviar(raiz, "Meu rascunho");
    await flush();
    expect(raiz.querySelector(".karu-conversa-aviso--erro")?.textContent).toContain(mensagem);
    expect(raiz.querySelector("textarea")?.value).toBe("Meu rascunho");
    expect(raiz.querySelector(".karu-conversa-mensagens")?.textContent).not.toContain("Meu rascunho");
  });

  it("arquivar pede confirmação", async () => {
    const arquivarConversa = vi.fn(async () => ({ ok: true }));
    const raiz = await montar({ arquivarConversa });

    (raiz.querySelector(".karu-conversa-item-arquivar") as HTMLButtonElement).click();
    const sim = raiz.querySelector(".karu-conversa-arquivar-confirmar") as HTMLButtonElement;
    expect(sim).not.toBeNull();
    sim.click();
    await flush();

    expect(arquivarConversa).toHaveBeenCalledWith("c1");
  });

  it("renomeia no cabeçalho e ignora título automático antigo", async () => {
    let evento!: (valor: EventoConversa) => void;
    let concluir!: () => void;
    const renomearConversa = vi.fn(async (_id: string, titulo: string) => titulo);
    const raiz = await montar({
      renomearConversa,
      enviarMensagem: (_id, _texto, cb) => { evento = cb; return new Promise<void>(r => { concluir = r; }); },
    });
    enviar(raiz, "Pergunta");
    raiz.querySelector<HTMLButtonElement>(".karu-conversa-renomear")!.click();
    const form = raiz.querySelector<HTMLFormElement>(".karu-conversa-cabecalho form")!;
    form.querySelector("input")!.value = "Meu título";
    form.querySelector<HTMLButtonElement>("[type=submit]")!.click();
    await flush();
    evento({ tipo: "titulo", titulo: "Título automático atrasado" });
    concluir();
    expect(renomearConversa).toHaveBeenCalledWith("c1", "Meu título");
    expect(raiz.querySelector("h1")?.textContent).toBe("Meu título");
  });

  it("mostra o resultado do comando como sistema e desfaz pelo identificador salvo", async () => {
    const sistema: MensagemApi = {
      id: 12, papel: "system", conteudo: "Tarefa anotada.", acoes: [], quando: "", desfazivel: true,
    };
    const desfazerComando = vi.fn(async () => ({ ...sistema, conteudo: "Desfeito.", desfazivel: false }));
    const raiz = await montar({
      desfazerComando,
      enviarMensagem: async (_id, _texto, evento) => evento({ tipo: "comando", mensagem: sistema }),
    });
    enviar(raiz, "# revisar a tarefa");
    await flush();
    const bloco = raiz.querySelector(".karu-mensagem--system")!;
    expect(bloco.textContent).toContain("Sistema");
    expect(bloco.textContent).toContain("Tarefa anotada.");
    expect(raiz.querySelector(".karu-conversa-mensagens")?.textContent).not.toContain("# revisar");
    bloco.querySelector("button")!.click();
    await flush();
    expect(desfazerComando).toHaveBeenCalledExactlyOnceWith("c1", 12);
    expect(bloco.textContent).toContain("Desfeito.");
    expect(bloco.querySelector("button")).toBeNull();
  });

  it("mantém o rascunho quando o código é inválido e mostra a orientação", async () => {
    const raiz = await montar({
      enviarMensagem: async (_id, _texto, evento) =>
        evento({ tipo: "comando_invalido", mensagem: "Descreva a tarefa." }),
    });
    enviar(raiz, "#");
    await flush();
    expect(raiz.querySelector("textarea")?.value).toBe("#");
    expect(raiz.querySelector(".karu-conversa-aviso--erro")?.textContent).toBe("Descreva a tarefa.");
  });

  it("não apaga a próxima pergunta quando a resposta termina", async () => {
    let evento!: (e: EventoConversa) => void; let concluir!: () => void;
    let rascunho = "";
    const raiz = await montar({
      aoMudarRascunho: texto => { rascunho = texto; },
      enviarMensagem: (_id, _texto, cb) => { evento = cb; return new Promise<void>(r => { concluir = r; }); },
    });
    enviar(raiz, "Primeira pergunta");
    const campo = raiz.querySelector("textarea")!;
    campo.value = "Próxima pergunta"; campo.dispatchEvent(new Event("input"));
    evento({ tipo: "texto", delta: "**Resposta**" }); evento({ tipo: "fim" }); concluir(); await flush();
    expect(campo.value).toBe("Próxima pergunta"); expect(rascunho).toBe("Próxima pergunta");
    expect(raiz.querySelector(".karu-mensagem:last-child strong")?.textContent).toBe("Resposta");
  });

  it("Parar ignora texto e proposta atrasados e conserva a resposta parcial legível", async () => {
    let evento!: (e: EventoConversa) => void; let concluir!: () => void;
    const raiz = await montar({ enviarMensagem: (_id, _texto, cb) => {
      evento = cb; return new Promise<void>(r => { concluir = r; });
    } });
    enviar(raiz, "Pergunta"); evento({ tipo: "texto", delta: "**Parcial**" });
    (raiz.querySelector(".karu-conversa-parar") as HTMLButtonElement).click();
    evento({ tipo: "texto", delta: "TARDIO" }); evento({ tipo: "proposta", proposta: REFERENCIA_PROPOSTA });
    evento({ tipo: "fim" }); concluir(); await flush();
    expect(raiz.textContent).not.toContain("TARDIO"); expect(raiz.querySelector(".karu-proposta")).toBeNull();
    expect(raiz.querySelector(".karu-mensagem:last-child strong")?.textContent).toBe("Parcial");
    expect(raiz.querySelector("[role=status]")?.textContent).toBe(VOZ.conversaInterrompida);
  });

  it("trocar de conversa aborta a resposta antiga e ignora seus eventos e finalização", async () => {
    let evento!: (e: EventoConversa) => void; let concluir!: () => void; let sinal!: AbortSignal;
    const segunda = { ...CONVERSA, id: "c2", titulo: "Segunda conversa", mensagens: [] };
    const raiz = await montar({
      listarConversas: async () => ({ ok: true, conversas: [CONVERSA, segunda] }),
      carregarConversa: async id => ({ ok: true, conversa: id === "c1" ? CONVERSA : segunda }),
      enviarMensagem: (_id, _texto, cb, s) => { evento = cb; sinal = s; return new Promise<void>(r => { concluir = r; }); },
    });
    enviar(raiz, "Primeira");
    (raiz.querySelector('[data-id="c2"] .karu-conversa-item-abrir') as HTMLButtonElement).click();
    await flush(); expect(sinal.aborted).toBe(true);
    evento({ tipo: "texto", delta: "TARDIO" }); evento({ tipo: "proposta", proposta: REFERENCIA_PROPOSTA });
    evento({ tipo: "titulo", titulo: "Título antigo" }); concluir(); await flush();
    expect(raiz.querySelector("h1")?.textContent).toBe("Segunda conversa");
    expect(raiz.textContent).not.toContain("TARDIO"); expect(raiz.querySelector(".karu-proposta")).toBeNull();
    expect((raiz.querySelector("textarea") as HTMLTextAreaElement).disabled).toBe(false);
  });

  it("ignora leitura atrasada de outra conversa", async () => {
    let terminar!: (r: { ok: true; conversa: ConversaApi }) => void;
    const segunda = { ...CONVERSA, id: "c2", titulo: "Segunda conversa", mensagens: [] };
    const raiz = await montar({
      listarConversas: async () => ({ ok: true, conversas: [CONVERSA, segunda] }),
      carregarConversa: id => id === "c1" ? new Promise(r => { terminar = r; }) : Promise.resolve({ ok: true, conversa: segunda }),
    });
    (raiz.querySelector('[data-id="c2"] .karu-conversa-item-abrir') as HTMLButtonElement).click(); await flush();
    terminar({ ok: true, conversa: CONVERSA }); await flush();
    expect(raiz.querySelector("h1")?.textContent).toBe("Segunda conversa");
    expect(raiz.querySelector(".karu-mensagem--user")).toBeNull();
  });

  it("401 conserva a pergunta enviada e o novo rascunho antes de desmontar", async () => {
    let evento!: (e: EventoConversa) => void; let concluir!: () => void; let rascunho = "";
    const raiz = await montar({ aoMudarRascunho: texto => { rascunho = texto; }, enviarMensagem: (_id, _texto, cb) => {
      evento = cb; return new Promise<void>(r => { concluir = r; });
    } });
    enviar(raiz, "Pergunta enviada");
    const campo = raiz.querySelector("textarea")!; campo.value = "Próxima pergunta"; campo.dispatchEvent(new Event("input"));
    evento({ tipo: "erro", falha: "sessao" });
    expect(rascunho).toBe("Pergunta enviada\n\nPróxima pergunta");
    expect(campo.value).toBe(rascunho); concluir(); await flush();
  });

  it("cria uma única conversa no primeiro envio e retém a pergunta se a criação falhar", async () => {
    const criarConversa = vi.fn(async () => ({ ok: false as const, falha: "generica" as const }));
    const raiz = await montar({ conversaInicial: undefined, listarConversas: async () => ({ ok: true, conversas: [] }), criarConversa });
    enviar(raiz, "Primeira pergunta"); enviar(raiz, "Duplicada"); await flush();
    expect(criarConversa).toHaveBeenCalledOnce();
    // O segundo Enter não envia enquanto cria; o texto digitado continua junto ao pedido.
    expect((raiz.querySelector("textarea") as HTMLTextAreaElement).value).toBe("Primeira pergunta\n\nDuplicada");
    expect(raiz.querySelector("[role=alert]")).not.toBeNull();
  });

  it("Parar enquanto cria a primeira conversa impede o envio e restaura a pergunta", async () => {
    let concluir!: (r: { ok: true; conversa: ConversaApi }) => void;
    const enviarMensagem = vi.fn(async () => undefined);
    const raiz = await montar({ conversaInicial: undefined,
      listarConversas: async () => ({ ok: true, conversas: [] }),
      criarConversa: () => new Promise(r => { concluir = r; }), enviarMensagem,
    });
    enviar(raiz, "Pergunta inicial");
    (raiz.querySelector(".karu-conversa-parar") as HTMLButtonElement).click();
    concluir({ ok: true, conversa: { ...CONVERSA, mensagens: [] } }); await flush();
    expect(enviarMensagem).not.toHaveBeenCalled();
    expect((raiz.querySelector("textarea") as HTMLTextAreaElement).value).toBe("Pergunta inicial");
    expect(raiz.querySelector("[role=status]")?.textContent).toBe(VOZ.conversaInterrompida);
  });

  it("proposta do Karu não vira cartão na conversa: só avisa o painel para atualizar a contagem", async () => {
    const aoMudarProposta = vi.fn();
    const raiz = await montar({ aoMudarProposta,
      enviarMensagem: async (_id, _texto, cb) => { cb({ tipo: "proposta", proposta: REFERENCIA_PROPOSTA }); cb({ tipo: "fim" }); },
    });
    enviar(raiz, "Proponha uma alteração"); await flush();
    expect(raiz.querySelector(".karu-proposta")).toBeNull();
    expect(raiz.querySelector(".karu-conversa-propostas")).toBeNull();
    expect(raiz.querySelector(".karu-proposta-aprovar")).toBeNull();
    expect(aoMudarProposta).toHaveBeenCalled();
  });
});


describe("nota anexada e histórico compactado", () => {
  it("foca a conversa anexada sem enviar mensagem e consome a indicação", async () => {
    const enviar = vi.fn(async () => undefined); const consumir = vi.fn();
    const raiz = await montar({ obterNotaInjetada: () => ({ id: "c1", titulo: "Estudo" }), aoConsumirNotaInjetada: consumir, enviarMensagem: enviar });
    const campo = raiz.querySelector<HTMLTextAreaElement>("textarea")!;
    expect(campo.placeholder).toBe("Pergunte algo ao Karu sobre [[Estudo]]...");
    expect(document.activeElement).toBe(campo);
    expect(consumir).toHaveBeenCalledOnce(); expect(enviar).not.toHaveBeenCalled();
  });
  it("mostra o selo copiado da v1 abaixo da resposta", async () => {
    const raiz = await montar({ enviarMensagem: async (_id, _texto, evento) => {
      evento({ tipo: "historico_compactado", mensagensCobertas: 8 });
      expect(raiz.querySelector(".ws-chat-selo")).toBeNull();
      evento({ tipo: "texto", delta: "Resposta nova" }); evento({ tipo: "fim" });
    } });
    const campo = raiz.querySelector<HTMLTextAreaElement>("textarea")!;
    campo.value = "Continue"; campo.dispatchEvent(new Event("input", { bubbles: true }));
    raiz.querySelector<HTMLButtonElement>(".karu-conversa-enviar")!.click(); await flush();
    const selo = raiz.querySelector<HTMLElement>(".ws-chat-selo-ok")!;
    expect(selo.textContent).toBe("🗜️ A parte antiga da conversa foi resumida (8 mensagens). Nada foi apagado.");
    expect(selo.title).toBe("O resumo traz só as gravações com recibo.");
  });
});
