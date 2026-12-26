/** Barra de controle do Portal (UX-1): a lateral, a marca, a trilha e as ações da pessoa. */

import type { ArmazemEstado, Tema } from "../nucleo/estado";
import { VOZ } from "../voz";
import { montarBuscaTopo, type ControleBusca, type OpcoesBusca } from "./busca";
import { criarBotaoIcone, criarIcone } from "./icones";

/** Pessoa logada mostrada no menu da barra de controle. */
export interface PessoaBarra {
  readonly nome: string;
}

export interface OpcoesBarraControle {
  readonly estado: ArmazemEstado;
  readonly pessoa?: PessoaBarra;
  /** Fonte viva da pessoa (o estado muda quando a sessão abre ou fecha). */
  readonly obterPessoa?: () => PessoaBarra | undefined;
  readonly aoNavegar: (caminho: string) => void;
  readonly aoExpandirLateral?: () => void;
  readonly aoSair?: () => void;
  /** Abre o diálogo "Gerar convite para alguém" (só aparece quando ligado). */
  readonly aoGerarConvite?: () => void;
  /** A busca da barra superior. Sem ela, a caixa fica desabilitada ("em breve"). */
  readonly busca?: OpcoesBusca;
  /** Abre o diálogo "Últimas alterações" (só aparece quando ligado). */
  readonly aoAbrirAlteracoes?: () => void;
  /** Abre o diálogo "Telegram" (só aparece quando ligado). */
  readonly aoAbrirTelegram?: () => void;
  readonly janela?: Pick<Window, "history">;
}

/** Converte a rota atual em pedaços de caminho para a trilha (`Karu > … > nota`). */
export function trilhaDaRota(rota: string): string[] {
  const semQuery = rota.split("?")[0] ?? "";
  const semBarra = semQuery.replace(/^\/+/, "");
  if (semBarra === "" || semBarra === "inicio") {
    return [VOZ.trilhaRaiz];
  }

  const segmentos = semBarra.split("/").filter((s) => s !== "");
  if (segmentos[0] === "nota") {
    const caminho = segmentos
      .slice(1)
      .map((seg) => {
        try {
          return decodeURIComponent(seg);
        } catch {
          return seg;
        }
      })
      .join("/");
    const partes = caminho.replace(/\.md$/i, "").split("/").filter((s) => s !== "");
    return partes.length > 0 ? partes : [VOZ.trilhaRaiz];
  }
  if (semBarra === "sobre-o-karu") {
    return [VOZ.sobreTitulo];
  }
  if (segmentos[0] === "tarefas") {
    return [VOZ.ferramentaTarefas];
  }
  if (segmentos[0] === "fontes") {
    return [VOZ.fontesTitulo];
  }
  if (segmentos[0] === "mapa") {
    return [VOZ.ferramentaMapa];
  }
  if (segmentos[0] === "busca") {
    return [VOZ.buscaRotulo];
  }
  if (segmentos[0] === "conversa") {
    return [VOZ.conversasRotulo];
  }
  return segmentos;
}

function montarTrilha(container: HTMLElement, rota: string): void {
  const partes = trilhaDaRota(rota);
  const fragmento = document.createDocumentFragment();

  const raiz = document.createElement("span");
  raiz.textContent = VOZ.nome;
  fragmento.append(raiz);

  partes.forEach((parte, indice) => {
    const separador = document.createElement("span");
    separador.className = "karu-trilha-separador";
    separador.setAttribute("aria-hidden", "true");
    separador.textContent = "›";
    fragmento.append(separador);

    const item = document.createElement("span");
    if (indice === partes.length - 1) {
      item.className = "karu-trilha-atual";
    }
    item.textContent = parte;
    fragmento.append(item);
  });

  container.replaceChildren(fragmento);
}

function criarBuscaTopo(): HTMLElement {
  const caixa = document.createElement("div");
  caixa.className = "karu-busca karu-busca-topo";

  const entrada = document.createElement("input");
  entrada.type = "search";
  entrada.className = "karu-busca-entrada";
  entrada.placeholder = VOZ.buscaGlobalPlaceholder;
  entrada.setAttribute("aria-label", VOZ.buscaGlobalRotulo);
  entrada.disabled = true;
  entrada.title = VOZ.buscaGlobalPlaceholder;

  const icone = document.createElement("span");
  icone.className = "karu-busca-icone";
  icone.setAttribute("aria-hidden", "true");
  icone.append(criarIcone("busca"));

  caixa.append(entrada, icone);
  return caixa;
}

/**
 * Menu da pessoa: o nome e o "Sair". Vive fechado e abre no clique; fecha ao clicar fora ou com
 * Esc. A pessoa vem do estado (Agy liga a sessão); sem ela, o botão mostra "Pessoa".
 */
