import { test, type TestContext } from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import type http from "node:http";
import { configFromEnv, currentSession, finishLogin, isSecureBase, loginRedirect, sign, unsign, type AuthConfig } from "../src/auth.ts";
import { makeServer } from "../src/server.ts";
import { listen } from "./fake.ts";

const { publicKey, privateKey } = crypto.generateKeyPairSync("rsa", { modulusLength: 2048 });
const jwk = { ...publicKey.export({ format: "jwk" }), kid: "k1" };
const now = () => Math.floor(Date.now() / 1000);

function token(claims: object, head: object = { alg: "RS256", kid: "k1" }) {
  const encode = (o: object) => Buffer.from(JSON.stringify(o)).toString("base64url");
  const signed = `${encode(head)}.${encode(claims)}`;
  return `${signed}.${crypto.sign("RSA-SHA256", Buffer.from(signed), privateKey).toString("base64url")}`;
}

type Options = { claims?: object; head?: object; idToken?: string | null; keys?: object; status?: number };

async function signIn(options: Options = {}, query = "code=abc") {
  const cfg: AuthConfig = { domain: "t.example", clientId: "client", clientSecret: "s", baseUrl: "http://localhost:4111", sessionSecret: "k".repeat(32) };
  const begin = loginRedirect(cfg);
  const q = new URL(begin.location).searchParams;
  const claims = { iss: "https://t.example/", aud: "client", sub: "u", exp: now() + 100, nonce: q.get("nonce"), ...options.claims };
  cfg.fetchImpl = (async (url: string) => {
    if (url.endsWith("jwks.json")) return Response.json(options.keys ?? { keys: [jwk] });
    const idToken = options.idToken === undefined ? token(claims, options.head) : options.idToken;
    return Response.json(idToken === null ? {} : { id_token: idToken }, { status: options.status ?? 200 });
  }) as typeof fetch;
  const req = { headers: { cookie: begin.setCookie.split(";")[0] } } as http.IncomingMessage;
  const out = await finishLogin(cfg, req, new URL(`http://localhost/callback?state=${q.get("state")}&${query}`));
  const raw = decodeURIComponent(out.setCookies[0].split(";")[0].slice("wc_session=".length));
  return JSON.parse(unsign(raw, cfg.sessionSecret)!);
}

test("a session keeps the best name available and lasts at most eight hours", async () => {
  assert.deepEqual([(await signIn({ claims: { name: "N", email: "e@x" } })).name, (await signIn({ claims: { nickname: "nick" } })).name], ["N", "nick"]);
  const bare = await signIn({ claims: { aud: ["other", "client"], exp: now() + 100000 } });
  assert.deepEqual([bare.name, bare.email], ["", ""]);
  assert.ok(bare.exp <= now() + 8 * 3600);
});

test("sign in refuses anything that does not check out", async () => {
  const cases: [Options, RegExp, string?][] = [
    [{}, /no code returned/, "nothing=1"],
    [{}, /access_denied/, "error_description=access_denied"],
    [{ status: 400 }, /token exchange failed/],
    [{ idToken: null }, /token exchange failed/],
    [{ idToken: "not-a-token" }, /malformed token/],
    [{ head: { alg: "HS256", kid: "k1" } }, /unexpected token algorithm/],
    [{ head: { alg: "RS256", kid: "other" } }, /signing key not found/],
    [{ keys: { error: "down" } }, /signing key not found/],
    [{ claims: { iss: "https://evil/" } }, /wrong issuer/],
    [{ claims: { aud: "someone-else" } }, /wrong audience/],
  ];
  for (const [options, message, query] of cases) await assert.rejects(signIn(options, query), message);
});

test("without an injected fetch the real one is used", async (t) => {
  const cfg: AuthConfig = { domain: "t.example", clientId: "c", clientSecret: "s", baseUrl: "http://localhost:1", sessionSecret: "k" };
  const begin = loginRedirect(cfg);
  const state = new URL(begin.location).searchParams.get("state");
  const req = { headers: { cookie: begin.setCookie.split(";")[0] } } as http.IncomingMessage;
  const replies = [Response.json({ id_token: token({}) }), Response.json({ keys: [] })];
  const seen: string[] = [];
  t.mock.method(globalThis, "fetch", async (url: string) => {
    seen.push(url);
    return replies.shift()!;
  });
  await assert.rejects(finishLogin(cfg, req, new URL(`http://localhost/callback?state=${state}&code=1`)), /signing key not found/);
  assert.deepEqual(seen, ["https://t.example/oauth/token", "https://t.example/.well-known/jwks.json"]);
});

test("unreadable cookies are ignored", () => {
  const cfg = { sessionSecret: "k" } as AuthConfig;
  const session = sign(JSON.stringify({ exp: now() + 60, sub: "u" }), "k");
  const read = (cookie?: string) => currentSession({ headers: { cookie } } as http.IncomingMessage, cfg);
  assert.equal(read(), null);
  assert.equal(read(`other=%E0%A4%A; junk; =x; wc_session=${session}`)?.sub, "u");
  assert.equal(read(`wc_session=${sign("not json", "k")}`), null);
  for (const bad of [undefined, "", "abc.", ".abc", "abc.def"]) assert.equal(unsign(bad, "k"), null);
});

test("cookies are only left unmarked on local http", () => {
  assert.equal(isSecureBase("not a url"), true);
  assert.equal(isSecureBase("https://localhost"), true);
  assert.equal(isSecureBase("http://[::1]:4111"), false);
});

test("settings come from the environment with sensible defaults", (t: TestContext) => {
  const env = { AUTH0_DOMAIN: "d", AUTH0_CLIENT_ID: "c", AUTH0_CLIENT_SECRET: "s", WHISPER_BASE_URL: "https://x", WHISPER_SESSION_SECRET: "fixed" };
  const cfg = configFromEnv(env)!;
  assert.deepEqual([cfg.baseUrl, cfg.sessionSecret, cfg.allowedEmails], ["https://x", "fixed", []]);
  const saved = process.env.WHISPER_AUTH;
  t.after(() => saved === undefined ? delete process.env.WHISPER_AUTH : process.env.WHISPER_AUTH = saved);
  process.env.WHISPER_AUTH = "off";
  assert.equal(configFromEnv(), null);
});

test("a failed sign in page cannot be used to inject markup", async (t) => {
  const cfg: AuthConfig = { domain: "t.example", clientId: "c", clientSecret: "s", baseUrl: "http://localhost:1", sessionSecret: "k" };
  const server = makeServer("http://127.0.0.1:1", async () => "", undefined, cfg);
  const url = await listen(server);
  t.after(() => server.close());
  const begin = await fetch(url + "/login", { redirect: "manual" });
  const state = new URL(begin.headers.get("location")!).searchParams.get("state");
  const cookie = begin.headers.getSetCookie()[0].split(";")[0];
  const r = await fetch(`${url}/callback?state=${state}&error_description=%3Cscript%3E`, { headers: { cookie } });
  assert.equal(r.status, 401);
  assert.match(await r.text(), /Sign in failed: script\./);
});
