import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { montarLeitorNota, sanitizarTextoParaFala } from "./leitor-nota";
import { VOZ } from "../voz";

class AudioFalso {
  static instancias: AudioFalso[] = [];
  paused = false;
  onended: (() => void) | null = null;
  onerror: (() => void) | null = null;
  play = vi.fn(async () => { this.paused = false; });
  pause = vi.fn(() => { this.paused = true; });
  removeAttribute = vi.fn(() => { this.src = ""; });
  constructor(public src: string) { AudioFalso.instancias.push(this); }
}

let leitor: ReturnType<typeof montarLeitorNota>;
let artigo: HTMLElement;
let botao: HTMLButtonElement;
const avisar = vi.fn();
const buscar = vi.fn<typeof fetch>();
const criarUrl = vi.fn(() => "blob:audio-local");
const liberarUrl = vi.fn();
const mp3 = (): Response => new Response("mp3", { headers: { "Content-Type": "audio/mpeg" } });
const ultimo = (): AudioFalso => AudioFalso.instancias.at(-1) as AudioFalso;
const aguardarAudio = (quantidade: number) => vi.waitFor(() => expect(AudioFalso.instancias).toHaveLength(quantidade));
const clicar = (titulo: string): void => { (artigo.querySelector(`[title="${titulo}"]`) as HTMLButtonElement).click(); };
const pedido = (): unknown => JSON.parse(String(buscar.mock.calls.at(-1)?.[1]?.body));

beforeEach(() => {
  AudioFalso.instancias = []; avisar.mockClear(); localStorage.clear();
  buscar.mockReset().mockImplementation(async () => mp3());
  criarUrl.mockClear(); liberarUrl.mockClear();
  vi.stubGlobal("Audio", AudioFalso);
  vi.stubGlobal("fetch", buscar);
  vi.stubGlobal("URL", class extends URL {
    static override createObjectURL = criarUrl;
    static override revokeObjectURL = liberarUrl;
  });
  artigo = document.createElement("article"); artigo.innerHTML = '<h1>Ideia</h1><p>Primeiro.</p><p>Segundo.</p><p><a href="#">Link</a></p><pre><code>não ler</code></pre><footer class="karu-nota-rodape"><p>Marca</p></footer>';
  botao = document.createElement("button"); artigo.append(botao); document.body.replaceChildren(artigo);
  leitor = montarLeitorNota(artigo, "Ideia", botao, avisar);
});

