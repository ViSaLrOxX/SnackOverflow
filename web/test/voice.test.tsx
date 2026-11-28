import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import FacilitatorCard from "../src/components/Facilitator";
import SocraticVoiceCard from "../src/components/SocraticVoice";
import { TutorPanel } from "../src/components/TutorPanel";
import VoiceTutorPanel from "../src/components/VoiceTutor";
import type { Practice } from "../src/types";
import { voice } from "./elevenlabs";
import { FakeAudio, installMicrophone, installSpeech } from "./fakes";
import { backend, click, dna, fail, flush, resetWorld, room, stubUrls, tick, turn } from "./helpers";

vi.mock("../src/auth", async () => (await import("./helpers")).authModule);
vi.mock("@elevenlabs/react", async () => (await import("./elevenlabs")).elevenlabsModule);

beforeEach(() => {
  resetWorld();
  voice.reset();
  installMicrophone({});
});

const body = () => document.body.textContent!;

describe("voice tutor", () => {
  it("connects with the turn's context and shows the call state", async () => {
    backend({ "GET /api/tutor/signed-url": { signed_url: "wss://x" } });
    render(<VoiceTutorPanel code="AB" userId="u1" variables={{ topic: "t" }} />);
    await click("Start voice tutor");
    expect(voice.session).toEqual({ signedUrl: "wss://x", dynamicVariables: { topic: "t" } });
    voice.set({ status: "connecting" });
    expect(body()).toContain("Connecting…");
    voice.set({ status: "connected" });
    expect(body()).toContain("Listening…");
    voice.set({ isSpeaking: true });
    expect(body()).toContain("Tutor is speaking");
    await click("End conversation");
    expect(voice.ended).toBe(1);
    voice.set({ status: "error" });
    expect(body()).toContain("Voice connection failed");
    voice.set({ message: "Dropped" });
    expect(body()).toContain("Dropped");
  });

  it("explains a refused microphone", async () => {
    installMicrophone({ deny: true });
    render(<VoiceTutorPanel code="AB" userId="u1" variables={{}} />);
    await click("Start voice tutor");
    expect(screen.getByRole("alert").textContent).toBe("denied");
  });
});

const practice = (over: Partial<Practice> = {}): Practice => ({
  id: "p1", mode: "tutor", topic: "Heat", question: "Why?", status: "active", confidence: 50, offline: false, ideas: 2,
  reached: [], history: [{ role: "tutor", text: "Why?" }], attempts: 0, can_reveal: false, answer: null, result: null,
  consent_scope: "you", voice: { configured: true, consented: true }, ...over,
});

describe("spoken Socratic tutor", () => {
  const start = async (routes: Record<string, unknown> = {}) => {
    const server = backend({ "POST /api/practice/p1/voice": { signed_url: "wss://s", variables: { q: "Why?" } }, ...routes });
    const onUpdate = vi.fn();
    const onEnd = vi.fn();
    const view = render(<SocraticVoiceCard practice={practice()} userId="u1" onUpdate={onUpdate} onEnd={onEnd} />);
    await click("Talk it through (voice)");
    return { server, onUpdate, onEnd, view, tools: voice.session.clientTools };
  };

  it("starts a call and captions the tutor", async () => {
    const { onEnd, view } = await start();
    expect(voice.session).toMatchObject({ signedUrl: "wss://s", dynamicVariables: { q: "Why?" } });
    expect(voice.session.onDisconnect).toBe(onEnd);
    voice.set({ status: "connecting" });
    expect(body()).toContain("Connecting…");
    voice.set({ status: "connected" });
    expect(body()).not.toContain("Tutor:");
    act(() => voice.session.onMessage({ message: "mine", role: "user" }));
    act(() => voice.session.onMessage({ message: "Think", role: "agent" }));
    expect(body()).toContain("Tutor: Think");
    expect(body()).not.toContain("mine");
    voice.set({ isSpeaking: true });
    expect(body()).toContain("Tutor is speaking");
    await click("End conversation");
    expect(voice.ended).toBe(1);
    voice.set({ status: "error", message: undefined });
    expect(body()).toContain("Voice connection failed");
    voice.set({ message: "Lost" });
    expect(body()).toContain("Lost");
    view.unmount();
  });

  it("hides the start button once the conversation is over", () => {
    backend({});
    const view = render(<SocraticVoiceCard practice={practice({ status: "resolved" })} userId="u1" onUpdate={() => {}} onEnd={() => {}} />);
    expect(view.container.textContent).toBe("");
  });

  it("checks spoken answers for the agent", async () => {
    let next = practice({ reached: ["a"], history: [{ role: "tutor", text: "And then?" }] });
    const { server, onUpdate, tools } = await start({ "POST /api/practice/p1/reply": () => next });
    expect(await tools.check_answer({})).toContain("No answer was heard");
    await act(async () => {
      expect(await tools.check_answer({ answer: " heat " })).toBe("resolved: no. ideas reached: 1 of 2. next_question: And then?");
    });
    expect(server.last("POST", "reply").body).toEqual({ user_id: "u1", text: "heat", via: "voice" });
    expect(onUpdate).toHaveBeenCalledWith(next);
    next = practice({ status: "resolved", answer: ["one", "two"] });
    await act(async () => {
      expect(await tools.check_answer({ answer: "x".repeat(5000) })).toContain("They have now expressed every idea: one; two.");
    });
    expect(server.last("POST", "reply").body.text).toHaveLength(4000);
    server.routes["POST /api/practice/p1/reply"] = fail("Closed");
    expect(await tools.check_answer({ answer: "y" })).toBe("That did not work: Closed");
  });

  it("reveals the idea only when allowed", async () => {
    const { server, tools } = await start({ "POST /api/practice/p1/reveal": practice({ history: [{ role: "tutor", text: "It moves." }] }) });
    await act(async () => expect(await tools.reveal_answer()).toBe("It moves."));
    server.routes["POST /api/practice/p1/reveal"] = practice({ history: [] });
    await act(async () => expect(await tools.reveal_answer()).toBe("Shown on screen."));
    server.routes["POST /api/practice/p1/reveal"] = fail("Too soon");
    expect(await tools.reveal_answer()).toBe("Not yet: Too soon. Encourage one more try.");
  });
});

