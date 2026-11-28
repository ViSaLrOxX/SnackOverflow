import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import net, { type AddressInfo } from "node:net";
import { makeServer } from "../src/server.ts";

function freePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.once("error", reject);
    s.listen(0, "127.0.0.1", () => {
      const p = (s.address() as AddressInfo).port;
      s.close(() => resolve(p));
    });
  });
}

async function boot(env: Record<string, string>) {
  const port = await freePort();
  const data = fs.mkdtempSync(path.join(os.tmpdir(), "wc-engine-"));
  const proc: ChildProcess = spawn("python3", ["-m", "whisperchain", "serve", "--port", String(port), "--data", data], {
    cwd: path.resolve(".."),
    env: { ...process.env, WHISPER_NO_DOTENV: "1", ...env },
  });
  const url = `http://127.0.0.1:${port}`;
  let up = false;
  for (let i = 0; i < 150 && !up; i++) {
    if (proc.exitCode !== null) throw new Error("the Python server exited early with code " + proc.exitCode);
    try {
      await fetch(url + "/api/config");
      up = true;
    } catch {
      await new Promise((r) => setTimeout(r, 200));
    }
  }
  if (!up) {
    proc.kill();
    throw new Error("the Python server did not start on " + url);
  }
  return { proc, url };
}

test("the Python pages use the TypeScript engine and get the same answers", async () => {
  const ts = makeServer("http://127.0.0.1:1", async () => "");
  await new Promise<void>((r) => ts.listen(0, "127.0.0.1", () => r()));
  const engineUrl = `http://127.0.0.1:${(ts.address() as AddressInfo).port}`;
  const viaTs = await boot({ WHISPER_ENGINE_URL: engineUrl });
  const plain = await boot({ WHISPER_ENGINE_URL: "" });
  try {
    const a = (await (await fetch(viaTs.url + "/api/sample", { method: "POST" })).json()) as any;
    const b = (await (await fetch(plain.url + "/api/sample", { method: "POST" })).json()) as any;
    const pick = (s: any) => s.analysis.points.map((p: any) => [p.id, p.steps.map((x: any) => x.status), p.first_change && p.first_change.step]);
    assert.deepEqual(pick(a), pick(b));
    const stats = (await (await fetch(viaTs.url + "/api/engine")).json()) as any;
    assert.ok(stats.remote > 0, "the TypeScript engine answered");
    assert.equal(stats.local, 0);
    const none = (await (await fetch(plain.url + "/api/engine")).json()) as any;
    assert.equal(none.remote, 0);
  } finally {
    viaTs.proc.kill();
    plain.proc.kill();
    ts.close();
  }
});
