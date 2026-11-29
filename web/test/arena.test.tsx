import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { gameId, inviteLink } from "../src/components/Games";
import { ArenaPage } from "../src/pages/ArenaPage";
import { backend, click, fail, flush, reply, resetWorld, submit, tick, type, world } from "./helpers";

vi.mock("../src/auth", async () => (await import("./helpers")).authModule);
beforeEach(() => resetWorld());
afterEach(() => {
  vi.useRealTimers();
  delete (navigator as { clipboard?: unknown }).clipboard;
});

const body = () => document.body.textContent!;
const card = (title: string) => within(screen.getByRole("heading", { name: title }).closest("section")!);
const text = (title: string) => screen.getByRole("heading", { name: title }).closest("section")!.textContent!;
const press = async (el: HTMLElement) => {
  await act(async () => el.click());
};
const rate = async (inside = card("Misconception Detective"), value = "70") => {
  await type(inside.getByLabelText("Confidence from 0 to 100 percent"), value);
  await press(inside.getByRole("button", { name: "Lock it in" }));
};

const calibration = { confidence: 70, accuracy: 20, gap: 50, calibration: "overconfident", revise: true };
const catalog = {
  bosses: [
    { id: "entropy", name: "Entropy Dragon", topic: "Thermodynamics", question: "Why above one?", ideas: 3 },
    { id: "ohm", name: "Ohm Wraith", topic: "Circuits", question: "Where does it go?", ideas: 3 },
  ],
  duel_topics: [{ id: "heat-pump", topic: "Heat pumps", ideas: 3 }, { id: "series", topic: "Series circuits", ideas: 2 }],
  case_topics: ["Series circuits", "Free fall"],
  rules: { boss_hearts: 5, boss_players: 6, xp: { detective_solved: 25 }, daily_cap: {} },
};
const summary = (over: object = {}) => ({
  xp: 250, level: 2, into_level: 50, level_size: 200, streak_days: 3, badges: [{ id: "daily", label: "Daily challenge" }],
  leaderboard_opt_in: true, weekly_rank: 2, weekly_ranked: 5, daily: { day: "2026-11-29", solved: true },
  cases_solved: 4, open_case: null,
  games: [{ kind: "boss", id: "b1", title: "Ohm Wraith", status: "active" },
    { kind: "duel", id: "d1", title: "Tides", status: "your turn" }],
  ...over,
});
const today = { id: "day1", topic: "Heat", day: "2026-11-29", statement: "Heat is cold", task: "Fix it", solved: false };
const hub = {
  "GET /api/arena/catalog": catalog,
  "GET /api/arena/summary": summary(),
  "GET /api/challenges/detective/open": { case: null },
  "GET /api/daily": today,
  "GET /api/leaderboard": [{ user_id: "u1", name: "Ana", xp: 50 }, { user_id: "u2", name: "Bo", xp: 20 }],
};
const kase = (over: object = {}) => ({
  id: "c1", topic: "Circuits", statement: "Current is used up", prompt: "Why?", source: "bank", xp_available: true, ...over,
});
const verdict = (over: object = {}) => ({
  found_error: false, explained_correctly: false, solved: false, feedback: "Look again", error_explanation: "E",
  correct_fact: "F", calibration: null, xp_awarded: [], ...over,
});

const open = async (routes: Record<string, unknown> = {}) => {
  const server = backend({ ...hub, ...routes });
  const view = render(<ArenaPage />);
  await flush();
  return { server, view };
};

