import { describe, test, expect, vi, beforeEach, afterEach } from "vitest";
import { $, text, click, fill, flush, until, shows, load, backend, devices, reply, refuse } from "./harness.js";
import { caps, session } from "./fixtures.js";

beforeEach(() => { devices(); localStorage.clear(); });
afterEach(() => { vi.useRealTimers(); });

async function arena(routes = {}, { name = "Ana" } = {}) {
  const server = backend({ "GET /api/config": caps(), "GET /api/sessions/s1/egress": { egress: [] }, ...routes });
  const state = await load({ arena: true });
  if (name) fill("a-name", name);
  return { server, state };
}

const room = (extra = {}) => ({ code: "ABC234", visibility: "private", host: "Ana", done: false, seats: [
  { label: "Student 1", name: "Ana", filled: true }, { label: "Student 2", ai: "AI Alex", filled: false }, { label: "Student 3", filled: false },
], ...extra });
const turn = (extra = {}) => ({ label: "Student 2", seat: 2, filled: false, can_record: true, previous: null, ...extra });

describe("player", () => {
  test("remembers the player name", async () => {
    localStorage.setItem("wc-player", "Bo");
    await arena({}, { name: "" });
    expect($("a-name").value).toBe("Bo");
    expect($("a-cp-gemini").checked).toBe(true);
    expect($("a-cp-groq").checked).toBe(false);
  });

  test("asks for a name first", async () => {
    await arena({}, { name: "" });
    click("a-load-profile");
    expect(text("a-profile")).toBe("Enter your name in the Player box first.");
  });

  test("works when storage is blocked", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocked"); });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
    await arena({ "POST /api/arena/profile": { name: "Ana", xp: 0, streak: 0, best_streak: 0, badges: [], recent: [] } }, { name: "" });
    expect($("a-name").value).toBe("");
    fill("a-name", "Ana");
    click("a-load-profile");
    await shows("a-profile", "Ana: 0 XP");
    expect(text("a-profile")).toContain("No badges yet.");
  });

  test("shows badges and recent activity", async () => {
    const { server } = await arena({ "POST /api/arena/profile": { name: "Ana", xp: 30, streak: 2, best_streak: 3, badges: [{ label: "First chain" }, { label: "Streak" }], recent: [{ xp: 10, activity: "daily_challenge" }] } });
    $("a-optin").click();
    click("a-load-profile");
    await shows("a-profile", "Badges: First chain, Streak");
    expect(text("a-profile")).toContain("+10 daily challenge");
    expect(server.last("POST", "/api/arena/profile").body).toEqual({ name: "Ana", opt_in: true });
    expect(localStorage.getItem("wc-player")).toBe("Ana");
    server.routes["POST /api/arena/profile"] = refuse(undefined, 500);
    click("a-load-profile");
    await shows("a-profile", "request failed");
  });

  test("keeps the saved leaderboard choice unless the box is changed", async () => {
    const saved = { name: "Ana", xp: 0, streak: 0, best_streak: 0, badges: [], recent: [], opt_in: true };
    const { server } = await arena({ "POST /api/arena/profile": saved });
    click("a-load-profile");
    await until(() => expect($("a-optin").checked).toBe(true));
    expect(server.last("POST", "/api/arena/profile").body).toEqual({ name: "Ana" });
    server.routes["POST /api/arena/profile"] = { ...saved, opt_in: false };
    $("a-optin").click();
    click("a-load-profile");
    await until(() => expect(server.last("POST", "/api/arena/profile").body).toEqual({ name: "Ana", opt_in: false }));
    await flush();
    click("a-load-profile");
    await until(() => expect(server.last("POST", "/api/arena/profile").body).toEqual({ name: "Ana" }));
  });

  test("shows the leaderboards", async () => {
    const { server } = await arena({ "GET /api/arena/leaderboard": { individual: [], groups: [], note: "Opt in only." } });
    click("a-load-board");
    await shows("a-board", "Nobody has opted in yet.");
    expect(text("a-board")).toContain("No group activity yet.");
    server.routes["GET /api/arena/leaderboard"] = { individual: [{ rank: 1, name: "Ana", xp: 30, streak: 2 }], groups: [{ room: "ABC", xp_per_member: 15, members: 2 }], note: "n" };
    click("a-load-board");
    await shows("a-board", "#1 Ana, 30 XP, streak 2");
    expect(text("a-board")).toContain("ABC: 15 (2 members)");
    server.routes["GET /api/arena/leaderboard"] = refuse("down");
    click("a-load-board");
    await shows("a-board", "down");
  });

  test("shows errors that carry no message", async () => {
    await arena();
    vi.stubGlobal("fetch", () => Promise.reject("socket"));
    click("a-load-board");
    await shows("a-board", "socket");
  });
});

