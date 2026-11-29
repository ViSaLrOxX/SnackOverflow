import { test } from "node:test";
import assert from "node:assert/strict";

test("the agents page loads an example and asks with the chosen consent", async (t) => {
  const elements: Record<string, any> = {};
  const body = { dataset: {} as Record<string, string> };
  (globalThis as any).document = { body, getElementById: (id: string) => elements[id] ??= { hidden: true, textContent: "", value: "", checked: false } };
  t.after(() => delete (globalThis as any).document);
  const calls: [string, string, unknown][] = [];
  let answer: object = {};
  let refusal: object | null = null;
  t.mock.method(globalThis, "fetch", async (url: string, init: RequestInit) => {
    calls.push([init.method!, url, init.body ? JSON.parse(String(init.body)) : undefined]);
    if (refusal && url.endsWith("/consent")) return Response.json(refusal, { status: 400 });
    return Response.json(url === "/api/sample" ? { id: "s1" } : url === "/agents/facilitator" ? answer : {});
  });
  const page = "../web/main.ts";
  await import(page);
  assert.equal(body.dataset.ready, "1");
  const { sample, ask } = elements.sample && elements.ask ? elements : (assert.fail("buttons not wired") as never);
  await ask.onclick();
  assert.equal(elements.out.textContent, "Load the example first.");
  await sample.onclick();
  assert.equal(elements.session.textContent, "Session s1");
  Object.assign(elements, { names: { value: " Ana, ,Ben " }, consent: { checked: true }, q: { value: "why" } });
  answer = { reply: "Because.", engine: "offline", note: "No key." };
  await ask.onclick();
  assert.equal(elements.out.textContent, "Because. (offline, No key.)");
  assert.deepEqual(calls.slice(1), [
    ["POST", "/api/sessions/s1/consent", { names: ["Ana", "Ben"], gemini: true }],
    ["POST", "/agents/facilitator", { session_id: "s1", question: "why" }],
  ]);
  answer = { reply: "Yes.", engine: "mastra-gemini" };
  await ask.onclick();
  assert.equal(elements.out.textContent, "Yes. (mastra-gemini)");
  answer = { error: "run the comparison first" };
  await ask.onclick();
  assert.equal(elements.out.textContent, "run the comparison first");
  answer = {};
  await ask.onclick();
  assert.equal(elements.out.textContent, "Something went wrong");
  for (const [reply, shown] of [[{ error: "record the participants" }, "record the participants"], [{}, "The consent choice could not be saved"]] as const) {
    refusal = reply;
    calls.length = 0;
    await ask.onclick();
    assert.equal(elements.out.textContent, shown);
    assert.equal(calls.length, 1);
  }
});
