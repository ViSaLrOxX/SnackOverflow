import { test } from "node:test";
import assert from "node:assert/strict";
import type { AddressInfo } from "node:net";

test("the entry point starts the server from the environment", async (t) => {
  Object.assign(process.env, { PORT: "0", WHISPER_NO_DOTENV: "1", WHISPER_AUTH: "off" });
  t.mock.method(console, "log", () => {});
  const { server } = await import("../src/main.ts");
  await new Promise((r) => server.once("listening", r));
  const port = (server.address() as AddressInfo).port;
  assert.equal((await fetch(`http://127.0.0.1:${port}/`)).status, 200);
  server.close();
});
