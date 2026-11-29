import { afterEach, describe, expect, it, vi } from "vitest";
import {
  agentHeaders, api, ApiError, authHeaders, fetchMediaBlobUrl, setAgentTokenGetter, setTokenGetter, socketUrl,
} from "../src/api";
import { backend, fail, reply, stubUrls } from "./helpers";

afterEach(() => setTokenGetter(async () => null));

describe("tokens", () => {
  it("agents use the session token until a separate getter is set", async () => {
    setTokenGetter(async () => "app");
    expect(await authHeaders()).toEqual({ Authorization: "Bearer app" });
    expect(await agentHeaders()).toEqual({ Authorization: "Bearer app" });
    setAgentTokenGetter(async () => "agent");
    expect(await agentHeaders()).toEqual({ Authorization: "Bearer agent" });
    expect(await authHeaders()).toEqual({ Authorization: "Bearer app" });
    setAgentTokenGetter(async () => null);
    expect(await agentHeaders()).toEqual({});
    setTokenGetter(async () => null);
    expect(await authHeaders()).toEqual({});
  });
});

const spoken = { text: " words ", consent: true };

const calls: [string, () => Promise<unknown>, string, string, object?][] = [
  ["health", () => api.health(), "GET", "/api/health"],
  ["signIn", () => api.signIn({ name: "A" }), "POST", "/api/me", { name: "A" }],
  ["createLocalUser", () => api.createLocalUser("A", "student"), "POST", "/api/users", { name: "A", role: "student" }],
  ["profile", () => api.profile("u"), "GET", "/api/users/u"],
  ["updateUser", () => api.updateUser("u", { name: "B" }), "PATCH", "/api/users/u", { name: "B" }],
  ["createSession", () => api.createSession({ owner_id: "u", topic: "t", mode: "group", visibility: "public", max_turns: 2, offline: false, course: "" }),
    "POST", "/api/sessions", { owner_id: "u", topic: "t", mode: "group", visibility: "public", max_turns: 2, offline: false, course: "" }],
  ["publicSessions", () => api.publicSessions(), "GET", "/api/sessions"],
  ["session", () => api.session("C", "a b"), "GET", "/api/sessions/C?user_id=a%20b"],
  ["setReference", () => api.setReference("C", "u", spoken), "POST", "/api/sessions/C/reference", { user_id: "u", consent: "true", text: "words" }],
  ["approveKeyPoints", () => api.approveKeyPoints("C", "u", ["k"]), "PUT", "/api/sessions/C/key-points", { user_id: "u", key_points: ["k"] }],
  ["handoff", () => api.handoff("C", "a b"), "GET", "/api/sessions/C/handoff?user_id=a%20b"],
  ["submitTurn", () => api.submitTurn("C", "u", { text: "  ", consent: false }), "POST", "/api/sessions/C/turns", { user_id: "u", consent: "false", lang: "en" }],
  ["aiTurn", () => api.aiTurn("C", "u", "omit"), "POST", "/api/sessions/C/ai-turns", { user_id: "u", style: "omit" }],
  ["finish", () => api.finish("C", "u"), "POST", "/api/sessions/C/finish", { user_id: "u" }],
  ["dna", () => api.dna("C", "u"), "GET", "/api/sessions/C/dna?user_id=u"],
  ["replay", () => api.replay("C", "u"), "POST", "/api/sessions/C/replay", { user_id: "u" }],
  ["tutor", () => api.tutor("C", "t", "u"), "POST", "/api/sessions/C/turns/t/tutor", { user_id: "u" }],
  ["deleteSession", () => api.deleteSession("C", "u"), "DELETE", "/api/sessions/C?user_id=u"],
  ["tutorSignedUrl", () => api.tutorSignedUrl("C", "u"), "GET", "/api/tutor/signed-url?code=C&user_id=u"],
  ["serverMe", () => api.serverMe(), "GET", "/auth/me"],
  ["serverToken", () => api.serverToken(), "GET", "/auth/token"],
  ["brief", () => api.brief("C", "u"), "GET", "/api/sessions/C/brief?user_id=u"],
  ["facilitator", () => api.facilitator("C", "u"), "POST", "/api/sessions/C/facilitator", { user_id: "u" }],
  ["takeSeat", () => api.takeSeat("C", "u", "N"), "POST", "/api/sessions/C/seats", { user_id: "u", name: "N" }],
  ["leaveSeat", () => api.leaveSeat("C", 2, "u"), "DELETE", "/api/sessions/C/seats/2?user_id=u"],
  ["fillAi", () => api.fillAi("C", "u"), "POST", "/api/sessions/C/fill-ai", { user_id: "u" }],
  ["verdict", () => api.verdict("C", { user_id: "u", turn_id: "t", key_point_id: "k", status: null, reason: "r" }),
    "PUT", "/api/sessions/C/verdicts", { user_id: "u", turn_id: "t", key_point_id: "k", status: null, reason: "r" }],
  ["askGuide", () => api.askGuide("C", "u", "k", "q"), "POST", "/api/sessions/C/ask", { user_id: "u", key_point_id: "k", question: "q" }],
  ["report", () => api.report("C", "u"), "GET", "/api/sessions/C/report?user_id=u"],
  ["sessionConsent", () => api.sessionConsent("C", "u"), "GET", "/api/sessions/C/consent?user_id=u"],
  ["giveSessionConsent", () => api.giveSessionConsent("C", "u", ["n"], ["p"]), "PUT", "/api/sessions/C/consent", { user_id: "u", names: ["n"], providers: ["p"] }],
  ["withdrawSessionConsent", () => api.withdrawSessionConsent("C", "u"), "DELETE", "/api/sessions/C/consent?user_id=u"],
  ["dataLog", () => api.dataLog("C", "u"), "GET", "/api/sessions/C/data-log?user_id=u"],
  ["sample", () => api.sample("u"), "POST", "/api/sample", { user_id: "u" }],
  ["lecture", () => api.lecture({ user_id: "u", title: "t", notes: "n", students: 2, points: 2, offline: true, course: "c" }),
    "POST", "/api/lecture", { user_id: "u", title: "t", notes: "n", students: 2, points: 2, offline: true, course: "c" }],
  ["dashboard", () => api.dashboard("u"), "GET", "/api/dashboard?user_id=u"],
  ["arenaCatalog", () => api.arenaCatalog(), "GET", "/api/arena/catalog"],
  ["arenaSummary", () => api.arenaSummary("a b"), "GET", "/api/arena/summary?user_id=a%20b"],
  ["daily", () => api.daily("u"), "GET", "/api/daily?user_id=u"],
  ["answerDaily", () => api.answerDaily("u", "t", 5, "2026-11-29"), "POST", "/api/daily/answer", { user_id: "u", text: "t", confidence: 5, day: "2026-11-29" }],
  ["newBoss", () => api.newBoss("u", { boss: "ohm", offline: true }), "POST", "/api/boss", { user_id: "u", boss: "ohm", offline: true }],
  ["newBoss for a chain", () => api.newBoss("u", { session_code: "C" }), "POST", "/api/boss", { user_id: "u", session_code: "C" }],
  ["newBoss by default", () => api.newBoss("u"), "POST", "/api/boss", { user_id: "u" }],
  ["boss", () => api.boss("a/b", "u"), "GET", "/api/boss/a%2Fb?user_id=u"],
  ["joinBoss", () => api.joinBoss("b", "u"), "POST", "/api/boss/b/join", { user_id: "u" }],
  ["attackBoss", () => api.attackBoss("b", "u", "t", null), "POST", "/api/boss/b/answer", { user_id: "u", text: "t", confidence: null }],
  ["newDuel", () => api.newDuel("u", { topic: "t", key_points: ["k"] }), "POST", "/api/duels", { user_id: "u", topic: "t", key_points: ["k"] }],
  ["newDuel on a preset", () => api.newDuel("u", { preset: "series", offline: true }), "POST", "/api/duels", { user_id: "u", preset: "series", offline: true }],
  ["duel", () => api.duel("d", "u"), "GET", "/api/duels/d?user_id=u"],
  ["submitDuel", () => api.submitDuel("d", "u", "t", 10), "POST", "/api/duels/d/submit", { user_id: "u", text: "t", confidence: 10 }],
  ["leaderboard", () => api.leaderboard("group", 30), "GET", "/api/leaderboard?scope=group&days=30"],
  ["newDetective", () => api.newDetective("u", { topic: "t", fact: "f" }), "POST", "/api/challenges/detective", { user_id: "u", topic: "t", fact: "f" }],
  ["newDetective by default", () => api.newDetective("u"), "POST", "/api/challenges/detective", { user_id: "u" }],
  ["openDetective", () => api.openDetective("u"), "GET", "/api/challenges/detective/open?user_id=u"],
  ["skipDetective", () => api.skipDetective("c", "u"), "POST", "/api/challenges/c/skip", { user_id: "u" }],
  ["answerDetective", () => api.answerDetective("c", "u", "a", 1), "POST", "/api/challenges/c/answer", { user_id: "u", answer: "a", confidence: 1 }],
  ["practiceQuestions", () => api.practiceQuestions(), "GET", "/api/practice/questions"],
  ["newPractice", () => api.newPractice({ user_id: "u", mode: "tutor" }), "POST", "/api/practice", { user_id: "u", mode: "tutor" }],
  ["practice", () => api.practice("p", "u"), "GET", "/api/practice/p?user_id=u"],
  ["ratePractice", () => api.ratePractice("p", "u", 3), "PUT", "/api/practice/p/confidence", { user_id: "u", confidence: 3 }],
  ["replyPractice", () => api.replyPractice("p", "u", "t"), "POST", "/api/practice/p/reply", { user_id: "u", text: "t", via: "text" }],
  ["revealPractice", () => api.revealPractice("p", "u"), "POST", "/api/practice/p/reveal", { user_id: "u" }],
  ["practiceVoice", () => api.practiceVoice("p", "u"), "POST", "/api/practice/p/voice", { user_id: "u" }],
  ["userConsent", () => api.userConsent("u"), "GET", "/api/consent?user_id=u"],
  ["giveUserConsent", () => api.giveUserConsent("u", ["n"], ["p"]), "PUT", "/api/consent", { user_id: "u", names: ["n"], providers: ["p"] }],
  ["withdrawUserConsent", () => api.withdrawUserConsent("u"), "DELETE", "/api/consent?user_id=u"],
];

