import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { ArenaPage } from "../src/pages/ArenaPage";
import { ClassPage } from "../src/pages/ClassPage";
import { HomePage } from "../src/pages/HomePage";
import { InterviewPage } from "../src/pages/InterviewPage";
import { SignInPage } from "../src/pages/SignInPage";
import { installMicrophone, removeMicrophone } from "./fakes";
import { backend, click, fail, flush, healthy, reply, resetWorld, submit, tick, type, world } from "./helpers";

vi.mock("../src/auth", async () => (await import("./helpers")).authModule);
vi.mock("../src/hooks/useHealth", async (original) => {
  const { world } = await import("./helpers");
  return { ...(await original<object>()), useHealth: () => world.health };
});
beforeEach(() => resetWorld());
afterEach(() => vi.useRealTimers());

const body = () => document.body.textContent!;
const button = (name: string | RegExp) => screen.getByRole("button", { name }) as HTMLButtonElement;
const field = (name: string | RegExp) => screen.getByLabelText(name) as HTMLInputElement;
const rate = async (value = "70") => {
  await type(field("Confidence from 0 to 100 percent"), value);
  await click("Lock it in");
};
const calibration = { confidence: 70, accuracy: 20, gap: 50, calibration: "overconfident", revise: true };

describe("sign-in page", () => {
  it("creates a dev account with a role", async () => {
    render(<SignInPage />);
    expect(button("Join").disabled).toBe(true);
    await type(field("Your name"), " Ana ");
    await click("Educator");
    await click("Student");
    await click("Educator");
    await submit(button("Join"));
    expect(world.devSignIn).toHaveBeenCalledWith("Ana", "educator");
  });

  it("shows why joining failed", async () => {
    world.devSignIn.mockRejectedValueOnce(new Error("Name taken"));
    render(<SignInPage />);
    await type(field("Your name"), "Ana");
    await submit(button("Join"));
    expect(screen.getByRole("alert").textContent).toBe("Name taken");
  });

  it("offers secure sign-in when it is set up", async () => {
    world.identity = { provider: "auth0", error: "Rejected" };
    render(<SignInPage />);
    await click("Sign in");
    expect(world.login).toHaveBeenLastCalledWith();
    await click("Join as a student");
    expect(world.login).toHaveBeenLastCalledWith("student");
    await click("Join as a lecturer");
    expect(world.login).toHaveBeenLastCalledWith("educator");
    expect(body()).toContain("Rejected");
  });
});

