export interface Call {
  method: string;
  url: string;
  headers: Record<string, string>;
  body: unknown;
}

type Reply = { status?: number; body?: unknown; fail?: boolean; raw?: string };

export function fakeBackend(reply: (call: Call) => Reply = () => ({})) {
  const calls: Call[] = [];
  const real = globalThis.fetch;
  globalThis.fetch = (async (input: string | URL | Request, init: RequestInit = {}) => {
    const body = init.body instanceof FormData ? Object.fromEntries(init.body.entries())
      : typeof init.body === "string" ? JSON.parse(init.body) : undefined;
    const call = {
      method: init.method ?? "GET",
      url: String(input),
      headers: Object.fromEntries(new Headers(init.headers).entries()),
      body,
    };
    calls.push(call);
    const out = reply(call);
    if (out.fail) throw new TypeError("fetch failed");
    return new Response(out.raw ?? JSON.stringify(out.body ?? { ok: true }), { status: out.status ?? 200 });
  }) as typeof fetch;
  return { calls, restore: () => { globalThis.fetch = real; } };
}
