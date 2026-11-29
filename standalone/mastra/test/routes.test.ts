import { test, type TestContext } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import type { AddressInfo } from "node:net";
import { arena, ask, defaultArenaRunner, defaultRunner, loadEnv, makeServer, sameOrigin, start } from "../src/server.ts";
import { mastra } from "../src/mastra/index.ts";
import { fakeApi, listen, type Reply, type Seen } from "./fake.ts";

const keys = ["GEMINI_API_KEY", "GOOGLE_GENERATIVE_AI_API_KEY", "WHISPER_OFFLINE_ONLY", "WHISPER_NO_DOTENV"];

function env(t: TestContext, values: Record<string, string> = {}) {
  const saved = keys.map((k) => [k, process.env[k]] as const);
  for (const k of keys) delete process.env[k];
  Object.assign(process.env, values);
  t.after(() => {
    for (const [k, v] of saved) {
      if (v === undefined) delete process.env[k];
      else process.env[k] = v;
    }
  });
}

async function agentsPage(t: TestContext, api: string) {
  const server = makeServer(api, async () => "reply");
  const url = await listen(server);
  t.after(() => server.close());
  return url;
}

async function api(t: TestContext, reply?: (seen: Seen) => Reply) {
  const fake = await fakeApi(reply);
  t.after(fake.close);
  return fake;
}

test("the page and its script are served", async (t) => {
  const base = await agentsPage(t, "http://127.0.0.1:1");
  const page = await fetch(base + "/");
  assert.equal(page.headers.get("content-type"), "text/html");
  assert.match(await page.text(), /Whisper Chain agents/);
  const script = await fetch(base + "/app.js");
  assert.equal(script.headers.get("content-type"), "text/javascript");
  assert.equal((await fetch(base + "/nowhere")).status, 404);
});

test("bodies that are not JSON objects are refused with 400", async (t) => {
  const base = await agentsPage(t, "http://127.0.0.1:1");
  for (const route of ["/agents/facilitator", "/agents/duel", "/engine/judge"]) {
    for (const body of ["{", "null", "[1]", "7"]) {
      const r = await fetch(base + route, { method: "POST", body });
      assert.equal(r.status, 400, route + body);
    }
    assert.equal((await fetch(base + route, { method: "POST" })).status, 400, route);
  }
  const r = await fetch(base + "/agents/facilitator", { method: "POST", body: JSON.stringify({ session_id: "a" }) });
  assert.equal(r.status, 400);
});

test("engine routes answer each kind of request", async (t) => {
  const base = await agentsPage(t, "http://127.0.0.1:1");
  const post = async (route: string, body: object) => {
    const r = await fetch(base + "/engine/" + route, { method: "POST", body: JSON.stringify(body) });
    return [r.status, await r.json()] as [number, any];
  };
  const point = { id: "p1", text: "Pumps move heat", keywords: ["pump", "mov", "heat"], wrong: [] };
  assert.equal((await post("judge", { point, text: "Pumps move heat" }))[1].status, "survived");
  assert.equal((await post("analyze", { points: [point], transcripts: ["Pumps move heat", "x"] }))[1].engine, "offline");
  assert.equal((await post("boss", { state: { points: [point], cleared: [], hp: 100, max_hp: 100 }, text: "Pumps move heat" }))[1].state.hp, 0);
  assert.equal((await post("boss", { state: { points: [point], cleared: [], hp: 100, max_hp: 100 } }))[1].state.hp, 100);
  const [status, body] = await post("analyze", {});
  assert.equal(status, 400);
  assert.ok(body.error);
  assert.equal((await post("judge", { point }))[1].status, "lost");
  assert.equal((await post("interview", { question: { q: "q", kw: ["a"], follow: "f" } }))[0], 200);
  assert.equal((await post("duel", {}))[0], 200);
  assert.equal((await post("compare", {}))[0], 400);
});

