import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SpokenInputForm } from "../src/components/SpokenInputForm";
import { ArenaPage } from "../src/pages/ArenaPage";
import { InterviewPage } from "../src/pages/InterviewPage";
import { QuizPage } from "../src/pages/QuizPage";
import { SessionPage } from "../src/pages/SessionPage";
import { FakeSocket, installMicrophone, removeMicrophone } from "./fakes";
import { backend, click, dna, flush, resetWorld, room, stubUrls, submit, tick, turn, type } from "./helpers";

vi.mock("../src/auth", async () => (await import("./helpers")).authModule);
vi.mock("@elevenlabs/react", async () => (await import("./elevenlabs")).elevenlabsModule);
vi.mock("../src/hooks/useHealth", async (original) => {
  const { world } = await import("./helpers");
  return { ...(await original<object>()), useHealth: () => world.health };
});
vi.mock("../src/mastra", async (original) => ({ ...(await original<object>()), loadThread: vi.fn(async () => []) }));

beforeEach(() => resetWorld());
afterEach(() => vi.useRealTimers());

const body = () => document.body.textContent!;
const button = (name: string | RegExp) => screen.getByRole("button", { name }) as HTMLButtonElement;

describe("what an answer sends", () => {
  const record = async () => {
    await click("Record", "tab");
    await click(/Start recording/);
    await click(/Stop/);
    await click(/I consent/, "checkbox");
  };

  beforeEach(() => {
    stubUrls();
    installMicrophone({});
  });
  afterEach(() => removeMicrophone());

  it("never sends typed words that are out of sight", async () => {
    const send = vi.fn(async () => undefined);
    render(<SpokenInputForm submitLabel="Send" placeholder="Say" onSubmit={send} consentNote="I consent to this." />);
    await click("Type", "tab");
    await type(screen.getByPlaceholderText("Say"), "half a draft");
    await click("Record", "tab");
    expect(button("Send").disabled).toBe(true);
    await submit(button("Send"));
    expect(send).not.toHaveBeenCalled();
    expect(body()).toContain("I consent to this.");
    await record();
    await submit(button("Send"));
    expect(send).toHaveBeenLastCalledWith({ audio: expect.any(Blob), text: "", consent: true });
  });

  it("sends the fallback transcript with its recording", async () => {
    const send = vi.fn(async () => undefined);
    render(<SpokenInputForm submitLabel="Send" placeholder="Say" voiceAvailable={false} onSubmit={send} />);
    await record();
    await type(screen.getByPlaceholderText(/fallback/), "what I said");
    await submit(button("Send"));
    expect(send).toHaveBeenLastCalledWith({ audio: expect.any(Blob), text: "what I said", consent: true });
  });
});

describe("interview", () => {
  const interview = (over: object = {}) => ({
    id: "i1", mode: "behavioural", topic: "Heat", target_gap: null, pressure: false, status: "active", summary: null,
    turns: [{ index: 0, question: "What is heat?", answer: null, feedback: null }], ...over,
  });

  it("keeps the answer when pressure mode is switched", async () => {
    backend({ "POST /api/interviews": interview(), "PATCH /api/interviews/i1": interview({ pressure: true }) });
    render(<InterviewPage />);
    await submit(button(/start the interview/i));
    await type(screen.getByPlaceholderText("Your answer…"), "Half an answer");
    await click("Turn on pressure mode");
    expect((screen.getByPlaceholderText("Your answer…") as HTMLTextAreaElement).value).toBe("Half an answer");
  });

  it("says that only the words are kept", async () => {
    stubUrls();
    installMicrophone({});
    backend({ "POST /api/interviews": interview() });
    render(<InterviewPage />);
    await submit(button(/start the interview/i));
    await click("Record", "tab");
    expect(body()).toContain("the recording is deleted straight away");
    expect(body()).not.toContain("The room owner can delete it");
    removeMicrophone();
  });
});

describe("results", () => {
  it("compares again when someone else changes the room", async () => {
    FakeSocket.all = [];
    vi.stubGlobal("WebSocket", FakeSocket);
    const server = backend({
      "GET /api/sessions/AB123": () => room({ status: "complete", turns: [turn(0)] }),
      "GET /api/sessions/AB123/consent": { given: false, names: [], providers: [] },
      "GET /api/sessions/AB123/data-log": [],
      "GET /api/sessions/AB123/dna": dna(),
    });
    render(<SessionPage code="AB123" />);
    await flush();
    const before = server.sent("GET", "/dna").length;
    await act(async () => FakeSocket.all[0].say({ event: "session_updated" }));
    await flush();
    expect(server.sent("GET", "/dna")).toHaveLength(before + 1);
  });
});

describe("games", () => {
  it("keeps the XP on screen while a battle is refreshed", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const boss = {
      id: "b1", boss: "Dragon", question: "Q?", hp: 60, max_hp: 100, won: false, players: ["Ana"], joined: true,
      coop: false, remaining: 1, turns: [],
    };
    const server = backend({
      "GET /api/boss/b1": boss,
      "POST /api/boss/b1/answer": { ...boss, xp_awarded: [{ user_id: "u1", kind: "boss", points: 5 }] },
    });
    render(<ArenaPage game="boss" id="b1" />);
    await flush();
    await click("Answer without rating");
    await type(screen.getByPlaceholderText("Explain it…"), "Heat moves");
    await submit(screen.getByPlaceholderText("Explain it…"));
    expect(body()).toContain("+5 XP");
    const before = server.sent("GET", "boss").length;
    await tick(4000);
    expect(server.sent("GET", "boss").length).toBeGreaterThan(before);
    expect(body()).toContain("+5 XP");
  });
});

describe("quiz", () => {
  it("counts only the questions it was given", async () => {
    const question = (id: string) => ({ id, topic: "Heat", question: `${id}?`, choices: ["Yes", "No"] });
    backend({
      "GET /api/calibration/topics": { topics: ["Heat"], example: [] },
      "GET /api/calibration/report": { answered: 0, topics: [] },
      "GET /api/calibration/questions": { questions: [question("a"), question("b"), question("c")] },
    });
    render(<QuizPage />);
    await flush();
    await click(/Heat/);
    expect(body()).toContain("Heat: question 1 of 3");
  });
});
