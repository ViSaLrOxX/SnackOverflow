import { act, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ConfidencePage } from "../src/pages/ConfidencePage";
import { QuizPage } from "../src/pages/QuizPage";
import { SocraticPage } from "../src/pages/SocraticPage";
import { TutorPage } from "../src/pages/TutorPage";
import type { Practice, SocraticTalk } from "../src/types";
import { voice } from "./elevenlabs";
import { FakeAudio, FakeRecognition, installSpeech } from "./fakes";
import { backend, click, fail, flush, reply, resetWorld, stubUrls, submit, type, world } from "./helpers";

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

const report = (over: object = {}) => ({
  topics: [
    { topic: "Heat", calibration: "overconfident", confidence: 90, accuracy: 20, gap: 70, revise: true, answers: 6, counted: 5 },
    { topic: "Ohm", calibration: "calibrated", confidence: 50, accuracy: 50, gap: 0, revise: false, answers: 1, counted: 1 },
  ],
  revision: [
    { record_id: "r1", topic: "Heat", question: "Why?", source: "daily", at: "", can_tutor: true, confidence: 90, accuracy: 0, gap: 90, calibration: "overconfident", revise: true },
    { record_id: "r2", topic: "Heat", question: "How?", source: "mystery", at: "", can_tutor: false, confidence: 80, accuracy: 10, gap: 70, calibration: "overconfident", revise: true },
  ],
  overall: { answers: 7, confidence: 70, accuracy: 35, gap: 35, calibration: "overconfident", revise: true },
  rules: { gap: 20, high_confidence: 70, low_accuracy: 50, recent: 5 },
  ...over,
});
const confidence = { ...bank, "GET /api/modules": { min_students: 3, teaching: [], joined: [] } };

describe("confidence page", () => {
  it("shows topics and sends revision to the tutor", async () => {
    const server = backend({ ...confidence, "GET /api/confidence": report(), "POST /api/practice": { id: "p5" } });
    render(<ConfidencePage />);
    await flush();
    expect(body()).toContain("7 rated answer(s)");
    expect(body()).toContain("HeatOverconfidentRevise");
    expect(body()).toContain("last 5 of 6 answer(s)");
    expect(body()).toContain("A gap of 20 points or more");
    expect(body()).toContain("HeatDaily challenge");
    expect(body()).toContain("Heatmystery");
    expect(body()).toContain("Add the correct idea");
    await click("Work it out with the tutor");
    expect(server.last("POST", "practice").body).toEqual({ user_id: "u1", mode: "tutor", record_id: "r1" });
    expect(window.location.hash).toBe("#/tutor/p5");
  });

  it.each([
    [report({ topics: [], revision: [], overall: null }), "Nothing yet."],
    [fail("Offline", 500), "Offline"],
  ])("handles nothing to show (%#)", async (answer, shown) => {
    backend({ ...confidence, "GET /api/confidence": answer });
    render(<ConfidencePage />);
    await flush();
    expect(body()).toContain(shown);
    expect(body()).not.toContain("Targeted revision");
  });

  it.each([["rules", 60, "offline rules"], ["gemini", 100, "Marked by gemini."]])(
    "checks an answer marked by %s", async (by, accuracy, note) => {
      const server = backend({
        ...confidence, "GET /api/confidence": report(),
        "POST /api/practice": (call: { body: { mode: string } }) => (call.body.mode === "check" ? practice({ mode: "check" }) : { id: "p6" }),
        "PUT /api/practice/p1/confidence": practice({ mode: "check", confidence: 80 }),
        "POST /api/practice/p1/answer": practice({ mode: "check", result: result({ marked_by: by, accuracy, rows: by === "rules" ? result().rows : undefined }) }),
      });
      render(<ConfidencePage />);
      await flush();
      const card = within(screen.getByRole("heading", { name: "Check yourself" }).closest("section")!);
      await click("Show me the question");
      expect(card.getByText("Why?")).toBeTruthy();
      expect(card.queryByText("Answer without rating")).toBeNull();
      await rate("80");
      const box = card.getByPlaceholderText(/Your answer, with the reason/);
      await type(box, " It flows ");
      const loads = server.sent("GET", "/api/confidence").length;
      await submit(box);
      expect(server.last("POST", "answer").body.text).toBe("It flows");
      expect(server.sent("GET", "/api/confidence").length).toBe(loads + 1);
      expect(body()).toContain(note);
      if (accuracy < 100) {
        await act(async () => card.getByRole("button", { name: "Work it out with the tutor" }).click());
        expect(server.last("POST", "practice").body).toEqual({ user_id: "u1", mode: "tutor", record_id: "rec1" });
        expect(window.location.hash).toBe("#/tutor/p6");
      } else {
        expect(card.queryByRole("button", { name: "Work it out with the tutor" })).toBeNull();
      }
      await click("Another question");
      expect(button("Show me the question")).toBeTruthy();
    });

  it("lets you change question and shows rating errors", async () => {
    backend({
      ...confidence, "GET /api/confidence": report(), "POST /api/practice": practice({ mode: "check" }),
      "PUT /api/practice/p1/confidence": fail("No rating"),
    });
    render(<ConfidencePage />);
    await flush();
    await click("Show me the question");
    await rate();
    expect(body()).toContain("No rating");
    await click("Choose a different question");
    expect(button("Show me the question")).toBeTruthy();
  });
});