test("API calls are passed through with their query, body and content type", async (t) => {
  const fake = await api(t, (s) => s.method === "GET" ? [200, "plain", ""] : [201, { ok: 1 }]);
  const base = await agentsPage(t, fake.url);
  const get = await fetch(base + "/api/things?x=1");
  assert.equal(get.headers.get("content-type"), "application/json");
  assert.equal(get.headers.get("x-content-type-options"), "nosniff");
  const post = await fetch(base + "/api/things", { method: "POST", headers: { "Content-Type": "application/json" }, body: '{"a":1}' });
  assert.equal(post.status, 201);
  assert.deepEqual(fake.seen.map((s) => [s.method, s.url, s.body, s.type]),
    [["GET", "/api/things?x=1", "", ""], ["POST", "/api/things", '{"a":1}', "application/json"]]);
});

test("recordings keep their own type and headers on the way through, and the voice header comes back", async (t) => {
  let got: Record<string, unknown> = {};
  const fake = http.createServer((req, res) => {
    got = { type: req.headers["content-type"], duration: req.headers["x-duration"] };
    req.resume();
    req.on("end", () => res.writeHead(200, { "Content-Type": "audio/mpeg", "X-Voice": "elevenlabs" }).end("a"));
  });
  await new Promise<void>((done) => fake.listen(0, "127.0.0.1", done));
  t.after(() => fake.close());
  const base = await agentsPage(t, `http://127.0.0.1:${(fake.address() as AddressInfo).port}`);
  const r = await fetch(base + "/api/sessions/s/steps/0/audio", { method: "PUT", headers: { "Content-Type": "audio/webm", "X-Duration": "3" }, body: "sound" });
  assert.deepEqual(got, { type: "audio/webm", duration: "3" });
  assert.equal(r.headers.get("x-voice"), "elevenlabs");
});

test("an unreachable API is reported as an error", async (t) => {
  const base = await agentsPage(t, "http://127.0.0.1:1");
  assert.equal((await fetch(base + "/api/config")).status, 500);
});

const ready = { consent: { given: true, gemini: true }, analysis: {} };

function sessionApi(over: Partial<Record<"doc" | "log" | "ask", Reply>> = {}) {
  return (s: Seen): Reply => {
    if (s.url.endsWith("/egress")) return over.log ?? [200, {}];
    if (s.url.endsWith("/ask")) return over.ask ?? [200, { reply: "offline reply", engine: "offline" }];
    return over.doc ?? [200, ready];
  };
}

test("a session id cannot escape its path", async (t) => {
  env(t);
  const fake = await api(t, sessionApi({ doc: [404, { error: "no such session" }] }));
  const out = await ask(fake.url, async () => "x", "../arena/xp-table?", "q", "");
  assert.deepEqual(out, { status: 404, body: { error: "no such session" } });
  assert.equal(fake.seen[0].url, "/api/sessions/..%2Farena%2Fxp-table%3F");
});

test("the facilitator falls back or explains when it cannot call the agent", async (t) => {
  env(t, { GEMINI_API_KEY: "k" });
  const answer = async (over: Parameters<typeof sessionApi>[0], runner = async () => "agent") => {
    const fake = await api(t, sessionApi(over));
    return ask(fake.url, runner, "s", "q", "p1") as Promise<{ status: number; body: any }>;
  };
  assert.equal((await answer({ doc: [200, { consent: ready.consent }] })).status, 400);
  assert.match((await answer({ doc: [200, {}] })).body.note, /No cloud consent/);
  assert.match((await answer({ log: [500, {}] })).body.note, /could not record/);
  assert.match((await answer({}, async () => "")).body.note, /empty reply/);
  assert.deepEqual(await answer({ log: [500, {}], ask: [409, { error: "not ready" }] }), { status: 409, body: { error: "not ready" } });
  assert.equal((await answer({ doc: [500, "<html>", "text/html"] })).status, 500);
});

