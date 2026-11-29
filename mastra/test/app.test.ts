import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

process.env.AUTH0_DOMAIN = "tenant.auth0.test";
process.env.AUTH0_AUDIENCE = "api";
process.env.AUTH0_ALLOWED_EMAILS = " a@b.test , ,c@d.test";
const folder = join(mkdtempSync(join(tmpdir(), "mastra-")), "app");
mkdirSync(folder);
process.chdir(folder);

test("the app registers its agents and workflows behind sign-in", async () => {
  const { mastra } = await import("../src/mastra/index");
  assert.deepEqual(Object.keys(mastra.listAgents()).sort(), ["arena", "interviewer", "tutor", "whisperChainHost"]);
  assert.deepEqual(Object.keys(mastra.listWorkflows()).sort(), ["compareChainWorkflow", "soloChainWorkflow"]);
  assert.ok(mastra.getServer()?.auth);
});

test("sign-in is switched on only when both Auth0 settings exist", async () => {
  const { serverOptions } = await import("../src/mastra/lib/server");
  const { allowlist } = await import("../src/mastra/lib/allowlist");
  const env = { AUTH0_DOMAIN: "tenant.auth0.test", AUTH0_AUDIENCE: "api" };
  assert.deepEqual(allowlist, ["a@b.test", "c@d.test"]);
  assert.equal(serverOptions({}, []), undefined);
  assert.throws(() => serverOptions({ AUTH0_DOMAIN: env.AUTH0_DOMAIN }, []), /partly set up/);
  assert.throws(() => serverOptions({ AUTH0_AUDIENCE: env.AUTH0_AUDIENCE }, []), /partly set up/);
  assert.throws(() => serverOptions({}, allowlist), /partly set up/);
  assert.ok(serverOptions(env, [])?.auth);
  assert.ok(serverOptions(env, allowlist)?.auth);
});

test("each agent only gets the tools for its job", async () => {
  const { arena, interviewer, tutor } = await import("../src/mastra/agents/coaches");
  const { whisperChainHost } = await import("../src/mastra/agents/host");
  const tools = async (agent: { listTools: () => unknown }) => Object.keys(await agent.listTools() as object);
  assert.ok((await tools(whisperChainHost)).includes("deleteSession"));
  for (const agent of [tutor, interviewer, arena]) assert.ok(!(await tools(agent)).includes("deleteSession"));
  assert.ok(!(await tools(tutor)).includes("submitTurn"));
});
