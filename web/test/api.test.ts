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
  ["insights", () => api.insights("u", "a&b", true), "GET", "/api/insights?user_id=u&course=a%26b&include_ai=true"],
  ["insightsExample", () => api.insightsExample(), "GET", "/api/insights/example"],
  ["insightsAdvice", () => api.insightsAdvice("u", "m", false, true), "POST", "/api/insights/advice", { user_id: "u", course: "m", example: false, include_ai: true }],
  ["modules", () => api.modules("u"), "GET", "/api/modules?user_id=u"],
  ["openModule", () => api.openModule("u", "n"), "POST", "/api/modules", { user_id: "u", name: "n" }],
  ["closeModule", () => api.closeModule("m", "u"), "DELETE", "/api/modules/m?user_id=u"],
  ["joinModule", () => api.joinModule("u", "c"), "POST", "/api/modules/join", { user_id: "u", code: "c", agree: true }],
  ["currentModule", () => api.currentModule("u", null), "PUT", "/api/modules/current", { user_id: "u", module_id: null }],
  ["leaveModule", () => api.leaveModule("m", "u"), "DELETE", "/api/modules/m/membership?user_id=u"],
  ["organisation", () => api.organisation("u"), "GET", "/api/orgs?user_id=u"],
  ["createOrganisation", () => api.createOrganisation("u", "n"), "POST", "/api/orgs", { user_id: "u", name: "n" }],
  ["joinOrganisation", () => api.joinOrganisation("u", "c"), "POST", "/api/orgs/join", { user_id: "u", code: "c" }],
  ["newInviteCode", () => api.newInviteCode("o", "u"), "POST", "/api/orgs/o/invite-code", { user_id: "u" }],
  ["setOrgRole", () => api.setOrgRole("o", "m", "u", "admin"), "PUT", "/api/orgs/o/members/m", { user_id: "u", role: "admin" }],
  ["removeOrgMember", () => api.removeOrgMember("o", "m", "u"), "DELETE", "/api/orgs/o/members/m?user_id=u"],
  ["shareWithOrg", () => api.shareWithOrg("o", "m", "u", true), "PUT", "/api/orgs/o/modules/m", { user_id: "u", shared: true }],
  ["orgInsights", () => api.orgInsights("o", "u"), "GET", "/api/orgs/o/insights?user_id=u"],
  ["checkout", () => api.checkout("o", "u"), "POST", "/api/orgs/o/billing/checkout", { user_id: "u" }],
  ["billingPortal", () => api.billingPortal("o", "u"), "POST", "/api/orgs/o/billing/portal", { user_id: "u" }],
  ["setCourse", () => api.setCourse("C", "u", "c"), "PUT", "/api/sessions/C/course", { user_id: "u", course: "c" }],
  ["daily", () => api.daily(), "GET", "/api/daily"],
  ["answerDaily", () => api.answerDaily("u", "t", 5), "POST", "/api/daily/answer", { user_id: "u", text: "t", confidence: 5 }],
  ["newBoss", () => api.newBoss("u", "C"), "POST", "/api/boss", { user_id: "u", session_code: "C" }],
  ["boss", () => api.boss("a/b", "u"), "GET", "/api/boss/a%2Fb?user_id=u"],
  ["joinBoss", () => api.joinBoss("b", "u"), "POST", "/api/boss/b/join", { user_id: "u" }],
  ["attackBoss", () => api.attackBoss("b", "u", "t", null), "POST", "/api/boss/b/answer", { user_id: "u", text: "t", confidence: null }],
  ["newDuel", () => api.newDuel("u", "t", ["k"]), "POST", "/api/duels", { user_id: "u", topic: "t", key_points: ["k"] }],
  ["duel", () => api.duel("d", "u"), "GET", "/api/duels/d?user_id=u"],
  ["submitDuel", () => api.submitDuel("d", "u", "t", 10), "POST", "/api/duels/d/submit", { user_id: "u", text: "t", confidence: 10 }],
  ["leaderboard", () => api.leaderboard("group", 30), "GET", "/api/leaderboard?scope=group&days=30"],
  ["newDetective", () => api.newDetective("u", "t", "f"), "POST", "/api/challenges/detective", { user_id: "u", topic: "t", fact: "f" }],
  ["answerDetective", () => api.answerDetective("c", "u", "a", 1), "POST", "/api/challenges/c/answer", { user_id: "u", answer: "a", confidence: 1 }],
  ["startInterview", () => api.startInterview({ user_id: "u", mode: "viva", pressure: false }), "POST", "/api/interviews", { user_id: "u", mode: "viva", pressure: false }],
  ["answerInterview", () => api.answerInterview("i", "u", spoken, 40), "POST", "/api/interviews/i/answer", { user_id: "u", consent: "true", text: "words", confidence: "40" }],
  ["answerInterview unrated", () => api.answerInterview("i", "u", spoken, null), "POST", "/api/interviews/i/answer", { user_id: "u", consent: "true", text: "words" }],
  ["setInterviewPressure", () => api.setInterviewPressure("i", "u", true), "PATCH", "/api/interviews/i", { user_id: "u", pressure: true }],
  ["endInterview", () => api.endInterview("i", "u"), "POST", "/api/interviews/i/end", { user_id: "u" }],
  ["calibrationTopics", () => api.calibrationTopics(), "GET", "/api/calibration/topics"],
  ["calibrationQuestions", () => api.calibrationQuestions("u", "A B"), "GET", "/api/calibration/questions?user_id=u&topic=A%20B"],
  ["calibrationAnswer", () => api.calibrationAnswer({ user_id: "u", question_id: "q", choice: 1, confidence: 2 }), "POST", "/api/calibration/answer", { user_id: "u", question_id: "q", choice: 1, confidence: 2 }],
  ["calibrationReport", () => api.calibrationReport("u"), "GET", "/api/calibration/report?user_id=u"],
  ["calibrationReset", () => api.calibrationReset("u"), "DELETE", "/api/calibration/answers?user_id=u"],
  ["socraticLessons", () => api.socraticLessons(), "GET", "/api/socratic/lessons"],
  ["startSocratic", () => api.startSocratic("u", "l"), "POST", "/api/socratic", { user_id: "u", lesson: "l" }],
  ["getSocratic", () => api.getSocratic("t", "u"), "GET", "/api/socratic/t?user_id=u"],
  ["lecturerInsights", () => api.lecturerInsights("u"), "GET", "/api/lecturer/insights?user_id=u"],
  ["replySocratic", () => api.replySocratic("t", "u", "m"), "POST", "/api/socratic/t/reply", { user_id: "u", message: "m" }],
  ["confidenceReport", () => api.confidenceReport("u"), "GET", "/api/confidence?user_id=u"],
  ["practiceQuestions", () => api.practiceQuestions(), "GET", "/api/practice/questions"],
  ["newPractice", () => api.newPractice({ user_id: "u", mode: "check" }), "POST", "/api/practice", { user_id: "u", mode: "check" }],
  ["practice", () => api.practice("p", "u"), "GET", "/api/practice/p?user_id=u"],
  ["ratePractice", () => api.ratePractice("p", "u", 3), "PUT", "/api/practice/p/confidence", { user_id: "u", confidence: 3 }],
  ["answerPractice", () => api.answerPractice("p", "u", "t"), "POST", "/api/practice/p/answer", { user_id: "u", text: "t" }],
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
    expect(server.calls[0].headers["Content-Type"]).toBe(path.match(/reference|C\/turns$|interviews\/i\/answer/) ? undefined : "application/json");
  });

  it("covers every method", () => {
    const covered = new Set(calls.map(([name]) => name.split(" ")[0]));
    const others = ["repair", "scanUpload", "speakSocratic"];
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

  it("keeps the web search off for an offline file", async () => {
    const server = backend({ "POST /api/scan": {} });
    await api.scanUpload("u", new File(["a"], "a.txt"), true, true);
    expect([server.calls[0].body.web_consent, server.calls[0].body.offline]).toEqual(["false", "true"]);
  });

  it("says which turn a submission was written for", async () => {
    const server = backend({ "POST /api/sessions/C/turns": {} });
    await api.submitTurn("C", "u", { text: "words", consent: false }, "en", 2);
    expect(server.calls[0].body.turn_index).toBe("2");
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

  it("turns spoken replies into audio, or nothing", async () => {
    const { made } = stubUrls();
    backend({ "POST /api/socratic/speak": new Blob(["mp3"]) });
    expect(await api.speakSocratic("u", "hi")).toBe(made[0]);
    backend({ "POST /api/socratic/speak": reply(204) });
    expect(await api.speakSocratic("u", "hi")).toBeNull();
    backend({ "POST /api/socratic/speak": reply(500) });
    expect(await api.speakSocratic("u", "hi")).toBeNull();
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