describe("live facilitator", () => {
  const session = room({
    reference_audio_url: "/ref", reference_text: "Original",
    turns: [turn(0, { audio_url: "/one" }), turn(1, { transcript: "Typed only" }), turn(2, { transcript: undefined })],
  });
  const trace = {
    signed_url: "wss://f", brief: "Brief",
    points: [{ point_id: "p1", key_point_id: "k1", text: "Heat moves" }, { point_id: "p9", key_point_id: "gone", text: "?" }],
  };

  async function start(routes: Record<string, unknown> = {}) {
    installSpeech();
    const urls = stubUrls();
    const server = backend({ "POST /api/sessions/AB123/facilitator": trace, ...routes });
    const onDna = vi.fn();
    const onChange = vi.fn();
    const view = render(
      <>
        <ul><li id="kp-k1">row</li></ul>
        <FacilitatorCard session={session} dna={dna()} onDna={onDna} onChange={onChange} />
      </>,
    );
    await click("Start the facilitator");
    return { server, urls, onDna, onChange, view, tools: voice.session.clientTools };
  }

  it("connects and shows the call state", async () => {
    await start();
    expect(voice.session).toMatchObject({ signedUrl: "wss://f", dynamicVariables: { session_brief: "Brief" } });
    voice.set({ status: "connecting" });
    expect(body()).toContain("Connecting…");
    voice.set({ status: "connected" });
    expect(body()).toContain("Listening…");
    voice.set({ isSpeaking: true });
    expect(body()).toContain("The facilitator is speaking");
    await click("End conversation");
    voice.set({ status: "error" });
    expect(body()).toContain("Voice connection failed");
    voice.set({ message: "Gone" });
    expect(body()).toContain("Gone");
  });

  it("reads the report and reports problems to the agent", async () => {
    const { tools, server } = await start({ "GET /api/sessions/AB123/brief": { brief: "Report" } });
    expect(await tools.get_chain_report({})).toBe("Report");
    server.routes["GET /api/sessions/AB123/brief"] = fail("Locked");
    expect(await tools.get_chain_report({})).toBe("That did not work: Locked");
  });

  it("plays recordings to the end, one at a time", async () => {
    const { tools, urls, view } = await start({ "GET /ref": new Blob(["r"]), "GET /one": new Blob(["1"]) });
    for (const step of [-1, 4, 1.5, Number.NaN]) {
      expect(await tools.play_recording({ step })).toBe("There is no recording with that number.");
    }
    expect(await tools.play_recording({ step: 2 })).toBe("That version has no audio. The words were: Typed only");
    expect(await tools.play_recording({ step: 3 })).toBe("That version has no audio. The words were: not available");

    const first = tools.play_recording({ step: 0 });
    await flush();
    const second = tools.play_recording({ step: 1 });
    expect(await first).toBe("Played.");
    await flush();
    expect(FakeAudio.all.map((a) => a.playing)).toEqual([false, true]);
    FakeAudio.all[1].onended!();
    expect(await second).toBe("Played.");
    expect(urls.revoked.sort()).toEqual(urls.made.sort());

    const third = tools.play_recording({ step: 1 });
    await flush();
    view.unmount();
    expect(await third).toBe("Played.");
  });

  it("says when playback is blocked", async () => {
    const { tools, urls } = await start({ "GET /ref": new Blob(["r"]) });
    FakeAudio.blocked = true;
    expect(await tools.play_recording({ step: 0 })).toBe("That did not work: blocked");
    expect(urls.revoked).toEqual(urls.made);
  });

  it("highlights where an idea changed", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { tools } = await start();
    const row = document.getElementById("kp-k1")!;
    expect(await tools.show_change({ point_id: "p1" })).toBe("Highlighted on screen.");
    expect(row.className).toBe("flash");
    await tick(4000);
    expect(row.className).toBe("");
    expect(await tools.show_change({ point_id: "p9" })).toBe("There is no such key point.");
    expect(await tools.show_change({ point_id: "zz" })).toBe("There is no such key point.");
    vi.useRealTimers();
  });

  it("holds challenges until the group confirms them", async () => {
    vi.spyOn(Date, "now").mockReturnValue(1);
    const { tools, server, onDna } = await start({ "PUT /api/sessions/AB123/verdicts": dna() });
    const good = { point_id: "p1", step: 1, status: "partial", reason: "r".repeat(400) };
    for (const bad of [{ ...good, point_id: "zz" }, { ...good, step: 9 }, { ...good, status: "fine" }, { ...good, reason: undefined }]) {
      expect(await tools.propose_challenge(bad)).toBe("Give a key point, a turn, a status and a reason.");
    }
    await act(async () => {
      expect(await tools.propose_challenge(good)).toContain("Noted as pending");
      await tools.propose_challenge({ ...good, step: 2, reason: "second" });
    });
    expect(screen.getAllByText("Pending challenge:")).toHaveLength(2);
    expect(server.sent("PUT", "verdicts")).toHaveLength(0);
    await act(async () => screen.getAllByRole("button", { name: "Confirm" })[0].click());
    expect(server.last("PUT", "verdicts").body).toEqual({
      user_id: "u1", turn_id: "t1", key_point_id: "k1", status: "partial", reason: "r".repeat(300),
    });
    expect(onDna).toHaveBeenCalled();
    expect(screen.getAllByText("Pending challenge:")).toHaveLength(1);
    await click("Dismiss");
    expect(screen.queryByText("Pending challenge:")).toBeNull();
    expect(server.sent("PUT", "verdicts")).toHaveLength(1);
  });

  it("submits a spoken repair", async () => {
    const { tools, server, onChange } = await start({
      "POST /api/sessions/AB123/repairs": { score: 0.5, summary: "Half.", results: [{ status: "retained", note: "ok" }, { status: "omitted" }] },
    });
    await act(async () => {
      expect(await tools.submit_repair({ explanation: "All of it" })).toBe("Score 50 percent. Half. retained: ok; omitted: ");
    });
    expect(server.last("POST", "repairs").body).toMatchObject({ text: "All of it", consent: "false", kind: "group_repair" });
    expect(onChange).toHaveBeenCalled();
    server.routes["POST /api/sessions/AB123/repairs"] = { score: 1, results: [] };
    await act(async () => expect(await tools.submit_repair({})).toBe("Score 100 percent.  "));
  });
});

