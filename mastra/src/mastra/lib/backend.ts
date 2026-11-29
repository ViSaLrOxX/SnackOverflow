import { MASTRA_AUTH_TOKEN_KEY } from "@mastra/core/request-context";

export const BACKEND_URL = (process.env.WHISPER_API_URL || "http://localhost:8000").replace(/\/$/, "");

export type BackendError = { error: string; status: number };
export type BackendResult<T> = T | BackendError;

export const isError = (x: unknown): x is BackendError =>
  !!x && typeof x === "object" && "error" in x && "status" in x;

export interface HasRequestContext {
  requestContext?: { get(key: string): unknown };
}

export const MAX_REMEMBERED = 500;
const userIdByToken = new Map<string, string>();

export function backend(ctx?: HasRequestContext) {
  const raw = ctx?.requestContext?.get(MASTRA_AUTH_TOKEN_KEY);
  const token = typeof raw === "string" && raw ? raw : undefined;
  const authHeader: Record<string, string> = {
    "X-Whisper-Client": "agent",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };

  async function call<T>(path: string, init: RequestInit = {}): Promise<BackendResult<T>> {
    let res: Response;
    try {
      res = await fetch(`${BACKEND_URL}${path}`, { ...init, headers: { ...authHeader, ...(init.headers ?? {}) } });
    } catch {
      return { error: `Whisper Chain backend is not reachable at ${BACKEND_URL}. Is uvicorn running?`, status: 0 };
    }
    const body = (await res.json().catch(() => ({}))) as { detail?: unknown };
    if (!res.ok) {
      const detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
      return { error: detail, status: res.status };
    }
    return body as T;
  }

  const get = <T = unknown>(path: string) => call<T>(path);

  const send = <T = unknown>(method: "POST" | "PUT" | "PATCH" | "DELETE", path: string, body?: unknown) =>
    call<T>(path, {
      method,
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });

  const sendForm = <T = unknown>(path: string, fields: Record<string, string | undefined>) => {
    const form = new FormData();
    for (const [k, v] of Object.entries(fields)) if (v !== undefined) form.append(k, v);
    return call<T>(path, { method: "POST", body: form });
  };

  async function userId(claimed?: string): Promise<BackendResult<string>> {
    if (token) {
      const cached = userIdByToken.get(token);
      if (cached) return cached;
      const me = await send<{ id: string }>("POST", "/api/me", {});
      if (isError(me)) return me;
      if (userIdByToken.size >= MAX_REMEMBERED) userIdByToken.clear();
      userIdByToken.set(token, me.id);
      return me.id;
    }
    if (claimed) return claimed;
    return { error: "No user id yet: ask the person's name and call register-user first.", status: 400 };
  }

  return { get, send, sendForm, userId, signedIn: !!token };
}

export type Backend = ReturnType<typeof backend>;

export async function asUser<T>(
  ctx: HasRequestContext | undefined,
  claimed: string | undefined,
  fn: (api: Backend, userId: string) => Promise<T>,
): Promise<T | BackendError> {
  const api = backend(ctx);
  const uid = await api.userId(claimed);
  if (isError(uid)) return uid;
  return fn(api, uid);
}

export const enc = encodeURIComponent;
