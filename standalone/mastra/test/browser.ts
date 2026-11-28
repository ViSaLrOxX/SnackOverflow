import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import type { AddressInfo } from "node:net";
import { makeServer } from "../src/server.ts";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const pyPort = 8800 + Math.floor(Math.random() * 400);
const data = fs.mkdtempSync(path.join(os.tmpdir(), "wc-b-"));
const py = spawn("python3", ["-m", "whisperchain", "serve", "--port", String(pyPort), "--data", data], { cwd: path.resolve("..") });
const api = `http://127.0.0.1:${pyPort}`;
for (let i = 0; i < 60; i++) {
  try {
    await fetch(api + "/api/config");
    break;
  } catch {
    await sleep(200);
  }
}
process.env.GEMINI_API_KEY = "stub";
const srv = makeServer(api, async () => "Stub agent: student 2 changed the verb.");
await new Promise<void>((r) => srv.listen(0, "127.0.0.1", r));
const base = `http://127.0.0.1:${(srv.address() as AddressInfo).port}`;

const port = 9300 + Math.floor(Math.random() * 500);
const chrome = spawn("google-chrome", ["--headless=new", "--no-sandbox", "--disable-gpu", `--remote-debugging-port=${port}`,
  `--user-data-dir=${fs.mkdtempSync("/tmp/wc-chrome-")}`, "about:blank"], { stdio: "ignore" });
let targets: any[] = [];
for (let i = 0; i < 50; i++) {
  try {
    targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
    break;
  } catch {
    await sleep(200);
  }
}
const ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0;
const pending: Record<number, (d: any) => void> = {};
const errors: string[] = [];
ws.onmessage = (m) => {
  const d = JSON.parse(String(m.data));
  if (d.id && pending[d.id]) pending[d.id](d);
  if (d.method === "Runtime.exceptionThrown") errors.push(JSON.stringify(d.params.exceptionDetails.text));
};
const send = (method: string, params: object = {}) => new Promise<any>((r) => { const i = ++id; pending[i] = r; ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr: string) => (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result.result.value;
const waitFor = async (expr: string, ms = 6000) => {
  const t = Date.now();
  while (Date.now() - t < ms) {
    try { if (await ev(expr)) return true; } catch {}
    await sleep(150);
  }
  return false;
};
let failed = 0;
const check = (name: string, ok: boolean, extra = "") => { console.log((ok ? "PASS " : "FAIL ") + name + (ok ? "" : " " + extra)); if (!ok) failed++; };

await send("Runtime.enable");
await send("Page.enable");
await send("Page.navigate", { url: base + "/" });
check("page loads", await waitFor("document.title === 'Whisper Chain agents' && document.body.dataset.ready === '1'"));
await ev("document.getElementById('sample').click(); true");
check("sample session loads through the proxy", await waitFor("document.getElementById('session').textContent.startsWith('Session ')"));
await ev("document.getElementById('ask').click(); true");
check("without consent the offline guide answers", await waitFor("/offline/.test(document.getElementById('out').textContent)"), await ev("document.getElementById('out').textContent"));
await ev("document.getElementById('consent').checked = true; document.getElementById('names').value = 'Ana'; document.getElementById('ask').click(); true");
check("with consent the Mastra agent answers", await waitFor("/Stub agent/.test(document.getElementById('out').textContent) && /mastra-gemini/.test(document.getElementById('out').textContent)"), await ev("document.getElementById('out').textContent"));
const shot = await send("Page.captureScreenshot", { format: "png" });
if (process.env.SHOT) fs.writeFileSync(process.env.SHOT, Buffer.from(shot.result.data, "base64"));
check("no script errors", errors.length === 0, errors.join(";"));
chrome.kill();
py.kill();
srv.close();
console.log(failed ? `${failed} failed` : "all browser checks passed");
process.exit(failed ? 1 : 0);