describe("your progress", () => {
  it("shows level, streak, rank, badges and games to go back to", async () => {
    await open();
    const progress = text("Your progress");
    for (const part of ["Level 2", "150 XP to level 3", "Total XP250", "Day streak3", "Cases solved4", "#2",
      "of 5 on the board", "Today's challenge: solved.", "Daily challenge"]) expect(progress).toContain(part);
    expect(screen.getByRole("meter", { name: "Progress to the next level" }).getAttribute("aria-valuenow")).toBe("50");
    const link = screen.getByRole("link", { name: "Duel: Tides" });
    expect(link.getAttribute("href")).toBe("#/arena/duel/d1");
    expect(link.parentElement!.textContent).toContain("Your turn");
    expect(screen.getByRole("link", { name: "Boss: Ohm Wraith" }).parentElement!.textContent).toContain("In progress");
  });

  it.each([[true, "Earn XP to appear"], [false, "Join the board below to be ranked"]])(
    "explains a missing rank (opted in: %s)", async (opted, hint) => {
      await open({ "GET /api/arena/summary": summary({
        weekly_rank: null, leaderboard_opt_in: opted, badges: [], games: [], daily: { day: "d", solved: false } }) });
      const progress = text("Your progress");
      expect(progress).toContain(hint);
      expect(progress).toContain("No badges yet");
      expect(progress).toContain("Today's challenge is waiting for you.");
      expect(progress).not.toContain("Your games");
    });

  it("reports when it cannot load", async () => {
    await open({ "GET /api/arena/summary": fail("Summary down", 500), "GET /api/arena/catalog": fail("No catalog", 500) });
    expect(text("Your progress")).toContain("Summary down");
    expect(body()).toContain("No catalog");
    expect(body()).toContain("Waking the bosses");
  });

  it("keeps the last totals if a refresh fails, and reads them again after a game", async () => {
    const { server } = await open({ "POST /api/challenges/detective": kase() });
    server.routes["GET /api/arena/summary"] = fail("Blip", 500);
    await click("Open a case");
    expect(text("Your progress")).toContain("Total XP250");
    expect(text("Your progress")).toContain("Blip");
    server.routes["GET /api/arena/summary"] = summary({ xp: 270 });
    server.routes["POST /api/challenges/c1/skip"] = { error_explanation: "E", correct_fact: "F" };
    await click("Give up and show the answer");
    expect(text("Your progress")).toContain("Total XP270");
    expect(text("Your progress")).not.toContain("Blip");
  });

  it("ignores replies that arrive after leaving the page", async () => {
    const waiting: ((v: unknown) => void)[] = [];
    const later = () => new Promise((resolve) => waiting.push(resolve));
    const { view } = await open({
      "GET /api/arena/summary": later, "GET /api/leaderboard": later, "GET /api/challenges/detective/open": later,
    });
    view.unmount();
    await act(async () => waiting.forEach((release) => release(reply(500))));
    cleanup();
    const second = await open({
      "GET /api/arena/summary": later, "GET /api/leaderboard": later, "GET /api/challenges/detective/open": later,
    });
    const rest = waiting.splice(3);
    second.view.unmount();
    await act(async () => rest.forEach((release) => release({ case: null })));
    expect(body()).toBe("");
  });
});