const questions = [
  { id: "t1", topic: "Heat", question: "First?", choices: ["Yes", "No"] },
  { id: "t2", topic: "Heat", question: "Second?", choices: ["Up", "Down"] },
];
const topicRow = (verdict: string, over: object = {}) => ({
  topic: verdict, confidence: 60, accuracy: 40, verdict, gap: 20, message: `About ${verdict}`, lesson: "lesson1", ...over,
});
const quiz = {
  "GET /api/calibration/topics": { topics: ["Heat"], example: [topicRow("calibrated")] },
  "GET /api/calibration/report": { topics: [], answered: 0 },
  "GET /api/calibration/questions": { questions },
};

describe("quiz", () => {
  it("asks each question with a confidence rating", async () => {
    let n = 0;
    const server = backend({
      ...quiz,
      "POST /api/calibration/answer": () => (++n === 1
        ? { correct: false, correct_choice: 0, explanation: "Because.", confident_error: true, report: {
          answered: 1, topics: [
            topicRow("misconception_risk", { confident_errors: ["a", "b"] }), topicRow("overconfident", { lesson: null }),
            topicRow("collecting", { confident_errors: [] }),
          ] } }
        : { correct: true, correct_choice: 1, explanation: "Yes.", confident_error: false, report: { answered: 2, topics: [topicRow("underconfident")] } }),
    });
    render(<QuizPage />);
    await flush();
    expect(body()).toContain("What the readings look like");
    expect(body()).toContain("Answer a few questions");
    await click(/Heat/);
    expect(body()).toContain("First?");
    await type(field("Confidence"), "85");
    await click("No");
    expect(server.last("POST", "answer").body).toEqual({ user_id: "u1", question_id: "t1", choice: 1, confidence: 85 });
    expect(button("No").className).toContain("wrong");
    expect(button("Yes").className).toContain("right");
    expect(body()).toContain("Not quite. Because.");
    expect(body()).toContain("You were sure about this one");
    expect(body()).toContain("Sure but wrong: a / b");
    expect(screen.getAllByRole("link", { name: "Revise with the Socratic tutor" }).map((a) => a.getAttribute("href"))).toEqual(["#/socratic/lesson1"]);
    expect(field("Confidence").disabled).toBe(true);
    await click("Next question");
    expect(field("Confidence").value).toBe("50");
    await click("Down");
    expect(body()).toContain("Correct. Yes.");
    expect(button("Up").className.trim()).toBe("choice");
    await click("See my results");
    expect(body()).toContain("Pick a topic");
    expect(body()).toContain("Underconfident");
  });

  it("clears saved results", async () => {
    let answered = 3;
    const server = backend({
      ...quiz, "GET /api/calibration/topics": { topics: [], example: [] },
      "GET /api/calibration/report": () => ({ answered, topics: answered ? [topicRow("calibrated")] : [] }),
      "DELETE /api/calibration/answers": fail("Locked"),
    });
    render(<QuizPage />);
    await flush();
    expect(body()).not.toContain("What the readings look like");
    await click("Clear my results");
    expect(body()).toContain("Locked");
    server.routes["DELETE /api/calibration/answers"] = () => ((answered = 0), {});
    await click("Clear my results");
    expect(screen.queryByRole("button", { name: "Clear my results" })).toBeNull();
    expect(body()).toContain("Answer a few questions");
  });

  it("shows errors", async () => {
    const server = backend({ ...quiz, "GET /api/calibration/report": fail("No report", 500) });
    const view = render(<QuizPage />);
    await flush();
    expect(body()).toContain("No report");
    view.unmount();
    server.routes["GET /api/calibration/report"] = { topics: [], answered: 0 };
    server.routes["GET /api/calibration/questions"] = fail("No questions");
    render(<QuizPage />);
    await flush();
    await click(/Heat/);
    expect(body()).toContain("No questions");
    server.routes["GET /api/calibration/questions"] = { questions };
    server.routes["POST /api/calibration/answer"] = fail("Not saved");
    await click(/Heat/);
    await click("Yes");
    expect(body()).toContain("Not saved");
  });
});

