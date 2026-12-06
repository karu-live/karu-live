/**
 * Política do projeto: testes do Portal nunca usam rede. Este setup roda antes de todo arquivo de
 * teste e faz net, tls, http, http2, https, dns (callback, promises e Resolver), dgram, fetch,
 * XMLHttpRequest e WebSocket falharem com
 * `RedeBloqueadaError`, antes de qualquer chamada ao sistema operacional (vale igual no CI, sem
 * depender de sandbox). Espelha o `pytest-socket` do lado Python.
 */
import dgram from "node:dgram";
import dns from "node:dns";
import dnsPromises from "node:dns/promises";
import http from "node:http";
import http2 from "node:http2";
import https from "node:https";
import { syncBuiltinESMExports } from "node:module";
import net from "node:net";
import tls from "node:tls";

export class RedeBloqueadaError extends Error {
  constructor(o: string) {
    super(`Rede bloqueada pela política do projeto (testes nunca usam rede): ${o}`);
    this.name = "RedeBloqueadaError";
  }
}

function bloqueia(origem: string): never {
  throw new RedeBloqueadaError(origem);
}

// Nível mais baixo: todo cliente TCP (net, tls, http, https) passa por Socket.connect.
net.Socket.prototype.connect = function connect(): never {
  return bloqueia("net.Socket.connect");
} as unknown as typeof net.Socket.prototype.connect;
net.Server.prototype.listen = function listen(): never {
  return bloqueia("net.Server.listen");
} as unknown as typeof net.Server.prototype.listen;
net.connect = net.createConnection = (() => bloqueia("net.connect")) as typeof net.connect;
tls.connect = (() => bloqueia("tls.connect")) as typeof tls.connect;
http.request = http.get = (() => bloqueia("http.request")) as typeof http.request;
https.request = https.get = (() => bloqueia("https.request")) as typeof https.request;
http2.connect = (() => bloqueia("http2.connect")) as typeof http2.connect;

// DNS inteiro: toda função exportada (lookup, resolve*, reverse, lookupService, ...) e todo método
// de instância de Resolver, nas duas APIs. A API de callback lança na hora; a de promises rejeita.
// Só ficam de fora os métodos que não fazem consulta (getServers, setServers, cancel, ...).
const SEM_CONSULTA = new Set(["constructor", "getServers", "setServers", "setLocalAddress", "cancel"]);
const CLASSES = new Set(["Resolver"]);

function bloquearObjeto(alvo: Record<string, unknown>, assincrono: boolean, rotulo: string): void {
  for (const nome of Object.keys(alvo)) {
    if (SEM_CONSULTA.has(nome) || CLASSES.has(nome)) continue;
    if (typeof alvo[nome] !== "function") continue;
    const origem = `${rotulo}.${nome}`;
    alvo[nome] = assincrono
      ? () => Promise.reject(new RedeBloqueadaError(origem))
      : () => bloqueia(origem);
  }
}

function bloquearResolver(classe: { prototype: object }, assincrono: boolean, rotulo: string): void {
  const proto = classe.prototype as Record<string, unknown>;
  for (const nome of Object.getOwnPropertyNames(proto)) {
    if (SEM_CONSULTA.has(nome) || typeof proto[nome] !== "function") continue;
    const origem = `${rotulo}.Resolver.${nome}`;
    proto[nome] = assincrono
      ? () => Promise.reject(new RedeBloqueadaError(origem))
      : () => bloqueia(origem);
  }
}

bloquearResolver(dns.Resolver, false, "dns");
bloquearResolver(dnsPromises.Resolver, true, "dns/promises");
bloquearObjeto(dns as unknown as Record<string, unknown>, false, "dns");
bloquearObjeto(dnsPromises as unknown as Record<string, unknown>, true, "dns/promises");
bloquearObjeto(dns.promises as unknown as Record<string, unknown>, true, "dns.promises");

// UDP: nenhum socket nasce, mesmo com a opção `lookup` própria; e os métodos de rede do Socket
// também ficam bloqueados, para quem construir a classe direto.
dgram.createSocket = (() => bloqueia("dgram.createSocket")) as typeof dgram.createSocket;
for (const nome of ["bind", "connect", "send"] as const) {
  (dgram.Socket.prototype as unknown as Record<string, unknown>)[nome] = () =>
    bloqueia(`dgram.Socket.${nome}`);
}

// Os `import { x } from "node:..."` de ESM só enxergam o que foi trocado depois deste sync.
syncBuiltinESMExports();

globalThis.fetch = (() => Promise.reject(new RedeBloqueadaError("fetch"))) as typeof fetch;

class WebSocketBloqueado {
  constructor() {
    bloqueia("WebSocket");
  }
}
class XMLHttpRequestBloqueado {
  constructor() {
    bloqueia("XMLHttpRequest");
  }
}
Object.defineProperty(globalThis, "WebSocket", { value: WebSocketBloqueado, configurable: true });
Object.defineProperty(globalThis, "XMLHttpRequest", {
  value: XMLHttpRequestBloqueado,
  configurable: true,
});
