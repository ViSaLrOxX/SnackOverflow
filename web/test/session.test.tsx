import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SessionPage } from "../src/pages/SessionPage";
import type { ChainSession } from "../src/types";
import { voice } from "./elevenlabs";
import { FakeSocket, installMicrophone, removeMicrophone, installSpeech } from "./fakes";
import {
  backend, cell, change, click, dna, fail, flush, reply, resetWorld, room, submit, turn, type, world,
} from "./helpers";

vi.mock("../src/auth", async () => (await import("./helpers")).authModule);
vi.mock("@elevenlabs/react", async () => (await import("./elevenlabs")).elevenlabsModule);
vi.mock("../src/hooks/useHealth", async (original) => {
  const { world } = await import("./helpers");
  return { ...(await original<object>()), useHealth: () => world.health };
});
vi.mock("../src/mastra", async (original) => ({ ...(await original<object>()), loadThread: vi.fn(async () => []) }));

beforeEach(() => {
  resetWorld();
  voice.reset();
  FakeSocket.all = [];
  vi.stubGlobal("WebSocket", FakeSocket);
});

const body = () => document.body.textContent!;
const button = (name: string | RegExp) => screen.getByRole("button", { name }) as HTMLButtonElement;
const field = (name: string | RegExp) => screen.getByLabelText(name) as HTMLInputElement;

async function open(session: ChainSession, routes: Record<string, unknown> = {}) {
  let current = session;
  const server = backend({
    "GET /api/sessions/AB123": () => current,
    "GET /api/sessions/AB123/consent": { given: false, names: [], providers: [] },
    "GET /api/sessions/AB123/data-log": [],
    "GET /api/sessions/AB123/dna": dna(),
    ...routes,
  });
  const view = render(<SessionPage code="AB123" />);
  await flush();
  await flush();
  const update = async (next: ChainSession) => {
    current = next;
    await act(async () => FakeSocket.all[0].say({ event: "session_updated" }));
    await flush();
  };
  return { server, view, update };
}

describe("opening a room", () => {
  it("shows the trail, copies the code and remembers the room", async () => {
    const write = vi.fn();
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: write } });
    const session = room({
      is_owner: false, max_turns: 3, turns: [turn(0, { user_id: "u1" }), turn(1, { is_ai: true })], visibility: "public",
    });
    await open(session, { "GET /api/sessions/AB123/handoff": {} });
    expect(body()).toContain("Group session · Open session");
    expect([...document.querySelectorAll(".link-node")].map((n) => n.textContent)).toEqual(["Lecturer", "1You", "AIAI", "3Open", "Final"]);
    await click("Copy");
    expect(write).toHaveBeenCalledWith("AB123");
    delete (navigator as { clipboard?: unknown }).clipboard;
    await click("Copy");
    expect(localStorage.getItem("whisper:recent-sessions")).toContain("AB123");
    expect(body()).not.toContain("Guide tools");
  });

  it("says which language a handed-on turn was explained in", async () => {
    const session = room({ is_owner: false, max_turns: 3, turns: [turn(0, { user_id: "u2" })], visibility: "public" });
    const handoff = { turn_index: 1, from: "Ben", is_ai: false, audio_url: null, transcript: "Heat moves.", lang: "en" };
    await open(session, { "GET /api/sessions/AB123/handoff": { ...handoff, translated_from: "es" } });
    await click("Hear the previous whisper");
    expect(body()).toContain("They explained it in Español.");
    expect(body()).toContain("You're getting a machine translation into English");
    cleanup();
    const synth = installSpeech();
    await open(session, { "GET /api/sessions/AB123/handoff": {
      ...handoff, transcript: "El zxyqw blorp.", lang: "es", translated_from: "es" } });
    await click("Hear the previous whisper");
    expect(body()).toContain("It couldn't be translated, so this is their own wording.");
    expect(body()).not.toContain("machine translation into English");
    expect(screen.getByText("“El zxyqw blorp.”").getAttribute("dir")).toBe("auto");
    await click("Read aloud");
    expect(synth.spoken[0].lang).toBe("es");
    cleanup();
    await open(session, { "GET /api/sessions/AB123/handoff": { ...handoff, translated_from: "xx" } });
    await click("Hear the previous whisper");
    expect(body()).toContain("They explained it in xx.");
  });

  it("keeps the page when a refresh fails, and drops a deleted room", async () => {
    const { server, update } = await open(room({ is_owner: false, mode: "individual", turns: [turn(0)] }));
    expect(body()).toContain("Solo study · Private session");
    expect(body()).toContain("Speaker 1");
    server.routes["GET /api/sessions/AB123"] = fail("Server busy", 503);
    await update(room());
    expect(body()).toContain("Server busy");
    expect(body()).toContain("Heat pumps");
    server.routes["GET /api/sessions/AB123"] = reply(404);
    await update(room());
    expect(body()).toContain("No session with code AB123.");
    expect(body()).not.toContain("Heat pumps");
    await click("Back home");
    expect(window.location.hash).toBe("#/");
  });

  it("reports a room that cannot load", async () => {
    await open(room(), { "GET /api/sessions/AB123": fail("Private room", 403) });
    expect(body()).toContain("Private room");
  });

  it("brings in the camp host except in offline rooms", async () => {
    const { update } = await open(room({ is_owner: false }));
    await click("Ask the session host");
    await flush();
    expect(body()).toContain("Session host");
    expect(document.querySelector(".with-side")).toBeTruthy();
    await click("Hide the session host");
    expect(document.querySelector(".with-side")).toBeNull();
    await click("Ask the session host");
    await update(room({ is_owner: false, offline: true }));
    expect(body()).toContain("Offline room");
    expect(document.querySelector(".side")).toBeNull();
    expect(screen.queryByRole("button", { name: /camp host/ })).toBeNull();
  });
});