describe("group room", () => {
  const keys = () => JSON.parse(localStorage.getItem("wc-host-keys"));

  test("keeps the host key of each room made here and shows it", async () => {
    const { server } = await arena({ "POST /api/rooms": room({ host_key: "first-key" }), "GET /api/rooms/ABC234/turn": turn() });
    fill("a-r-kp", "Heat moves");
    click("a-r-create");
    await shows("a-room-out", "Host key: first-key. Keep it.");
    server.routes["POST /api/rooms"] = room({ host_key: "second-key" });
    click("a-r-create");
    await shows("a-room-out", "second-key");
    expect(keys()).toEqual(["second-key", "first-key"]);
  });

  test("still shows the host key when storage is blocked", async () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
    await arena({ "POST /api/rooms": room({ host_key: "only-key" }), "GET /api/rooms/ABC234/turn": turn() });
    fill("a-r-kp", "Heat moves");
    click("a-r-create");
    await shows("a-room-out", "Host key: only-key.");
    expect(keys()).toBeNull();
  });

  test("creates a room and takes a turn", async () => {
    const { server } = await arena({
      "POST /api/rooms": room(),
      "GET /api/rooms/ABC234/turn": turn({ previous: "Heat is moved.", previous_step: 1, has_audio: true }),
      "POST /api/rooms/ABC234/seats/2": room(),
    });
    fill("a-r-kp", "Heat moves");
    click("a-r-create");
    await shows("a-turn", "You are Student 2.");
    expect(server.last("POST", "/api/rooms").body).toMatchObject({ host: "Ana", students: 3, visibility: "private" });
    expect(text("a-room-out")).toContain("Student 1: Ana (recorded)Student 2: AI AlexStudent 3: empty");
    expect($("a-code").value).toBe("ABC234");
    expect($("a-turn").querySelector("audio").getAttribute("src")).toBe("/api/rooms/ABC234/seats/1/audio?name=Ana");
    fill("a-turn-text", "It moves heat.");
    click("a-turn-send");
    await shows("a-turn", "Recorded. Waiting for the next voice.");
    expect(server.last("POST", "/api/rooms/ABC234/seats/2").body).toEqual({ name: "Ana", transcript: "It moves heat." });
  });

  test.each([
    [turn({ filled: true }), "You have recorded your turn."],
    [turn({ can_record: false }), "Wait for the previous voice to finish."],
  ])("explains why there is nothing to record (%#)", async (state, message) => {
    await arena({ "POST /api/rooms/ABC234/join": { room: room() }, "GET /api/rooms/ABC234/turn": state });
    fill("a-code", " abc234 ");
    click("a-r-join");
    await shows("a-turn", message);
    expect($("a-turn-send")).toBeNull();
  });

  test("shows the previous voice without audio, and the first seat without a previous voice", async () => {
    const { server } = await arena({ "POST /api/rooms/ABC234/join": { room: room() }, "GET /api/rooms/ABC234/turn": turn({ previous: "Text only.", has_audio: false }), "POST /api/rooms/ABC234/seats/2": refuse("Too short.") });
    fill("a-code", "ABC234");
    click("a-r-join");
    await shows("a-turn", "Text only.");
    expect($("a-turn").querySelector("audio")).toBeNull();
    fill("a-turn-text", "ok");
    click("a-turn-send");
    await shows("a-turn", "Too short.");
    click("a-turn-send");
    await flush();
    expect($("a-turn").querySelectorAll(".msg.error")).toHaveLength(1);
    expect($("a-turn-text").value).toBe("ok");
    vi.stubGlobal("fetch", () => Promise.reject("socket closed"));
    click("a-turn-send");
    await shows("a-turn", "socket closed");
    backend(server.routes);
    server.routes["GET /api/rooms/ABC234/turn"] = turn({ previous: undefined });
    click("a-r-join");
    await until(() => expect($("a-turn").querySelector("blockquote")).toBeNull());
    expect(text("a-turn")).toContain("Your explanation");
  });

  test("reports failures", async () => {
    const { server } = await arena({}, { name: "" });
    click("a-r-create");
    expect(text("a-room-out")).toContain("Enter your name");
    click("a-r-join");
    expect(text("a-room-out")).toContain("Enter your name");
    click("a-r-ai");
    expect(text("a-room-out")).toContain("Enter your name");
    fill("a-name", "Ana");
    server.routes["POST /api/rooms"] = refuse("Add key points.");
    click("a-r-create");
    await shows("a-room-out", "Add key points.");
    click("a-r-join");
    await shows("a-room-out", "no route");
    click("a-r-ai");
    await shows("a-room-out", "no route for POST /api/rooms/null/doppelganger");
  });

  const revealed = { session: "s1", ai_participants: [{ label: "Student 2", pattern: "wrong_assumption", planted: "Said it creates heat." }] };

  test("reveals a finished chain after the last turn and opens it", async () => {
    const { server } = await arena({
      "POST /api/rooms": room(), "GET /api/rooms/ABC234/turn": turn(),
      "POST /api/rooms/ABC234/seats/2": room({ done: true }),
      "GET /api/rooms/ABC234/reveal": revealed, "GET /api/sessions/s1": session(),
    });
    click("a-r-create");
    await until(() => expect($("a-turn-send")).not.toBeNull());
    click("a-turn-send");
    await shows("a-reveal", "Student 2 was an AI participant (wrong assumption). Said it creates heat.");
    expect(text("a-room-out")).toContain(", finished");
    server.routes["GET /api/sessions/s1"] = refuse("gone", 404);
    click("a-open");
    await shows("a-reveal", "gone");
    expect(text("a-turn")).toBe("Recorded. The chain is complete.");
    server.routes["GET /api/sessions/s1"] = session();
    click("a-open");
    await until(() => expect($("panel-reveal").hidden).toBe(false));
    expect(text("reveal-title")).toBe("Heat pumps");
  });

  test("fills empty seats with AI participants", async () => {
    const { server } = await arena({
      "POST /api/rooms": room(), "GET /api/rooms/ABC234/turn": turn(),
      "POST /api/rooms/ABC234/doppelganger": { room: room() },
      "GET /api/rooms/ABC234/reveal": { session: "s1", ai_participants: [] },
    });
    click("a-r-create");
    await until(() => expect($("a-turn-send")).not.toBeNull());
    click("a-r-ai");
    await flush();
    expect(server.sent("GET", "/api/rooms/ABC234/reveal")).toHaveLength(0);
    server.routes["POST /api/rooms/ABC234/doppelganger"] = { room: room({ done: true }) };
    click("a-r-ai");
    await shows("a-reveal", "The chain is finished.");
    expect(text("a-reveal")).not.toContain("AI participants revealed");
    server.routes["GET /api/rooms/ABC234/reveal"] = refuse("not yet");
    click("a-r-ai");
    await shows("a-reveal", "not yet");
  });
});