describe("misconception detective", () => {
  const answerBox = () => card("Misconception Detective").getByLabelText("Your explanation");
  const give = async (words = " It is conserved ") => {
    await rate();
    await type(answerBox(), words);
    await submit(answerBox());
  };

  it("takes a case from start to verdict and moves on to the next", async () => {
    let n = 0;
    const { server } = await open({
      "POST /api/challenges/detective": () => kase({ id: `c${++n}`, xp_available: n === 1 }),
      "POST /api/challenges/c1/answer": verdict({
        found_error: true, explained_correctly: true, solved: true, feedback: "Great", calibration,
        xp_awarded: [{ kind: "detective_solved", points: 20 }] }),
      "POST /api/challenges/c2/answer": verdict(),
    });
    await click("Open a case");
    expect(server.last("POST", "detective").body).toEqual({ user_id: "u1", source: "auto" });
    expect(text("Misconception Detective")).toContain("Built-in case · +25 XP if you solve it");
    await rate();
    expect(answerBox()).toHaveProperty("maxLength", 4000);
    await type(answerBox(), "  no ");
    const send = card("Misconception Detective").getByRole("button", { name: "Submit my explanation" });
    expect(send).toHaveProperty("disabled", true);
    await type(answerBox(), " It is conserved ");
    await submit(answerBox());
    expect(server.last("POST", "answer").body).toEqual({ user_id: "u1", answer: "It is conserved", confidence: 70 });
    const done = text("Misconception Detective");
    for (const part of ["Case solved.", "Great", "The error: E", "What's true: F", "+20 XP", "Overconfident"])
      expect(done).toContain(part);
    expect(screen.queryByRole("button", { name: "Give up and show the answer" })).toBeNull();

    await click("Next case");
    expect(text("Misconception Detective")).toContain("practice only, no XP");
    expect(text("Misconception Detective")).not.toContain("Case solved.");
    await give();
    expect(text("Misconception Detective")).toContain("Not quite.");
    await click("Choose another kind of case");
    expect(screen.getByRole("button", { name: "Open a case" })).toBeTruthy();
  });

  it.each([
    [{ found_error: true }, "You found it. Now explain what really happens."],
    [{ explained_correctly: true }, "Right idea. Now say what is wrong with the statement."],
  ])("says what is still missing (%o)", async (partial, headline) => {
    await open({ "POST /api/challenges/detective": kase(), "POST /api/challenges/c1/answer": verdict(partial) });
    await click("Open a case");
    await give();
    expect(text("Misconception Detective")).toContain(headline);
  });

  it("asks for the kind of case chosen", async () => {
    const { server } = await open({ "POST /api/challenges/detective": kase({ source: "own", xp_available: false }) });
    const mode = () => screen.getByLabelText("Where should the case come from?");
    const asked = async () => {
      await click("Open a case");
      const sent = server.last("POST", "detective").body;
      await click("Choose another kind of case");
      return sent;
    };
    await type(mode(), "gaps");
    expect(await asked()).toEqual({ user_id: "u1", source: "gaps" });
    await type(mode(), "bank");
    expect(await asked()).toEqual({ user_id: "u1", source: "bank" });
    await type(screen.getByLabelText("Case topic"), "Free fall");
    expect(await asked()).toEqual({ user_id: "u1", topic: "Free fall" });
    await type(mode(), "own");
    expect(screen.getByRole("button", { name: "Open a case" })).toHaveProperty("disabled", true);
    expect(screen.getByLabelText("Correct fact")).toHaveProperty("maxLength", 1000);
    await type(screen.getByLabelText("Correct fact"), " Conserved ");
    expect(await asked()).toEqual({ user_id: "u1", fact: "Conserved" });
    await type(screen.getByLabelText("Topic (optional)"), " Circuits ");
    await click("Open a case");
    expect(server.last("POST", "detective").body).toEqual({ user_id: "u1", topic: "Circuits", fact: "Conserved" });
    expect(text("Misconception Detective")).toContain("Your own fact · practice only, no XP");
  });

  it("copes without the catalog", async () => {
    await open({ "GET /api/arena/catalog": fail("No catalog", 500), "POST /api/challenges/detective": kase({ source: "gaps" }) });
    await type(screen.getByLabelText("Where should the case come from?"), "bank");
    expect(within(screen.getByLabelText("Case topic")).getAllByRole("option")).toHaveLength(1);
    await click("Open a case");
    expect(text("Misconception Detective")).toContain("From your gaps · +20 XP if you solve it");
  });

  it("picks up an unanswered case and can give up on it", async () => {
    const { server } = await open({
      "GET /api/challenges/detective/open": { case: kase() },
      "POST /api/challenges/c1/skip": { error_explanation: "Because", correct_fact: "It is conserved" },
    });
    expect(text("Misconception Detective")).toContain("Current is used up");
    await click("Give up and show the answer");
    expect(server.last("POST", "skip").body).toEqual({ user_id: "u1" });
    for (const part of ["Here is the answer.", "The error: Because", "It is conserved"])
      expect(text("Misconception Detective")).toContain(part);
    expect(screen.getByRole("button", { name: "Next case" })).toBeTruthy();
  });

  it("does not replace a case already on screen with an older one", async () => {
    let release!: (v: unknown) => void;
    await open({
      "GET /api/challenges/detective/open": () => new Promise((r) => (release = r)),
      "POST /api/challenges/detective": kase({ statement: "Newer statement" }),
    });
    await click("Open a case");
    await act(async () => release({ case: kase({ id: "old", statement: "Older statement" }) }));
    await flush();
    expect(body()).toContain("Newer statement");
    expect(body()).not.toContain("Older statement");
  });

  it("shows what went wrong", async () => {
    const { server } = await open({
      "GET /api/challenges/detective/open": reply(500), "POST /api/challenges/detective": fail("There are no gaps to practise yet"),
    });
    await click("Open a case");
    expect(text("Misconception Detective")).toContain("no gaps");
    server.routes["POST /api/challenges/detective"] = kase();
    server.routes["POST /api/challenges/c1/answer"] = fail("Already answered", 409);
    await click("Open a case");
    await give();
    expect(text("Misconception Detective")).toContain("Already answered");
    await click("Choose another kind of case");
    expect(text("Misconception Detective")).not.toContain("Already answered");
  });
});

