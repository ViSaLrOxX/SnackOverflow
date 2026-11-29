import { BACKEND_URL } from "./backend";

export const allowlist = (process.env.AUTH0_ALLOWED_EMAILS ?? "").split(",").map((x) => x.trim()).filter(Boolean);

export async function permitted(_user: unknown, request?: unknown): Promise<boolean> {
  const header = readAuthorization(request);
  if (!header) return false;
  try {
    const res = await fetch(`${BACKEND_URL}/api/me/access`, { headers: { Authorization: header } });
    return res.ok && ((await res.json()) as { restricted?: unknown }).restricted === true;
  } catch {
    return false;
  }
}

function readAuthorization(request: unknown): string | null {
  const r = request as { headers?: unknown; header?: (n: string) => string | undefined; raw?: Request } | undefined;
  if (!r) return null;
  if (r.raw instanceof Request) return r.raw.headers.get("authorization");
  if (r.headers instanceof Headers) return r.headers.get("authorization");
  if (typeof r.header === "function") return r.header("authorization") ?? null;
  return (r.headers as Record<string, string> | undefined)?.authorization ?? null;
}