describe("interview", () => {
  const question = (extra = {}) => ({ id: "i1", note: "Practice only.", done: false, answered: 0, total: 2, question: "Explain heat pumps.", pressure: false, ...extra });
  const scores = { clarity: 3, relevance: 4, reasoning: 2, accuracy: 5 };
  const feedback = (extra = {}) => ({ scores, notes: [], engine: "offline", ...extra });
  const finished = (exercises) => question({ done: true, summary: { average_scores: scores, exercises } });

  test("runs a timed interview and leaves pressure mode", async () => {
    vi.useFakeTimers();
    const { server } = await arena({
      "POST /api/interviews": question({ pressure: true, time_limit_seconds: 30, interruption: "Quickly!", follow_up_to_previous: "Why?" }),
      "POST /api/interviews/i1/exit-pressure": refuse("cannot leave"),
    });
    $("a-i-press").checked = true;
    click("a-i-start");
    await flush();
    expect(text("a-timer")).toBe("Time left: 30s");
    await vi.advanceTimersByTimeAsync(2000);
    expect(text("a-timer")).toBe("Time left: 28s");
    await vi.advanceTimersByTimeAsync(60000);
    expect(text("a-timer")).toBe("Time left: 0s");
    expect(text("a-int-out")).toContain("Interruption: Quickly!");
    expect(text("a-int-out")).toContain("Follow-up on your last answer: Why?");
    click("a-i-exit");
    await flush();
    expect(text("a-int-out")).toContain("cannot leave");
    click("a-i-start");
    await flush();
    server.routes["POST /api/interviews/i1/exit-pressure"] = question();
    click("a-i-exit");
    await flush();
    expect($("a-timer")).toBeNull();
    server.routes["POST /api/interviews/i1/answer"] = { interview: finished(["Draw the cycle."]), feedback: feedback() };
    click("a-i-send");
    await flush();
    expect(server.last("POST", "/api/interviews/i1/answer").body.seconds).toBe(0);
    expect(text("a-int-out")).toContain("Practice next");
    expect(text("a-int-out")).toContain("Clarity 3, relevance 4, reasoning 2, accuracy 5 (out of 5).");
  });

  test("times answers in pressure mode and shows every kind of feedback", async () => {
    vi.useFakeTimers();
    const timed = question({ pressure: true, time_limit_seconds: 30 });
    const { server } = await arena({
      "POST /api/interviews": timed,
      "POST /api/interviews/i1/answer": { interview: timed, feedback: feedback({ notes: ["Give an example."], over_time: "Over time.", cloud_note: "Cloud refused", follow_up: "And then?", engine: "gemini" }) },
    });
    click("a-i-start");
    await flush();
    expect(text("a-int-out")).not.toContain("Interruption");
    await vi.advanceTimersByTimeAsync(4000);
    click("a-i-send");
    await flush();
    expect(server.last("POST", "/api/interviews/i1/answer").body.seconds).toBeCloseTo(4);
    expect(text("a-i-feedback")).toContain("Give an example.Over time.Scored by: gemini. Cloud refused Follow-up: And then?");
    server.routes["POST /api/interviews/i1/answer"] = { interview: finished([]), feedback: feedback() };
    click("a-i-send");
    await flush();
    expect(text("a-i-feedback")).toContain("Scored by: offline");
    expect(text("a-int-out")).not.toContain("Practice next");
  });

  test("sends cloud consent only when ticked, and reports failures", async () => {
    const { server } = await arena({ "POST /api/interviews": question() }, { name: "" });
    click("a-i-start");
    expect(text("a-int-out")).toContain("Enter your name");
    fill("a-name", "Ana");
    click("a-i-start");
    await until(() => expect($("a-i-send")).not.toBeNull());
    expect(server.last("POST", "/api/interviews").body.cloud_consent).toBeUndefined();
    $("a-cloud").checked = true;
    $("a-cp-groq").checked = true;
    fill("a-cloud-names", "Ana, , Ben ");
    click("a-i-start");
    await flush();
    expect(server.last("POST", "/api/interviews").body).toMatchObject({ cloud_consent: true, cloud_providers: ["gemini", "groq"], consent_names: ["Ana", "Ben"] });
    await until(() => expect($("a-i-send")).not.toBeNull());
    click("a-i-send");
    await shows("a-int-out", "no route");
    server.routes["POST /api/interviews"] = refuse("Pick a kind.");
    click("a-i-start");
    await shows("a-int-out", "Pick a kind.");
  });
});

