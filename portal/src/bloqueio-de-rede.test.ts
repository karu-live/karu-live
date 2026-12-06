/** Prova que o bloqueio de rede do Vitest (vitest.setup.ts) está ligado, em qualquer ambiente. */
import dgram from "node:dgram";
import dns, { Resolver } from "node:dns";
import dnsPromises, { Resolver as ResolverPromises, lookup } from "node:dns/promises";
import http2 from "node:http2";
import http from "node:http";
import https from "node:https";
import net from "node:net";
import tls from "node:tls";
import { describe, expect, it } from "vitest";

const POLITICA = /Rede bloqueada pela política do projeto/;

describe("bloqueio de rede dos testes", () => {
  it("net.connect falha pela política", () => {
    expect(() => net.connect(9, "127.0.0.1")).toThrow(POLITICA);
  });

  it("new net.Socket().connect falha pela política", () => {
    expect(() => new net.Socket().connect(9, "127.0.0.1")).toThrow(POLITICA);
  });

  it("net.createServer().listen falha pela política", () => {
    expect(() => net.createServer().listen(0, "127.0.0.1")).toThrow(POLITICA);
  });

  it("tls.connect falha pela política", () => {
    expect(() => tls.connect(443, "exemplo.invalid")).toThrow(POLITICA);
  });

  it("http.get e https.request falham pela política", () => {
    expect(() => http.get("http://127.0.0.1:9/")).toThrow(POLITICA);
    expect(() => https.request("https://exemplo.invalid/")).toThrow(POLITICA);
  });

  it("dns.lookup falha pela política", () => {
    expect(() => dns.lookup("exemplo.invalid", () => undefined)).toThrow(POLITICA);
  });

  it("dns de callback: resolve*, reverse e lookupService falham pela política", () => {
    expect(() => dns.resolve4("exemplo.invalid", () => undefined)).toThrow(POLITICA);
    expect(() => dns.resolveTxt("exemplo.invalid", () => undefined)).toThrow(POLITICA);
    expect(() => dns.reverse("127.0.0.1", () => undefined)).toThrow(POLITICA);
    expect(() => dns.lookupService("127.0.0.1", 80, () => undefined)).toThrow(POLITICA);
  });

  it("dns/promises (import nomeado e padrão): tudo rejeita pela política", async () => {
    await expect(lookup("localhost")).rejects.toThrow(POLITICA);
    await expect(dnsPromises.lookup("localhost")).rejects.toThrow(POLITICA);
    await expect(dnsPromises.resolve4("exemplo.invalid")).rejects.toThrow(POLITICA);
    await expect(dnsPromises.resolve("exemplo.invalid", "MX")).rejects.toThrow(POLITICA);
    await expect(dnsPromises.reverse("127.0.0.1")).rejects.toThrow(POLITICA);
    await expect(dns.promises.lookup("localhost")).rejects.toThrow(POLITICA);
  });

  it("Resolver de dns/promises, com servidor próprio, rejeita antes de consultar", async () => {
    const r = new ResolverPromises({ timeout: 50, tries: 1 });
    r.setServers(["127.0.0.1:9"]);
    await expect(r.resolve4("exemplo.invalid")).rejects.toThrow(POLITICA);
    await expect(r.resolveAny("exemplo.invalid")).rejects.toThrow(POLITICA);
    await expect(r.reverse("127.0.0.1")).rejects.toThrow(POLITICA);
  });

  it("Resolver de callback falha pela política", () => {
    const r = new Resolver({ timeout: 50, tries: 1 });
    r.setServers(["127.0.0.1:9"]);
    expect(() => r.resolve4("exemplo.invalid", () => undefined)).toThrow(POLITICA);
    expect(() => r.reverse("127.0.0.1", () => undefined)).toThrow(POLITICA);
  });

  it("dgram.createSocket falha pela política, mesmo com lookup próprio", () => {
    expect(() => dgram.createSocket("udp4")).toThrow(POLITICA);
    expect(() =>
      dgram.createSocket({ type: "udp4", lookup: (_h, _o, cb) => cb(null, "127.0.0.1", 4) }),
    ).toThrow(POLITICA);
  });

  it("dgram.Socket construído direto não faz bind nem send", () => {
    const Socket = dgram.Socket as unknown as new (tipo: string) => dgram.Socket;
    const s = new Socket("udp4");
    expect(() => s.bind(0, "127.0.0.1")).toThrow(POLITICA);
    expect(() => s.send("x", 9, "127.0.0.1")).toThrow(POLITICA);
    expect(() => s.connect(9, "127.0.0.1")).toThrow(POLITICA);
    s.close();
  });

  it("http2.connect falha pela política", () => {
    expect(() => http2.connect("http://127.0.0.1:9")).toThrow(POLITICA);
  });

  it("fetch rejeita pela política", async () => {
    await expect(fetch("http://127.0.0.1:9/")).rejects.toThrow(POLITICA);
  });

  it("WebSocket falha pela política", () => {
    expect(() => new WebSocket("ws://127.0.0.1:9/")).toThrow(POLITICA);
  });

  it("XMLHttpRequest falha pela política", () => {
    expect(() => new XMLHttpRequest()).toThrow(POLITICA);
  });
});