function criarMenuPessoa(opcoes: OpcoesBarraControle): {
  readonly raiz: HTMLElement;
  atualizar: (pessoa: PessoaBarra | undefined) => void;
  destruir: () => void;
} {
  const raiz = document.createElement("div");
  raiz.className = "karu-pessoa";

  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = "karu-pessoa-botao";
  botao.setAttribute("aria-haspopup", "menu");
  botao.setAttribute("aria-expanded", "false");
  botao.setAttribute("aria-label", VOZ.pessoaMenuRotulo);

  const icone = document.createElement("span");
  icone.className = "karu-pessoa-icone";
  icone.setAttribute("aria-hidden", "true");
  icone.append(criarIcone("pessoa"));

  const nomeCurto = document.createElement("span");
  nomeCurto.className = "karu-pessoa-nome-curto";
  nomeCurto.textContent = VOZ.pessoaRotulo;

  botao.append(icone, nomeCurto);

  const menu = document.createElement("div");
  menu.className = "karu-pessoa-menu karu-oculto";
  menu.setAttribute("role", "menu");
  menu.setAttribute("aria-label", VOZ.pessoaRotulo);

  const nomeCompleto = document.createElement("span");
  nomeCompleto.className = "karu-pessoa-menu-nome";
  nomeCompleto.textContent = VOZ.pessoaRotulo;

  const sair = document.createElement("button");
  sair.type = "button";
  sair.className = "karu-pessoa-sair";
  sair.setAttribute("role", "menuitem");
  sair.append(criarIcone("sair"), document.createTextNode(VOZ.sair));
  sair.disabled = opcoes.aoSair === undefined;
  sair.addEventListener("click", () => {
    fechar();
    opcoes.aoSair?.();
  });

  const convidar = document.createElement("button");
  convidar.type = "button";
  convidar.className = "karu-pessoa-convidar";
  convidar.setAttribute("role", "menuitem");
  convidar.append(criarIcone("convite"), document.createTextNode(VOZ.conviteMenu));
  convidar.classList.toggle("karu-oculto", opcoes.aoGerarConvite === undefined);
  convidar.addEventListener("click", () => {
    fechar();
    opcoes.aoGerarConvite?.();
  });

  const alteracoes = document.createElement("button");
  alteracoes.type = "button";
  alteracoes.className = "karu-pessoa-alteracoes";
  alteracoes.setAttribute("role", "menuitem");
  alteracoes.append(criarIcone("atualizar"), document.createTextNode(VOZ.historicoMenu));
  alteracoes.classList.toggle("karu-oculto", opcoes.aoAbrirAlteracoes === undefined);
  alteracoes.addEventListener("click", () => {
    fechar();
    opcoes.aoAbrirAlteracoes?.();
  });

  const telegram = document.createElement("button");
  telegram.type = "button";
  telegram.className = "karu-pessoa-telegram";
  telegram.setAttribute("role", "menuitem");
  telegram.append(criarIcone("aviao"), document.createTextNode(VOZ.telegramMenu));
  telegram.classList.toggle("karu-oculto", opcoes.aoAbrirTelegram === undefined);
  telegram.addEventListener("click", () => {
    fechar();
    opcoes.aoAbrirTelegram?.();
  });


  menu.append(nomeCompleto, convidar, telegram, alteracoes, sair);
  raiz.append(botao, menu);

  const aberto = (): boolean => !menu.classList.contains("karu-oculto");
  const fechar = (): void => {
    menu.classList.add("karu-oculto");
    botao.setAttribute("aria-expanded", "false");
  };
  const abrir = (): void => {
    menu.classList.remove("karu-oculto");
    botao.setAttribute("aria-expanded", "true");
  };
  const alternar = (): void => {
    if (aberto()) {
      fechar();
    } else {
      abrir();
    }
  };

  botao.addEventListener("click", (evento) => {
    evento.stopPropagation();
    alternar();
  });

  const documento = raiz.ownerDocument;
  const aoClicarFora = (evento: Event): void => {
    if (aberto() && !raiz.contains(evento.target as Node)) {
      fechar();
    }
  };
  const aoTeclar = (evento: KeyboardEvent): void => {
    if (evento.key === "Escape" && aberto()) {
      fechar();
      botao.focus();
    }
  };
  documento.addEventListener("click", aoClicarFora);
  documento.addEventListener("keydown", aoTeclar);

  return {
    raiz,
    atualizar(pessoa): void {
      const nome = pessoa?.nome ?? "";
      const rotulo = nome !== "" ? nome : VOZ.pessoaRotulo;
      nomeCurto.textContent = rotulo;
      nomeCompleto.textContent = rotulo;
      botao.title = rotulo;
      if (nome === "") {
        fechar();
      }
    },
    destruir(): void {
      documento.removeEventListener("click", aoClicarFora);
      documento.removeEventListener("keydown", aoTeclar);
    },
  };
}

