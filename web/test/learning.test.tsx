import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { TutorPage } from "../src/pages/TutorPage";
import type { Practice } from "../src/types";
import { voice } from "./elevenlabs";
import { backend, click, fail, flush, resetWorld, submit, type } from "./helpers";

vi.mock("../src/auth", async () => (await import("./helpers")).authModule);
vi.mock("@elevenlabs/react", async () => (await import("./elevenlabs")).elevenlabsModule);
vi.mock("../src/hooks/useHealth", async (original) => {
  const { world } = await import("./helpers");
  return { ...(await original<object>()), useHealth: () => world.health };
});

beforeEach(() => {
  resetWorld();
  voice.reset();
});

const body = () => document.body.textContent!;
const button = (name: string | RegExp) => screen.getByRole("button", { name }) as HTMLButtonElement;
const missing = (name: string | RegExp) => expect(screen.queryByRole("button", { name })).toBeNull();
const field = (name: string | RegExp) => screen.getByLabelText(name) as HTMLInputElement;
const rate = async (value = "70") => {
  await type(field("Confidence from 0 to 100 percent"), value);
  await click("Lock it in");
};
const settle = async () => {
  await flush();
  await vi.dynamicImportSettled();
  await flush();
};

const bank = { "GET /api/practice/questions": [{ id: "q1", topic: "Heat", question: "Why?" }] };

const practice = (over: Partial<Practice> = {}): Practice => ({
  id: "p1", mode: "tutor", topic: "Heat", question: "Why?", status: "active", confidence: null, offline: false, ideas: 2,
  reached: [], history: [{ role: "tutor", text: "Why does heat move?" }], attempts: 0, can_reveal: false, answer: null,
  result: null, consent_scope: "you", voice: { configured: false, consented: false }, ...over,
});

const result = (over: object = {}) => ({
  confidence: 80, accuracy: 50, gap: 30, calibration: "overconfident" as const, revise: true, record_id: "rec1",
  marked_by: "rules", rows: [{ point: "Moves", status: "partial" as const }], ...over,
});

describe("tutor start", () => {
  it("opens a conversation on the chosen question", async () => {
    const server = backend({ ...bank, "POST /api/practice": fail("Busy") });
    render(<TutorPage />);
    await flush();
    await click("Start");
    expect(body()).toContain("Busy");
    server.routes["POST /api/practice"] = { id: "p9" };
    await click("Start");
    expect(server.last("POST", "practice").body).toEqual({ user_id: "u1", mode: "tutor", bank_id: "q1", offline: false });
    expect(window.location.hash).toBe("#/tutor/p9");
  });
});

describe("tutor conversation", () => {
  const open = async (item: Practice, routes: Record<string, unknown> = {}) => {
    let current = item;
    const server = backend({ "GET /api/practice/p1": () => current, ...routes });
    render(<TutorPage id="p1" />);
    await settle();
    return { server, set: (next: Practice) => (current = next) };
  };

  it("shows loading problems", async () => {
    backend({ "GET /api/practice/p1": fail("No such question", 404) });
    render(<TutorPage id="p1" />);
    expect(body()).toContain("Loading");
    await flush();
    expect(body()).toContain("No such question");
  });

  it("rejects other kinds of practice", async () => {
    await open(practice({ mode: "check" }));
    expect(body()).toContain("That question isn't a tutor conversation.");
  });

  it("records confidence, then takes replies and reveals", async () => {
    const replied = practice({
      confidence: 40, attempts: 1, can_reveal: true, reached: ["a"],
      history: [{ role: "tutor", text: "Why?" }, { role: "student", text: "Energy", via: "voice" }, { role: "tutor", text: "Which way?" }],
      result: result(),
    });
    const { server } = await open(practice(), {
      "PUT /api/practice/p1/confidence": practice({ confidence: 40 }),
      "POST /api/practice/p1/reply": replied,
      "POST /api/practice/p1/reveal": practice({ status: "revealed", answer: ["Hot to cold"], attempts: 2 }),
    });
    expect(screen.queryByLabelText("Your answer")).toBeNull();
    await rate("40");
    expect(body()).toContain("Confidence 40% · 0 of 2 idea(s) reached");
    expect(body()).toContain("Voice isn't set up on this server");
    expect(button("Reply").disabled).toBe(true);
    missing("Show me the idea");
    await type(field("Your answer"), " Energy ");
    await submit(field("Your answer"));
    expect(server.last("POST", "reply").body).toEqual({ user_id: "u1", text: "Energy", via: "text" });
    expect(body()).toContain("Energyvoice");
    expect(body()).toContain("Your first answer, before any help");
    expect(field("Your answer").value).toBe("");
    await click("Show me the idea");
    expect(body()).toContain("Here's the idea.");
    expect(body()).toContain("Hot to cold");
    await click("New question");
    expect(window.location.hash).toBe("#/tutor");
  });

  it("keeps the rating box when saving it fails, or lets you skip", async () => {
    await open(practice(), { "PUT /api/practice/p1/confidence": fail("Try later") });
    await rate();
    expect(body()).toContain("Try later");
    expect(button("Lock it in")).toBeTruthy();
    await click("Answer without rating");
    expect(field("Your answer")).toBeTruthy();
  });

  it("celebrates working it out", async () => {
    await open(practice({ status: "resolved", answer: ["Done"], attempts: 3, consent_scope: "room", offline: true }));
    expect(body()).toContain("You got there yourself.");
    expect(screen.queryByLabelText("Your answer")).toBeNull();
  });

  it.each([
    [{ voice: { configured: true, consented: false }, consent_scope: "room" as const }, "room owner to record consent"],
    [{ voice: { configured: true, consented: false } }, "your consent for ElevenLabs, below"],
    [{ offline: true, voice: { configured: true, consented: true } }, "Offline only: this conversation stays"],
  ])("explains why there is no voice (%#)", async (over, why) => {
    await open(practice({ attempts: 1, ...over }));
    expect(body()).toContain(why);
    missing("Talk it through (voice)");
  });

  it("offers voice when allowed and reloads after the call", async () => {
    const { server } = await open(practice({ confidence: 60, voice: { configured: true, consented: true } }), {
      "POST /api/practice/p1/voice": { signed_url: "w", variables: {} },
    });
    const mic = { getUserMedia: async () => ({}) };
    Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: mic });
    await click("Talk it through (voice)");
    const before = server.sent("GET", "practice/p1").length;
    await act(async () => voice.session.onDisconnect());
    expect(server.sent("GET", "practice/p1").length).toBe(before + 1);
    delete (navigator as { mediaDevices?: unknown }).mediaDevices;
  });

  it("scrolls to the newest message", async () => {
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    await open(practice({ attempts: 1, history: [{ role: "tutor", text: "a" }, { role: "student", text: "b" }] }));
    expect(scroll).toHaveBeenCalledWith({ block: "nearest" });
  });
});
