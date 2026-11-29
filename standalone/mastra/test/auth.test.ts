import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import type { AddressInfo } from "node:net";
import { makeServer } from "../src/server.ts";
import { configFromEnv, sign, unsign, type AuthConfig } from "../src/auth.ts";

const DOMAIN = "tenant.example.auth0.com";
const CLIENT = "client123";
const { publicKey, privateKey } = crypto.generateKeyPairSync("rsa", { modulusLength: 2048 });
const other = crypto.generateKeyPairSync("rsa", { modulusLength: 2048 });
const jwk = { ...publicKey.export({ format: "jwk" }), kid: "k1", alg: "RS256", use: "sig" };

let nonceSeen = "";
let tokenMode: "ok" | "badnonce" | "badsig" | "expired" | "rejected" = "ok";
let tokenCalls: string[] = [];
let emailVerified = true;

function jwt(claims: Record<string, unknown>, key = privateKey) {
  const b = (o: unknown) => Buffer.from(JSON.stringify(o)).toString("base64url");
  const head = b({ alg: "RS256", kid: "k1" });
  const body = b(claims);
  const sig = crypto.sign("RSA-SHA256", Buffer.from(`${head}.${body}`), key).toString("base64url");
  return `${head}.${body}.${sig}`;
}

const fakeFetch = (async (input: any, init?: any) => {
  const url = String(input);
  const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  if (url.endsWith("/.well-known/jwks.json")) return json(200, { keys: [jwk] });
  if (url.endsWith("/oauth/token")) {
    tokenCalls.push(String(init.body));
    if (tokenMode === "rejected") return json(403, { error_description: "bad code" });
    const claims: Record<string, unknown> = {
      iss: `https://${DOMAIN}/`, aud: CLIENT, sub: "auth0|u1", name: "Vishal", email: "v@example.com", email_verified: emailVerified,
      exp: Math.floor(Date.now() / 1000) + (tokenMode === "expired" ? -60 : 3600), nonce: tokenMode === "badnonce" ? "other" : nonceSeen,
    };
    return json(200, { id_token: jwt(claims, tokenMode === "badsig" ? other.privateKey : privateKey) });
  }
  return json(404, {});
}) as typeof fetch;

let srv: ReturnType<typeof makeServer>;
let base = "";
let cfg: AuthConfig;

before(async () => {
  cfg = { domain: DOMAIN, clientId: CLIENT, clientSecret: "shh", baseUrl: "", sessionSecret: "s".repeat(32), fetchImpl: fakeFetch };
  srv = makeServer("http://127.0.0.1:1", async () => "", undefined, cfg);
  await new Promise<void>((r) => srv.listen(0, "127.0.0.1", r));
  base = `http://127.0.0.1:${(srv.address() as AddressInfo).port}`;
  cfg.baseUrl = base;
});
after(() => srv.close());

const get = (p: string, cookie = "") => fetch(base + p, { redirect: "manual", headers: cookie ? { Cookie: cookie } : {} });
const jar = (r: Response) => r.headers.getSetCookie().map((c) => c.split(";")[0]).filter((c) => !c.endsWith("="));

async function startLogin() {
  const r = await get("/login");
  assert.equal(r.status, 302);
  const loc = new URL(r.headers.get("location")!);
  assert.equal(loc.host, DOMAIN);
  assert.equal(loc.searchParams.get("response_type"), "code");
  assert.equal(loc.searchParams.get("scope"), "openid profile email");
  assert.equal(loc.searchParams.get("redirect_uri"), `${base}/callback`);
  nonceSeen = loc.searchParams.get("nonce")!;
  return { state: loc.searchParams.get("state")!, cookie: jar(r).join("; ") };
}

test("no session: page redirects to login and the API says sign in", async () => {
  const p = await get("/");
  assert.equal(p.status, 302);
  assert.equal(p.headers.get("location"), "/login");
  for (const path of ["/api/config", "/me"]) assert.equal((await get(path)).status, 401);
  const e = await fetch(base + "/engine/duel", { method: "POST", body: "{}" });
  assert.equal(e.status, 401);
});

test("full sign in sets a session, /me answers, logout clears it", async () => {
  tokenMode = "ok";
  tokenCalls = [];
  const { state, cookie } = await startLogin();
  const cb = await get(`/callback?code=abc&state=${state}`, cookie);
  assert.equal(cb.status, 302);
  assert.equal(cb.headers.get("location"), "/");
  const session = jar(cb).join("; ");
  assert.match(session, /wc_session=/);
  assert.match(tokenCalls[0], /client_secret=shh/);
  const me = await (await get("/me", session)).json() as any;
  assert.deepEqual(me, { name: "Vishal", email: "v@example.com" });
  assert.equal((await get("/", session)).status, 200);
  const out = await get("/logout", session);
  assert.equal(out.status, 302);
  assert.match(out.headers.get("location")!, new RegExp(`^https://${DOMAIN}/v2/logout`));
  assert.match(out.headers.getSetCookie().join(";"), /wc_session=;/);
});