describe("duel", () => {
  const done = (extra = {}) => ({ done: true, feedback: { summary: "Both covered it.", strengths: [], to_work_on: [], ...extra } });

  test("creates a duel and submits an explanation", async () => {
    const { server } = await arena({ "POST /api/duels": { id: "d1" }, "POST /api/duels/d1/submit": {}, "GET /api/duels/d1": { done: false } });
    click("a-d-start");
    await shows("a-duel-out", "Duel code d1.");
    expect($("a-d-id").value).toBe("d1");
    click("a-d-send");
    await shows("a-duel-out", "Waiting for the second player");
    server.routes["GET /api/duels/d1"] = done({ coach: { text: "Coach says." }, strengths: ["Clear"], to_work_on: ["Detail"] });
    click("a-d-send");
    await shows("a-duel-out", "Coach says.");
    expect(text("a-duel-out")).toContain("StrongClearTo work onDetail");
    server.routes["GET /api/duels/d1"] = done({ coach: {} });
    click("a-d-send");
    await until(() => expect(text("a-duel-out")).toBe("Both covered it."));
    server.routes["POST /api/duels/d1/submit"] = refuse("Already submitted.");
    click("a-d-send");
    await shows("a-duel-out", "Already submitted.");
  });

  test("checks feedback", async () => {
    const { server } = await arena({ "GET /api/duels/d1": { done: false } });
    fill("a-d-id", " d1 ");
    click("a-d-check");
    await shows("a-duel-out", "Not finished yet.");
    server.routes["GET /api/duels/d1"] = { done: true, feedback: null };
    click("a-d-check");
    await shows("a-duel-out", "Not finished yet.");
    server.routes["GET /api/duels/d1"] = done({ to_work_on: ["Detail"] });
    click("a-d-check");
    await shows("a-duel-out", "Both covered it.Detail");
    server.routes["GET /api/duels/d1"] = refuse("Unknown duel.");
    click("a-d-check");
    await shows("a-duel-out", "Unknown duel.");
  });

  test("reports failures", async () => {
    await arena({ "POST /api/duels": refuse("Add points.") }, { name: "" });
    click("a-d-start");
    await shows("a-duel-out", "Add points.");
    click("a-d-send");
    expect(text("a-duel-out")).toContain("Enter your name");
    click("a-d-check");
    expect(text("a-duel-out")).toContain("Enter your name");
  });
});