describe("setting up", () => {
  const setup = room({ status: "reference_pending", reference_text: null, key_points: [], mode: "seats", seats: [null, null, null] });

  it("tells players to wait", async () => {
    await open({ ...setup, is_owner: false });
    expect(body()).toContain("Waiting for the lecturer");
    expect(body()).toContain("Named seats");
  });

  it("records the explanation, then approves key points", async () => {
    const saved = room({
      status: "reference_pending", extracted_by: "offline", reference_audio_url: null,
      key_points: [{ id: "k1", text: "Moves heat", approved: false, wrong: ["makes heat"] }],
    });
    const { server } = await open(setup, {
      "POST /api/sessions/AB123/reference": saved,
      "POST /api/scan": { filename: "n.txt", flagged: false, status: "passed", flags: [], notices: [], stages: [], message: "ok", text: "From the file text" },
      "PUT /api/sessions/AB123/key-points": room({ status: "active" }),
    });
    await act(async () => void fireEvent.change(field("File to check"), { target: { files: [new File(["x"], "n.txt")] } }));
    await flush();
    await submit(button("Save explanation"));
    expect(server.last("POST", "reference").body).toEqual({ user_id: "u1", consent: "false", text: "From the file text" });
    expect(body()).toContain("suggested by offline");
    expect(body()).toContain("“Heat moves.”");
    expect(button("Replace explanation")).toBeTruthy();
    const inputs = () => [...document.querySelectorAll<HTMLInputElement>(".kp-edit input")];
    expect(inputs().map((i) => i.value)).toEqual(["Moves heat | wrong: makes heat"]);
    await click("+ Add key point");
    await type(inputs()[1], " Needs work ");
    await click("+ Add key point");
    await click("+ Add key point");
    await act(async () => screen.getAllByRole("button", { name: "Remove" })[3].click());
    await click("Approve and open the chain");
    expect(server.last("PUT", "key-points").body.key_points).toEqual(["Moves heat | wrong: makes heat", "Needs work"]);
    expect(body()).toContain("Turn 1 of 3");
  });

  it("limits the list to eight and needs one point", async () => {
    world.health = undefined;
    const many = Array.from({ length: 8 }, (_, i) => ({ id: `k${i}`, text: `p${i}`, approved: false, wrong: [] }));
    const { update } = await open(room({ status: "reference_pending", key_points: many }));
    expect(screen.queryByRole("button", { name: "+ Add key point" })).toBeNull();
    expect(body()).not.toContain("suggested by");
    await update(room({ status: "reference_pending", key_points: [] }));
    expect(button("Approve and open the chain").disabled).toBe(true);
  });

  it("shows why saving failed", async () => {
    await open(setup, { "POST /api/sessions/AB123/reference": fail("Too short") });
    await click("Type", "tab").catch(() => {});
    await type(screen.getByPlaceholderText(/A heat pump transfers/), "Heat pumps move heat.");
    await submit(button("Save explanation"));
    expect(body()).toContain("Too short");
  });
});

