import assert from "node:assert/strict";
import test from "node:test";
import { MASTRA_AUTH_TOKEN_KEY } from "@mastra/core/request-context";
import { asUser, backend, BACKEND_URL, isError, MAX_REMEMBERED } from "../src/mastra/lib/backend";
import { allowlist, permitted } from "../src/mastra/lib/allowlist";
import { fakeBackend } from "./fake.ts";

const signedIn = (token: unknown) => ({ requestContext: { get: (key: string) => key === MASTRA_AUTH_TOKEN_KEY ? token : undefined } });

test("calls are marked as coming from an agent and carry the person's token", async (t) => {
  const fake = fakeBackend();
  t.after(fake.restore);
  await backend(signedIn("tok")).get("/api/health");
  await backend(signedIn(42)).send("DELETE", "/api/x");
  assert.equal(BACKEND_URL, "http://localhost:8000");
  assert.equal(fake.calls[0].headers["x-whisper-client"], "agent");
  assert.equal(fake.calls[0].headers.authorization, "Bearer tok");
  assert.equal(fake.calls[1].headers.authorization, undefined);
  assert.equal(fake.calls[1].body, undefined);
});

test("backend errors come back as readable values", async (t) => {
  const replies = [
    { status: 404, body: { detail: "Session not found" } },
    { status: 422, body: { detail: [{ msg: "bad" }] } },
    { status: 500, body: { other: 1 } },
    { status: 502, raw: "<html>" },
    { fail: true },
  ];
  const fake = fakeBackend(() => replies.shift()!);
  t.after(fake.restore);
  const api = backend();
  assert.deepEqual(await api.get("/a"), { error: "Session not found", status: 404 });
  assert.deepEqual(await api.get("/b"), { error: '[{"msg":"bad"}]', status: 422 });
  assert.deepEqual(await api.get("/c"), { error: '{"other":1}', status: 500 });
  assert.deepEqual(await api.get("/d"), { error: "{}", status: 502 });
  const down = await api.get<{ ok: boolean }>("/e");
  assert.ok(isError(down) && down.status === 0 && down.error.includes("not reachable"));
  assert.equal(isError(null), false);
  assert.equal(isError({ error: "x" }), false);
});

test("forms leave out empty fields", async (t) => {
  const fake = fakeBackend();
  t.after(fake.restore);
  await backend().sendForm("/f", { a: "1", b: undefined });
  assert.deepEqual(fake.calls[0].body, { a: "1" });
});

test("a signed-in person is looked up once", async (t) => {
  let up = false;
  const fake = fakeBackend(() => up ? { body: { id: "u1" } } : { status: 401, body: { detail: "no" } });
  t.after(fake.restore);
  const ctx = signedIn("fresh");
  assert.equal(backend(ctx).signedIn, true);
  assert.deepEqual(await backend(ctx).userId("someone"), { error: "no", status: 401 });
  up = true;
  assert.equal(await backend(ctx).userId(), "u1");
  assert.equal(await backend(ctx).userId(), "u1");
  assert.equal(fake.calls.length, 2);
});

test("without sign-in the claimed id is used, and one is required", async () => {
  assert.equal(await asUser(undefined, "me", async (_api, id) => id), "me");
  const out = await asUser(undefined, undefined, async () => "never");
  assert.ok(typeof out === "object" && out.status === 400);
});

test("the allow list asks the backend about the same token", async (t) => {
  let status = 200;
  let restricted = true;
  const fake = fakeBackend(() => status ? { status, body: { restricted } } : { fail: true });
  t.after(fake.restore);
  const header = "Bearer t";
  const shapes = [
    { raw: new Request("http://x", { headers: { authorization: header } }) },
    { headers: new Headers({ authorization: header }) },
    { header: (name: string) => name === "authorization" ? header : undefined },
    { headers: { authorization: header } },
  ];
  for (const request of shapes) assert.equal(await permitted(null, request), true);
  assert.deepEqual(fake.calls.map((c) => c.headers.authorization), [header, header, header, header]);
  for (const request of [undefined, {}, { header: () => undefined }]) assert.equal(await permitted(null, request), false);
  assert.ok(fake.calls.every((c) => c.url.endsWith("/api/me/access")));
  restricted = false;
  assert.equal(await permitted(null, shapes[3]), false);
  restricted = true;
  status = 404;
  assert.equal(await permitted(null, shapes[3]), false);
  status = 403;
  assert.equal(await permitted(null, shapes[3]), false);
  status = 0;
  assert.equal(await permitted(null, shapes[3]), false);
  assert.deepEqual(allowlist, []);
});

test("an unreadable answer lets nobody in", async (t) => {
  const fake = fakeBackend(() => ({ raw: "<html>" }));
  t.after(fake.restore);
  assert.equal(await permitted(null, { headers: { authorization: "Bearer t" } }), false);
});

test("remembered people are forgotten once there are too many", async (t) => {
  const fake = fakeBackend(() => ({ body: { id: "u" } }));
  t.after(fake.restore);
  for (let i = 0; i <= MAX_REMEMBERED; i++) await backend(signedIn(`many-${i}`)).userId();
  const before = fake.calls.length;
  await backend(signedIn(`many-${MAX_REMEMBERED}`)).userId();
  assert.equal(fake.calls.length, before);
  await backend(signedIn("many-0")).userId();
  assert.equal(fake.calls.length, before + 1);
});