describe("daily challenge", () => {
  const box = () => card("Today's challenge").getByLabelText("Your correction");

  it("keeps the first calibration and marks the day solved", async () => {
    let tries = 0;
    const { server } = await open({
      "POST /api/daily/answer": () => (++tries === 1
        ? { correct: false, solved: false, rows: [{ status: "omitted", point: "Idea 1" }], calibration, xp_awarded: [] }
        : { correct: true, solved: true, rows: [], calibration: null, xp_awarded: [{ kind: "daily_challenge", points: 20 }] }),
    });
    expect(server.sent("GET", "daily")[0].path).toBe("/api/daily?user_id=u1");
    expect(text("Today's challenge")).toContain("Heat is cold");
    expect(text("Today's challenge")).not.toContain("Solved today");
    await rate(card("Today's challenge"), "90");
    expect(box()).toHaveProperty("maxLength", 4000);
    await type(box(), " Heat moves ");
    await submit(box());
    expect(server.last("POST", "daily").body).toEqual(
      { user_id: "u1", text: "Heat moves", confidence: 90, day: "2026-11-29" });
    expect(text("Today's challenge")).toContain("Not all of it yet");
    await submit(box());
    expect(server.last("POST", "daily").body.confidence).toBeNull();
    for (const part of ["Solved.", "Solved today", "+20 XP", "Overconfident"])
      expect(text("Today's challenge")).toContain(part);
  });

  it("swaps in the new statement after midnight", async () => {
    const { server } = await open({ "POST /api/daily/answer": fail("A new daily challenge has started", 409) });
    await rate(card("Today's challenge"));
    await type(box(), "Heat moves");
    server.routes["GET /api/daily"] = { ...today, id: "day2", day: "2026-11-30", statement: "Light is slow" };
    await submit(box());
    await flush();
    expect(text("Today's challenge")).toContain("Light is slow");
    expect(text("Today's challenge")).toContain("A new daily challenge has started");
    expect(card("Today's challenge").queryByLabelText("Your correction")).toBeNull(); // confidence is asked afresh
  });

  it("keeps the same statement after other errors", async () => {
    const { server } = await open({ "POST /api/daily/answer": fail("Server busy", 500) });
    await rate(card("Today's challenge"));
    await type(box(), "Heat moves");
    await submit(box());
    expect(text("Today's challenge")).toContain("Server busy");
    expect(server.sent("GET", "daily")).toHaveLength(1);
  });

  it("shows a solved day and a day that cannot load", async () => {
    await open({ "GET /api/daily": { ...today, solved: true } });
    expect(text("Today's challenge")).toContain("Solved today");
    cleanup();
    await open({ "GET /api/daily": fail("Not today", 500) });
    expect(text("Today's challenge")).toContain("Not today");
  });
});