describe("boss", () => {
  const boss = (extra = {}) => ({ id: "b1", boss: "Entropy Dragon", hp: 50, max_hp: 100, won: false, question: "Why does it spread?", coop: false, players: ["Ana"], turns: [], ...extra });
  const hit = (turn, extra = {}) => boss({ turns: [{ damage: 10, wrong: [], ...turn }], ...extra });

  test("fights alone and shows each hit", async () => {
    const { server } = await arena({ "POST /api/boss": boss(), "POST /api/boss/b1/answer": hit({ wrong: ["x"], follow_up: "Go on." }) });
    click("a-b-start");
    await shows("a-boss-out", "Entropy Dragon, health 50 of 100");
    expect(server.last("POST", "/api/boss").body).toEqual({ players: ["Ana"] });
    expect($("a-boss-out").querySelector(".hpfill").style.width).toBe("50%");
    click("a-b-send");
    await shows("a-boss-out", "Damage 10. A wrong idea was spotted. Go on.");
    expect(server.last("POST", "/api/boss/b1/answer").body.player).toBe("Ana");
    server.routes["POST /api/boss/b1/answer"] = hit({ hint: "Think of energy." });
    click("a-b-send");
    await until(() => expect(text("a-b-last")).toBe("Damage 10. Think of energy."));
    server.routes["POST /api/boss/b1/answer"] = hit({});
    click("a-b-send");
    await until(() => expect(text("a-b-last")).toBe("Damage 10."));
    server.routes["POST /api/boss/b1/answer"] = hit({}, { won: true, hp: 0 });
    click("a-b-send");
    await shows("a-boss-out", "Defeated.");
    expect($("a-b-send")).toBeNull();
  });

  test("fights together using the gaps of the open chain", async () => {
    const { server, state } = await arena({ "POST /api/boss": boss({ coop: true, players: ["Ana", "Ben"] }), "POST /api/boss/b1/answer": refuse("Say more.") }, { name: "" });
    fill("a-b-players", " Ana, Ben, ");
    $("a-b-gap").checked = true;
    click("a-b-start");
    await until(() => expect($("a-b-who")).not.toBeNull());
    expect(server.last("POST", "/api/boss").body).toEqual({ players: ["Ana", "Ben"] });
    state.enter(session({ analysis: null }));
    click("a-b-start");
    await flush();
    expect(server.last("POST", "/api/boss").body.session).toBeUndefined();
    state.enter(session());
    click("a-b-start");
    await flush();
    expect(server.last("POST", "/api/boss").body.session).toBe("s1");
    fill("a-b-who", "Ben");
    click("a-b-send");
    await shows("a-boss-out", "Say more.");
    expect(server.last("POST", "/api/boss/b1/answer").body.player).toBe("Ben");
  });

  test("reports failures", async () => {
    const { server } = await arena({}, { name: "" });
    click("a-b-start");
    expect(text("a-boss-out")).toContain("Enter your name");
    fill("a-b-players", "Ana");
    server.routes["POST /api/boss"] = refuse("Too many.");
    click("a-b-start");
    await shows("a-boss-out", "Too many.");
  });
});

