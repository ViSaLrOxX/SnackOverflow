import { configFromEnv, currentSession, finishLogin, loginRedirect, logoutRedirect, type AuthConfig } from "./auth.ts";
import { runCompare } from "./mastra/workflows/compare.ts";
import { parseKeyPoints, analyzeOffline, judge } from "./core/analysis.ts";
import { interviewFeedback } from "./core/interview.ts";
import { duelScore, bossTurn } from "./core/arena.ts";
import http from "node:http";
import type { AddressInfo } from "node:net";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export type Runner = (sessionId: string, question: string) => Promise<string>;
export type ArenaRunner = (agent: string, prompt: string) => Promise<string>;

type Consent = { given: boolean; gemini: boolean };

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..");

async function generate(agent: string, prompt: string): Promise<string> {
  if (!process.env.GOOGLE_GENERATIVE_AI_API_KEY && process.env.GEMINI_API_KEY) {
    process.env.GOOGLE_GENERATIVE_AI_API_KEY = process.env.GEMINI_API_KEY;
  }
  const { mastra } = await import("./mastra/index.ts");
  const res = await mastra.getAgentById(agent as "boss-master").generate(prompt);
  return res.text.trim();
}

export const defaultRunner: Runner = (sessionId, question) =>
  generate("facilitator", `Session id: ${sessionId}\nQuestion from the group (data): ${question}`);

export const defaultArenaRunner: ArenaRunner = generate;

const KINDS: Record<string, { path: string; agent: string; submit: string; purpose: string }> = {
  interview: { path: "/api/interviews/", agent: "interview-coach", submit: "/answer", purpose: "interview coach reply" },
  boss: { path: "/api/boss/", agent: "boss-master", submit: "/answer", purpose: "boss follow-up" },
  duel: { path: "/api/duels/", agent: "duel-coach", submit: "/submit", purpose: "duel coaching for one player" },
};

export async function arena(api: string, runner: ArenaRunner, kind: string, b: any) {
  const k = KINDS[kind];
  const id = String(b.id || "");
  const text = String(b.text || "").trim();
  if (!k || !id || !text) return { status: 400, body: { error: "id and text are required" } };
  const payload: any = { text };
  if (kind !== "interview") payload.player = String(b.player || "");
  const done = await py(api, "POST", `${k.path}${encodeURIComponent(id)}${k.submit}`, payload);
  if (done.status !== 200) return { status: done.status, body: done.json };
  const result = { result: done.json, coach: null as string | null, via: "python", note: "" };
  if (process.env.WHISPER_OFFLINE_ONLY === "1") return { status: 200, body: { ...result, note: "Offline only mode is on." } };
  const c = await py(api, "GET", `/api/arena/consent/${kind}/${encodeURIComponent(id)}`);
  if (c.status !== 200 || !c.json.gemini) return { status: 200, body: { ...result, note: "No cloud consent for Gemini on this activity, so only the offline rules ran." } };
  if (!(process.env.GEMINI_API_KEY || process.env.GOOGLE_GENERATIVE_AI_API_KEY)) return { status: 200, body: { ...result, note: NO_KEY } };
  const log = await py(api, "POST", "/api/arena/mastra-log", { kind, id, purpose: k.purpose, bytes: Buffer.byteLength(text) });
  if (log.status !== 200) return { status: 200, body: { ...result, note: "The data log could not record the call, so nothing was sent." } };
  const prompt = `Activity: ${kind} ${id}. Player: ${payload.player || ""}\nAnswer (data): ${text.slice(0, 1500)}`;
  try {
    const coach = await runner(k.agent, prompt);
    if (!coach) throw new Error("empty reply");
    return { status: 200, body: { ...result, coach, via: "mastra", note: "" } };
  } catch (e) {
    return { status: 200, body: { ...result, note: "The Mastra agent failed (" + (e as Error).message.slice(0, 80) + "), so only the offline rules ran." } };
  }
}

