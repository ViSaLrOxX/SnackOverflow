import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import type { AddressInfo } from "node:net";
import { makeServer } from "../src/server.ts";

let py: ChildProcess;
let api = "";
let calls: string[] = [];
let mode: "ok" | "fail" = "ok";
let arenaCalls: string[] = [];
const arenaRunner = async (agent: string, prompt: string) => {
  arenaCalls.push(agent);
  if (mode === "fail") throw new Error("model down");
  return "Coach says: " + agent;
};
const runner = async (sid: string, q: string) => {
  calls.push(q);
  if (mode === "fail") throw new Error("model down");
  return "Student 2 changed moves to makes.";
};
let agents: ReturnType<typeof makeServer>;
let base = "";

async function j(method: string, url: string, body?: unknown, host = api) {
  const r = await fetch(host + url, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return { status: r.status, json: (await r.json()) as any };
}

before(async () => {
  const port = 8800 + Math.floor(Math.random() * 500);
  const data = fs.mkdtempSync(path.join(os.tmpdir(), "wc-agents-"));
  py = spawn("python3", ["-m", "whisperchain", "serve", "--port", String(port), "--data", data], { cwd: path.resolve("..") });
  api = `http://127.0.0.1:${port}`;
  for (let i = 0; i < 60; i++) {
    try {
      await fetch(api + "/api/config");
      break;
    } catch {
      await new Promise((r) => setTimeout(r, 200));
    }
  }
  agents = makeServer(api, runner, arenaRunner);
  await new Promise<void>((r) => agents.listen(0, "127.0.0.1", r));
  base = `http://127.0.0.1:${(agents.address() as AddressInfo).port}`;
});

after(() => {
  py.kill();
  agents.close();
});

async function session(consent: boolean) {
  const s = await j("POST", "/api/sample");
  if (consent) await j("POST", `/api/sessions/${s.json.id}/consent`, { names: ["Ana"], gemini: true });
  return s.json.id as string;
}

test("no consent: the offline guide answers and the agent is not called", async () => {
  process.env.GEMINI_API_KEY = "k";
  calls = [];
  const id = await session(false);
  const r = await j("POST", "/agents/facilitator", { session_id: id, question: "where?" }, base);
  assert.equal(r.status, 200);
  assert.equal(r.json.via, "python");
  assert.equal(r.json.engine, "offline");
  assert.deepEqual(calls, []);
});

test("consent and key: the agent answers and the call is logged", async () => {
  process.env.GEMINI_API_KEY = "k";
  mode = "ok";
  calls = [];
  const id = await session(true);
  const r = await j("POST", "/agents/facilitator", { session_id: id, question: "where?" }, base);
  assert.equal(r.json.engine, "mastra-gemini");
  assert.equal(calls.length, 1);
  const eg = await j("GET", `/api/sessions/${id}/egress`);
  assert.equal(eg.json.egress.at(-1).service, "mastra-gemini");
});

test("agent failure falls back to the offline guide", async () => {
  process.env.GEMINI_API_KEY = "k";
  mode = "fail";
  const id = await session(true);
  const r = await j("POST", "/agents/facilitator", { session_id: id, question: "where?" }, base);
  assert.equal(r.status, 200);
  assert.equal(r.json.via, "python");
  assert.match(r.json.note, /failed/);
});

test("no key: nothing is sent", async () => {
  delete process.env.GEMINI_API_KEY;
  delete process.env.GOOGLE_GENERATIVE_AI_API_KEY;
  calls = [];
  const id = await session(true);
  const r = await j("POST", "/agents/facilitator", { session_id: id, question: "where?" }, base);
  assert.equal(r.json.via, "python");
  assert.deepEqual(calls, []);
});

test("offline only mode wins over consent", async () => {
  process.env.GEMINI_API_KEY = "k";
  process.env.WHISPER_OFFLINE_ONLY = "1";
  calls = [];
  const id = await session(true);
  const r = await j("POST", "/agents/facilitator", { session_id: id, question: "where?" }, base);
  delete process.env.WHISPER_OFFLINE_ONLY;
  assert.equal(r.json.via, "python");
  assert.deepEqual(calls, []);
});

test("the egress log refuses other services", async () => {
  const id = await session(true);
  const r = await j("POST", `/api/sessions/${id}/egress`, { service: "gemini", purpose: "x", bytes: 1 });
  assert.equal(r.status, 400);
});

const KP = "A heat pump moves heat from a cold place to a warm place | wrong: creates heat\nIt needs electricity to move heat";
const consent = { cloud_consent: true, consent_names: ["Ana"], cloud_providers: ["gemini"] };

async function newInterview(c: boolean) {
  const r = await j("POST", "/api/interviews", { name: "Ana", kind: "technical", count: 1, ...(c ? consent : {}) });
  return r.json.id as string;
}

test("interview: offline scoring always runs, the agent only with consent", async () => {
  process.env.GEMINI_API_KEY = "k";
  mode = "ok";
  arenaCalls = [];
  const plain = await newInterview(false);
  const a = await j("POST", "/agents/interview", { id: plain, text: "A queue is first in first out." }, base);
  assert.equal(a.status, 200);
  assert.ok(a.json.result.feedback);
  assert.equal(a.json.coach, null);
  assert.deepEqual(arenaCalls, []);
  const withC = await newInterview(true);
  const b = await j("POST", "/agents/interview", { id: withC, text: "A queue is first in first out." }, base);
  assert.equal(b.json.via, "mastra");
  assert.deepEqual(arenaCalls, ["interview-coach"]);
  const eg = await j("GET", `/api/arena/egress/${withC}`);
  assert.equal(eg.json.egress.at(-1).service, "mastra-gemini");
});

test("interview: agent failure keeps the offline result", async () => {
  process.env.GEMINI_API_KEY = "k";
  mode = "fail";
  const id = await newInterview(true);
  const r = await j("POST", "/agents/interview", { id, text: "A queue is first in first out." }, base);
  assert.equal(r.status, 200);
  assert.equal(r.json.coach, null);
  assert.match(r.json.note, /failed/);
});

test("interview: offline only and missing key block the agent", async () => {
  mode = "ok";
  arenaCalls = [];
  process.env.GEMINI_API_KEY = "k";
  process.env.WHISPER_OFFLINE_ONLY = "1";
  const id = await newInterview(true);
  const r = await j("POST", "/agents/interview", { id, text: "A queue is first in first out." }, base);
  delete process.env.WHISPER_OFFLINE_ONLY;
  assert.equal(r.json.coach, null);
  delete process.env.GEMINI_API_KEY;
  delete process.env.GOOGLE_GENERATIVE_AI_API_KEY;
  const id2 = await newInterview(true);
  const r2 = await j("POST", "/agents/interview", { id: id2, text: "A queue is first in first out." }, base);
  assert.equal(r2.json.coach, null);
  assert.deepEqual(arenaCalls, []);
});

test("boss and duel go through their agents with consent", async () => {
  process.env.GEMINI_API_KEY = "k";
  mode = "ok";
  arenaCalls = [];
  const boss = await j("POST", "/api/boss", { name: "Ana", ...consent });
  const b = await j("POST", "/agents/boss", { id: boss.json.id, player: "Ana", text: "A heat pump moves heat using electricity." }, base);
  assert.equal(b.status, 200);
  assert.equal(b.json.via, "mastra");
  const duel = await j("POST", "/api/duels", { title: "Heat", key_points: KP, ...consent });
  const d = await j("POST", "/agents/duel", { id: duel.json.id, player: "Ana", text: "It moves heat with electricity." }, base);
  assert.equal(d.status, 200);
  assert.equal(d.json.via, "mastra");
  assert.deepEqual(arenaCalls, ["boss-master", "duel-coach"]);
});

test("bad requests are rejected", async () => {
  const r = await j("POST", "/agents/interview", { id: "", text: "" }, base);
  assert.equal(r.status, 400);
});

test("engine routes run the TypeScript scoring", async () => {
  const srv = makeServer("http://127.0.0.1:1", async () => "");
  await new Promise<void>((r) => srv.listen(0, "127.0.0.1", () => r()));
  const port = (srv.address() as any).port;
  const post = async (p: string, b: unknown) => (await fetch(`http://127.0.0.1:${port}${p}`, { method: "POST", body: JSON.stringify(b) })).json() as Promise<any>;
  const kp = "Heat moves from cold to warm using electricity\nThe compressor does the work";
  const c = await post("/engine/compare", { key_points: kp, transcripts: ["Heat moves from cold to warm using electricity. The compressor does the work.", "Heat moves using electricity.", "It makes heat."] });
  assert.equal(c.engine, "offline");
  assert.equal(c.points.length, 2);
  const d = await post("/engine/duel", { key_points: kp, text: "Heat moves from cold to warm using electricity." });
  assert.ok(d.score > 0);
  const i = await post("/engine/interview", { question: { q: "What is a heat pump", kw: ["heat", "pump"], follow: "Why?" }, text: "A heat pump moves heat because it uses work." });
  assert.ok(i.scores.accuracy >= 1);
  srv.close();
});

import { loadEnv, NO_KEY } from "../src/server.ts";

test("loadEnv fills missing values, keeps the shell's, and the no-key message says where to look", () => {
  delete process.env.WHISPER_NO_DOTENV;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wc-env-"));
  const file = path.join(dir, ".env");
  fs.writeFileSync(file, "# c\nWC_ENV_A=one\nexport WC_ENV_B=\"two words\"\nWC_ENV_C=from-file\nWC_ENV_D=\n");
  process.env.WC_ENV_C = "from-shell";
  delete process.env.WC_ENV_A;
  assert.deepEqual(loadEnv([file, path.join(dir, "nope")]), [file]);
  assert.equal(process.env.WC_ENV_A, "one");
  assert.equal(process.env.WC_ENV_B, "two words");
  assert.equal(process.env.WC_ENV_C, "from-shell");
  assert.equal(process.env.WC_ENV_D, undefined);
  assert.match(NO_KEY, /GEMINI_API_KEY/);
  assert.match(NO_KEY, /\.env/);
  for (const k of ["WC_ENV_A", "WC_ENV_B", "WC_ENV_C"]) delete process.env[k];
});

test("loadEnv drops a byte order mark and trailing comments on unquoted values", () => {
  delete process.env.WHISPER_NO_DOTENV;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wc-env-"));
  const file = path.join(dir, ".env");
  fs.writeFileSync(file, "\uFEFFWC_BOM_A=1\nWC_BOM_B=2 # note\nWC_BOM_C=\"x # y\" # tail\nWC_BOM_D=a#b\n");
  for (const k of ["WC_BOM_A", "WC_BOM_B", "WC_BOM_C", "WC_BOM_D"]) delete process.env[k];
  loadEnv([file]);
  assert.equal(process.env.WC_BOM_A, "1");
  assert.equal(process.env.WC_BOM_B, "2");
  assert.equal(process.env.WC_BOM_C, "x # y");
  assert.equal(process.env.WC_BOM_D, "a#b");
  for (const k of ["WC_BOM_A", "WC_BOM_B", "WC_BOM_C", "WC_BOM_D"]) delete process.env[k];
});