describe("starting and joining games", () => {
  it("reads IDs from whatever is pasted", () => {
    expect(gameId("  AB12 ")).toBe("ab12");
    expect(gameId(inviteLink("boss", "9f3c"))).toBe("9f3c");
    expect(gameId("join me: http://app.test/#/arena/duel/9f3c/ ")).toBe("9f3c");
    expect(gameId("   ")).toBe("");
    expect(inviteLink("duel", "x1")).toBe("http://app.test/#/arena/duel/x1");
  });

  it("starts the chosen boss, off-grid if asked", async () => {
    const { server } = await open({ "POST /api/boss": { id: "b9" } });
    expect(text("Boss battle")).toContain("Up to 6 people");
    await press(card("Boss battle").getByLabelText(/Off-grid/));
    await click("Fight the Ohm Wraith");
    expect(server.last("POST", "boss").body).toEqual({ user_id: "u1", boss: "ohm", offline: true });
    expect(window.location.hash).toBe("#/arena/boss/b9");
  });

  it("starts a duel on a ready-made topic or your own", async () => {
    const { server } = await open({ "POST /api/duels": { id: "d9" } });
    const duel = card("Explanation duel");
    await submit(duel.getByRole("button", { name: "Start a duel" }));
    expect(server.last("POST", "duels").body).toEqual({ user_id: "u1", preset: "heat-pump", offline: false });
    expect(window.location.hash).toBe("#/arena/duel/d9");
    await type(duel.getByLabelText("Duel topic"), "series");
    await press(duel.getByLabelText(/Off-grid/));
    await submit(duel.getByRole("button", { name: "Start a duel" }));
    expect(server.last("POST", "duels").body).toEqual({ user_id: "u1", preset: "series", offline: true });

    await press(duel.getByRole("button", { name: "Write your own" }));
    const start = () => duel.getByRole("button", { name: "Start a duel" }) as HTMLButtonElement;
    expect(start().disabled).toBe(true);
    await type(duel.getByLabelText("Topic"), " Tides ");
    await type(duel.getByLabelText(/Key points to cover/), "1\n2\n3\n4\n5\n6");
    expect(start().disabled).toBe(true);
    await type(duel.getByLabelText(/Key points to cover/), "a\n\n b \n");
    await submit(start());
    expect(server.last("POST", "duels").body).toEqual(
      { user_id: "u1", topic: "Tides", key_points: ["a", "b"], offline: true });
    await press(duel.getByRole("button", { name: "Ready-made topic" }));
    expect(duel.getByLabelText("Duel topic")).toBeTruthy();
  });

  it("waits for topics before offering a ready-made duel", async () => {
    await open({ "GET /api/arena/catalog": () => new Promise(() => {}) });
    expect(text("Explanation duel")).toContain("Fetching topics");
    expect(card("Explanation duel").getByRole("button", { name: "Start a duel" })).toHaveProperty("disabled", true);
    expect(text("Boss battle")).toContain("Up to 6 people");
  });

  it("joins a friend's game from an ID or link", async () => {
    await open();
    const boss = card("Boss battle");
    const field = boss.getByLabelText("boss ID");
    await submit(field);
    expect(window.location.hash).toBe("");
    await type(field, "http://app.test/#/arena/boss/AB12");
    await submit(field);
    expect(window.location.hash).toBe("#/arena/boss/ab12");
    await type(card("Explanation duel").getByLabelText("duel ID"), "zz9");
    await submit(card("Explanation duel").getByLabelText("duel ID"));
    expect(window.location.hash).toBe("#/arena/duel/zz9");
  });

  it("shows why a game could not start", async () => {
    await open({ "POST /api/boss": fail("Unknown boss", 422), "POST /api/duels": fail("Unknown topic", 422) });
    await click("Fight the Entropy Dragon");
    expect(text("Boss battle")).toContain("Unknown boss");
    await submit(screen.getByRole("button", { name: "Start a duel" }));
    expect(text("Explanation duel")).toContain("Unknown topic");
  });
});

