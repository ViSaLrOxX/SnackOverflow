import assert from "node:assert/strict";
import test from "node:test";
import { MASTRA_AUTH_TOKEN_KEY } from "@mastra/core/request-context";
import * as chain from "../src/mastra/tools/chain";
import * as games from "../src/mastra/tools/games";
import * as learning from "../src/mastra/tools/learning";
import * as users from "../src/mastra/tools/users";
import { fakeBackend } from "./fake.ts";

type Tool = { id: string; execute?: (input: never, context: never) => Promise<unknown> };

const run = (tool: Tool, input: object, token?: string) =>
  tool.execute!(input as never, (token ? { requestContext: { get: (k: string) => k === MASTRA_AUTH_TOKEN_KEY ? token : undefined } } : {}) as never);

const me = { userId: "u 1" };
const room = { ...me, code: "AB12C" };

const cases: [Tool, object, string, string, object?][] = [
  [users.getProfile, me, "GET", "/api/users/u%201"],
  [users.setLeaderboardOptIn, { ...me, optIn: true }, "PATCH", "/api/users/u%201", { leaderboard_opt_in: true }],
  [chain.createSession, { ...me, topic: "T", mode: "group", visibility: "private", maxTurns: 4 }, "POST", "/api/sessions",
    { owner_id: "u 1", topic: "T", mode: "group", visibility: "private", max_turns: 4 }],
  [chain.listPublicSessions, {}, "GET", "/api/sessions"],
  [chain.getSession, room, "GET", "/api/sessions/AB12C?user_id=u%201"],
  [chain.setReference, { ...room, explanation: "Heat moves from cold" }, "POST", "/api/sessions/AB12C/reference",
    { user_id: "u 1", text: "Heat moves from cold" }],
  [chain.approveKeyPoints, { ...room, keyPoints: ["a"] }, "PUT", "/api/sessions/AB12C/key-points", { user_id: "u 1", key_points: ["a"] }],
  [chain.getHandoff, room, "GET", "/api/sessions/AB12C/handoff?user_id=u%201"],
  [chain.submitTurn, { ...room, paraphrase: "p" }, "POST", "/api/sessions/AB12C/turns", { user_id: "u 1", text: "p" }],
  [chain.addAIParticipant, { ...room, style: "omit" }, "POST", "/api/sessions/AB12C/ai-turns", { user_id: "u 1", style: "omit" }],
  [chain.finishChain, room, "POST", "/api/sessions/AB12C/finish", { user_id: "u 1" }],
  [chain.getKnowledgeDNA, room, "GET", "/api/sessions/AB12C/dna?user_id=u%201"],
  [chain.getVoicedReplay, room, "POST", "/api/sessions/AB12C/replay", { user_id: "u 1" }],
  [chain.submitRepair, { ...room, kind: "reverse_whisper", explanation: "e" }, "POST", "/api/sessions/AB12C/repairs",
    { user_id: "u 1", kind: "reverse_whisper", text: "e" }],
  [chain.getTutorPack, { ...room, turnId: "t/1" }, "POST", "/api/sessions/AB12C/turns/t%2F1/tutor", { user_id: "u 1" }],
  [chain.deleteSession, room, "DELETE", "/api/sessions/AB12C?user_id=u%201"],
  [games.lectureToChain, { ...me, title: "L", notes: "n".repeat(20), students: 3, points: 4 }, "POST", "/api/lecture",
    { user_id: "u 1", title: "L", notes: "n".repeat(20), students: 3, points: 4 }],
  [games.getClassDashboard, me, "GET", "/api/dashboard?user_id=u%201"],
  [games.askAboutFinding, { ...room, keyPointId: "k", question: "q" }, "POST", "/api/sessions/AB12C/ask",
    { user_id: "u 1", key_point_id: "k", question: "q" }],
  [games.getArenaCatalog, {}, "GET", "/api/arena/catalog"],
  [games.getArenaSummary, me, "GET", "/api/arena/summary?user_id=u%201"],
  [games.getDailyChallenge, me, "GET", "/api/daily?user_id=u%201"],
  [games.answerDailyChallenge, { ...me, answer: "a", confidence: 5, day: "2026-11-29" }, "POST", "/api/daily/answer",
    { user_id: "u 1", text: "a", confidence: 5, day: "2026-11-29" }],
  [games.startBossBattle, { ...me, sessionCode: "AB12C" }, "POST", "/api/boss", { user_id: "u 1", session_code: "AB12C" }],
  [games.getBossBattle, { ...me, bossId: "b/1" }, "GET", "/api/boss/b%2F1?user_id=u%201"],
  [games.joinBossBattle, { ...me, bossId: "b" }, "POST", "/api/boss/b/join", { user_id: "u 1" }],
  [games.attackBoss, { ...me, bossId: "b", answer: "a" }, "POST", "/api/boss/b/answer", { user_id: "u 1", text: "a" }],
  [games.startDuel, { ...me, preset: "series" }, "POST", "/api/duels", { user_id: "u 1", preset: "series" }],
  [games.getDuel, { ...me, duelId: "d" }, "GET", "/api/duels/d?user_id=u%201"],
  [games.submitDuel, { ...me, duelId: "d", explanation: "e" }, "POST", "/api/duels/d/submit", { user_id: "u 1", text: "e" }],
  [learning.newDetectiveCase, { ...me, topic: "T" }, "POST", "/api/challenges/detective", { user_id: "u 1", topic: "T" }],
  [learning.getOpenDetectiveCase, me, "GET", "/api/challenges/detective/open?user_id=u%201"],
  [learning.answerDetectiveCase, { ...me, challengeId: "c", answer: "abc" }, "POST", "/api/challenges/c/answer", { user_id: "u 1", answer: "abc" }],
  [learning.skipDetectiveCase, { ...me, challengeId: "c" }, "POST", "/api/challenges/c/skip", { user_id: "u 1" }],
  [learning.getLeaderboard, { scope: "group", days: 30 }, "GET", "/api/leaderboard?scope=group&days=30"],
  [learning.getServiceStatus, {}, "GET", "/api/health"],
];

