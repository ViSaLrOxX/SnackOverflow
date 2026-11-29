import assert from "node:assert/strict";
import test from "node:test";
import { compareChainWorkflow } from "../src/mastra/workflows/compare-chain";
import { soloChainWorkflow } from "../src/mastra/workflows/solo-chain";
import { fakeBackend, type Call } from "./fake.ts";

async function start(workflow: { createRun: () => Promise<unknown> }, inputData: object) {
  const run = await workflow.createRun() as { start: (o: object) => Promise<{ status: string; result?: never; error?: Error }> };
  return run.start({ inputData });
}

const input = { userId: "u1", topic: "Heat pumps", explanation: "A heat pump moves heat from cold to warm.", styles: ["faithful", "omit"] };

function chainReplies(call: Call) {
  const path = call.url.slice(21);
  if (path === "/api/sessions") return { body: { code: "AB12C" } };
  if (path.endsWith("/reference")) return { body: { key_points: [{ text: "Heat moves" }] } };
  if (path.endsWith("/key-points")) {
    return { body: { turns: [{ ai_style: "jargon", transcript: "Thermal flux." }, { ai_style: null }] } };
  }
  if (path.endsWith("/ai-turns")) {
    return { body: (call.body as { style: string }).style === "omit" ? {} : { transcript: "Heat moves." } };
  }
  if (path.includes("/dna")) {
    return { body: { key_points: [
      { text: "Heat moves", first_change: { turn_index: 1, status: "omitted", before: "a", after: "b", note: "n" } },
      { text: "It needs work", first_change: null },
    ] } };
  }
  return {};
}

test("a solo chain runs from set-up to Knowledge DNA", async (t) => {
  const fake = fakeBackend(chainReplies);
  t.after(fake.restore);
  const out = await start(soloChainWorkflow, input);
  assert.equal(out.status, "success");
  assert.deepEqual(out.result, {
    code: "AB12C",
    chain: [{ style: "jargon", text: "Thermal flux." }, { style: "opening", text: "" },
      { style: "faithful", text: "Heat moves." }, { style: "omit", text: "" }],
    firstChanges: [
      { keyPoint: "Heat moves", turn: 2, status: "omitted", before: "a", after: "b", note: "n" },
      { keyPoint: "It needs work", turn: null, status: "retained throughout", before: null, after: null, note: null },
    ],
  });
  assert.deepEqual(fake.calls[2].body, { user_id: "u1", key_points: ["Heat moves"] });
  assert.deepEqual((fake.calls[0].body as { max_turns: number }).max_turns, 2);
});

test("approved key points replace the suggestions", async (t) => {
  const fake = fakeBackend(chainReplies);
  t.after(fake.restore);
  await start(soloChainWorkflow, { ...input, keyPoints: ["Mine"] });
  assert.deepEqual(fake.calls[2].body, { user_id: "u1", key_points: ["Mine"] });
});

test("a failed step stops the workflow and says why", async (t) => {
  const fake = fakeBackend(() => ({ status: 409, body: { detail: "closed" } }));
  t.after(fake.restore);
  const out = await start(soloChainWorkflow, input);
  assert.equal(out.status, "failed");
  assert.match(String(out.error?.message ?? out.error), /create session failed: closed/);
});

test("the offline comparison runs without a backend", async () => {
  const out = await start(compareChainWorkflow, {
    keyPoints: ["A heat pump moves heat | wrong: creates heat"], reference: "A heat pump moves heat.",
    turns: ["A heat pump creates heat."],
  });
  assert.equal(out.status, "success");
  assert.equal((out.result as unknown as { rows: { firstChange: { turn: number } }[] }).rows[0].firstChange.turn, 1);
});