describe("home page", () => {
  const profile = {
    ...{ id: "u1" }, xp: 120, streak_days: 3, badges: [], recent_xp: [],
    gaps: Array.from({ length: 6 }, (_, i) => ({ status: "omitted", key_point: `Idea ${i}`, topic: "Heat", note: i ? "" : "dropped" })),
  };
  const publicList = [{ code: "PUB01", topic: "Tides", status: "active", turns: 1, max_turns: 4 }];
  const routes = { "GET /api/users/u1": profile, "GET /api/sessions": publicList };

  it("greets the learner with their progress and rooms", async () => {
    resetWorld({}, { ai_providers: ["gemini", "groq"], auth: "auth0", speech_to_text: true });
    localStorage.setItem("whisper:recent-sessions", JSON.stringify([{ code: "OLD01", topic: "Light" }]));
    backend(routes);
    render(<HomePage />);
    await flush();
    expect(body()).toContain("Welcome back, Ana.");
    expect(body()).toContain("120XP3day streak6topics to revisit");
    expect(screen.getByRole("link", { name: /OLD01 Light/ }).getAttribute("href")).toBe("#/s/OLD01");
    expect(body()).toContain("PUB01 Tides · In progress · 1/4 turns");
    expect(body()).toContain("AI analysis (gemini, groq)");
    expect(body()).toContain("Sign-in (Auth0)");
    expect(body()).toContain("dropped");
    expect(body()).not.toContain("Idea 5");
  });

  it("copes without a profile, rooms or a backend", async () => {
    resetWorld();
    world.health = null;
    backend({ "GET /api/users/u1": reply(500), "GET /api/sessions": reply(500) });
    render(<HomePage />);
    await flush();
    expect(body()).toContain("No open sessions");
    expect(body()).toContain("Can't reach the Whisper Chain backend");
    expect(body()).not.toContain("Your recent sessions");
    expect(body()).not.toContain("trails to revisit");
  });

  it("describes offline mode and waits for the service check", async () => {
    backend({ "GET /api/users/u1": { ...profile, gaps: [] }, "GET /api/sessions": [] });
    world.health = undefined;
    const view = render(<HomePage />);
    await flush();
    expect(body()).not.toContain("Signal check");
    expect(body()).not.toContain("Only you can see these");
    world.health = healthy;
    view.rerender(<HomePage />);
    expect(body()).toContain("off-grid mode");
    expect(body()).toContain("Sign-in (dev mode)");
  });

  it("pitches a new chain with the chosen settings", async () => {
    const server = backend({ ...routes, "POST /api/sessions": { code: "NEW01" } });
    render(<HomePage />);
    await flush();
    expect(button("Create the chain").disabled).toBe(true);
    await type(field("Topic"), " Tides ");
    await type(field(/Module \(optional/), "Sea");
    await type(field("Mode"), "seats");
    await type(field("Room"), "public");
    await type(field("Turns"), "6");
    await click(/Offline room/, "checkbox");
    await submit(button("Create the chain"));
    expect(server.last("POST", "/api/sessions").body).toEqual({
      owner_id: "u1", topic: "Tides", mode: "seats", visibility: "public", max_turns: 6, offline: true, course: "Sea",
    });
    expect(window.location.hash).toBe("#/s/NEW01");
  });

  it("joins by code and loads the sample", async () => {
    const server = backend({ ...routes, "POST /api/sample": { code: "SMPL1" } });
    render(<HomePage />);
    await flush();
    await type(field("Session code"), "ab");
    await submit(field("Session code"));
    expect(window.location.hash).toBe("");
    await type(field("Session code"), "ab-12c");
    expect(field("Session code").value).toBe("AB12C");
    await submit(field("Session code"));
    expect(window.location.hash).toBe("#/s/AB12C");
    await click("Load the sample chain");
    expect(window.location.hash).toBe("#/s/SMPL1");
    expect(server.last("POST", "sample").body).toEqual({ user_id: "u1" });
  });
});

const dashboard = {
  sessions: 2, hardest_turn: 3, turns: [],
  points: [
    { text: "Moves heat", sessions: 2, drifted: 1, rate: 0.5, usual_turn: 2, usual_kind: "distorted" },
    { text: "Needs work", sessions: 2, drifted: 0, rate: 0, usual_turn: null, usual_kind: null },
  ],
  recent: [{ code: "R0001", topic: "Heat" }],
};

describe("class page", () => {
  it("shows a student the practice builder and dashboard", async () => {
    const server = backend({ "GET /api/users/u1": { id: "u1", xp: 1, streak_days: 0, badges: [], recent_xp: [], gaps: [] }, "POST /api/lecture": { code: "LEC01" } });
    render(<ClassPage />);
    await flush();
    expect(body()).not.toContain("Lecturer intelligence");
    expect(button("Build the chain").disabled).toBe(true);
    await type(field("Notes"), "Heat pumps move heat from cold to warm.");
    await type(field("Module (optional)"), "Thermo");
    await type(field("Title"), "  ");
    await type(field("AI students"), "4");
    await type(field("Key points"), "2");
    await click(/Offline room/, "checkbox");
    await submit(button("Build the chain"));
    expect(server.last("POST", "lecture").body).toEqual({
      user_id: "u1", title: "Lecture notes", notes: "Heat pumps move heat from cold to warm.", students: 4, points: 2, offline: true, course: "Thermo",
    });
    expect(window.location.hash).toBe("#/s/LEC01");
  });

  it("loads notes from a file", async () => {
    backend({
      "GET /api/dashboard": { ...dashboard, hardest_turn: null },
      "POST /api/scan": { filename: "n.txt", flagged: false, status: "passed", flags: [], notices: [], stages: [], message: "ok", text: "x".repeat(13000) },
    });
    render(<ClassPage />);
    await flush();
    expect(body()).not.toContain("Ideas most often first change");
    await act(async () => void fireEvent.change(field("File to check"), { target: { files: [new File(["x"], "n.txt")] } }));
    await flush();
    expect(field("Notes").value).toHaveLength(12000);
    expect(body()).toContain("Only the first 12,000 characters were loaded.");
  });

  it("explains an empty or unavailable dashboard", async () => {
    resetWorld({ role: "educator" });
    backend({ "GET /api/dashboard": { ...dashboard, sessions: 0 } });
    const view = render(<ClassPage />);
    await flush();
    expect(body()).toContain("Finish a chain you're guiding");
    view.unmount();
    backend({ "GET /api/dashboard": fail("Down", 500) });
    render(<ClassPage />);
    await flush();
    expect(screen.getAllByRole("alert").map((n) => n.textContent)).toContain("Down");
  });

  it("shows a student their own progress and no class dashboard", async () => {
    const none = { sessions: 0, points: [], turns: [], hardest_turn: null, recent: [] };
    backend({ "GET /api/users/u1": { id: "u1", xp: 5, streak_days: 1, badges: ["a"], recent_xp: [], gaps: [] },
      "GET /api/dashboard": none });
    const view = render(<ClassPage />);
    expect(view.container.querySelector(".spinner")).toBeTruthy();
    await flush();
    expect(body()).toContain("No topics to revisit yet");
    expect(screen.getByText("Chains you've guided").closest("details")!.open).toBe(false);
    expect(body()).toContain("Finish a chain you're guiding");
    expect(body()).not.toContain("Class tools");
    view.unmount();
    backend({ "GET /api/users/u1": { id: "u1", xp: 5, streak_days: 1, badges: [], recent_xp: [],
      gaps: [{ status: "omitted", key_point: "Idea", topic: "Heat", note: "" }] }, "GET /api/dashboard": none });
    render(<ClassPage />);
    await flush();
    expect(body()).toContain("Idea");
    expect(body()).not.toContain("No topics to revisit yet");
  });

  it("says why a student's progress couldn't load", async () => {
    backend({ "GET /api/users/u1": fail("No profile", 500), "GET /api/dashboard": fail("Down", 500) });
    const view = render(<ClassPage />);
    await flush();
    expect(screen.getAllByRole("alert").map((n) => n.textContent)).toEqual(["No profile", "Down"]);
    expect(view.container.querySelector(".spinner")).toBeNull();
  });

  it("shows the lecturer dashboard on the home page", async () => {
    resetWorld({ role: "educator", name: "Dr Lee" });
    const server = backend({ "GET /api/dashboard": dashboard, "GET /api/sessions": [] });
    const view = render(<HomePage />);
    await flush();
    expect(server.sent("GET", "/api/dashboard")).toHaveLength(1);
    expect(body()).toContain("Good to see you, Dr Lee.");
    expect(body()).toContain("2finished chains3usual drift turn1ideas drifting");
    view.unmount();
    backend({ "GET /api/dashboard": { ...dashboard, hardest_turn: null }, "GET /api/sessions": [] });
    render(<HomePage />);
    await flush();
    expect(body()).toContain("–usual drift turn");
    cleanup();
    backend({ "GET /api/dashboard": fail("Down", 500), "GET /api/sessions": [] });
    render(<HomePage />);
    await flush();
    expect(body()).toContain("Good to see you, Dr Lee.");
    expect(body()).not.toContain("finished chains");
  });

  it("adds the lecturer tools for educators", async () => {
    resetWorld({ role: "educator" });
    backend({
      "GET /api/dashboard": dashboard, "GET /api/insights": fail("x"), "GET /api/modules": { min_students: 3, teaching: [], joined: [] },
    });
    render(<ClassPage />);
    await flush();
    expect(body()).toContain("Lecturer intelligence");
    expect(body()).toContain("turn 3");
    expect(body()).toContain("2 finished chain(s)");
    expect(screen.getByRole("row", { name: /Moves heat/ }).textContent).toBe("Moves heat1 / 250%2distorted");
    expect(screen.getByRole("row", { name: /Needs work/ }).textContent).toBe("Needs work0 / 20%––");
    expect(screen.getByRole("link", { name: "Open organisation" }).getAttribute("href")).toBe("#/org");
  });
});

const boss = (over: object = {}) => ({
  id: "b1", boss: "Entropy Dragon", question: "Explain heat", hp: 60, max_hp: 100, won: false, players: ["Ana"], joined: true,
  coop: true, remaining: 2, turns: [], ...over,
});
const duel = (over: object = {}) => ({ id: "d1", topic: "Tides", done: false, players: [], ...over });
const arena = {
  "GET /api/daily": { id: "day1", day: "2026-11-28", statement: "Heat is cold", task: "Fix it" },
  "GET /api/users/u1": { xp: 50, streak_days: 2, badges: [{ id: "a", label: "First" }], gaps: [] },
  "GET /api/leaderboard": [{ user_id: "u1", name: "Ana", xp: 50 }, { user_id: "u2", name: "Bo", xp: 20 }],
};

describe("arena", () => {
  it("runs a detective case from start to verdict", async () => {
    let n = 0;
    const server = backend({
      ...arena,
      "POST /api/challenges/detective": () => ({ id: `c${++n}`, topic: "Circuits", statement: "Current is used up", prompt: "Why?" }),
      "POST /api/challenges/c1/answer": { found_error: false, explained_correctly: false, feedback: "Look again", error_explanation: "E", correct_fact: "F", calibration, xp_awarded: [] },
      "POST /api/challenges/c2/answer": { found_error: true, explained_correctly: false, feedback: "Why", error_explanation: "E", correct_fact: "F", calibration: null, xp_awarded: [] },
      "POST /api/challenges/c3/answer": { found_error: true, explained_correctly: true, feedback: "Great", error_explanation: "E", correct_fact: "F", calibration: null, xp_awarded: [{ kind: "detective", points: 20 }] },
    });
    render(<ArenaPage />);
    await flush();
    const card = () => screen.getByRole("heading", { name: "Case file" }).closest("section")!;
    await click("Open a case");
    expect(server.last("POST", "detective").body).toEqual({ user_id: "u1" });
    for (const [i, headline] of ["Not quite.", "You found it. Now explain why.", "Case solved"].entries()) {
      await type(within(card()).getByLabelText("Confidence from 0 to 100 percent"), "70");
      await act(async () => within(card()).getByRole("button", { name: "Lock it in" }).click());
      const answer = within(card()).getByPlaceholderText(/What's wrong/);
      expect(answer).toHaveProperty("maxLength", 4000);
      expect(within(card()).getByRole("button", { name: "Submit my explanation" })).toHaveProperty("disabled", true);
      await type(answer, " It is conserved ");
      await submit(answer);
      expect(server.last("POST", "answer").body).toEqual({ user_id: "u1", answer: "It is conserved", confidence: 70 });
      expect(card().textContent).toContain(headline);
      if (i < 2) {
        await click("New case");
        await type(field("Topic (optional)"), " Circuits ");
        expect(field("Correct fact (optional)")).toHaveProperty("maxLength", 1000);
        await type(field("Correct fact (optional)"), " Conserved ");
        await click("Open a case");
        expect(server.last("POST", "detective").body).toEqual({ user_id: "u1", topic: "Circuits", fact: "Conserved" });
      }
    }
    expect(card().textContent).toContain("+20 XP");
  });

  it("shows case errors", async () => {
    backend({ ...arena, "POST /api/challenges/detective": fail("No gaps") });
    render(<ArenaPage />);
    await flush();
    await click("Open a case");
    expect(body()).toContain("No gaps");
  });

  it("sets today's challenge and keeps the first calibration", async () => {
    let tries = 0;
    const server = backend({
      ...arena,
      "POST /api/daily/answer": () => (++tries === 1
        ? { correct: false, rows: [{ status: "omitted", point: "Heat moves" }], calibration, xp_awarded: [] }
        : { correct: true, rows: [], calibration: null, xp_awarded: [{ kind: "daily", points: 10 }] }),
    });
    render(<ArenaPage />);
    await flush();
    const card = screen.getByRole("heading", { name: "Today's challenge" }).closest("section")!;
    expect(card.textContent).toContain("Heat is cold");
    await type(within(card).getByLabelText("Confidence from 0 to 100 percent"), "90");
    await act(async () => within(card).getByRole("button", { name: "Lock it in" }).click());
    const box = within(card).getByPlaceholderText("Your correction…");
    await type(box, "Heat moves");
    await submit(box);
    expect(server.last("POST", "daily").body).toEqual({ user_id: "u1", text: "Heat moves", confidence: 90 });
    expect(card.textContent).toContain("Not all of it yet");
    await submit(box);
    expect(server.last("POST", "daily").body.confidence).toBeNull();
    expect(card.textContent).toContain("Solved.");
    expect(card.textContent).toContain("Overconfident");
  });

  it("shows when the daily challenge cannot load", async () => {
    backend({ ...arena, "GET /api/daily": fail("Not today", 500) });
    render(<ArenaPage />);
    await flush();
    expect(body()).toContain("Not today");
  });

  it("starts or joins boss battles and duels", async () => {
    const server = backend({ ...arena, "POST /api/boss": boss(), "POST /api/duels": duel() });
    render(<ArenaPage />);
    await flush();
    await type(field("boss ID"), "ab-12!");
    expect(field("boss ID").value).toBe("ab12");
    await submit(field("boss ID"));
    expect(window.location.hash).toBe("#/arena/boss/ab12");
    await click("Face the Entropy Dragon");
    expect(window.location.hash).toBe("#/arena/boss/b1");
    await type(field("duel ID"), "zz9");
    await submit(field("duel ID"));
    expect(window.location.hash).toBe("#/arena/duel/zz9");
    expect(button("Start a duel").disabled).toBe(true);
    await type(field("Topic"), "Tides");
    await type(field(/Key points to cover/), "a\n\n b \n");
    await submit(button("Start a duel"));
    expect(server.last("POST", "duels").body).toEqual({ user_id: "u1", topic: "Tides", key_points: ["a", "b"] });
    expect(window.location.hash).toBe("#/arena/duel/d1");
    await type(field(/Key points to cover/), "1\n2\n3\n4\n5\n6");
    expect(button("Start a duel").disabled).toBe(true);
  });

  it("ranks learners and camps", async () => {
    const server = backend({ ...arena, "PATCH /api/users/u1": { id: "u1", leaderboard_opt_in: true } });
    render(<ArenaPage />);
    await flush();
    expect(body()).toContain("You: 50 XP · 2-day streak");
    expect(body()).toContain("Your badges: First");
    expect(document.querySelector(".board .mine")!.textContent).toBe("1Ana50 XP");
    await click(/Show me on the individual leaderboard/, "checkbox");
    expect(server.last("PATCH", "users").body).toEqual({ leaderboard_opt_in: true });
    expect(world.setUser).toHaveBeenCalled();
    server.routes["GET /api/leaderboard"] = [{ session_code: "C1", topic: "Heat", members: 4, xp_per_member: 12.6 }];
    await click("Groups");
    expect(body()).toContain("13 XP/member");
    expect(body()).toContain("Groups are ranked by XP per member");
    server.routes["GET /api/leaderboard"] = [];
    await type(field("Period"), "30");
    expect(server.calls.at(-1)!.path).toBe("/api/leaderboard?scope=group&days=30");
    expect(body()).toContain("No one's on the board yet");
    await click("Individual");
  });

  it("ignores a leaderboard that arrives for an old choice", async () => {
    let release!: (v: unknown) => void;
    const server = backend({ ...arena, "GET /api/users/u1": reply(500), "GET /api/leaderboard": () => new Promise((r) => (release = r)) });
    render(<ArenaPage />);
    await flush();
    const old = release;
    await click("Groups");
    await act(async () => old([{ user_id: "u9", name: "Stale", xp: 1 }]));
    await flush();
    expect(body()).not.toContain("Stale");
    expect(server.sent("GET", "leaderboard")).toHaveLength(2);
  });

  it("fights a boss to the end", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const turns = [
      { player: "Ana", damage: 20, hit: ["heat moves"], wrong: 1, hint: "hint", follow_up: "Why?" },
      { player: "Bo", damage: 0, hit: [], wrong: 0, hint: "Think again", follow_up: null },
      { player: "Cy", damage: 0, hit: [], wrong: 0, hint: null, follow_up: null },
    ];
    const server = backend({
      "GET /api/boss/b1": boss({ joined: false }), "POST /api/boss/b1/join": boss(),
      "POST /api/boss/b1/answer": boss({ turns, calibration, xp_awarded: [{ user_id: "u1", kind: "boss", points: 5 }, { user_id: "u2", kind: "boss", points: 9 }] }),
    });
    const write = vi.fn();
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: write } });
    render(<ArenaPage game="boss" id="b1" />);
    await flush();
    await click("Copy");
    expect(write).toHaveBeenCalledWith("b1");
    expect(screen.getByRole("meter").getAttribute("aria-valuenow")).toBe("60");
    await click("Join this battle");
    await rate();
    await type(screen.getByPlaceholderText("Explain it…"), " Heat moves ");
    await submit(screen.getByPlaceholderText("Explain it…"));
    expect(server.last("POST", "answer").body).toEqual({ user_id: "u1", text: "Heat moves", confidence: 70 });
    expect(body()).toContain("Landed: heat moves");
    expect(body()).toContain("1 idea(s) came out backwards.");
    expect(body()).toContain("Why?");
    expect(body()).toContain("Think again");
    expect(body()).toContain("+5 XP");
    expect(body()).toContain("Overconfident");
    await click("Answer without rating");
    await type(screen.getByPlaceholderText("Explain it…"), "Again");
    server.routes["POST /api/boss/b1/answer"] = boss();
    await submit(screen.getByPlaceholderText("Explain it…"));
    expect(body()).not.toContain("Overconfident");

    const before = server.sent("GET", "boss").length;
    server.routes["GET /api/boss/b1"] = reply(500);
    await tick(4000);
    server.routes["GET /api/boss/b1"] = boss({ won: true, hp: 0 });
    await tick(4000);
    expect(body()).toContain("Defeated. Well fought.");
    await tick(8000);
    expect(server.sent("GET", "boss")).toHaveLength(before + 2);
    delete (navigator as { clipboard?: unknown }).clipboard;
    await click("Copy");
    await click("Leave");
    expect(window.location.hash).toBe("#/arena");
  });

  it("runs a duel without showing results early", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const server = backend({
      "GET /api/duels/d1": duel(), "POST /api/duels/d1/submit": duel({ players: ["Ana"], you: { score: 1, improved: null, confidence: null, rows: [] } }),
    });
    render(<ArenaPage game="duel" id="d1" />);
    await flush();
    expect(body()).toContain("Nobody has answered yet.");
    await rate();
    await type(screen.getByPlaceholderText("Your explanation…"), " Moon ");
    await submit(screen.getByPlaceholderText("Your explanation…"));
    expect(server.last("POST", "submit").body).toEqual({ user_id: "u1", text: "Moon", confidence: 70 });
    expect(body()).toContain("Saved. Send your opponent the ID");
    expect(body()).toContain("Answered: Ana");
    const feedback = {
      summary: "Close.", strengths: [], to_work_on: [], ask_your_opponent_about: ["spring tides"], coach: "Slow down",
      clarity: { words: 10, average_sentence_words: 5, filler_words: 1 },
    };
    server.routes["GET /api/duels/d1"] = duel({
      done: true, players: ["Ana", "Bo"], feedback, xp_awarded: [{ kind: "duel", points: 3 }],
      you: { score: 0.5, improved: true, confidence: 80, rows: [{ status: "retained", point: "pull" }] },
    });
    const result = server.routes["GET /api/duels/d1"];
    server.routes["GET /api/duels/d1"] = reply(500);
    await tick(4000);
    expect(body()).toContain("Saved. Send your opponent the ID");
    server.routes["GET /api/duels/d1"] = result;
    await tick(4000);
    expect(body()).toContain("Close. Better than your last duel on this topic.");
    expect(body()).toContain("You rated your confidence 80% and scored 50%.");
    expect(body()).toContain("Ask your opponent about: spring tides");
    expect(body()).toContain("10 words, 5 per sentence, 1 filler words.");
    expect(body()).toContain("Slow down");
    await click("Leave");
    expect(window.location.hash).toBe("#/arena");
  });

  it.each([[undefined], [null]])("leaves out what a duel result does not have (%s)", async (confidence) => {
    backend({
      "GET /api/duels/d1": duel({
        done: true, you: { score: 0, improved: false, confidence, rows: [] },
        feedback: { summary: "S.", ask_your_opponent_about: [], coach: null, clarity: { words: 1, average_sentence_words: 1, filler_words: 0 } },
      }),
    });
    render(<ArenaPage game="duel" id="d1" />);
    await flush();
    expect(body()).not.toContain("You rated");
    expect(body()).not.toContain("Ask your opponent about");
    expect(body()).not.toContain("Better than");
  });

  it.each([["boss", "boss ID"], ["duel", "duel ID"]] as const)("reports a missing %s", async (game, label) => {
    backend({ "GET /api/boss/x": fail("No such battle", 404), "GET /api/duels/x": fail("No such duel", 404) });
    render(<ArenaPage game={game} id="x" />);
    await flush();
    expect(screen.getByRole("alert").textContent).toMatch(/No such/);
    expect(field(label)).toBeTruthy();
  });
});