describe("leaderboards", () => {
  it("ranks learners and groups", async () => {
    const { server } = await open({ "PATCH /api/users/u1": { id: "u1", leaderboard_opt_in: true } });
    expect(document.querySelector(".board .mine")!.textContent).toBe("1Ana50 XP");
    const reads = server.sent("GET", "summary").length;
    await click(/Show me on the individual leaderboard/, "checkbox");
    expect(server.last("PATCH", "users").body).toEqual({ leaderboard_opt_in: true });
    expect(world.setUser).toHaveBeenCalled();
    expect(server.sent("GET", "summary").length).toBeGreaterThan(reads);
    server.routes["GET /api/leaderboard"] = [{ session_code: "C1", topic: "Heat", members: 4, xp_per_member: 12.6 }];
    await click("Groups");
    expect(body()).toContain("13 XP/member");
    expect(body()).toContain("Groups are ranked by XP per member");
    server.routes["GET /api/leaderboard"] = [];
    await type(screen.getByLabelText("Period"), "30");
    expect(server.sent("GET", "leaderboard").at(-1)!.path).toBe("/api/leaderboard?scope=group&days=30");
    expect(body()).toContain("No one's on the board yet");
    await click("Individual");
  });

  it("never shows rows from an old choice", async () => {
    const waiting: ((v: unknown) => void)[] = [];
    await open({ "GET /api/leaderboard": () => new Promise((r) => waiting.push(r)) });
    await click("Groups");
    await act(async () => waiting[0]([{ user_id: "u9", name: "Stale", xp: 1 }]));
    await flush();
    expect(body()).not.toContain("Stale");
    expect(text("Leaderboards")).toContain("Loading");
  });

  it("reports errors", async () => {
    await open({ "GET /api/leaderboard": fail("Board down", 500), "PATCH /api/users/u1": fail("Cannot change", 500) });
    expect(text("Leaderboards")).toContain("Board down");
    expect(text("Leaderboards")).not.toContain("Loading");
    cleanup();
    await open({ "PATCH /api/users/u1": fail("Cannot change", 500) });
    await click(/Show me on the individual leaderboard/, "checkbox");
    expect(text("Leaderboards")).toContain("Cannot change");
  });
});

const boss = (over: object = {}) => ({
  id: "b1", boss: "Entropy Dragon", topic: "Thermodynamics", question: "Explain heat", hp: 60, max_hp: 100, hearts: 4,
  max_hearts: 5, status: "active", won: false, ideas: 3, players: ["Ana"], joined: true, contributors: [], coop: false,
  remaining: 2, revealed: [], earned: [], turns: [], ...over,
});