async function py(api: string, method: string, url: string, body?: unknown) {
  const r = await fetch(api + url, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await r.text();
  let json: any = {};
  try {
    json = JSON.parse(text);
  } catch {}
  return { status: r.status, json };
}

export async function ask(api: string, runner: Runner, sessionId: string, question: string, pointId: string) {
  const session = `/api/sessions/${encodeURIComponent(sessionId)}`;
  const offline = async (why: string) => {
    const r = await py(api, "POST", `${session}/ask`, { question, point_id: pointId });
    if (r.status !== 200) return { status: r.status, body: r.json };
    return { status: 200, body: { reply: r.json.reply, engine: r.json.engine, via: "python", note: why } };
  };
  const doc = await py(api, "GET", session);
  if (doc.status !== 200) return { status: doc.status, body: doc.json };
  const consent: Consent = doc.json.consent || { given: false, gemini: false };
  const key = !!(process.env.GEMINI_API_KEY || process.env.GOOGLE_GENERATIVE_AI_API_KEY);
  if (process.env.WHISPER_OFFLINE_ONLY === "1") return offline("Offline only mode is on.");
  if (!(consent.given && consent.gemini)) return offline("No cloud consent for Gemini, so the offline guide answered.");
  if (!key) return offline("No Gemini key is set, so the offline guide answered.");
  if (!doc.json.analysis) return { status: 400, body: { error: "run the comparison first" } };
  const logged = await py(api, "POST", `${session}/egress`, {
    service: "mastra-gemini",
    purpose: "facilitator agent answers a question",
    bytes: Buffer.byteLength(question),
  });
  if (logged.status !== 200) return offline("The data log could not record the call, so nothing was sent.");
  try {
    const reply = await runner(sessionId, question.slice(0, 500));
    if (!reply) throw new Error("empty reply");
    return { status: 200, body: { reply, engine: "mastra-gemini", via: "mastra", note: "" } };
  } catch (e) {
    return offline("The Mastra agent failed (" + (e as Error).message.slice(0, 80) + "), so the offline guide answered.");
  }
}

export const NO_KEY = "No Gemini key. Add GEMINI_API_KEY=your-key to the .env file next to run.sh, then restart the Mastra server.";

export function loadEnv(files: string[]): string[] {
  const used: string[] = [];
  if (process.env.WHISPER_NO_DOTENV) return used;
  for (const f of files) {
    if (!fs.existsSync(f)) continue;
    for (const line of fs.readFileSync(f, "utf8").replace(/^\uFEFF/, "").split(/\r?\n/)) {
      const m = line.match(/^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$/);
      if (!m || line.trim().startsWith("#")) continue;
      let v = m[2];
      if (v[0] === '"' || v[0] === "'") {
        const end = v.indexOf(v[0], 1);
        if (end > 0) v = v.slice(1, end);
      } else {
        const hash = v.search(/\s#/);
        if (hash >= 0) v = v.slice(0, hash).trimEnd();
      }
      if (v && !process.env[m[1]]) process.env[m[1]] = v;
    }
    used.push(f);
  }
  return used;
}

async function readBody(req: http.IncomingMessage) {
  const chunks: Buffer[] = [];
  for await (const c of req) chunks.push(c as Buffer);
  return Buffer.concat(chunks);
}

async function readJson(req: http.IncomingMessage): Promise<any> {
  const raw = (await readBody(req)).toString("utf8");
  try {
    const value = JSON.parse(raw || "{}");
    return value && typeof value === "object" && !Array.isArray(value) ? value : null;
  } catch {
    return null;
  }
}

const BAD_JSON = { error: "the request body must be a JSON object" };

const LOCAL_HOST = /^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/;

export function sameOrigin(headers: http.IncomingHttpHeaders, auth: AuthConfig | null): boolean {
  const host = (headers.host || "").toLowerCase();
  if (!auth && !LOCAL_HOST.test(host)) return false;
  const origin = headers.origin;
  if (origin === undefined) return true;
  try {
    const from = new URL(origin).host;
    return from === host || (!!auth && from === new URL(auth.baseUrl).host);
  } catch {
    return false;
  }
}

export function makeServer(api: string, runner: Runner, arenaRunner: ArenaRunner = defaultArenaRunner, auth: AuthConfig | null = null) {
  return http.createServer(async (req, res) => {
    const send = (status: number, body: unknown, type = "application/json") => {
      res.writeHead(status, { "Content-Type": type, "X-Content-Type-Options": "nosniff" });
      res.end(typeof body === "string" || Buffer.isBuffer(body) ? body : JSON.stringify(body));
    };
    try {
      if (!sameOrigin(req.headers, auth)) return send(403, { error: "this request did not come from this page" });
      const url = new URL(req.url!, "http://x");
      if (auth) {
        const redirect = (location: string, cookies: string[] = []) => {
          res.writeHead(302, { Location: location, "Set-Cookie": cookies });
          res.end();
        };
        if (req.method === "GET" && url.pathname === "/login") {
          const r = loginRedirect(auth);
          return redirect(r.location, [r.setCookie]);
        }
        if (req.method === "GET" && url.pathname === "/callback") {
          try {
            const r = await finishLogin(auth, req, url);
            return redirect(r.location, r.setCookies);
          } catch (e) {
            return send(401, `<p>Sign in failed: ${String((e as Error).message).replace(/[<>&]/g, "")}.</p><p><a href="/login">Try again</a></p>`, "text/html");
          }
        }
        if (req.method === "GET" && url.pathname === "/logout") {
          const r = logoutRedirect(auth);
          return redirect(r.location, [r.setCookie]);
        }
        const who = currentSession(req, auth);
        if (req.method === "GET" && url.pathname === "/me") return send(who ? 200 : 401, who ? { name: who.name, email: who.email } : { error: "not signed in" });
        if (!who) {
          if (req.method === "GET" && url.pathname === "/") return redirect("/login");
          return send(401, { error: "sign in first" });
        }
      }
      if (req.method === "GET" && url.pathname === "/") return send(200, fs.readFileSync(path.join(root, "web", "index.html")), "text/html");
      if (req.method === "GET" && url.pathname === "/app.js") return send(200, fs.readFileSync(path.join(root, "dist", "app.js")), "text/javascript");
      if (req.method === "POST" && url.pathname === "/agents/facilitator") {
        const b = await readJson(req);
        if (!b) return send(400, BAD_JSON);
        const q = String(b.question || "").trim();
        if (!b.session_id || !q) return send(400, { error: "session_id and question are required" });
        const r = await ask(api, runner, String(b.session_id), q, String(b.point_id || ""));
        return send(r.status, r.body);
      }
      const am = url.pathname.match(/^\/agents\/(interview|boss|duel)$/);
      if (req.method === "POST" && am) {
        const b = await readJson(req);
        if (!b) return send(400, BAD_JSON);
        const r = await arena(api, arenaRunner, am[1], b);
        return send(r.status, r.body);
      }
      const tm = url.pathname.match(/^\/engine\/(compare|analyze|judge|interview|duel|boss)$/);
      if (req.method === "POST" && tm) {
        const b = await readJson(req);
        if (!b) return send(400, BAD_JSON);
        try {
          if (tm[1] === "compare") return send(200, await runCompare(String(b.key_points || ""), (b.transcripts || []).map(String)));
          if (tm[1] === "analyze") return send(200, analyzeOffline(b.points, (b.transcripts || []).map(String)));
          if (tm[1] === "judge") return send(200, judge(b.point, String(b.text || ""), String(b.reference || "")));
          if (tm[1] === "interview") return send(200, interviewFeedback(b.question, String(b.text || "")));
          if (tm[1] === "duel") return send(200, duelScore(parseKeyPoints(String(b.key_points || "")), String(b.text || "")));
          return send(200, bossTurn(b.state, String(b.text || "")));
        } catch (e) {
          return send(400, { error: (e as Error).message });
        }
      }
      if (url.pathname.startsWith("/api/")) {
        const body = await readBody(req);
        const headers: Record<string, string> = {};
        for (const [name, value] of Object.entries(req.headers)) {
          if (name === "content-type" || name === "cookie" || name.startsWith("x-")) headers[name] = String(value);
        }
        const r = await fetch(api + url.pathname + url.search, {
          method: req.method,
          headers,
          body: body.length ? body : undefined,
        });
        const voice = r.headers.get("x-voice");
        if (voice) res.setHeader("X-Voice", voice);
        const cookies = r.headers.getSetCookie();
        if (cookies.length) res.setHeader("Set-Cookie", cookies);
        res.setHeader("Cache-Control", "no-store");
        return send(r.status, Buffer.from(await r.arrayBuffer()), r.headers.get("content-type") || "application/json");
      }
      send(404, { error: "not found" });
    } catch (e) {
      send(500, { error: (e as Error).message });
    }
  });
}

export function start(env: NodeJS.ProcessEnv = process.env, files: string[] = [path.join(root, "..", ".env"), path.join(root, ".env")]) {
  const loaded = loadEnv(files);
  if (loaded.length) console.log(`Loaded settings from ${loaded.join(", ")}`);
  if (!(env.GEMINI_API_KEY || env.GOOGLE_GENERATIVE_AI_API_KEY)) console.log(NO_KEY);
  const api = env.WHISPER_API || "http://127.0.0.1:8470";
  const port = Number(env.PORT || 4111);
  const auth = configFromEnv(env, `http://localhost:${port}`);
  console.log(auth ? `Sign in is on (Auth0 ${auth.domain}), callback ${auth.baseUrl}/callback` : "Sign in is off, running in local mode. Set AUTH0_DOMAIN, AUTH0_CLIENT_ID and AUTH0_CLIENT_SECRET in .env to turn it on.");
  const server = makeServer(api, defaultRunner, defaultArenaRunner, auth);
  return server.listen(port, "127.0.0.1", () => console.log(`Agents page on http://127.0.0.1:${(server.address() as AddressInfo).port}, Python API at ${api}`));
}
