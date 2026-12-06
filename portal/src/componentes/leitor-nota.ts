/** Leitor da v1: MP3 neural, reserva pt, parágrafos, dock e MediaSession. */
import { mensagemLimitePedidos } from "../nucleo/cliente-http";
import { VOZ } from "../voz";

export function sanitizarTextoParaFala(texto: string): string {
  return texto.trim().replace(/https?:\/\/\S+/gi, "")
    .replace(/^\[\s*\]/g, VOZ.audioPendente).replace(/^\[x\]/gi, VOZ.audioFeito)
    .replace(/[*_#`~>]/g, "").replace(/\[\[(?:[^|\]]*\|)?([^\]]+)\]\]/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").replace(/-->|->/g, " para ")
    .replace(/—|–/g, ", ").replace(/\|/g, ", ").trim();
}

function melhorVoz(): SpeechSynthesisVoice | null {
  if (!("speechSynthesis" in window)) return null;
  const vozes = window.speechSynthesis.getVoices();
  const idioma = (v: SpeechSynthesisVoice): string => v.lang.replace("_", "-").toLowerCase();
  const pt = vozes.filter(v => idioma(v).startsWith("pt-br") || idioma(v) === "pt");
  for (const nome of ["Google", "Luciana", "Joana", "Siri", "Felipe", "Daniel", "Francisca", "Yara", "Heloisa", "Maria", "Letícia"]) {
    const voz = pt.find(v => v.name.includes(nome));
    if (voz) return voz;
  }
  return pt[0] ?? vozes.find(v => idioma(v).startsWith("pt")) ?? null;
}

function esperaDoServidor(valor: string | null): number {
  if (!valor) return 1;
  const segundos = /^\d+$/.test(valor) ? Number(valor) : (Date.parse(valor) - Date.now()) / 1000;
  return Number.isFinite(segundos) ? Math.max(0, Math.ceil(segundos)) : 1;
}

export function montarLeitorNota(
  artigo: HTMLElement, titulo: string, botao: HTMLButtonElement,
  avisar: (texto: string, tipo: "info" | "sucesso" | "erro", duracaoMs?: number) => void,
): { parar: () => void; destruir: () => void } {
  const itens = Array.from(artigo.querySelectorAll<HTMLElement>("h1, h2, h3, h4, p, li, blockquote"))
    .filter(el => !el.closest(".karu-nota-acoes, .karu-nota-rodape"))
    .map(el => ({ el, texto: sanitizarTextoParaFala(el.textContent ?? "") }))
    .filter(item => item.texto.length > 1 && !item.texto.startsWith("---"));
  let tocando = false;
  let pausado = false;
  let indice = 0;
  const taxas = [1, 1.25, 1.5, 2, 0.8];
  const taxaGuardada = Number(localStorage.getItem("karu_audio_rate"));
  let taxa = taxas.includes(taxaGuardada) ? taxaGuardada : 1;
  let voz = melhorVoz();
  let audio: HTMLAudioElement | null = null;
  let urlAudio: string | undefined;
  let consultaAudio: AbortController | undefined;
  let retomarEm = 0;
  let atualizadorEspera: ReturnType<typeof setInterval> | undefined;
  const privacidade = document.createElement("small");
  privacidade.id = "karu-audio-privacidade";
  privacidade.className = "karu-audio-privacidade";
  privacidade.textContent = VOZ.audioPrivacidade;
  const cabecalho = artigo.querySelector(":scope > header");
  if (cabecalho) cabecalho.after(privacidade);
  else artigo.prepend(privacidade);
  botao.setAttribute("aria-describedby", privacidade.id);
  let geracao = 0;
  const dock = document.createElement("div");
  dock.className = "karu-audio-dock";
  dock.setAttribute("role", "region");
  dock.setAttribute("aria-label", VOZ.audioPlayer);
  const criar = (classe: string, texto = ""): HTMLDivElement => {
    const el = document.createElement("div"); el.className = classe; el.textContent = texto; return el;
  };
  const dentro = criar("karu-audio-dock-inner");
  const info = criar("karu-audio-dock-info");
  const texto = criar("karu-audio-dock-text");
  const nome = criar("karu-audio-dock-title", VOZ.audioTitulo);
  const progresso = criar("karu-audio-dock-subtitle", VOZ.audioPronto);
  const faixa = criar("karu-audio-progress-wrap");
  const slider = document.createElement("input");
  slider.type = "range"; slider.className = "karu-audio-slider";
  slider.min = "1"; slider.max = "1"; slider.value = "1"; slider.step = "1";
  slider.title = VOZ.audioEscolher;
  faixa.append(progresso, slider); texto.append(nome, faixa);
  info.append(criar("karu-audio-dock-icon", "🦜"), texto);
  const controles = criar("karu-audio-dock-controls");
  const controle = (rotulo: string, icone: string, acao: () => void, classe = ""): HTMLButtonElement => {
    const el = document.createElement("button"); el.type = "button";
    el.className = `karu-audio-ctrl-btn ${classe}`; el.title = rotulo;
    el.setAttribute("aria-label", rotulo); el.textContent = icone;
    el.addEventListener("click", acao); controles.append(el); return el;
  };
  const vigente = (id: number): boolean => id === geracao && tocando && !pausado;
  const limparAudio = (): void => {
    consultaAudio?.abort();
    consultaAudio = undefined;
    if (audio) { audio.pause(); audio.removeAttribute("src"); audio = null; }
    if (urlAudio) { URL.revokeObjectURL(urlAudio); urlAudio = undefined; }
  };
  const atualizarProgresso = (): void => {
    const espera = Math.ceil((retomarEm - Date.now()) / 1000);
    const posicao = `§ ${indice + 1}/${itens.length}`;
    progresso.textContent = espera > 0 ? `${posicao} · ${espera} s` : posicao;
    if (espera <= 0) clearInterval(atualizadorEspera);
  };
  const parar = (): void => {
    geracao++; tocando = false; pausado = false; indice = 0;
    clearInterval(atualizadorEspera); retomarEm = 0;
    limparAudio();
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    for (const item of itens) item.el.classList.remove("karu-reading-active");
    dock.classList.remove("visible"); botao.classList.remove("is-active");
    botao.textContent = "🔊"; botao.title = VOZ.audioOuvir; botao.setAttribute("aria-label", VOZ.audioOuvir);
  };
  const ler = (): void => {
    if (!tocando) return;
    if (indice >= itens.length) { parar(); avisar(VOZ.audioConcluidaSucesso, "sucesso"); return; }
    const item = itens[indice];
    if (!item) return;
    // Invalida callbacks antes de cancelar a reprodução anterior.
    const id = ++geracao;
    for (const outro of itens) outro.el.classList.remove("karu-reading-active");
    item.el.classList.add("karu-reading-active");
    item.el.scrollIntoView?.({ behavior: "smooth", block: "center" });
    atualizarProgresso();
    slider.max = String(itens.length); slider.value = String(indice + 1);
    limparAudio();
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    if (Date.now() < retomarEm) {
      pausado = true; pausa.textContent = "▶️";
      return;
    }
    const taxaStr = taxa === 1 ? "+0%" : `${taxa > 1 ? "+" : "-"}${Math.round(Math.abs(taxa - 1) * 100)}%`;
    let reserva = false;
    const avancar = (): void => { if (vigente(id)) { indice++; ler(); } };
    const usarReserva = (): void => {
      if (!vigente(id) || reserva) return;
      reserva = true;
      if (!("speechSynthesis" in window)) { avisar(VOZ.audioIndisponivel, "erro", 5000); parar(); return; }
      voz ??= melhorVoz();
      if (!voz) { avisar(VOZ.audioIndisponivel, "erro", 5000); parar(); return; }
      const fala = new SpeechSynthesisUtterance(item.texto);
      fala.lang = "pt-BR"; fala.rate = taxa; fala.pitch = 1; fala.voice = voz;
      fala.onend = avancar;
      fala.onerror = evento => { if (evento.error !== "canceled" && evento.error !== "interrupted") avancar(); };
      window.speechSynthesis.speak(fala);
    };
    const consulta = new AbortController();
    consultaAudio = consulta;
    void (async () => {
      const resposta = await fetch("/api/v1/portal/audio/falar", {
        method: "POST",
        credentials: "same-origin",
        redirect: "error",
        headers: { "Content-Type": "application/json", Accept: "audio/mpeg" },
        body: JSON.stringify({ texto: Array.from(item.texto).slice(0, 4000).join(""), taxa: taxaStr }),
        signal: consulta.signal,
      });
      if (resposta.status === 429) {
        const segundos = esperaDoServidor(resposta.headers.get("Retry-After"));
        const retomarDepois = Date.now() + segundos * 1000;
        const mensagem = mensagemLimitePedidos(await resposta.json().catch(() => undefined));
        if (!vigente(id)) return;
        retomarEm = retomarDepois;
        pausado = true; pausa.textContent = "▶️";
        atualizarProgresso();
        clearInterval(atualizadorEspera);
        if (Date.now() < retomarEm) atualizadorEspera = setInterval(atualizarProgresso, 1000);
        const espera = VOZ.audioAguarde(Math.max(0, Math.ceil((retomarEm - Date.now()) / 1000)));
        avisar(mensagem ? `${mensagem} ${espera}` : espera, "info", 5000);
        return;
      }
      if (!resposta.ok) { usarReserva(); return; }
      const blob = await resposta.blob();
      if (!vigente(id)) return;
      urlAudio = URL.createObjectURL(blob);
      audio = new Audio(urlAudio);
      audio.onended = () => { if (!reserva) avancar(); };
      audio.onerror = usarReserva;
      await audio.play();
    })().catch(usarReserva).finally(() => {
      if (consultaAudio === consulta) consultaAudio = undefined;
    });
  };
  const retomar = (): void => { pausado = false; pausa.textContent = "⏸️"; ler(); };
  const alternarPausa = (): void => {
    if (!tocando) return;
    if (pausado) {
      pausado = false; pausa.textContent = "⏸️";
      if (audio?.paused) audio.play().catch(ler); else ler();
    } else {
      pausado = true; pausa.textContent = "▶️";
      consultaAudio?.abort(); audio?.pause(); if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    }
  };
  const anterior = (): void => { if (tocando) { indice = Math.max(0, indice - 1); retomar(); } };
  const proximo = (): void => {
    if (!tocando) return;
    if (indice < itens.length - 1) { indice++; retomar(); }
    else { parar(); avisar(VOZ.audioConcluida, "sucesso"); }
  };
  controle(VOZ.audioAnterior, "⏮️", anterior);
  const pausa = controle(VOZ.audioPausa, "⏸️", alternarPausa, "ctrl-play-pause");
  controle(VOZ.audioProximo, "⏭️", proximo);
  const velocidade = controle(VOZ.audioVelocidade, `${taxa}x`, () => {
    taxa = taxas[(taxas.indexOf(taxa) + 1) % taxas.length] ?? 1;
    try { localStorage.setItem("karu_audio_rate", String(taxa)); } catch { /* v1 */ }
    velocidade.textContent = `${taxa}x`; avisar(VOZ.audioTaxa(taxa), "info");
    if (tocando && !pausado) ler();
  }, "ctrl-rate");
  controle(VOZ.audioEncerrar, "⏹️", parar, "ctrl-stop");
  dentro.append(info, controles); dock.append(dentro); artigo.append(dock);
  const iniciar = (inicio = 0): void => {
    if (!itens.length) { avisar(VOZ.audioSemTexto, "info"); return; }
    tocando = true; pausado = false; indice = Math.max(0, Math.min(itens.length - 1, inicio));
    voz = melhorVoz(); nome.textContent = titulo || VOZ.audioNota;
    botao.classList.add("is-active"); botao.textContent = "⏹️";
    botao.title = VOZ.audioParar; botao.setAttribute("aria-label", VOZ.audioParar);
    dock.classList.add("visible"); pausa.textContent = "⏸️";
    if ("mediaSession" in navigator) {
      try {
        navigator.mediaSession.metadata = new MediaMetadata({ title: titulo, artist: VOZ.audioArtista, album: VOZ.audioAlbum,
          artwork: [{ src: "/marca/simbolo.png", sizes: "512x512", type: "image/png" }, { src: "/marca/favicon-512.png", sizes: "512x512", type: "image/png" }] });
        for (const [acao, fn] of [["play", alternarPausa], ["pause", alternarPausa], ["previoustrack", anterior], ["nexttrack", proximo], ["stop", parar]] as const) {
          navigator.mediaSession.setActionHandler(acao, fn);
        }
      } catch { /* Aparelhos sem suporte completo à MediaSession. */ }
    }
    ler();
  };
  const alternar = (): void => { if (tocando) parar(); else iniciar(); };
  const clicar = (evento: MouseEvent): void => {
    const alvo = evento.target;
    if (!(alvo instanceof Element) || alvo.closest("input, button, a, pre, code, .karu-nota-acoes, .karu-nota-rodape, .karu-audio-dock")) return;
    if (window.getSelection()?.toString().trim()) return;
    const el = alvo.closest("p, li, blockquote, h1, h2, h3, h4");
    if (!el || !artigo.contains(el)) return;
    let posicao = itens.findIndex(item => item.el === el || item.el.contains(el) || el.contains(item.el));
    if (posicao < 0) posicao = itens.findIndex(item => item.el.textContent?.trim().startsWith(el.textContent?.trim().slice(0, 30) ?? ""));
    if (tocando) { indice = Math.max(0, posicao); retomar(); } else iniciar(Math.max(0, posicao));
  };
  slider.addEventListener("input", () => {
    if (Date.now() < retomarEm) return;
    progresso.textContent = `§ ${slider.value}/${itens.length || slider.max}`;
  });
  slider.addEventListener("change", () => { indice = Math.max(0, Math.min(itens.length - 1, Number(slider.value) - 1)); retomar(); });
  const atualizarVoz = (): void => { voz = melhorVoz(); };
  if ("speechSynthesis" in window) window.speechSynthesis.addEventListener("voiceschanged", atualizarVoz);
  botao.addEventListener("click", alternar); artigo.addEventListener("click", clicar);
  return { parar, destruir: () => {
    parar(); dock.remove(); privacidade.remove(); botao.removeAttribute("aria-describedby"); botao.removeEventListener("click", alternar); artigo.removeEventListener("click", clicar);
    if ("speechSynthesis" in window) window.speechSynthesis.removeEventListener("voiceschanged", atualizarVoz);
    if ("mediaSession" in navigator) {
      for (const acao of ["play", "pause", "previoustrack", "nexttrack", "stop"] as const) {
        try { navigator.mediaSession.setActionHandler(acao, null); } catch { /* v1 */ }
      }
    }
  } };
}