describe("a boss battle", () => {
  const move = () => screen.getByLabelText("Your explanation");
  const strike = async (words: string) => {
    await rate(card("Boss battle"));
    await type(move(), words);
    await submit(move());
  };
  const fight = async (routes: Record<string, unknown>) => {
    const server = backend(routes);
    render(<ArenaPage game="boss" id="b1" />);
    await flush();
    return server;
  };

  it("is joined, fought and won", async () => {
    const turns = [
      { player: "Ana", damage: 20, hit: ["heat moves"], wrong: 1, hint: "hint", follow_up: "Why?" },
      { player: "Bo", damage: 0, hit: [], wrong: 0, hint: "Think again", follow_up: null },
      { player: "Cy", damage: 0, hit: [], wrong: 0, hint: null, follow_up: null },
    ];
    const server = await fight({
      "GET /api/boss/b1": boss({ joined: false }), "POST /api/boss/b1/join": boss(),
      "POST /api/boss/b1/answer": boss({ turns, calibration }),
    });
    expect(screen.getByRole("meter").getAttribute("aria-valuenow")).toBe("60");
    expect(screen.getByRole("img", { name: "4 of 5 hearts left" }).textContent).toBe("♥♥♥♥♡");
    await click("Join this battle");
    await rate(card("Boss battle"));
    expect(move()).toHaveProperty("maxLength", 4000);
    await type(move(), " Heat moves ");
    await submit(move());
    expect(server.last("POST", "answer").body).toEqual({ user_id: "u1", text: "Heat moves", confidence: 70 });
    for (const part of ["Landed: heat moves", "1 idea(s) came out backwards.", "Why?", "Think again", "Overconfident"])
      expect(body()).toContain(part);
    server.routes["POST /api/boss/b1/answer"] = boss({
      status: "won", won: true, hp: 0, contributors: ["Ana", "Bo"], earned: [{ kind: "group_challenge", points: 100 }] });
    await strike("The rest of it");
    expect(body()).toContain("Defeated. Well fought, Ana, Bo.");
    expect(body()).toContain("+100 XP");
    expect(body()).not.toContain("Overconfident");
    expect(screen.queryByLabelText("Your explanation")).toBeNull();
    await click("Back to the Arena");
    expect(window.location.hash).toBe("#/arena");
  });

  it("shows what was left standing when the boss wins", async () => {
    await fight({ "GET /api/boss/b1": boss({ status: "lost", hearts: 0, revealed: ["Heat moves", "COP"] }) });
    expect(body()).toContain("The boss won this time.");
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Heat moves", "COP"]);
    expect(screen.queryByLabelText("Your explanation")).toBeNull();
  });

  it("copies an invite link and says so", async () => {
    await fight({ "GET /api/boss/b1": boss({ status: "won", won: true }) });
    expect(body()).toContain("Defeated. Well fought.");
    const write = vi.fn(async () => {});
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: write } });
    await click("Copy invite link");
    expect(write).toHaveBeenCalledWith("http://app.test/#/arena/boss/b1");
    expect(body()).toContain("Link copied");
    delete (navigator as { clipboard?: unknown }).clipboard;
    await click("Copy invite link");
    expect(body()).toContain("Couldn't copy");
  });

  it("follows other players, and stops once it is over", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const server = await fight({ "GET /api/boss/b1": boss() });
    server.routes["GET /api/boss/b1"] = reply(500);
    await tick(4000);
    expect(body()).toContain("Ana");
    server.routes["GET /api/boss/b1"] = boss({ status: "won", won: true, hp: 0 });
    await tick(4000);
    expect(body()).toContain("Defeated.");
    const reads = server.sent("GET", "boss").length;
    await tick(12000);
    expect(server.sent("GET", "boss")).toHaveLength(reads);
  });

  it("never lets a slow refresh undo a newer move", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const server = await fight({ "GET /api/boss/b1": boss(), "POST /api/boss/b1/answer": boss({ hp: 20 }) });
    let release!: (v: unknown) => void;
    server.routes["GET /api/boss/b1"] = () => new Promise((r) => (release = r));
    await tick(4000);
    await strike("Heat moves");
    expect(screen.getByRole("meter").getAttribute("aria-valuenow")).toBe("20");
    await act(async () => release(boss({ hp: 100 })));
    await tick();
    expect(screen.getByRole("meter").getAttribute("aria-valuenow")).toBe("20");
  });

  it("keeps your words after a refused move and checks the battle again", async () => {
    const server = await fight({
      "GET /api/boss/b1": boss(), "POST /api/boss/b1/answer": fail("That explanation has already been tried", 409),
    });
    await strike("Heat moves");
    expect(body()).toContain("already been tried");
    expect((move() as HTMLTextAreaElement).value).toBe("Heat moves");
    expect(server.sent("GET", "boss")).toHaveLength(2);
  });

  it("says it is looking before offering anything else, then reports a missing battle", async () => {
    let release!: (v: unknown) => void;
    backend({ "GET /api/boss/b1": () => new Promise((r) => (release = r)) });
    render(<ArenaPage game="boss" id="b1" />);
    await flush();
    expect(body()).toContain("Finding that boss");
    expect(screen.queryByRole("button", { name: /Fight/ })).toBeNull();
    await act(async () => release(fail("No such boss", 404)));
    await flush();
    expect(screen.getByRole("alert").textContent).toContain("No such boss");
    expect(screen.getByLabelText("boss ID")).toBeTruthy();
    await click("Back to the Arena");
  });
});