const feedback = {
  clarity: 4, relevance: 3, reasoning: 2, technical_accuracy: 5, strengths: ["Clear"], improvements: ["Example"],
  targeted_exercise: "Try again", follow_up_question: "And?",
};
const interview = (over: object = {}) => ({
  id: "i1", mode: "technical", topic: "Heat", target_gap: null, pressure: false, status: "active", summary: null,
  turns: [{ index: 0, question: "What is heat?", answer: null, feedback: null }], ...over,
});

describe("interview", () => {
  it("asks rated technical questions with a timer", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const server = backend({
      "POST /api/interviews": interview(),
      "POST /api/interviews/i1/answer": { feedback, calibration, next_question: "Why does it flow?" },
      "PATCH /api/interviews/i1": () => interview({ pressure: true }),
      "POST /api/interviews/i1/end": interview({
        status: "complete", xp_awarded: [{ kind: "interview", points: 30 }],
        summary: { average_score: 3.45, questions_answered: 1, improvements: ["Examples"], note: "Practice only" },
      }),
    });
    render(<InterviewPage />);
    await type(field(/^Topic/), " Heat ");
    await click("Behavioural");
    await click("Technical");
    await click(/Pressure mode/, "checkbox");
    await type(field("Answer timer"), "hard");
    await submit(button(/start the interview/i));
    expect(server.calls[0].body).toEqual({ user_id: "u1", mode: "technical", topic: "Heat", pressure: true });
    expect(body()).toContain("Technical · Heat");
    await rate();
    expect(screen.getByRole("timer").textContent).toBe("40s left");
    await tick(45_000);
    expect(screen.getByRole("timer").textContent).toBe("5s over time. Finish your thought.");
    await type(screen.getByPlaceholderText("Your answer…"), "Energy");
    await submit(screen.getByPlaceholderText("Your answer…"));
    expect(server.last("POST", "answer").body).toMatchObject({ text: "Energy", confidence: "70" });
    expect(body()).toContain("Question 2");
    expect(body()).toContain("Why does it flow?");
    expect(body()).toContain("Clarity4/5");
    expect(body()).toContain("Interviewer cuts in");
    expect(body()).toContain("Overconfident");
    await rate();
    expect(screen.getByRole("timer").textContent).toBe("40s left");
    await click("Turn on pressure mode");
    expect(server.last("PATCH", "interviews").body).toEqual({ user_id: "u1", pressure: true });
    expect(body()).toContain("recordings stop at 40 seconds");
    await click("Turn off pressure mode");
    await click("Finish interview");
    expect(body()).toContain("3.5average / 5");
    expect(body()).toContain("Examples");
    expect(body()).toContain("+30 XP");
    await click("New interview");
    expect(button(/start the interview/i)).toBeTruthy();
  });

  it.each([[false, 120], [true, 60]])("asks behavioural questions without rating (pressure %s)", async (pressure, seconds) => {
    resetWorld({}, { speech_to_text: false });
    const server = backend({
      "POST /api/interviews": interview({ mode: "behavioural", pressure, turns: [] }),
      "POST /api/interviews/i1/answer": { feedback, calibration: null, next_question: "Next?" },
      "POST /api/interviews/i1/end": interview({ status: "complete" }),
    });
    render(<InterviewPage />);
    await submit(button(/start the interview/i));
    expect(server.calls[0].body.topic).toBeUndefined();
    expect(screen.queryByLabelText("Confidence from 0 to 100 percent")).toBeNull();
    expect(screen.queryByRole("timer")).toBeNull();
    expect(body().includes(`stop at ${seconds} seconds`)).toBe(pressure);
    await type(screen.getByPlaceholderText("Your answer…"), "Story");
    await submit(screen.getByPlaceholderText("Your answer…"));
    expect(server.last("POST", "answer").body.confidence).toBeUndefined();
    expect(body()).not.toContain("Interviewer cuts in");
    await click("Finish interview");
    expect(body()).toContain("Debrief");
    expect(screen.queryByText("answered")).toBeNull();
  });

  it("offers recording before the service check returns", async () => {
    world.health = undefined;
    installMicrophone({});
    backend({ "POST /api/interviews": interview({ mode: "behavioural" }) });
    render(<InterviewPage />);
    await submit(button(/start the interview/i));
    expect(body()).not.toContain("Speech-to-text isn't configured");
    expect(button(/Start recording/)).toBeTruthy();
    removeMicrophone();
  });

  it("shows an empty debrief and errors", async () => {
    resetWorld();
    world.health = undefined;
    const server = backend({ "POST /api/interviews": fail("Busy") });
    render(<InterviewPage />);
    await submit(button(/start the interview/i));
    expect(screen.getByRole("alert").textContent).toBe("Busy");
    server.routes["POST /api/interviews"] = interview({ mode: "viva" });
    server.routes["POST /api/interviews/i1/end"] = fail("Cannot end");
    await submit(button(/start the interview/i));
    await click("Finish interview");
    expect(screen.getByRole("alert").textContent).toBe("Cannot end");
    server.routes["POST /api/interviews/i1/end"] = interview({
      status: "complete", summary: { average_score: null, questions_answered: 0, improvements: [], note: "None yet" },
    });
    await click("Finish interview");
    expect(body()).toContain("–average / 50answered");
    expect(body()).not.toContain("Work on");
  });
});