const pack = {
  turn_id: "t1", speaker: "Ana", voice_agent_available: true, agent_variables: { a: "b" },
  notes: { headline: "Head", explanation: "Explain", key_points: ["One"], check_question: "Check?" },
  videos: [{ url: "https://v/1", title: "Video", channel: "Chan" }, { url: "https://v/2", title: "Other", channel: null }],
};

describe("help with my turn", () => {
  const props = { code: "AB", turnId: "t1", userId: "u1", topic: "Heat" };

  it("starts a guided conversation", async () => {
    const server = backend({ "POST /api/practice": { id: "p7" } });
    render(<TutorPanel {...props} />);
    await click("Guide me to it");
    expect(server.calls[0].body).toEqual({ user_id: "u1", mode: "tutor", session_code: "AB", turn_id: "t1" });
    expect(window.location.hash).toBe("#/tutor/p7");
  });

  it("shows notes, chat and voice", async () => {
    backend({
      "POST /api/sessions/AB/turns/t1/tutor": pack,
      "GET http://localhost:4111/api/memory/threads/00000000-0000-0000-0000-000000000000/messages": {},
      "GET /api/tutor/signed-url": { signed_url: "w" },
    });
    vi.spyOn(crypto, "randomUUID").mockReturnValue("00000000-0000-0000-0000-000000000000");
    render(<TutorPanel {...props} />);
    await click("Open the tutor for my turn");
    expect(body()).toContain("Head");
    expect(screen.getByRole("link", { name: "Video" }).getAttribute("href")).toBe("https://v/1");
    expect(body()).toContain("· Chan");
    await click("Chat");
    await flush();
    expect(body()).toContain("Study tutor");
    await click("Voice");
    await click("Start voice tutor");
    expect(voice.session.dynamicVariables).toEqual({ a: "b" });
    await click("Notes");
    expect(body()).toContain("Check?");
  });

  it("keeps offline rooms away from cloud tools", async () => {
    backend({ "POST /api/sessions/AB/turns/t1/tutor": { ...pack, videos: [], voice_agent_available: false } });
    render(<TutorPanel {...props} offline />);
    await click("Open the tutor for my turn");
    expect(screen.queryByRole("button", { name: "Chat" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Voice" })).toBeNull();
    expect(body()).not.toContain("Watch");
  });

  it("shows why the tutor could not open", async () => {
    backend({ "POST /api/sessions/AB/turns/t1/tutor": fail("Not yet") });
    render(<TutorPanel {...props} />);
    await click("Open the tutor for my turn");
    expect(screen.getByRole("alert").textContent).toBe("Not yet");
  });
});
