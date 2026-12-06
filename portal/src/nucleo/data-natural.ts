/**
 * Interpreta datas naturais em português numa frase de tarefa rápida
 * (ex.: "amanhã", "sexta", "dia 27", "27/11") e formata com `📅 AAAA-MM-DD`.
 */

export interface ResultadoDataNatural {
  readonly textoLimpo: string;
  readonly prazo: string | null;
  readonly textoComPrazo: string;
}

const DIAS_SEMANA: Readonly<Record<string, number>> = {
  domingo: 0,
  segunda: 1,
  terca: 2,
  quarta: 3,
  quinta: 4,
  sexta: 5,
  sabado: 6,
};

function normalizar(texto: string): string {
  return texto
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

function formatarIso(data: Date): string {
  const ano = data.getFullYear();
  const mes = String(data.getMonth() + 1).padStart(2, "0");
  const dia = String(data.getDate()).padStart(2, "0");
  return `${ano}-${mes}-${dia}`;
}

function somarDias(base: Date, dias: number): Date {
  return new Date(base.getFullYear(), base.getMonth(), base.getDate() + dias);
}

function proximoDiaSemana(base: Date, alvo: number): Date {
  const diff = (alvo - base.getDay() + 7) % 7;
  return somarDias(base, diff === 0 ? 7 : diff);
}

function dataValida(ano: number, mes: number, dia: number): Date | null {
  if (mes < 1 || mes > 12 || dia < 1 || dia > 31) return null;
  const d = new Date(ano, mes - 1, dia);
  if (d.getFullYear() !== ano || d.getMonth() !== mes - 1 || d.getDate() !== dia) {
    return null;
  }
  return d;
}

function limparEspacos(texto: string): string {
  return texto.replace(/\s{2,}/g, " ").replace(/[\s,;-]+$/, "").trim();
}

/**
 * Extrai a primeira data natural reconhecida na frase de tarefa.
 * Se já houver `📅 AAAA-MM-DD`, preserva o texto intacto.
 */
export function extrairDataNatural(
  frase: string,
  referencia: Date = new Date(),
): ResultadoDataNatural {
  const original = frase.trim();
  if (original === "") {
    return { textoLimpo: "", prazo: null, textoComPrazo: "" };
  }

  const jaComEmoji = /📅\s*(\d{4}-\d{2}-\d{2})/.exec(original);
  if (jaComEmoji) {
    return {
      textoLimpo: limparEspacos(original.replace(jaComEmoji[0], "")),
      prazo: jaComEmoji[1] ?? null,
      textoComPrazo: original,
    };
  }

  const base = new Date(referencia.getFullYear(), referencia.getMonth(), referencia.getDate());
  const regras: readonly {
    readonly padrao: RegExp;
    readonly resolver: (match: RegExpExecArray) => Date | null;
  }[] = [
    {
      padrao: /(?<![\p{L}\p{N}_])depois\s+de\s+amanh[aã](?![\p{L}\p{N}_])/iu,
      resolver: () => somarDias(base, 2),
    },
    {
      padrao: /(?<![\p{L}\p{N}_])amanh[aã](?![\p{L}\p{N}_])/iu,
      resolver: () => somarDias(base, 1),
    },
    {
      padrao: /(?<![\p{L}\p{N}_])hoje(?![\p{L}\p{N}_])/iu,
      resolver: () => base,
    },
    {
      padrao: /(?<![\p{L}\p{N}_])(segunda|ter[cç]a|quarta|quinta|sexta|s[aá]bado|domingo)(?:-feira)?(?![\p{L}\p{N}_])/iu,
      resolver: (m) => {
        const chave = normalizar(m[1] ?? "");
        const alvo = DIAS_SEMANA[chave];
        return alvo === undefined ? null : proximoDiaSemana(base, alvo);
      },
    },
    {
      padrao: /(?<![\p{L}\p{N}_])dia\s+(\d{1,2})(?![\p{L}\p{N}_])/iu,
      resolver: (m) => {
        const dia = Number(m[1]);
        const esteMes = dataValida(base.getFullYear(), base.getMonth() + 1, dia);
        if (esteMes && esteMes >= base) return esteMes;
        const proxMes = new Date(base.getFullYear(), base.getMonth() + 1, 1);
        return dataValida(proxMes.getFullYear(), proxMes.getMonth() + 1, dia);
      },
    },
    {
      padrao: /(?<![\p{L}\p{N}_])(\d{1,2})\/(\d{1,2})(?:\/(\d{4}))?(?![\p{L}\p{N}_])/u,
      resolver: (m) => {
        const dia = Number(m[1]);
        const mes = Number(m[2]);
        const ano = m[3] ? Number(m[3]) : base.getFullYear();
        const candidata = dataValida(ano, mes, dia);
        if (!candidata) return null;
        if (!m[3] && candidata < base) {
          return dataValida(ano + 1, mes, dia);
        }
        return candidata;
      },
    },
  ];

  for (const regra of regras) {
    const match = regra.padrao.exec(original);
    if (!match) continue;
    const data = regra.resolver(match);
    if (!data) continue;
    const prazo = formatarIso(data);
    const semData = limparEspacos(
      `${original.slice(0, match.index)} ${original.slice(match.index + match[0].length)}`,
    );
    const textoLimpo = semData || original;
    return {
      textoLimpo,
      prazo,
      textoComPrazo: `${textoLimpo} 📅 ${prazo}`,
    };
  }

  return { textoLimpo: original, prazo: null, textoComPrazo: original };
}
