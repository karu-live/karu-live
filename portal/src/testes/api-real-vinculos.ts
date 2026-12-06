/** API real em Python sobre cofre temporário; transporte por pipes, sem rede. */
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { resolve } from "node:path";
import { criarClienteHttpReal } from "../nucleo/cliente-http";

export async function criarApiRealVinculos() {
  const repo = resolve(process.cwd(), "..");
  const filho = spawn(resolve(repo, ".venv/bin/python"), ["-m", "tests.ajuda_fluxo_vinculos"], {
    cwd: repo, env: { PATH: process.env.PATH ?? "", PYTHONPATH: `${repo}/src:${repo}` }, stdio: ["pipe", "pipe", "pipe"],
  });
  let sequencia = 0, erros = "";
  const pendentes = new Map<number, { resolve: (valor: { status: number; dados: unknown }) => void; reject: (erro: Error) => void }>();
  let resolverPronto!: (valor: { alvo: string; origens: string[] }) => void;
  let rejeitarPronto!: (erro: Error) => void;
  const pronto = new Promise<{ alvo: string; origens: string[] }>((resolve, reject) => { resolverPronto = resolve; rejeitarPronto = reject; });
  filho.stderr.on("data", b => { erros += String(b); });
  createInterface({ input: filho.stdout }).on("line", linha => {
    try {
      const valor = JSON.parse(linha);
      if (valor.pronto) resolverPronto(valor);
      else { pendentes.get(valor.id)?.resolve(valor); pendentes.delete(valor.id); }
    } catch { rejeitarPronto(new Error(`Resposta inválida da ponte: ${linha}`)); }
  });
  filho.on("exit", code => {
    const erro = new Error(`Ponte ASGI encerrou (${code}): ${erros}`);
    rejeitarPronto(erro); for (const p of pendentes.values()) p.reject(erro); pendentes.clear();
  });
  const pedir = (pedido: object) => new Promise<{ status: number; dados: unknown }>((resolve, reject) => {
    const id = ++sequencia; pendentes.set(id, { resolve, reject }); filho.stdin.write(JSON.stringify({ ...pedido, id }) + "\n");
  });
  const dados = await pronto;
  const fetchImpl: typeof fetch = async (url, init) => {
    const resposta = await pedir({ rota: String(url), metodo: init?.method ?? "GET", ...(init?.body ? { corpo: JSON.parse(String(init.body)) } : {}) });
    return new Response(JSON.stringify(resposta.dados), { status: resposta.status, headers: { "Content-Type": "application/json" } });
  };
  return {
    ...dados, http: criarClienteHttpReal({ fetchImpl }),
    snapshot: async () => (await pedir({ snapshot: true })).dados as {
      arquivos: Record<string, string>; recibos: { id: string; tipo: string; quem: string; como: string }[];
    },
    fechar: async () => {
      if (filho.exitCode !== null) return;
      await new Promise<void>(resolve => {
        const limite = setTimeout(() => filho.kill("SIGTERM"), 2000);
        filho.once("exit", () => { clearTimeout(limite); resolve(); });
        filho.stdin.end(JSON.stringify({ fim: true }) + "\n");
      });
    },
  };
}