/**
 * Monta a barra de controle e devolve a limpeza. Observa o estado para manter trilha, ambiente e
 * tema em dia.
 */
export function montarBarraControle(container: HTMLElement, opcoes: OpcoesBarraControle): () => void {
  const barra = document.createElement("div");
  barra.className = "karu-barra-controle";

  const expandir = criarBotaoIcone("chevron-direita", VOZ.expandirLateral, {
    classe: "karu-icone-botao--quadrado karu-botao-expandir",
    aoClicar: opcoes.aoExpandirLateral,
  });

  expandir.setAttribute("aria-controls", "karu-lateral");

  const marca = document.createElement("a");
  marca.className = "karu-marca-compacta";
  marca.href = "#/inicio";
  marca.title = `${VOZ.nome} — ${VOZ.lema}`;
  marca.addEventListener("click", (ev) => {
    ev.preventDefault();
    opcoes.aoNavegar("/inicio");
  });
  const simbolo = document.createElement("img");
  simbolo.className = "karu-marca-simbolo";
  simbolo.src = "/marca/simbolo.png";
  simbolo.alt = "";
  simbolo.setAttribute("aria-hidden", "true");
  const palavra = document.createElement("span");
  palavra.className = "karu-marca-palavra";
  palavra.textContent = VOZ.nome.toLowerCase();
  marca.append(simbolo, palavra);

  const historico = document.createElement("div");
  historico.className = "karu-historico";
  const janela = opcoes.janela ?? window;
  historico.append(
    criarBotaoIcone("seta-esquerda", VOZ.historicoVoltar, {
      aoClicar: () => {
        janela.history.back();
      },
    }),
    criarBotaoIcone("seta-direita", VOZ.historicoAvancar, {
      aoClicar: () => {
        janela.history.forward();
      },
    }),
  );

  const trilha = document.createElement("nav");
  trilha.className = "karu-trilha";
  trilha.setAttribute("aria-label", VOZ.trilhaRotulo);

  const acoes = document.createElement("div");
  acoes.className = "karu-barra-controle-acoes";

  const buscaSlot = document.createElement("div");
  buscaSlot.className = "karu-busca-slot";
  let controleBusca: ControleBusca | undefined;
  if (opcoes.busca) {
    controleBusca = montarBuscaTopo(buscaSlot, opcoes.busca);
  } else {
    buscaSlot.replaceChildren(criarBuscaTopo());
  }

  const pessoa = criarMenuPessoa(opcoes);

  const botaoTema = criarBotaoIcone("lua", VOZ.temaEscuroRotulo, {
    classe: "karu-botao-tema",
    aoClicar: () => {
      const atual = opcoes.estado.obter().tema;
      const proximo: Tema = atual === "light" ? "dark" : "light";
      opcoes.estado.atualizar({ tema: proximo });
    },
  });

  acoes.append(buscaSlot, pessoa.raiz, botaoTema);

  let ultimaRota = "";
  const sincronizar = (): void => {
    const estado = opcoes.estado.obter();
    document.documentElement.setAttribute("data-theme", estado.tema);

    montarTrilha(trilha, estado.rotaAtual);
    controleBusca?.atualizarAmbientes();
    if (controleBusca && estado.rotaAtual !== ultimaRota) {
      ultimaRota = estado.rotaAtual;
      const idx = estado.rotaAtual.indexOf("?");
      const baseRota = idx === -1 ? estado.rotaAtual : estado.rotaAtual.slice(0, idx);
      if (baseRota === "/busca") {
        const q = idx === -1 ? "" : (new URLSearchParams(estado.rotaAtual.slice(idx + 1)).get("q")?.trim() ?? "");
        if (q !== controleBusca.obterConsulta().trim()) {
          controleBusca.definirConsulta(q);
        }
      }
    } else {
      ultimaRota = estado.rotaAtual;
    }
    pessoa.atualizar(opcoes.obterPessoa?.() ?? opcoes.pessoa);

    const escuro = estado.tema === "dark";
    const icone = botaoTema.querySelector("svg");
    const rotulo = escuro ? VOZ.temaClaroRotulo : VOZ.temaEscuroRotulo;
    botaoTema.title = rotulo;
    botaoTema.setAttribute("aria-label", rotulo);
    if (icone) {
      icone.replaceWith(criarIcone(escuro ? "sol" : "lua"));
    }
  };

  sincronizar();
  const cancelarAssinatura = opcoes.estado.assinar(sincronizar);

  barra.append(expandir, marca, historico, trilha, acoes);
  container.replaceChildren(barra);

  return () => {
    cancelarAssinatura();
    controleBusca?.destruir();
    pessoa.destruir();
    barra.remove();
  };
}