describe("taking a turn", () => {
  it("hears the previous speaker and passes it on", async () => {
    const { server, update } = await open(room({ is_owner: false }), {
      "GET /api/sessions/AB123/handoff": { turn_index: 0, from: "Guide", is_ai: false, audio_url: null, transcript: "Heat moves." },
      "POST /api/sessions/AB123/turns": turn(0, { user_id: "u1" }),
    });
    await click("Hear the previous whisper");
    expect(body()).toContain("From Guide");
    expect(body()).toContain("“Heat moves.”");
    expect(body()).not.toContain("translated to English");
    await type(field("I'm explaining in"), "fr");
    expect(body()).toContain("translated to English");
    await type(screen.getByPlaceholderText("Explain it in your own words…"), "La chaleur bouge");
    await submit(button(/Pass it on/));
    expect(server.last("POST", "turns").body).toEqual({ user_id: "u1", consent: "false", text: "La chaleur bouge", lang: "fr", turn_index: "0" });
    await update(room({
      is_owner: false, turns: [turn(0, {
        user_id: "u1", translation: "Heat moves", transcription_concerns: "noisy",
        changes: [{ key_point_id: "k1", status: "retained", evidence: "", note: "" }],
      })],
    }));
    expect(body()).toContain("You took the last turn.");
    expect(body()).toContain("How your turn (1) came through");
    expect(body()).toContain("Compared as: “Heat moves”");
    expect(body()).toContain("not counted against you): noisy");
    expect(body()).toContain("A turn that touches at least one key point earns 30 XP.");
    expect(body()).not.toContain("Something shifted");
  });

  it("plays audio with an optional transcript and offers help when ideas slip", async () => {
    const mine = turn(0, {
      user_id: "u1", transcript: undefined,
      changes: [{ key_point_id: "gone", status: "omitted", evidence: "", note: "left out" }],
    });
    await open(room({ is_owner: false, turns: [mine, turn(1)] }), {
      "GET /api/sessions/AB123/handoff": { turn_index: 1, from: "AI", is_ai: true, audio_url: "/a", transcript: "Spoken" },
      "GET /a": new Blob(["a"]),
    });
    expect(body()).toContain("Something shifted");
    expect(body()).toContain("omitted Key point");
    expect(button("Guide me to it")).toBeTruthy();
    await click("Hear the previous whisper");
    expect(body()).toContain("From AI participant");
    expect(body()).not.toContain("“Spoken”");
    await click("Show transcript");
    expect(body()).toContain("“Spoken”");
    await click("Hide transcript");
    expect(body()).not.toContain("“Spoken”");
  });

  it("offers recording before the service check returns", async () => {
    world.health = undefined;
    installMicrophone({});
    const { update } = await open(room({ is_owner: false }), {
      "GET /api/sessions/AB123/handoff": { turn_index: 0, from: "Guide", is_ai: false, audio_url: null, transcript: null },
    });
    await click("Hear the previous whisper");
    expect(button(/Start recording/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Read aloud" })).toBeNull();
    await update(finished({ reference_audio_url: null, turns: [] }));
    expect(button(/Start recording/)).toBeTruthy();
    removeMicrophone();
  });

  it("keeps the comparison and the results from people who may not see them yet", async () => {
    const { server, update } = await open(room({ is_owner: false, turns: [turn(0, { user_id: "u1" })] }), {
      "GET /api/sessions/AB123/handoff": { turn_index: 1, from: "Ben", is_ai: false, audio_url: null, transcript: "Heat moves." },
    });
    expect(body()).toContain("Your turn (1) is in");
    expect(body()).toContain("How each turn compared stays hidden until the chain finishes");
    expect(body()).not.toContain("Something shifted");
    await update(finished({ is_owner: false, revealed: false, is_member: false, turns: [] }));
    expect(body()).toContain("only the lecturer and the people in this chain can see its results");
    expect(server.calls.some((c) => c.path.includes("/dna"))).toBe(false);
  });

  it("explains a failed handoff", async () => {
    await open(room({ is_owner: false }), { "GET /api/sessions/AB123/handoff": fail("Not your turn") });
    await click("Hear the previous whisper");
    expect(body()).toContain("Not your turn");
  });

  it("adds AI players", async () => {
    const { server } = await open(room(), {
      "POST /api/sessions/AB123/ai-turns": {}, "POST /api/sessions/AB123/fill-ai": fail("No slots"),
    });
    await type(field("AI style"), "sceptic");
    await click("Add AI turn");
    expect(server.last("POST", "ai-turns").body).toEqual({ user_id: "u1", style: "sceptic" });
    await click(/Fill every remaining turn/);
    expect(body()).toContain("No slots");
    server.routes["POST /api/sessions/AB123/fill-ai"] = {};
    await click(/Fill every remaining turn/);
    expect(body()).not.toContain("No slots");
  });

  it("passes the screen between named seats", async () => {
    const seats = [{ name: "Bo", mine: false }, null, null];
    const { update } = await open(room({ mode: "seats", seats }));
    expect(body()).toContain("Pass the screen to Bo.");
    expect(button(/Fill every empty seat/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /guide view/ })).toBeNull();
    await update(room({ mode: "seats", seats, turns: [turn(0, { user_id: "u1", audio_url: "/x", transcript: undefined })] }));
    expect(body()).toContain("This seat is empty.");
    expect(body()).not.toContain("How your turn");
    expect(body()).not.toContain("Lecturer view: every turn");
    await click(/Show the lecturer view/);
    expect(body()).toContain("Lecturer view: every turn");
    await click("Hide the lecturer view");
    expect(body()).not.toContain("Lecturer view: every turn");
    await update(room({ mode: "seats", is_owner: false, seats }));
    expect(body()).toContain("Waiting for Bo to take this turn.");
    await update(room({ mode: "seats", is_owner: false, seats: [{ name: "Ana", mine: true }] }));
    expect(body()).toContain("Pass the screen to Ana.");
    await update(room({ mode: "seats", is_owner: false, seats: null }));
    expect(body()).toContain("This seat is empty. Give it a name below.");
    expect(body()).not.toContain("Add an AI student");
    await update(room({ mode: "seats", is_owner: false, is_member: true, seats: [null] }));
    expect(body()).toContain("Give it a name below, or fill it with an AI participant.");
    expect(body()).toContain("Add an AI student");
  });

  it("offers a solo room's turns only to whoever opened it", async () => {
    const { update } = await open(room({ mode: "individual", is_owner: false }));
    expect(body()).toContain("This is a solo study room, so only the person who opened it takes turns.");
    expect(screen.queryByRole("button", { name: "Hear the previous whisper" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Add AI turn" })).toBeNull();
    await update(room({ mode: "individual" }));
    expect(button("Hear the previous whisper")).toBeTruthy();
    expect(button("Add AI turn")).toBeTruthy();
  });

  it("lets the guide watch every turn", async () => {
    const { server } = await open(room({ turns: [turn(0, { is_ai: true, transcript: undefined }), turn(1)] }), {
      "POST /api/sessions/AB123/finish": fail("Cannot finish"),
    });
    expect(body()).toContain("Lecturer view: every turn so far");
    expect(body()).toContain("“Said 2”");
    await click(/End the session and reveal the results/);
    expect(body()).toContain("Cannot finish");
    expect(server.sent("POST", "finish")).toHaveLength(1);
    server.routes["POST /api/sessions/AB123/finish"] = {};
    await click(/End the session and reveal the results/);
    expect(server.sent("POST", "finish")).toHaveLength(2);
  });

  it("asks before deleting a room", async () => {
    const { server } = await open(room({ status: "reference_pending" }), { "DELETE /api/sessions/AB123": {} });
    await click("Delete session…");
    await click("Cancel");
    expect(server.sent("DELETE", "sessions")).toHaveLength(0);
    await click("Delete session…");
    await click("Delete");
    expect(server.sent("DELETE", "/api/sessions/AB123?user_id=u1")).toHaveLength(1);
    expect(window.location.hash).toBe("#/");
  });
});

const finished = (over: Partial<ChainSession> = {}) => room({
  status: "repair", reference_audio_url: "/ref",
  turns: [
    turn(0, { user_id: "u1", translation: "Moves", transcription_concerns: "quiet", audio_url: "/one",
      changes: [{ key_point_id: "k1", status: "distorted", evidence: "", note: "flipped" }] }),
    turn(1, { is_ai: true, ai_style: "sceptic", planted_change: "Dropped work", transcript: undefined }),
  ],
  ...over,
});

const repairResult = (over: object = {}) => ({
  id: "r1", kind: "group_repair", score: 0.5, success: false, summary: "Half way.", session_status: "repair", recovered: 1,
  final_recording_kept: 0, results: [{ key_point_id: "k1", status: "partial", evidence: "", note: "nearly" }],
  xp_awarded: [{ user_id: "u1", kind: "repair", points: 7 }, { user_id: "u2", kind: "repair", points: 99 }, { kind: "bonus", points: 1 }],
  ...over,
});

describe("after the chain", () => {
  const media = { "GET /ref": new Blob(["r"]), "GET /one": new Blob(["1"]) };

  it("shows the trail log, what AI players changed and my turns", async () => {
    await open(finished(), media);
    expect(body()).toContain("Where each idea first changed");
    expect(body()).toContain("The lecturer's original explanation");
    expect(body()).toContain("Compared as: “Moves”");
    expect(body()).toContain("Transcription note: quiet");
    expect(body()).toContain("Turn 2 (sceptic): Dropped work");
    expect(body()).toContain("Work on your turns");
    expect(body()).toContain("distorted Heat moves");
    expect(body()).toContain("Report and data log");
    expect(screen.queryByText("Live facilitator")).toBeNull();
  });

  it("offers the live facilitator to people in the room", async () => {
    resetWorld({}, { facilitator: true });
    await open(finished({ is_owner: false }), media);
    expect(await screen.findByRole("heading", { name: "Live facilitator" }, { timeout: 10_000 })).toBeTruthy();
  });

  it("keeps spectators to reading", async () => {
    await open(finished({ is_owner: false, reference_text: null, turns: [turn(0)], status: "complete" }), {
      "GET /api/sessions/AB123/dna": { ...dna(), key_points: [{ key_point_id: "k2", text: "Intact", repair_status: null, cells: [cell(0)], first_change: null }] },
    });
    expect(body()).not.toContain("Work on your turns");
    expect(body()).not.toContain("Report and data log");
    expect(body()).not.toContain("Question a finding");
    expect(body()).not.toContain("changed on purpose");
    expect(body()).toContain("Repair (done, but you can keep practising)");
    expect(body()).toContain("Repaired");
    expect(body()).toContain("Only the lecturer and the people in this chain can submit a repair.");
    expect(screen.queryByRole("button", { name: /Check our repair/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Play the replay" })).toBeNull();
  });

  it("shows why the analysis is missing", async () => {
    await open(finished(), { ...media, "GET /api/sessions/AB123/dna": fail("Still analysing", 409) });
    expect(body()).toContain("Still analysing");
  });

  it("replays the changes", async () => {
    const { server } = await open(finished(), {
      ...media,
      "POST /api/sessions/AB123/replay": fail("Narrator busy"),
    });
    await click("Play the replay");
    expect(body()).toContain("Narrator busy");
    server.routes["POST /api/sessions/AB123/replay"] = {
      voiced: false,
      items: [{ key_point_id: "k1", turn_index: 0, text: "It flipped", audio_url: null }, { key_point_id: "k2", turn_index: 1, text: "It went", audio_url: "/one" }],
    };
    await click("Play the replay");
    expect(document.querySelectorAll(".replay li")).toHaveLength(2);
    expect(body()).toContain("Cloud narration isn't available");
  });

  it("celebrates an unchanged chain", async () => {
    await open(finished(), { ...media, "POST /api/sessions/AB123/replay": { voiced: true, items: [] } });
    await click("Play the replay");
    expect(body()).toContain("Nothing to replay.");
    expect(body()).not.toContain("Cloud narration");
  });

  it("checks a repair and a reverse whisper", async () => {
    let result = repairResult();
    const { server } = await open(finished({ turns: [turn(0, { user_id: "u1" })] }), { "POST /api/sessions/AB123/repairs": () => result });
    const send = async (words: string) => {
      await type(screen.getByPlaceholderText("The corrected explanation…"), words);
      await submit(button("Check our repair"));
    };
    await send("Heat pumps move heat");
    expect(server.last("POST", "repairs").body.kind).toBe("group_repair");
    expect(body()).toContain("Score 50%. Close, keep going.");
    expect(body()).toContain("Half way.");
    expect(body()).toContain("partial Heat movesnearly");
    expect(body()).toContain("+8 XP");
    expect(body()).not.toContain("Your rebuild recovered");
    await click("Reverse whisper");
    expect(body()).toContain("Final turn: “Said 1”");
    result = repairResult({ kind: "reverse_whisper", success: true });
    await send("Rebuilt explanation");
    expect(server.last("POST", "repairs").body.kind).toBe("reverse_whisper");
    expect(body()).toContain("Back on track.");
    expect(body()).toContain("recovered 1 key point(s); the final turn had kept 0.");
    await click("Group repair");
  });

  it("lists earlier attempts and explains a failed repair", async () => {
    const repairs = [
      { id: "a", kind: "group_repair" as const, text: "first", score: 1, success: true, results: [], created_at: "" },
      { id: "b", kind: "reverse_whisper" as const, text: "second", score: 0.2, success: false, results: [], created_at: "" },
    ];
    await open(finished({ repairs, turns: [turn(0, { transcript: undefined })] }), { "POST /api/sessions/AB123/repairs": fail("Too vague") });
    expect(body()).toContain("Earlier attempts (2)");
    expect(body()).toContain("100% Group repair: “first”");
    expect(body()).toContain("20% Reverse whisper: “second”");
    await click("Reverse whisper");
    expect(body()).not.toContain("Final turn:");
    await type(screen.getByPlaceholderText("The corrected explanation…"), "Heat pumps move heat");
    await submit(button("Check our repair"));
    expect(body()).toContain("Too vague");
  });

  it("summons a boss from the lost ideas", async () => {
    const { server } = await open(finished(), { ...media, "POST /api/boss": { id: "b7" } });
    await click("Summon the boss");
    expect(server.last("POST", "boss").body).toEqual({ user_id: "u1", session_code: "AB123" });
    expect(window.location.hash).toBe("#/arena/boss/b7");
  });

  it("only summons a boss when something was lost", async () => {
    const kept = dna();
    kept.key_points = [{ ...kept.key_points[0], cells: [cell(0, { status: "partial" })], first_change: change({ status: "partial" }) }];
    await open(finished(), { ...media, "GET /api/sessions/AB123/dna": kept });
    expect(body()).not.toContain("Fight what got lost");
  });

  it("refreshes the analysis when a repair arrives", async () => {
    const { server, update } = await open(finished(), media);
    const before = server.sent("GET", "/dna").length;
    await update(finished({ repairs: [{ id: "a", kind: "group_repair", text: "x", score: 1, success: true, results: [], created_at: "" }] }));
    expect(server.sent("GET", "/dna").length).toBe(before + 1);
  });
});

describe("room recording and handoff regressions", () => {
  it("keeps offline uploads local and saves a consenting recording with a typed transcript", async () => {
    resetWorld({}, { speech_to_text: true });
    installMicrophone({});
    const setup = room({ offline: true, status: "reference_pending", reference_text: null, key_points: [] });
    const { server } = await open(setup, {
      "POST /api/scan": { filename: "notes.txt", flagged: false, status: "passed", flags: [], notices: [], stages: [] },
      "POST /api/sessions/AB123/reference": setup,
    });
    const picker = screen.getByLabelText("File to check");
    expect(screen.queryByText(/Also search the web/)).toBeNull();
    await act(async () => {
      fireEvent.change(picker, { target: { files: [new File(["Local notes"], "notes.txt")] } });
    });
    expect(server.last("POST", "/api/scan").body).toMatchObject({ web_consent: "false", room_code: "AB123" });
    await click("Record", "tab");
    await click(/Start recording/);
    await click(/Stop/);
    const save = button("Save explanation");
    expect(save.disabled).toBe(true);
    await click(/I consent/, "checkbox");
    expect(save.disabled).toBe(true);
    await type(screen.getByPlaceholderText("What you said (fallback transcript)"), "Heat pumps transfer heat.");
    await submit(save);
    expect(server.last("POST", "/reference").body).toMatchObject({
      consent: "true", text: "Heat pumps transfer heat.", audio: expect.any(File),
    });
    removeMicrophone();
  });

  it("shows a stale handoff conflict and sends the latest index after reopening the whisper", async () => {
    const { server, update } = await open(room({ is_owner: false }), {
      "GET /api/sessions/AB123/handoff": { turn_index: 0, from: "Guide", is_ai: false, audio_url: null, transcript: "Old wording." },
      "POST /api/sessions/AB123/turns": fail("The chain has moved on. Hear the latest whisper before submitting.", 409),
    });
    await click("Hear the previous whisper");
    await type(screen.getByPlaceholderText("Explain it in your own words…"), "My first explanation.");
    await submit(button(/Pass it on/));
    expect(body()).toContain("The chain has moved on.");
    expect(server.last("POST", "/turns").body.turn_index).toBe("0");
    await update(room({ is_owner: false, turns: [turn(0, { user_id: "u2" })] }));
    server.routes["GET /api/sessions/AB123/handoff"] = {
      turn_index: 1, from: "Ben", is_ai: false, audio_url: null, transcript: "New wording.",
    };
    server.routes["POST /api/sessions/AB123/turns"] = turn(1);
    await click("Hear the previous whisper");
    expect(body()).toContain("New wording.");
    await type(screen.getByPlaceholderText("Explain it in your own words…"), "My revised explanation.");
    await submit(button(/Pass it on/));
    expect(server.last("POST", "/turns").body.turn_index).toBe("1");
  });

  it("surfaces other submission failures without treating them as a stale handoff", async () => {
    const { server } = await open(room({ is_owner: false }), {
      "GET /api/sessions/AB123/handoff": { turn_index: 0, from: "Guide", is_ai: false, audio_url: null, transcript: "Heat moves." },
      "POST /api/sessions/AB123/turns": fail("Write a longer explanation.", 400),
    });
    const refreshes = server.sent("GET", "/api/sessions/AB123?").length;
    await click("Hear the previous whisper");
    await type(screen.getByPlaceholderText("Explain it in your own words…"), "Here is my explanation.");
    await submit(button(/Pass it on/));
    expect(body()).toContain("Write a longer explanation.");
    expect(server.sent("GET", "/api/sessions/AB123?")).toHaveLength(refreshes);
  });
});