test("arena coaching reports every reason for staying offline", async (t) => {
  env(t, { GEMINI_API_KEY: "k" });
  const coach = async (over: Partial<Record<"submit" | "consent" | "log", Reply>>, runner = async () => "coach", body: object = { id: "a b", text: "answer" }) => {
    const fake = await api(t, (s) => {
      if (s.url.includes("/consent/")) return over.consent ?? [200, { gemini: true }];
      if (s.url.endsWith("/mastra-log")) return over.log ?? [200, {}];
      return over.submit ?? [200, { done: true }];
    });
    return arena(fake.url, runner, "duel", body) as Promise<{ status: number; body: any }>;
  };
  assert.equal((await arena("http://127.0.0.1:1", async () => "", "chess", { id: "a", text: "b" })).status, 400);
  assert.deepEqual(await coach({ submit: [409, { error: "full" }] }), { status: 409, body: { error: "full" } });
  assert.match((await coach({ consent: [404, {}] })).body.note, /No cloud consent/);
  assert.match((await coach({ log: [500, {}] })).body.note, /could not record/);
  assert.match((await coach({}, async () => "")).body.note, /empty reply/);
  assert.equal((await coach({})).body.coach, "coach");
});

test("the default runners hand the Gemini key to Mastra and trim the reply", async (t) => {
  env(t, { GEMINI_API_KEY: "k1" });
  const asked: string[] = [];
  for (const id of ["facilitator", "boss-master"] as const) {
    const agent = mastra.getAgentById(id as "boss-master") as any;
    t.mock.method(agent, "generate", async (prompt: string) => {
      asked.push(prompt);
      return { text: `  from ${id}  ` };
    });
  }
  assert.equal(await defaultRunner("s1", "why?"), "from facilitator");
  assert.equal(process.env.GOOGLE_GENERATIVE_AI_API_KEY, "k1");
  process.env.GEMINI_API_KEY = "k2";
  assert.equal(await defaultArenaRunner("boss-master", "go"), "from boss-master");
  assert.equal(process.env.GOOGLE_GENERATIVE_AI_API_KEY, "k1");
  assert.deepEqual(asked, ["Session id: s1\nQuestion from the group (data): why?", "go"]);
});

function envFile(text: string) {
  const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "wc-env-")), ".env");
  fs.writeFileSync(file, text);
  return file;
}

test("env files handle comments, quotes and the off switch", (t) => {
  env(t);
  const file = envFile('﻿WC_T_A=value # note\nWC_T_B="open\nnot a setting\n');
  t.after(() => {
    delete process.env.WC_T_A;
    delete process.env.WC_T_B;
  });
  process.env.WHISPER_NO_DOTENV = "1";
  assert.deepEqual(loadEnv([file]), []);
  delete process.env.WHISPER_NO_DOTENV;
  loadEnv([file]);
  assert.deepEqual([process.env.WC_T_A, process.env.WC_T_B], ["value", '"open']);
});

async function started(t: TestContext, settings: NodeJS.ProcessEnv, files?: string[]) {
  const lines: string[] = [];
  const log = t.mock.method(console, "log", (line: string) => lines.push(line));
  const server = start(settings, files);
  await new Promise((r) => server.once("listening", r));
  log.mock.restore();
  t.after(() => server.close());
  return { lines, url: `http://127.0.0.1:${(server.address() as AddressInfo).port}` };
}

test("starting in local mode says what was loaded and what is missing", async (t) => {
  env(t);
  const file = envFile("WC_T_C=1\n");
  t.after(() => delete process.env.WC_T_C);
  const { lines, url } = await started(t, { PORT: "0" }, [file]);
  assert.match(lines.join("\n"), /Loaded settings from .*\.env\nNo Gemini key[\s\S]*Sign in is off/);
  assert.equal((await fetch(url + "/")).status, 200);
});

test("the default port is 4111", (t) => {
  env(t, { WHISPER_NO_DOTENV: "1" });
  const lines: string[] = [];
  t.mock.method(console, "log", (line: string) => lines.push(line));
  const listen = t.mock.method(http.Server.prototype, "listen", function (this: http.Server) {
    return this;
  });
  start({});
  assert.deepEqual(listen.mock.calls[0].arguments.slice(0, 2), [4111, "127.0.0.1"]);
});