describe("requests", () => {
  it.each(calls)("%s", async (_name, call, method, path, body) => {
    const server = backend({ [`${method} ${path}`]: { ok: 1 } });
    setTokenGetter(async () => "tok");
    expect(await call()).toEqual({ ok: 1 });
    expect(server.calls).toHaveLength(1);
    expect(server.calls[0].body).toEqual(body);
    expect(server.calls[0].headers.Authorization).toBe("Bearer tok");
    expect(server.calls[0].headers["Content-Type"]).toBe(path.match(/reference|C\/turns$/) ? undefined : "application/json");
  });

  it("covers every method", () => {
    const covered = new Set(calls.map(([name]) => name.split(" ")[0]));
    const others = ["repair", "scanUpload"];
    expect(Object.keys(api).filter((k) => !covered.has(k) && !others.includes(k))).toEqual([]);
  });

  it.each([["audio/mp4", "mp4"], ["audio/ogg", "ogg"], ["audio/webm", "webm"]])("uploads %s recordings with a matching name", async (mime, ext) => {
    const server = backend({ "POST /api/sessions/C/repairs": {} });
    await api.repair("C", "u", "group_repair", { audio: new Blob(["x"], { type: mime }), consent: true });
    const body = server.calls[0].body;
    expect([body.audio.name, body.kind]).toEqual([`recording.${ext}`, "group_repair"]);
    expect(body.text).toBeUndefined();
  });

  it("uploads a file to be checked", async () => {
    const server = backend({ "POST /api/scan": {} });
    await api.scanUpload("u", new File(["a"], "a.txt"), true);
    expect([server.calls[0].body.file.name, server.calls[0].body.web_consent]).toEqual(["a.txt", "true"]);
  });

  it.each([
    [fail("Nope", 403), "Nope"],
    [reply(422, { detail: [{ loc: ["body", "topic"], msg: "required" }, { msg: "bad" }] }), "topic: required; input: bad"],
    [reply(500, { other: 1 }), "Request failed (500)"],
  ])("explains a failure", async (response, message) => {
    backend({ "GET /api/health": response });
    const error = await api.health().catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe(message);
  });

  it("copes with an error page that is not JSON", async () => {
    vi.stubGlobal("fetch", async () => new Response("<html>", { status: 502 }));
    await expect(api.health()).rejects.toThrow("Request failed (502)");
  });

  it("loads recordings with the sign-in token", async () => {
    const { made } = stubUrls();
    const server = backend({ "GET /api/media/1": new Blob(["a"]), "GET /api/media/2": reply(404) });
    setTokenGetter(async () => "tok");
    expect(await fetchMediaBlobUrl("/api/media/1")).toBe(made[0]);
    expect(server.calls[0].headers.Authorization).toBe("Bearer tok");
    await expect(fetchMediaBlobUrl("/api/media/2")).rejects.toThrow("Couldn't load the recording");
  });

  it("builds the socket address from the page address", () => {
    expect(socketUrl("AB")).toBe("ws://app.test/ws/sessions/AB");
  });
});

describe("with a separate API address", () => {
  it("uses it for requests and sockets, and reads the Auth0 settings", async () => {
    vi.stubEnv("VITE_API_URL", " https://api.test/ ");
    vi.stubEnv("VITE_MASTRA_URL", "https://agents.test");
    vi.stubEnv("VITE_AUTH0_DOMAIN", "https://tenant.test/");
    vi.stubEnv("VITE_AUTH0_CLIENT_ID", "c");
    vi.stubEnv("VITE_AUTH0_AUDIENCE", "a");
    vi.resetModules();
    const { socketUrl } = await import("../src/api");
    const { config, auth0Enabled } = await import("../src/config");
    expect(socketUrl("AB")).toBe("wss://api.test/ws/sessions/AB");
    expect(config).toEqual({ apiUrl: "https://api.test", mastraUrl: "https://agents.test", auth0: { domain: "tenant.test", clientId: "c", audience: "a" } });
    expect(auth0Enabled).toBe(true);
  });
});
