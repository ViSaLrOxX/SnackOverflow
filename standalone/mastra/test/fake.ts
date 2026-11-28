import http from "node:http";
import type { AddressInfo } from "node:net";

export type Seen = { method: string; url: string; body: string; type: string };
export type Reply = [status: number, body: unknown, type?: string];

export async function listen(server: http.Server): Promise<string> {
  await new Promise<void>((r) => server.listen(0, "127.0.0.1", r));
  return `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
}

export async function fakeApi(reply: (seen: Seen) => Reply = () => [200, {}]) {
  const seen: Seen[] = [];
  const server = http.createServer(async (req, res) => {
    let body = "";
    for await (const c of req) body += c;
    const call = { method: req.method!, url: req.url!, body, type: req.headers["content-type"] ?? "" };
    seen.push(call);
    const [status, out, type] = reply(call);
    res.writeHead(status, type === "" ? {} : { "Content-Type": type ?? "application/json" });
    res.end(typeof out === "string" ? out : JSON.stringify(out));
  });
  return { url: await listen(server), seen, close: () => server.close() };
}