for (const [tool, input, method, path, body] of cases) {
  test(`${tool.id} calls the backend as documented`, async (t) => {
    const fake = fakeBackend();
    t.after(fake.restore);
    assert.deepEqual(await run(tool, input), { ok: true });
    assert.equal(fake.calls.length, 1);
    const [call] = fake.calls;
    assert.deepEqual([call.method, call.url], [method, `http://localhost:8000${path}`]);
    assert.deepEqual(call.body, body);
  });
}

test("every tool is covered by a case", () => {
  const all = [chain, games, learning, users].flatMap((m) => Object.values(m))
    .filter((v): v is Tool => !!v && typeof v === "object" && "execute" in v);
  const named = new Set([...cases.map(([tool]) => tool.id), users.registerUser.id]);
  assert.deepEqual(all.map((tool) => tool.id).filter((id) => !named.has(id)), []);
});

test("permanent deletion needs approval", () => {
  assert.equal(chain.deleteSession.requireApproval, true);
});

test("registering uses the sign-in when there is one", async (t) => {
  const fake = fakeBackend();
  t.after(fake.restore);
  await run(users.registerUser, { role: "educator" }, "tok");
  await run(users.registerUser, { name: "Ana" });
  await run(users.registerUser, { name: "Lee", role: "educator" });
  const missing = await run(users.registerUser, {});
  assert.deepEqual(missing, { error: "Ask for their name first.", status: 400 });
  assert.deepEqual(fake.calls.map((c) => [c.url.slice(21), c.body]), [
    ["/api/me", { role: "educator" }],
    ["/api/users", { name: "Ana", role: "student" }],
    ["/api/users", { name: "Lee", role: "educator" }],
  ]);
});

test("today's challenge can be read before anyone is registered", async (t) => {
  const fake = fakeBackend();
  t.after(fake.restore);
  await run(games.getDailyChallenge, {});
  assert.deepEqual(fake.calls.map((c) => c.url.slice(21)), ["/api/daily"]);
});