for (const mode of ["badnonce", "badsig", "expired", "rejected"] as const) {
  test(`callback refuses a ${mode} token`, async () => {
    tokenMode = mode;
    const { state, cookie } = await startLogin();
    const cb = await get(`/callback?code=abc&state=${state}`, cookie);
    assert.equal(cb.status, 401);
    assert.equal(jar(cb).some((c) => c.startsWith("wc_session=")), false);
  });
}

test("callback refuses a wrong state and a missing login cookie", async () => {
  tokenMode = "ok";
  const { cookie } = await startLogin();
  assert.equal((await get("/callback?code=abc&state=wrong", cookie)).status, 401);
  assert.equal((await get("/callback?code=abc&state=x")).status, 401);
});

test("a forged or expired session cookie is not accepted", async () => {
  const good = sign(JSON.stringify({ sub: "x", name: "n", email: "e", exp: Math.floor(Date.now() / 1000) + 100 }), cfg.sessionSecret);
  assert.equal((await get("/me", `wc_session=${good}`)).status, 200);
  const forged = sign(JSON.stringify({ sub: "x", name: "n", email: "e", exp: Math.floor(Date.now() / 1000) + 100 }), "wrong secret");
  assert.equal((await get("/me", `wc_session=${forged}`)).status, 401);
  const old = sign(JSON.stringify({ sub: "x", name: "n", email: "e", exp: 1 }), cfg.sessionSecret);
  assert.equal((await get("/me", `wc_session=${old}`)).status, 401);
  assert.equal(unsign("garbage", cfg.sessionSecret), null);
});

test("local mode: no Auth0 settings means no sign in", () => {
  assert.equal(configFromEnv({}), null);
  for (const half of [{ AUTH0_DOMAIN: "d", AUTH0_CLIENT_ID: "c" }, { AUTH0_CLIENT_ID: "c" }, { AUTH0_CLIENT_SECRET: "s" }, { AUTH0_ALLOWED_EMAILS: "a@x.com" }]) {
    assert.throws(() => configFromEnv(half as any), /only partly set up/);
  }
  assert.equal(configFromEnv({ AUTH0_ALLOWED_EMAILS: "  " } as any), null);
  assert.equal(configFromEnv({ AUTH0_DOMAIN: "d", AUTH0_CLIENT_ID: "c", AUTH0_CLIENT_SECRET: "s", WHISPER_AUTH: "off" }), null);
  const on = configFromEnv({ AUTH0_DOMAIN: "d", AUTH0_CLIENT_ID: "c", AUTH0_CLIENT_SECRET: "s" }, "http://localhost:4111");
  assert.equal(on?.baseUrl, "http://localhost:4111");
});

test("allowed email list: only listed, verified accounts get a session", async () => {
  tokenMode = "ok";
  const attempt = async () => {
    const { state, cookie } = await startLogin();
    return get(`/callback?code=abc&state=${state}`, cookie);
  };
  cfg.allowedEmails = ["someone@else.com"];
  assert.equal((await attempt()).status, 401);
  cfg.allowedEmails = ["V@Example.com"];
  const ok = await attempt();
  assert.equal(ok.status, 302);
  assert.match(jar(ok).join(";"), /wc_session=/);
  emailVerified = false;
  assert.equal((await attempt()).status, 401);
  emailVerified = true;
  cfg.allowedEmails = [];
  assert.equal((await attempt()).status, 302);
});

test("session cookie is Secure when the site is not on localhost", async () => {
  const saved = cfg.baseUrl;
  cfg.baseUrl = "https://class.example.org";
  const r = await get("/login");
  assert.match(r.headers.getSetCookie().join(";"), /; Secure/);
  cfg.baseUrl = saved;
  const l = await get("/login");
  assert.doesNotMatch(l.headers.getSetCookie().join(";"), /Secure/);
});

test("AUTH0_ALLOWED_EMAILS is read from the environment", () => {
  const c = configFromEnv({ AUTH0_DOMAIN: "d", AUTH0_CLIENT_ID: "c", AUTH0_CLIENT_SECRET: "s", AUTH0_ALLOWED_EMAILS: " A@x.com, b@y.com ," } as any);
  assert.deepEqual(c!.allowedEmails, ["a@x.com", "b@y.com"]);
});