afterEach(() => { leitor.destruir(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it("avisa antes do envio e toca MP3 de um POST na mesma origem", async () => {
  expect(artigo.querySelector("#karu-audio-privacidade")?.textContent).toBe(VOZ.audioPrivacidade);
  expect(botao.getAttribute("aria-describedby")).toBe("karu-audio-privacidade");
  expect(buscar).not.toHaveBeenCalled();
  botao.click();
  expect(buscar).toHaveBeenCalledWith("/api/v1/portal/audio/falar", expect.objectContaining({
    method: "POST", credentials: "same-origin", redirect: "error",
    headers: { "Content-Type": "application/json", Accept: "audio/mpeg" },
  }));
  expect(pedido()).toEqual({ texto: "Ideia", taxa: "+0%" });
  await aguardarAudio(1);
  expect(ultimo().src).toBe("blob:audio-local");
  expect(artigo.querySelector("h1")?.classList.contains("karu-reading-active")).toBe(true);
  expect(artigo.querySelector(".karu-audio-dock.visible")).not.toBeNull();
  const antigo = ultimo(); botao.click(); antigo.onended?.(); antigo.onerror?.();
  expect(AudioFalso.instancias).toHaveLength(1);
  expect(antigo.src).toBe("");
  expect(liberarUrl).toHaveBeenCalledWith("blob:audio-local");
  expect(artigo.querySelector(".karu-reading-active")).toBeNull();
});

it("aborta o POST pendente e ignora o áudio atrasado ao parar", async () => {
  let responder!: (resposta: Response) => void;
  buscar.mockImplementationOnce(() => new Promise(resolve => { responder = resolve; }));
  botao.click();
  const sinal = buscar.mock.calls[0]?.[1]?.signal!;
  botao.click();
  expect(sinal.aborted).toBe(true);
  responder(mp3());
  await new Promise(resolve => setTimeout(resolve, 0));
  expect(criarUrl).not.toHaveBeenCalled();
});

it.each([false, true])("preserva o trecho e retoma só depois de Retry-After (após áudio: %s)", async (aposAudio) => {
  let agora = Date.now();
  vi.spyOn(Date, "now").mockImplementation(() => agora);
  const detail = "Dê um instante para eu terminar. Depois, tente de novo.";
  if (aposAudio) buscar.mockImplementationOnce(async () => mp3());
  buscar.mockResolvedValueOnce(new Response(JSON.stringify({ detail, codigo: "limite_pedidos" }), {
    status: 429, headers: { "Retry-After": "7" },
  }));
  botao.click();
  if (aposAudio) {
    await aguardarAudio(1);
    ultimo().onended?.();
  }
  await vi.waitFor(() => expect(avisar).toHaveBeenCalledWith(`${detail} Aguarde 7 s para retomar.`, "info", 5000));
  const esperado = aposAudio ? "Primeiro." : "Ideia";
  expect(artigo.querySelector(".karu-audio-dock.visible")).not.toBeNull();
  expect(artigo.querySelector(".karu-reading-active")?.textContent).toBe(esperado);
  expect(artigo.querySelector(".karu-audio-dock-subtitle")?.textContent).toBe(`§ ${aposAudio ? 2 : 1}/4 · 7 s`);
  expect(artigo.querySelector<HTMLInputElement>(".karu-audio-slider")?.value).toBe(aposAudio ? "2" : "1");
  clicar(VOZ.audioPausa);
  expect(buscar).toHaveBeenCalledTimes(aposAudio ? 2 : 1);
  agora += 7000;
  clicar(VOZ.audioPausa);
  expect(pedido()).toMatchObject({ texto: esperado });
  await aguardarAudio(aposAudio ? 2 : 1);
});

it("pausa, retoma, avança, volta, altera velocidade e persiste", async () => {
  botao.click(); await aguardarAudio(1);
  const primeiro = ultimo(); clicar(VOZ.audioPausa);
  expect(primeiro.pause).toHaveBeenCalled(); clicar(VOZ.audioPausa);
  expect(primeiro.play).toHaveBeenCalledTimes(2);
  clicar(VOZ.audioProximo); expect(pedido()).toMatchObject({ texto: "Primeiro." });
  primeiro.onended?.(); expect(pedido()).toMatchObject({ texto: "Primeiro." });
  clicar(VOZ.audioAnterior); expect(pedido()).toMatchObject({ texto: "Ideia" });
  clicar(VOZ.audioVelocidade); expect(pedido()).toMatchObject({ taxa: "+25%" });
  expect(localStorage.getItem("karu_audio_rate")).toBe("1.25");
});

it("salta pelo parágrafo e pelo slider, ignora links, seleção e rodapé", () => {
  (artigo.querySelectorAll("p")[1] as HTMLElement).click();
  expect(pedido()).toMatchObject({ texto: "Segundo." });
  const quantidade = buscar.mock.calls.length;
  artigo.querySelector("a")?.click(); artigo.querySelector<HTMLElement>("footer p")?.click();
  expect(buscar).toHaveBeenCalledTimes(quantidade);
  const selecao = vi.spyOn(window, "getSelection").mockReturnValue({ toString: () => "selecionado" } as Selection);
  artigo.querySelector("h1")?.click(); expect(buscar).toHaveBeenCalledTimes(quantidade); selecao.mockRestore();
  const slider = artigo.querySelector("input") as HTMLInputElement; slider.value = "2";
  slider.dispatchEvent(new Event("input")); expect(artigo.querySelector(".karu-audio-dock-subtitle")?.textContent).toBe("§ 2/4");
  slider.dispatchEvent(new Event("change")); expect(pedido()).toMatchObject({ texto: "Primeiro." });
});

it("reserva só usa português, uma vez por parágrafo, sem terminar ao falhar MP3", async () => {
  const speak = vi.fn(); const cancel = vi.fn();
  vi.stubGlobal("speechSynthesis", { getVoices: () => [{ lang: "ja-JP", name: "Outro" }, { lang: "pt-BR", name: "Google" }], speak, cancel, addEventListener: vi.fn(), removeEventListener: vi.fn() });
  vi.stubGlobal("SpeechSynthesisUtterance", class { constructor(public text: string) {} });
  botao.click(); await aguardarAudio(1);
  const audio = ultimo(); audio.onerror?.(); audio.onerror?.(); audio.onended?.();
  expect(speak).toHaveBeenCalledTimes(1); expect(speak.mock.calls[0]?.[0].voice.lang).toBe("pt-BR");
  expect(AudioFalso.instancias).toHaveLength(1);
  speak.mock.calls[0]?.[0].onend(); await aguardarAudio(2);
});

it("usa a voz do navegador sem aviso técnico quando o servidor devolve 503", async () => {
  const speak = vi.fn();
  vi.stubGlobal("speechSynthesis", {
    getVoices: () => [{ lang: "pt-BR", name: "Português" }],
    speak, cancel: vi.fn(), addEventListener: vi.fn(), removeEventListener: vi.fn(),
  });
  vi.stubGlobal("SpeechSynthesisUtterance", class { constructor(public text: string) {} });
  buscar.mockResolvedValueOnce(new Response('{"detail":"Use a voz do navegador."}', { status: 503 }));
  botao.click();
  await vi.waitFor(() => expect(speak).toHaveBeenCalledTimes(1));
  expect(speak.mock.calls[0]?.[0].text).toBe("Ideia");
  expect(AudioFalso.instancias).toHaveLength(0);
  expect(avisar).not.toHaveBeenCalledWith(expect.anything(), "erro", expect.anything());
});

it("sem voz portuguesa avisa e para; callbacks após destruir não reiniciam", async () => {
  vi.stubGlobal("speechSynthesis", { getVoices: () => [{ lang: "en-US", name: "English" }], speak: vi.fn(), cancel: vi.fn(), addEventListener: vi.fn(), removeEventListener: vi.fn() });
  botao.click(); await aguardarAudio(1);
  const antigo = ultimo(); antigo.onerror?.();
  expect(avisar).toHaveBeenCalledWith(VOZ.audioIndisponivel, "erro", 5000);
  leitor.destruir(); antigo.onended?.(); expect(AudioFalso.instancias).toHaveLength(1);
});

it("conclui ao terminar e não lê marca nem código", async () => {
  botao.click();
  for (let i = 1; i <= 4; i++) { await aguardarAudio(i); ultimo().onended?.(); }
  expect(avisar).toHaveBeenCalledWith(VOZ.audioConcluidaSucesso, "sucesso");
  expect(buscar).toHaveBeenCalledTimes(4);
});

it("limpa o texto com as regras da v1", () => {
  expect(sanitizarTextoParaFala("[x] **Feito** https://exemplo.test [[nota|Alvo]] [link](destino) — fim")).toBe("Item concluído:  Feito  Alvo link ,  fim");
});
