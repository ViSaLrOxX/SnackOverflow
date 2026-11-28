import { test, type TestContext } from "node:test";
import assert from "node:assert/strict";
import { getActivity } from "../src/mastra/tools/activity.ts";
import { API, getTrace } from "../src/mastra/tools/trace.ts";
import { compareWorkflow, runCompare } from "../src/mastra/workflows/compare.ts";
import { mastra } from "../src/mastra/index.ts";

function backend(t: TestContext, replies: [number, unknown][]) {
  const seen: string[] = [];
  t.mock.method(globalThis, "fetch", async (url: string) => {
    seen.push(url.replace(API(), ""));
    const [status, body] = replies.shift()!;
    return Response.json(body, { status });
  });
  return seen;
}

const run = (tool: typeof getTrace | typeof getActivity, input: object) => (tool.execute as any)(input, {});

test("the API address can be set from the environment", (t) => {
  const saved = process.env.WHISPER_API;
  t.after(() => saved === undefined ? delete process.env.WHISPER_API : process.env.WHISPER_API = saved);
  delete process.env.WHISPER_API;
  assert.equal(API(), "http://127.0.0.1:8470");
  process.env.WHISPER_API = "http://api";
  assert.equal(API(), "http://api");
});

test("a chain is only read with cloud consent", async (t) => {
  const ok = { consent: { given: true, gemini: true } };
  const seen = backend(t, [[200, ok], [200, { brief: "b" }], [404, {}], [200, {}], [200, { consent: { given: true } }], [200, ok], [500, {}]]);
  assert.deepEqual(await run(getTrace, { sessionId: "a/b" }), { brief: "b" });
  assert.deepEqual(seen, ["/api/sessions/a%2Fb", "/api/sessions/a%2Fb/brief"]);
  for (let i = 0; i < 3; i++) await assert.rejects(run(getTrace, { sessionId: "s" }), /no cloud consent/);
  await assert.rejects(run(getTrace, { sessionId: "s" }), /failed with 500/);
});

test("an activity is only read with cloud consent, and a duel only for its player", async (t) => {
  const ok: [number, unknown] = [200, { gemini: true }];
  const seen = backend(t, [ok, [200, { a: "x".repeat(9000) }], ok, [200, {}], [404, {}], [200, {}], ok, [503, {}]]);
  assert.equal((await run(getActivity, { kind: "duel", id: "d 1", player: "A B" })).view.length, 6000);
  await run(getActivity, { kind: "boss", id: "b", player: "A" });
  assert.deepEqual(seen, ["/api/arena/consent/duel/d%201", "/api/duels/d%201?player=A%20B", "/api/arena/consent/boss/b", "/api/boss/b"]);
  for (let i = 0; i < 2; i++) await assert.rejects(run(getActivity, { kind: "interview", id: "i" }), /no cloud consent/);
  await assert.rejects(run(getActivity, { kind: "interview", id: "i" }), /failed with 503/);
});

test("the comparison workflow returns the offline analysis", async (t) => {
  const out = await runCompare("Pumps move heat", ["Pumps move heat", "Pumps make heat"]) as { engine: string };
  assert.equal(out.engine, "offline");
  t.mock.method(compareWorkflow, "createRun", async () => ({ start: async () => ({ status: "failed" }) }));
  await assert.rejects(runCompare("a", ["b", "c"]), /comparison workflow failed/);
});

test("each agent has one read-only tool", async () => {
  for (const [id, tool] of [["facilitator", "getTrace"], ["interview-coach", "getActivity"], ["boss-master", "getActivity"], ["duel-coach", "getActivity"]]) {
    const agent = mastra.getAgentById(id as "facilitator");
    assert.deepEqual(Object.keys(await agent.listTools()), [tool]);
  }
});
