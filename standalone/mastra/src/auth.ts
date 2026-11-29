import crypto from "node:crypto";
import type http from "node:http";

export type AuthConfig = {
  domain: string;
  clientId: string;
  clientSecret: string;
  baseUrl: string;
  sessionSecret: string;
  allowedEmails?: string[];
  fetchImpl?: typeof fetch;
};

export type Session = { sub: string; name: string; email: string; exp: number };

const COOKIE = "wc_session";
const PENDING = "wc_login";
const b64 = (b: Buffer | string) => Buffer.from(b).toString("base64url");

export function configFromEnv(env = process.env, baseUrl = "http://localhost:4111"): AuthConfig | null {
  if (env.WHISPER_AUTH === "off") return null;
  const domain = env.AUTH0_DOMAIN || "";
  const clientId = env.AUTH0_CLIENT_ID || "";
  const clientSecret = env.AUTH0_CLIENT_SECRET || "";
  if (!domain || !clientId || !clientSecret) {
    if (domain || clientId || clientSecret || env.AUTH0_ALLOWED_EMAILS?.trim()) {
      throw new Error("Sign-in is only partly set up. Set AUTH0_DOMAIN, AUTH0_CLIENT_ID and AUTH0_CLIENT_SECRET, or set WHISPER_AUTH=off.");
    }
    return null;
  }
  return {
    domain,
    clientId,
    clientSecret,
    baseUrl: env.WHISPER_BASE_URL || baseUrl,
    sessionSecret: env.WHISPER_SESSION_SECRET || crypto.randomBytes(32).toString("hex"),
    allowedEmails: (env.AUTH0_ALLOWED_EMAILS || "").split(",").map((x) => x.trim().toLowerCase()).filter(Boolean),
  };
}

export function sign(value: string, secret: string): string {
  const mac = crypto.createHmac("sha256", secret).update(value).digest("base64url");
  return `${b64(value)}.${mac}`;
}

export function unsign(token: string | undefined, secret: string): string | null {
  if (!token) return null;
  const [body, mac] = token.split(".");
  if (!body || !mac) return null;
  const value = Buffer.from(body, "base64url").toString();
  const want = crypto.createHmac("sha256", secret).update(value).digest("base64url");
  const a = Buffer.from(mac);
  const c = Buffer.from(want);
  if (a.length !== c.length || !crypto.timingSafeEqual(a, c)) return null;
  return value;
}

function cookies(req: http.IncomingMessage): Record<string, string> {
  const out: Record<string, string> = {};
  for (const part of (req.headers.cookie || "").split(";")) {
    const i = part.indexOf("=");
    if (i <= 0) continue;
    try {
      out[part.slice(0, i).trim()] = decodeURIComponent(part.slice(i + 1).trim());
    } catch {}
  }
  return out;
}

export function isSecureBase(baseUrl: string): boolean {
  try {
    const u = new URL(baseUrl);
    return u.protocol === "https:" || !["localhost", "127.0.0.1", "[::1]"].includes(u.hostname);
  } catch {
    return true;
  }
}

function cookie(cfg: AuthConfig, name: string, value: string, maxAge: number): string {
  const secure = isSecureBase(cfg.baseUrl) ? "; Secure" : "";
  return `${name}=${encodeURIComponent(value)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${maxAge}${secure}`;
}

export function currentSession(req: http.IncomingMessage, cfg: AuthConfig): Session | null {
  const raw = unsign(cookies(req)[COOKIE], cfg.sessionSecret);
  if (!raw) return null;
  try {
    const s = JSON.parse(raw) as Session;
    return s.exp > Date.now() / 1000 ? s : null;
  } catch {
    return null;
  }
}