test("starting with Auth0 settings turns sign in on", async (t) => {
  env(t, { WHISPER_NO_DOTENV: "1" });
  const { lines, url } = await started(t, {
    PORT: "0", GEMINI_API_KEY: "k", AUTH0_DOMAIN: "d.example", AUTH0_CLIENT_ID: "c", AUTH0_CLIENT_SECRET: "s", WHISPER_API: "http://127.0.0.1:1",
  });
  assert.match(lines[0], /Sign in is on \(Auth0 d\.example\)/);
  assert.equal((await fetch(url + "/", { redirect: "manual" })).headers.get("location"), "/login");
});

function send(base: string, method: string, route: string, headers: Record<string, string>, body = "") {
  return new Promise<number>((resolve, reject) => {
    const req = http.request(base + route, { method, headers }, (res) => {
      res.resume();
      res.on("end", () => resolve(res.statusCode!));
    });
    req.on("error", reject);
    req.end(body);
  });
}

test("requests from other websites are refused before anything is passed on", async (t) => {
  const fake = await api(t);
  const base = await agentsPage(t, fake.url);
  const own = new URL(base).host;
  const foreign: Record<string, string>[] = [
    { host: "attacker.example" },
    { host: "localhost.attacker.example:4111" },
    { host: own, origin: "http://attacker.example" },
    { host: own, origin: "null" },
    { host: own, origin: "not an address" },
    { host: "attacker.example", origin: "http://attacker.example" },
  ];
  for (const headers of foreign) {
    for (const [method, route] of [["GET", "/api/sessions"], ["POST", "/api/sessions/a/consent"], ["GET", "/"], ["POST", "/engine/duel"]]) {
      assert.equal(await send(base, method, route, headers, method === "POST" ? "{}" : ""), 403, route + JSON.stringify(headers));
    }
  }
  assert.equal(fake.seen.length, 0);
  assert.equal(await send(base, "POST", "/api/sessions", { host: own, origin: base }, "{}"), 200);
  assert.equal(await send(base, "GET", "/api/sessions", { host: "localhost:4111", origin: "http://localhost:4111" }), 200);
  assert.equal(fake.seen.length, 2);
});

test("the local address rule and the sign-in address", () => {
  for (const host of ["localhost", "LocalHost:4111", "127.0.0.1:9", "[::1]:4111"]) assert.ok(sameOrigin({ host }, null), host);
  for (const host of ["", "10.0.0.5:4111", "localhost.evil", "evil.localhost:1"]) assert.ok(!sameOrigin({ host }, null), host);
  assert.ok(!sameOrigin({}, null));
  const auth = { domain: "d", clientId: "c", clientSecret: "s", baseUrl: "https://agents.example.com", sessionSecret: "x" };
  assert.ok(sameOrigin({ host: "agents.example.com" }, auth));
  assert.ok(sameOrigin({ host: "agents.example.com", origin: "https://agents.example.com" }, auth));
  assert.ok(sameOrigin({ host: "127.0.0.1:4111", origin: "https://agents.example.com" }, auth));
  assert.ok(!sameOrigin({ host: "agents.example.com", origin: "https://evil.example" }, auth));
  assert.ok(!sameOrigin({ host: "agents.example.com", origin: "null" }, auth));
  assert.ok(!sameOrigin({ origin: "https://evil.example" }, auth));
});

test("the API proxy keeps room browser credentials on both sides of the response", async (t) => {
  const cookie = "wc_room_ABC123_0=seat-key";
  const upstream = http.createServer((req, res) => {
    res.writeHead(200, { "Set-Cookie": cookie + "; Path=/api/; HttpOnly; SameSite=Strict" });
    res.end(req.headers.cookie || "");
  });
  const apiUrl = await listen(upstream);
  t.after(() => upstream.close());
  const base = await agentsPage(t, apiUrl);
  const result = await fetch(base + "/api/rooms/ABC123", { headers: { Cookie: cookie } });
  assert.equal(await result.text(), cookie);
  assert.deepEqual(result.headers.getSetCookie(), [cookie + "; Path=/api/; HttpOnly; SameSite=Strict"]);
  assert.equal(result.headers.get("cache-control"), "no-store");
});