const duel = (over: object = {}) => ({
  id: "d1", topic: "Tides", done: false, players: [], ideas: 3, full: false, checklist_by: null, earned: [], ...over,
});
const feedback = {
  summary: "You covered 1 of 2 key points.", strengths: [], to_work_on: [], ask_your_opponent_about: ["spring tides"],
  together: { covered: 2, total: 2 }, coach: "Slow down",
  clarity: { words: 10, average_sentence_words: 5, filler_words: 1 },
};

describe("an explanation duel", () => {
  const box = () => screen.getByLabelText("Your explanation");
  const show = async (routes: Record<string, unknown>) => {
    const server = backend(routes);
    render(<ArenaPage game="duel" id="d1" />);
    await flush();
    return server;
  };

  it("keeps results hidden until both have answered", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const mine = { score: 1, improved: null, confidence: 70, calibration: null, rows: [] };
    const server = await show({
      "GET /api/duels/d1": duel({ checklist_by: "Bo" }),
      "POST /api/duels/d1/submit": duel({ players: ["Ana"], checklist_by: "Bo", you: mine }),
    });
    expect(body()).toContain("3 key points to cover. Nobody has answered yet.");
    expect(body()).toContain("Checklist written by Bo");
    await rate(card("Explanation duel"));
    expect(box()).toHaveProperty("maxLength", 4000);
    await type(box(), " Moon ");
    await submit(box());
    expect(server.last("POST", "submit").body).toEqual({ user_id: "u1", text: "Moon", confidence: 70 });
    expect(body()).toContain("Saved. Send your opponent the invite link");
    expect(body()).toContain("Answered: Ana");
    server.routes["GET /api/duels/d1"] = duel({
      done: true, full: true, players: ["Ana", "Bo"], feedback, earned: [{ kind: "duel_completed", points: 20 }],
      you: { score: 0.5, improved: true, confidence: 70, calibration, rows: [{ status: "retained", point: "pull" }] },
    });
    await tick(4000);
    for (const part of ["You covered 1 of 2 key points. Better than your last duel on this topic.",
      "Between you, 2 of 2 key points were covered.", "Ask your opponent about: spring tides",
      "10 words, 5 per sentence, 1 filler words.", "Slow down", "Overconfident", "+20 XP"]) expect(body()).toContain(part);
    expect(body()).not.toContain("Saved. Send");
    const reads = server.sent("GET", "duels").length;
    await tick(12000);
    expect(server.sent("GET", "duels")).toHaveLength(reads);
  });

  it("leaves out what a result does not have", async () => {
    await show({ "GET /api/duels/d1": duel({
      done: true, full: true, you: { score: 0, improved: false, confidence: null, calibration: null, rows: [] },
      feedback: { ...feedback, ask_your_opponent_about: [], coach: null },
    }) });
    expect(body()).not.toContain("Overconfident");
    expect(body()).not.toContain("Ask your opponent about");
    expect(body()).not.toContain("Better than");
    expect(body()).not.toContain("Slow down");
  });

  it("tells a third person the places are taken", async () => {
    await show({ "GET /api/duels/d1": duel({ done: true, full: true, players: ["Ana", "Bo"] }) });
    expect(body()).toContain("already has its two explanations");
    expect(screen.queryByLabelText("Your explanation")).toBeNull();
  });

  it("checks again when a submission is refused", async () => {
    const server = await show({
      "GET /api/duels/d1": duel(), "POST /api/duels/d1/submit": fail("A duel has two players", 409),
    });
    await rate(card("Explanation duel"));
    await type(box(), "Moon");
    await submit(box());
    expect(body()).toContain("A duel has two players");
    expect(server.sent("GET", "duels")).toHaveLength(2);
    await click("Back to the Arena");
    expect(window.location.hash).toBe("#/arena");
  });

  it("reports a missing duel", async () => {
    await show({ "GET /api/duels/d1": fail("No such duel", 404) });
    expect(screen.getByRole("alert").textContent).toContain("No such duel");
    expect(screen.getByLabelText("duel ID")).toBeTruthy();
  });
});