describe("app shell", () => {
  const quiet = () => vi.stubGlobal("fetch", () => new Promise(() => {}));

  it("waits, reports errors and asks for sign-in", async () => {
    quiet();
    world.identity = { status: "loading" };
    const view = render(<App />);
    expect(body()).toContain("Loading");
    world.identity = { status: "error", error: "Bad token" };
    view.rerender(<App />);
    expect(body()).toContain("Bad token");
    await click("Sign out and try again");
    expect(world.logout).toHaveBeenCalled();
    world.identity = { status: "signed-out" };
    view.rerender(<App />);
    expect(body()).toContain("Join");
    world.identity = { status: "ready", user: null };
    view.rerender(<App />);
    expect(body()).toContain("Join");
  });

  it("starts each new page at the top", async () => {
    quiet();
    const top = vi.spyOn(window, "scrollTo");
    const move = async (hash: string) => {
      await act(async () => {
        window.location.hash = hash;
        window.dispatchEvent(new HashChangeEvent("hashchange"));
      });
      await flush();
    };
    world.identity = { status: "signed-out" };
    const view = render(<App />);
    expect(top).not.toHaveBeenCalled();
    resetWorld();
    view.rerender(<App />);
    await flush();
    expect(top.mock.calls).toEqual([[0, 0]]);
    await move("#/coach");
    expect(top).toHaveBeenCalledTimes(2);
    // Choosing another assistant stays on the same page, so it does not jump.
    await move("#/coach/tutor");
    expect(top).toHaveBeenCalledTimes(2);
    await move("#/arena");
    expect(top).toHaveBeenCalledTimes(3);
    top.mockRestore();
  });

  it.each([
    ["", "Home", "Set up a new chain"], ["#/s/AB123", "Home", "Loading session"], ["#/arena", "Arena", "Case file"],
    ["#/arena/duel/d1", "Arena", "Explanation duel"], ["#/tutor", "Tutor", "Pick something to work out"],
    ["#/tutor/p1", "Tutor", "Work it out"], ["#/confidence", "Confidence", "Do you know what you know?"],
    ["#/interview", "Interview", "Pack for the trip"], ["#/quiz", "Quiz", "Pick a topic"], ["#/socratic", "Lessons", "Pick a conversation"],
    ["#/class", "Class", "Your practice"], ["#/org", "Class", "Organisation"], ["#/coach", "Assistants", "Session host"],
  ])("opens %s", async (hash, tab, shown) => {
    quiet();
    window.location.hash = hash;
    render(<App />);
    await flush();
    expect(screen.getByRole("link", { current: "page" }).textContent).toBe(tab);
    expect(document.querySelector("main")!.textContent).toContain(shown);
    expect(screen.queryByRole("link", { name: "Practice insights" })).toBeNull();
  });

  it("gives educators their insights and shows who is signed in", async () => {
    quiet();
    resetWorld({ role: "educator" });
    window.location.hash = "#/insights";
    const view = render(<App />);
    await flush();
    expect(screen.getByRole("link", { current: "page" }).textContent).toBe("Practice insights");
    expect(document.querySelector(".who")!.textContent).toBe("Ana ReiddevSign out");
    await click("Sign out");
    expect(world.logout).toHaveBeenCalled();
    world.identity = { provider: "auth0" };
    view.rerender(<App />);
    expect(document.querySelector(".who")!.textContent).toBe("Ana ReidSign out");
  });
});