const talk = (over: Partial<SocraticTalk> = {}): SocraticTalk => ({
  id: "s1", lesson: "heat", title: "Heat flow", topic: "Thermo", status: "active",
  messages: [{ role: "tutor", text: "What moves?" }], ...over,
});
const lessons = { "GET /api/socratic/lessons": { lessons: [{ id: "heat", title: "Heat flow", topic: "Thermo" }] } };

describe("lessons", () => {
  const start = async (routes: Record<string, unknown> = {}, lesson: string | null = "heat") => {
    const server = backend({ ...lessons, "POST /api/socratic": talk(), "POST /api/socratic/speak": reply(204), ...routes });
    const view = render(<SocraticPage lesson={lesson ?? undefined} />);
    await flush();
    await flush();
    return { server, view };
  };
  const answer = async (words: string) => {
    await type(field("Your answer"), words);
    await submit(field("Your answer"));
    await flush();
  };

  it("lists lessons and opens one", async () => {
    const { server } = await start({}, null);
    await click(/Heat flow/);
    await flush();
    expect(window.location.hash).toBe("#/socratic/heat");
    expect(body()).toContain("What moves?");
    expect(JSON.parse(localStorage.getItem("whisper:socratic:u1")!)).toEqual({ heat: "s1" });
    expect(server.sent("POST", "/api/socratic")).toHaveLength(1);
    missing("Speak your answer");
    await click("Other topics");
    expect(window.location.hash).toBe("#/socratic");
    expect(body()).toContain("Pick a conversation");
  });

  it("resumes an unfinished conversation", async () => {
    localStorage.setItem("whisper:socratic:u1", JSON.stringify({ heat: "old" }));
    const { server } = await start({ "GET /api/socratic/old": talk({ id: "old", messages: [{ role: "tutor", text: "Where were we?" }] }) });
    expect(body()).toContain("Where were we?");
    expect(server.sent("POST", "socratic")).toHaveLength(0);
  });

  it.each([[talk({ status: "complete" })], [fail("gone", 404)]])("starts again when the old one is over (%#)", async (old) => {
    localStorage.setItem("whisper:socratic:u1", JSON.stringify({ heat: "old" }));
    const { server } = await start({ "GET /api/socratic/old": old });
    expect(server.sent("POST", "socratic")).toHaveLength(1);
  });

  it("works with unusable storage", async () => {
    localStorage.setItem("whisper:socratic:u1", "{");
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("full");
    });
    await start();
    expect(body()).toContain("What moves?");
  });

  it("takes typed answers until complete, then starts over", async () => {
    const { server } = await start({
      "POST /api/socratic/s1/reply": talk({ status: "complete", messages: [{ role: "tutor", text: "Q" }, { role: "student", text: "Heat" }] }),
    });
    await submit(field("Your answer"));
    expect(server.sent("POST", "reply")).toHaveLength(0);
    await answer(" Heat ");
    expect(server.last("POST", "reply").body).toEqual({ user_id: "u1", message: "Heat" });
    expect(body()).toContain("YouHeat");
    expect(screen.getByRole("link", { name: "Check my confidence" })).toBeTruthy();
    await click("Go again");
    await flush();
    expect(server.sent("POST", "socratic").filter((c) => c.path === "/api/socratic")).toHaveLength(2);
    expect(field("Your answer")).toBeTruthy();
  });

  it("keeps the words when sending fails", async () => {
    await start({ "POST /api/socratic/s1/reply": fail("Busy") });
    await answer("Heat");
    expect(body()).toContain("Busy");
    expect(field("Your answer").value).toBe("Heat");
  });

  it("shows why a lesson could not open", async () => {
    await start({ "POST /api/socratic": fail("Unknown lesson", 404) });
    expect(body()).toContain("Unknown lesson");
    expect(body()).toContain("Pick a conversation");
  });

  it("asks for cloud consent when a cloud voice exists", async () => {
    resetWorld({}, { voiced_replay: true, cloud_consent_required: true, ai_providers: [] });
    await start({ "GET /api/consent": { given: false, names: [], providers: [] } });
    expect(button("I agree")).toBeTruthy();
  });

  it("says when voice has no way to listen", async () => {
    await start();
    await click("Start voice conversation");
    expect(screen.getByRole("status").textContent).toBe("Voice conversation is on · this browser cannot hear you, so type your answers");
    await answer("Heat");
  });

  it("holds a spoken conversation, listening after the tutor finishes", async () => {
    const synth = installSpeech();
    let turns = 0;
    const { server } = await start({
      "POST /api/socratic/s1/reply": () => talk({
        status: ++turns > 1 ? "complete" : "active",
        messages: [{ role: "tutor", text: "What moves?" }, { role: "student", text: "heat" }, { role: "tutor", text: `Next ${turns}` }],
      }),
    });
    await click("Start voice conversation");
    await flush();
    expect(body()).toContain("Tutor is speaking · using your browser voice");
    expect(synth.spoken[0].text).toBe("What moves?");
    expect(FakeRecognition.all).toHaveLength(0);
    await act(async () => synth.spoken[0].onend!());
    await flush();
    expect(body()).toContain("Listening, go ahead and answer");
    await act(async () => FakeRecognition.all[0].hear("heat"));
    await flush();
    await act(async () => FakeRecognition.all[0].onend!());
    expect(server.last("POST", "reply").body.message).toBe("heat");
    expect(synth.spoken.at(-1)!.text).toBe("Next 1");
    await act(async () => synth.spoken.at(-1)!.onend!());
    await flush();
    expect(FakeRecognition.all).toHaveLength(2);
    await click("Stop listening");
    expect(FakeRecognition.all[1].stopped).toBe(true);
    await click("Speak your answer");
    await act(async () => FakeRecognition.all[2].hear("more"));
    await flush();
    await act(async () => synth.spoken.at(-1)!.onend!());
    await flush();
    expect(FakeRecognition.all).toHaveLength(3);
    await act(async () => FakeRecognition.all[2].hear("after the end"));
    expect(server.sent("POST", "reply")).toHaveLength(2);
  });

  it("goes quiet when voice is switched off mid-sentence", async () => {
    installSpeech();
    stubUrls();
    await start({ "POST /api/socratic/speak": new Blob(["mp3"]) });
    await click("Start voice conversation");
    await flush();
    expect(body()).toContain("voice by ElevenLabs");
    await click("Voice conversation on");
    await flush();
    expect(FakeAudio.all[0].playing).toBe(false);
    expect(FakeRecognition.all).toHaveLength(0);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("does not listen or speak for a finished or student-last conversation", async () => {
    const synth = installSpeech();
    await start({ "POST /api/socratic": talk({ status: "complete" }) });
    await click("Start voice conversation");
    await flush();
    expect(synth.spoken).toHaveLength(0);
    await click("Go again");
    await flush();
    expect(synth.spoken).toHaveLength(1);
  });

  it("waits for a tutor message before speaking", async () => {
    const synth = installSpeech();
    await start({
      "POST /api/socratic": talk({ messages: [{ role: "student", text: "me" }] }),
      "POST /api/socratic/s1/reply": talk({ messages: [] }),
    });
    await click("Start voice conversation");
    await answer("x");
    expect(synth.spoken).toHaveLength(0);
  });

  it("stays quiet for typed answers when voice is off", async () => {
    const synth = installSpeech();
    await start({ "POST /api/socratic/s1/reply": talk() });
    await answer("x");
    expect(synth.spoken).toHaveLength(0);
    expect(world.health).toBeTruthy();
  });
});