export function loginRedirect(cfg: AuthConfig): { location: string; setCookie: string } {
  const state = crypto.randomBytes(16).toString("hex");
  const nonce = crypto.randomBytes(16).toString("hex");
  const q = new URLSearchParams({
    response_type: "code",
    client_id: cfg.clientId,
    redirect_uri: `${cfg.baseUrl}/callback`,
    scope: "openid profile email",
    state,
    nonce,
  });
  return {
    location: `https://${cfg.domain}/authorize?${q}`,
    setCookie: cookie(cfg, PENDING, sign(JSON.stringify({ state, nonce }), cfg.sessionSecret), 600),
  };
}

function decodeJwt(token: string) {
  const [h, p, s] = token.split(".");
  if (!h || !p || !s) throw new Error("malformed token");
  return { header: JSON.parse(Buffer.from(h, "base64url").toString()), claims: JSON.parse(Buffer.from(p, "base64url").toString()), signed: `${h}.${p}`, sig: Buffer.from(s, "base64url") };
}

async function verifyIdToken(cfg: AuthConfig, token: string, nonce: string) {
  const f = cfg.fetchImpl || fetch;
  const { header, claims, signed, sig } = decodeJwt(token);
  if (header.alg !== "RS256") throw new Error("unexpected token algorithm");
  const jwks = (await (await f(`https://${cfg.domain}/.well-known/jwks.json`)).json()) as { keys: any[] };
  const jwk = jwks.keys?.find((k) => k.kid === header.kid);
  if (!jwk) throw new Error("signing key not found");
  const key = crypto.createPublicKey({ key: jwk, format: "jwk" });
  if (!crypto.verify("RSA-SHA256", Buffer.from(signed), key, sig)) throw new Error("bad token signature");
  if (claims.iss !== `https://${cfg.domain}/`) throw new Error("wrong issuer");
  const aud = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
  if (!aud.includes(cfg.clientId)) throw new Error("wrong audience");
  if (!(claims.exp > Date.now() / 1000)) throw new Error("token expired");
  if (claims.nonce !== nonce) throw new Error("nonce mismatch");
  return claims;
}

export async function finishLogin(cfg: AuthConfig, req: http.IncomingMessage, url: URL): Promise<{ setCookies: string[]; location: string }> {
  const f = cfg.fetchImpl || fetch;
  const pending = unsign(cookies(req)[PENDING], cfg.sessionSecret);
  if (!pending) throw new Error("login expired, start again");
  const { state, nonce } = JSON.parse(pending) as { state: string; nonce: string };
  if (url.searchParams.get("state") !== state) throw new Error("state mismatch");
  const code = url.searchParams.get("code");
  if (!code) throw new Error(url.searchParams.get("error_description") || "no code returned");
  const r = await f(`https://${cfg.domain}/oauth/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code",
      client_id: cfg.clientId,
      client_secret: cfg.clientSecret,
      code,
      redirect_uri: `${cfg.baseUrl}/callback`,
    }),
  });
  const tok = (await r.json()) as { id_token?: string; error_description?: string };
  if (!r.ok || !tok.id_token) throw new Error(tok.error_description || "token exchange failed");
  const claims = await verifyIdToken(cfg, tok.id_token, nonce);
  if (cfg.allowedEmails && cfg.allowedEmails.length) {
    const mail = String(claims.email || "").toLowerCase();
    if (!claims.email_verified || !cfg.allowedEmails.map((x) => x.toLowerCase()).includes(mail)) throw new Error("this account is not on the allowed list");
  }
  const session: Session = { sub: claims.sub, name: claims.name || claims.nickname || "", email: claims.email || "", exp: Math.min(claims.exp, Math.floor(Date.now() / 1000) + 8 * 3600) };
  return {
    setCookies: [cookie(cfg, COOKIE, sign(JSON.stringify(session), cfg.sessionSecret), 8 * 3600), cookie(cfg, PENDING, "", 0)],
    location: "/",
  };
}

export function logoutRedirect(cfg: AuthConfig): { location: string; setCookie: string } {
  const q = new URLSearchParams({ client_id: cfg.clientId, returnTo: cfg.baseUrl });
  return { location: `https://${cfg.domain}/v2/logout?${q}`, setCookie: cookie(cfg, COOKIE, "", 0) };
}