describe("daily challenge", () => {
  test("checks a correction", async () => {
    const { server } = await arena({
      "GET /api/arena/daily": { id: "x1", task: "Find the error.", statement: "Heat is created." },
      "POST /api/arena/detective/x1/answer": { correct: true, answer: "It is moved.", xp: 10, rows: [{ point: "Moves heat", status: "survived" }] },
    });
    click("a-daily-load");
    await shows("a-daily-out", "Heat is created.");
    click("a-dd-send");
    await shows("a-daily-out", "Correct. It is moved. +10 XP.");
    expect(text("a-daily-out")).toContain("Moves heat: survived");
    server.routes["POST /api/arena/detective/x1/answer"] = { correct: true, answer: "Moved.", xp: 0, rows: [] };
    click("a-dd-send");
    await shows("a-daily-out", "Correct. Moved.");
    server.routes["POST /api/arena/detective/x1/answer"] = { correct: false, answer: "Not quite.", rows: [] };
    click("a-dd-send");
    await shows("a-daily-out", "Not quite.");
    server.routes["POST /api/arena/detective/x1/answer"] = refuse("Name needed.");
    click("a-dd-send");
    await shows("a-daily-out", "Name needed.");
    server.routes["GET /api/arena/daily"] = refuse("none today");
    click("a-daily-load");
    await shows("a-daily-out", "none today");
  });

  test("needs a name to answer and keeps the typed correction", async () => {
    const { server } = await arena({ "GET /api/arena/daily": { id: "x1", task: "t", statement: "s" }, "POST /api/arena/detective/x1/answer": { correct: false, answer: "No.", rows: [] } }, { name: "" });
    click("a-daily-load");
    await until(() => expect($("a-dd-send")).not.toBeNull());
    fill("a-dd-text", "mine");
    click("a-dd-send");
    expect(text("a-daily-out")).toContain("Enter your name");
    expect($("a-dd-text").value).toBe("mine");
    fill("a-name", "Ana");
    click("a-dd-send");
    await shows("a-daily-out", "No.");
    expect(text("a-daily-out")).not.toContain("Enter your name");
    expect(server.sent("POST", "/api/arena/detective/x1/answer")).toHaveLength(1);
  });
});

