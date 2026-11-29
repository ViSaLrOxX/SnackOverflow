import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

process.env.AUTH0_DOMAIN = "";
process.env.AUTH0_ALLOWED_EMAILS = " a@b.test , ,c@d.test";
const folder = join(mkdtempSync(join(tmpdir(), "mastra-")), "app");
mkdirSync(folder);
process.chdir(folder);

test("the app registers its agents and workflows, open when sign-in is not configured", async () => {
  const { mastra } = await import("../src/mastra/index");
  assert.deepEqual(Object.keys(mastra.listAgents()).sort(), ["arena", "tutor", "whisperChainHost"]);
  assert.deepEqual(Object.keys(mastra.listWorkflows()).sort(), ["compareChainWorkflow", "soloChainWorkflow"]);
  assert.equal(mastra.getServer()?.auth, undefined);
});

test("sign-in is switched on only when both Auth0 settings exist", async () => {
  const { serverOptions } = await import("../src/mastra/lib/server");
  const { allowlist } = await import("../src/mastra/lib/allowlist");
  const env = { AUTH0_DOMAIN: "tenant.auth0.test", AUTH0_AUDIENCE: "api" };
  assert.deepEqual(allowlist, ["a@b.test", "c@d.test"]);
  assert.equal(serverOptions({ AUTH0_DOMAIN: env.AUTH0_DOMAIN }, []), undefined);
  assert.equal(serverOptions({ AUTH0_AUDIENCE: env.AUTH0_AUDIENCE }, []), undefined);
  assert.ok(serverOptions(env, [])?.auth);
  assert.ok(serverOptions(env, allowlist)?.auth);
});

test("each agent only gets the tools for its job", async () => {
  const { arena, tutor } = await import("../src/mastra/agents/coaches");
  const { whisperChainHost } = await import("../src/mastra/agents/host");
  const tools = async (agent: { listTools: () => unknown }) => Object.keys(await agent.listTools() as object);
  assert.ok((await tools(whisperChainHost)).includes("deleteSession"));
  for (const agent of [tutor, arena]) assert.ok(!(await tools(agent)).includes("deleteSession"));
  assert.ok(!(await tools(tutor)).includes("submitTurn"));
  for (const tool of ["startDuel", "submitDuel", "getArenaSummary", "skipDetectiveCase", "getBossBattle"]) {
    assert.ok((await tools(arena)).includes(tool), tool);
  }
});