describe("chain tools", () => {
  test("need an open chain", async () => {
    await arena();
    for (const [button, box] of [["a-dna-load", "a-dna-out"], ["a-rev-send", "a-rev-out"], ["a-ml-send", "a-ml-out"]]) {
      click(button);
      expect(text(box)).toBe("Open or create a chain first.");
    }
  });

  async function withChain(routes) {
    const out = await arena(routes);
    out.state.enter(session());
    return out;
  }

  test("shows the knowledge DNA", async () => {
    const dna = (extra = {}) => ({ labels: ["Lecturer", "Student 1"], repair: false, note: "Offline.", ai_participants: [], rows: [{ text: "Moves heat", cells: ["survived", "lost"], first_change: { step: 1 } }, { text: "Power", cells: ["survived", "survived"] }], ...extra });
    const { server } = await withChain({ "GET /api/sessions/s1/dna": dna() });
    click("a-dna-load");
    await shows("a-dna-out", "Moves heat");
    expect($("a-dna-out").querySelectorAll("th")).toHaveLength(3);
    expect($("a-dna-out").querySelector("td.first").textContent).toBe("lost");
    server.routes["GET /api/sessions/s1/dna"] = dna({ repair: true, ai_participants: [{ step: 1, planted: "Dropped a word." }], rows: [{ text: "A", cells: ["lost"], repair: "survived" }, { text: "B", cells: ["lost"], repair: null }] });
    click("a-dna-load");
    await shows("a-dna-out", "After repair");
    expect(text("a-dna-out")).toContain("Step 1 was an AI participant: Dropped a word.");
    server.routes["GET /api/sessions/s1/dna"] = refuse("Compare first.");
    click("a-dna-load");
    await shows("a-dna-out", "Compare first.");
  });

  test("scores a reverse whisper", async () => {
    const result = (extra) => ({ recovered: 1, total: 2, final_recording_kept: 0, xp: 5, rows: [{ text: "A", reconstruction: "kept", missing: [] }, { text: "B", reconstruction: "lost", missing: ["power", "work"] }], ...extra });
    const { server } = await withChain({ "POST /api/sessions/s1/reverse": result() });
    click("a-rev-send");
    await shows("a-rev-out", "kept 1 of 2 key points. The final recording kept 0. +5 XP.");
    expect(text("a-rev-out")).toContain("B: lost (missing power, work)");
    expect(server.last("POST", "/api/sessions/s1/reverse").body.name).toBeUndefined();
    server.routes["POST /api/sessions/s1/reverse"] = result({ xp: 0 });
    click("a-rev-send");
    await until(() => expect(text("a-rev-out")).not.toContain("XP"));
    server.routes["POST /api/sessions/s1/reverse"] = refuse("Write more.");
    click("a-rev-send");
    await shows("a-rev-out", "Write more.");
  });

  test("compares meaning across languages", async () => {
    const { server } = await withChain({ "POST /api/sessions/s1/multilingual": { note: "Offline glossary.", flags: [], analysis: { points: [{ text: "A", first_change: null }] } } });
    fill("a-ml-langs", " EN, fr ");
    click("a-ml-send");
    await shows("a-ml-out", "All steps are English.");
    expect(text("a-ml-out")).toContain("A: no change");
    expect(server.last("POST", "/api/sessions/s1/multilingual").body).toEqual({ langs: ["en", "fr"] });
    server.routes["POST /api/sessions/s1/multilingual"] = { note: "n", flags: [
      { label: "Student 1", lang: "fr", status: "flagged", reasons: ["negation", "number"], translation: "heat" },
      { label: "Student 2", lang: "es", status: "ok", reasons: [], translation: "calor" },
    ], analysis: { points: [{ text: "A", first_change: { step: 0 } }, { text: "B", first_change: { step: 2, uncertain: true } }] } };
    click("a-ml-send");
    await shows("a-ml-out", "Student 1 (fr): flagged, negation; number. Offline reading: heat");
    expect(text("a-ml-out")).toContain("Student 2 (es): ok. Offline reading: calor");
    expect(text("a-ml-out")).toContain("A: first change at Lecturer");
    expect(text("a-ml-out")).toContain("B: first change at Student 2 (flagged, may be a translation or transcription error)");
    server.routes["POST /api/sessions/s1/multilingual"] = refuse("Unknown language.");
    click("a-ml-send");
    await shows("a-ml-out", "Unknown language.");
  });
});
