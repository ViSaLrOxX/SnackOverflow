import { describe, test, expect, vi, beforeEach } from "vitest";
import { $, text, click, fill, flush, until, shows, load, backend, devices, reply, refuse, audio, buttonNamed, Player, Recognition } from "./harness.js";
import { sdk } from "./elevenlabs.js";
import { caps, consent, session, analysis, point, changed, step } from "./fixtures.js";

let kit;
beforeEach(() => { kit = devices(); });

async function open(doc = session(), extra = {}, tab = "reveal") {
  const server = backend({
    "GET /api/config": caps(),
    "GET /api/sessions/s1": doc,
    "GET /api/sessions/s1/egress": { egress: [] },
    "POST /api/sessions/s1/narrate": { reason: "no key", text: "spoken line" },
    "GET /api/sessions/s1/steps/0/audio": audio(),
    "GET /api/sessions/s1/steps/1/audio": audio(),
    "GET /api/sessions/s1/steps/2/audio": audio(),
    "GET /api/sessions/s1/steps/3/audio": audio(),
    ...extra,
  });
  const state = await load();
  state.enter(doc, tab);
  await flush();
  return { server, state };
}

const play = async () => { await flush(); Player.all.at(-1).onended(); await flush(); };

describe("results", () => {
  test("shows the first change, the timeline and the findings", async () => {
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = scrolled;
    await open();
    expect(text("first-banner")).toContain("First meaning change · Student 2 · ~0:05");
    expect(text("first-banner")).toContain("It creates heat.");
    expect(text("first-banner")).toContain("“moves” became “creates heat”");
    expect(text("hear-change")).toBe("Hear the change (play from 0:05)".replace("0:05", "~0:05"));
    click("hear-change");
    await flush();
    const player = Player.all.at(-1);
    player.listeners.loadedmetadata();
    expect(player.currentTime).toBeCloseTo(5.2);
    Object.defineProperty(player, "currentTime", { set() { throw new Error("not seekable"); } });
    expect(() => player.listeners.loadedmetadata()).not.toThrow();
    expect($("cell-p1-2").textContent).toBe("wrong (first)");
    expect(text("repair-finding")).toContain("Finding under discussion · Student 2");
    expect(text("repair-debrief")).toContain("One idea changed.");
    expect($("kp-list").children).toHaveLength(2);
    expect(text("vcard-0")).toContain("Original");
    expect(text("vcard-0")).toContain("Source recording · 0:12");
    expect(text("vdetail-1")).toContain("Quote found word for word");
    expect(text("vdetail-2")).toContain("not found in the transcript");
    expect(text("vdetail-3")).toContain("nothing to quote");
    expect(text("vdetail-2")).toContain("It matches the known mistake");
    expect(text("vdetail-3")).toContain("Not heard: heat, moves.");
    expect($("vdetail-2").hidden).toBe(false);
    expect($("vdetail-1").hidden).toBe(true);
    click("vtoggle-1");
    expect($("vtoggle-1").getAttribute("aria-expanded")).toBe("true");
    click("vtoggle-1");
    expect($("vtoggle-1").getAttribute("aria-expanded")).toBe("false");
    expect(text("vfrom-2")).toBe("Play from ~0:05");
    click("vfrom-2");
    click("vplay-0");
    await flush();
    expect(Player.all.at(-1).listeners.loadedmetadata).toBeUndefined();
    click("vopen-1");
    expect(text("finding")).toContain("Student 1: kept");
    expect(scrolled).toHaveBeenCalled();
    delete Element.prototype.scrollIntoView;
    click("vopen-1");
    click("cell-p2-0");
    expect($("verdict-go").disabled).toBe(true);
  });

  test("words the banner for changes without quotes or timing", async () => {
    const doc = session({
      steps: [step(), step(), step({ has_audio: false, transcript: "", duration: 0 }), step()],
      analysis: analysis([changed("p1", { quote: "", at: null, from: "", dropped: undefined }), point("p2")]),
    });
    const { state } = await open(doc);
    expect(text("first-banner")).toContain("Now says “creates heat”");
    expect($("hear-change")).toBeNull();
    expect($("vfrom-2")).toBeNull();
    expect($("vplay-2").disabled).toBe(true);
    expect(text("vdetail-2")).toContain("(no transcript)");
    state.enter(session({ analysis: analysis([changed("p1", { quote: "", to_phrase: "", introduced: ["uses", "work"] })]) }));
    expect(text("first-banner")).toContain("“moves” became “uses work”");
    expect(text("hear-change")).toContain("play from");
    state.enter(session({ analysis: analysis([changed("p1", { quote: "", to_phrase: "", introduced: undefined, at: undefined })]) }));
    expect(text("first-banner")).not.toContain("became");
    expect(text("hear-change")).toBe("Hear the change");
    expect(text("vfrom-2")).toBe("Play the change");
    click("vfrom-2");
    click("hear-change");
  });

  test("picks the earliest change and explains each kind of step", async () => {
    const long = "word ".repeat(60);
    const late = changed("p1", { step: 3, explanation: "Late.", quote: "" });
    const early = changed("p2", { step: 1, explanation: "Swapped the verb." });
    const odd = point("p3", { evidence: undefined });
    odd.steps[1] = { ...odd.steps[1], status: "weakened", negated: ["not"] };
    odd.steps[2] = { ...odd.steps[2], status: "weakened" };
    odd.steps[3] = { ...odd.steps[3], status: "unknown", overridden: true };
    const doc = session({ steps: [step({ transcript: long }), step(), step(), step()], analysis: analysis([late, early, odd], { note: "Cloud refused" }) });
    await open(doc);
    expect(text("first-banner")).toContain("Student 1");
    expect(text("summary")).toContain("Engine: offline. Cloud refused");
    expect(text("vdetail-0")).toContain("...");
    click("finding-p2");
    expect(text("vdetail-1")).toContain("Swapped the verb.");
    click("finding-p3");
    expect(text("vdetail-1")).toContain("A key word was negated.");
    expect(text("vdetail-2")).toContain("The meaning differs");
    expect(text("vdetail-3")).toContain("Set by a group verdict.");
    expect(text("cell-p3-3")).toBe("unknown *");
    expect($("cell-p3-3").classList.contains("verdict")).toBe(true);
  });

  test("filters the findings", async () => {
    const dropped = changed("p3", { to: "lost" });
    const unclear = point("p4", { source_issue: true });
    const disputed = point("p5");
    const doc = session({ disputes: ["p5"], analysis: analysis([changed(), point("p2"), dropped, unclear, disputed]) });
    await open(doc);
    const shown = () => [...$("findings").querySelectorAll("button")].map((b) => b.id.replace("finding-", ""));
    for (const [filter, ids] of [["survived", ["p2"]], ["changed", ["p1"]], ["dropped", ["p3"]], ["unclear", ["p4", "p5"]]]) {
      fill("filter", filter);
      $("filter").dispatchEvent(new Event("change"));
      expect(shown()).toEqual(ids);
    }
    expect(text("timeline")).toContain("the lecturer did not get this across");
    expect($("cell-p5-0").classList.contains("disputed")).toBe(true);
    click("cell-p4-1");
    expect(text("finding")).toContain("so no student is marked");
    fill("filter", "all");
    $("filter").dispatchEvent(new Event("change"));
    expect(shown()).toHaveLength(5);
  });

  test("says when nothing changed or nothing matches", async () => {
    await open(session({ analysis: analysis([point("p2")]) }));
    expect(text("banner")).toContain("No change found.");
    expect(text("repair-finding")).toContain("Every key point survived.");
    expect($("detail").children).toHaveLength(0);
    fill("filter", "dropped");
    $("filter").dispatchEvent(new Event("change"));
    expect(text("findings")).toBe("No findings match this filter.");
    expect($("voice-cards").children).toHaveLength(0);
  });

  test("leaves the finding out of the repair step when there is no quote", async () => {
    await open(session({ analysis: analysis([changed("p1", { quote: "" })]) }));
    expect($("repair-finding").querySelector(".say")).toBeNull();
  });

  test("shows the test question and replays the step", async () => {
    const doc = session({ analysis: analysis([changed("p1", { explanation: "Verb swapped.", test_question: "What moves?", expected_answer: "Heat." }), point("p2")]) });
    const { server } = await open(doc);
    expect(text("finding")).toContain("Verb swapped.");
    expect($("answer-text").hidden).toBe(true);
    click("show-answer");
    expect(text("answer-text")).toBe("Heat.");
    expect($("answer-text").hidden).toBe(false);
    click("replay");
    await play();
    expect(server.last("POST", "/api/sessions/s1/narrate").body.text).toBe("Between student 1 and student 2 the verb changed.");
    expect(kit.spoken).toEqual(["spoken line"]);
    expect(text("voice-msg")).toBe("Browser voice used (no key)");
    click("cell-p2-1");
    click("replay");
    await play();
    expect(server.sent("POST", "/api/sessions/s1/narrate")).toHaveLength(1);
  });

  test("hides a missing expected answer and skips silent steps", async () => {
    const doc = session({ steps: [step(), step({ has_audio: false }), step(), step()], analysis: analysis([changed("p1", { test_question: "Why?", expected_answer: undefined })]) });
    const { server } = await open(doc);
    expect(text("answer-text")).toBe("");
    click("cell-p1-1");
    click("replay");
    await flush();
    expect(server.sent("GET", "/api/sessions/s1/steps/1/audio")).toHaveLength(0);
  });

  test("sends challenges and keeps the reply on screen", async () => {
    const { server } = await open(session(), { "POST /api/sessions/s1/challenge": { reply: "Listen again." } });
    fill("challenge-text", "I disagree");
    click("challenge-go");
    await until(() => expect(text("challenge-out")).toBe("Listen again."));
    expect($("challenge-out").hidden).toBe(false);
    expect(server.last("POST", "/api/sessions/s1/challenge").body).toEqual({ point_id: "p1", message: "I disagree" });
    server.routes["POST /api/sessions/s1/challenge"] = refuse("Say more.");
    click("challenge-go");
    await until(() => expect(text("challenge-out")).toBe("Say more."));
  });

  test("applies, undoes and settles verdicts", async () => {
    const doc = session();
    doc.analysis.points[0].steps[2].overridden = true;
    const { server } = await open(doc, {
      "POST /api/sessions/s1/verdict": {}, "POST /api/sessions/s1/verdict/undo": {}, "POST /api/sessions/s1/resolve": {},
    });
    expect($("verdict-undo").hidden).toBe(false);
    fill("verdict-status", "lost");
    click("verdict-go");
    await flush();
    expect(server.last("POST", "/api/sessions/s1/verdict").body).toMatchObject({ point_id: "p1", step: 2, status: "lost" });
    click("verdict-undo");
    await flush();
    click("resolve-go");
    await flush();
    expect(server.sent("POST", "/api/sessions/s1/resolve")).toHaveLength(1);
    for (const [button, route] of [["verdict-go", "verdict"], ["verdict-undo", "verdict/undo"], ["resolve-go", "resolve"]]) {
      server.routes[`POST /api/sessions/s1/${route}`] = refuse(`${route} refused`);
      click(button);
      await shows("analyze-msg", `${route} refused`);
    }
  });

  test("confirms or dismisses pending challenges", async () => {
    const doc = session({ challenges: [
      { state: "done", point_id: "p1", message: "old" },
      { state: "pending", point_id: "p1", step: 2, status: "lost", message: "It was lost." },
      { state: "pending", point_id: "gone", message: "Unknown point." },
    ] });
    const { server } = await open(doc, { "POST /api/sessions/s1/challenges/1/confirm": {}, "POST /api/sessions/s1/challenges/2/dismiss": {} });
    expect(text("pending")).toContain("Idea p1: the group thinks Student 2 is lost");
    expect(text("pending")).toContain("gone");
    document.querySelectorAll(".pending-confirm")[0].click();
    await flush();
    expect(server.sent("POST", "/api/sessions/s1/challenges/1/confirm")).toHaveLength(1);
    document.querySelectorAll(".pending-dismiss")[1].click();
    await flush();
    expect(server.sent("POST", "/api/sessions/s1/challenges/2/dismiss")).toHaveLength(1);
    document.querySelectorAll(".pending-confirm")[1].click();
    await shows("analyze-msg", "no route");
    server.routes["POST /api/sessions/s1/challenges/1/dismiss"] = refuse("already settled");
    document.querySelectorAll(".pending-dismiss")[0].click();
    await shows("analyze-msg", "already settled");
  });

  test("dictates a challenge where the browser supports it", async () => {
    window.webkitSpeechRecognition = Recognition;
    await open();
    click("challenge-talk");
    Recognition.all.at(-1).hear("spoken doubt");
    expect($("challenge-text").value).toBe("spoken doubt");
  });

  test("has no dictation button without speech recognition", async () => {
    await open();
    expect($("challenge-talk")).toBeNull();
  });
});

describe("repair, questions and data", () => {
  test("checks the repair", async () => {
    const { server } = await open(session(), { "POST /api/sessions/s1/repair": { recovered: 1, total: 2, statuses: [
      { status: "survived", missing: [] }, { status: "lost", missing: ["power"] },
    ] } });
    fill("repair-text", "It moves heat.");
    click("repair-go");
    await shows("repair-out", "1 of 2 key points are back");
    expect(text("repair-out")).toContain("Idea p2: lost (not heard: power)");
    server.routes["POST /api/sessions/s1/repair"] = refuse("Write more.");
    click("repair-go");
    await until(() => expect(text("repair-out")).toBe("Write more."));
    click("to-reveal");
    expect($("panel-reveal").hidden).toBe(false);
  });

  test("answers typed and spoken questions", async () => {
    const { server } = await open(session(), { "POST /api/sessions/s1/ask": { reply: "Because of the verb." } });
    fill("ask-text", "  ");
    click("ask-go");
    await flush();
    expect(server.sent("POST", "/api/sessions/s1/ask")).toHaveLength(0);
    fill("ask-text", "Why?");
    click("ask-go");
    await shows("ask-out", "Because of the verb.");
    expect(server.last("POST", "/api/sessions/s1/ask").body).toEqual({ question: "Why?", point_id: "p1" });
    click("ask-mic");
    expect(text("ask-out")).toContain("no speech recognition");
    window.SpeechRecognition = Recognition;
    click("ask-mic");
    Recognition.all.at(-1).onerror();
    expect(text("ask-out")).toBe("Could not hear that. Type the question instead.");
    Recognition.all.at(-1).hear("And why now?");
    await until(() => expect(server.last("POST", "/api/sessions/s1/ask").body.question).toBe("And why now?"));
    server.routes["POST /api/sessions/s1/ask"] = refuse("Compare first.");
    click("ask-go");
    await shows("ask-out", "Compare first.");
  });

  test("asks about the first change, or nothing, when no finding is selected", async () => {
    const { server, state } = await open(session(), { "POST /api/sessions/s1/ask": { reply: "ok" } });
    state.sel = null;
    click("ask-go");
    await shows("ask-out", "ok");
    expect(server.last("POST", "/api/sessions/s1/ask").body.point_id).toBe("p1");
    state.enter(session({ analysis: null }));
    click("ask-go");
    await flush();
    expect(server.last("POST", "/api/sessions/s1/ask").body.point_id).toBe("");
  });

  test("plays the debrief with ElevenLabs", async () => {
    const { server, state } = await open(session(), { "POST /api/sessions/s1/narrate": audio() });
    click("debrief");
    await play();
    expect(text("voice-msg")).toBe("Spoken by ElevenLabs");
    await play();
    expect(server.sent("POST", "/api/sessions/s1/narrate").map((c) => c.body.text)).toEqual(["One idea changed.", "Between student 1 and student 2 the verb changed."]);
    click("repair-play");
    await flush();
    const first = Player.all.at(-1);
    expect(state.audio()).toBe(first);
    click("sample-debrief");
    expect(first.paused).toBe(true);
    expect(state.audio()).toBeNull();
  });

  test("reads aloud with the most natural local voice at a gentler pace", async () => {
    const { server } = await open();
    const heard = [];
    const voices = [{ name: "Alex", lang: "en-US" }, { name: "Aria Online (Natural)", lang: "en_GB" }, { name: "Anna", lang: "de-DE" }];
    vi.stubGlobal("speechSynthesis", { getVoices: () => voices, speak: (u) => { heard.push(u); u.onend(); } });
    click("debrief");
    await until(() => expect(heard.length).toBeGreaterThan(0));
    expect(heard[0].voice.name).toBe("Aria Online (Natural)");
    expect(heard[0].rate).toBe(0.95);
    heard.length = 0;
    voices.splice(1, 1);
    click("debrief");
    await until(() => expect(heard.length).toBeGreaterThan(0));
    expect(heard[0].voice.name).toBe("Alex");
    heard.length = 0;
    voices.splice(0, voices.length, { name: "Daniel", lang: "en-GB" }, { name: "Sam", lang: "en_US" });
    click("debrief");
    await until(() => expect(heard.length).toBeGreaterThan(0));
    expect(heard[0].voice.name).toBe("Sam");
    heard.length = 0;
    voices.splice(0, voices.length, { name: "Daniel", lang: "en-GB" });
    click("debrief");
    await until(() => expect(heard.length).toBeGreaterThan(0));
    expect(heard[0].voice.name).toBe("Daniel");
    heard.length = 0;
    voices.length = 0;
    click("debrief");
    await until(() => expect(heard.length).toBeGreaterThan(0));
    expect(heard[0].voice).toBeUndefined();
    expect(server.sent("POST", "/api/sessions/s1/narrate").length).toBeGreaterThan(0);
  });

  test("falls back when speech is unavailable or playback fails", async () => {
    const { server, state } = await open();
    vi.stubGlobal("speechSynthesis", undefined);
    delete window.speechSynthesis;
    click("debrief");
    await until(() => expect(server.sent("POST", "/api/sessions/s1/narrate")).toHaveLength(2));
    server.routes["POST /api/sessions/s1/narrate"] = audio();
    Player.fail = true;
    click("debrief");
    await until(() => expect(server.sent("POST", "/api/sessions/s1/narrate")).toHaveLength(4));
    Player.fail = false;
    click("debrief");
    await flush();
    Player.all.at(-1).onerror();
    await until(() => expect(server.sent("POST", "/api/sessions/s1/narrate")).toHaveLength(6));
    state.enter(session({ analysis: null }));
    click("debrief");
    expect(text("voice-msg")).toBe("Run the comparison first.");
  });

  test("says why a debrief or the sample could not be played", async () => {
    const { server } = await open(session({ sample: true }), { "POST /api/sessions/s1/narrate": refuse("Voice is switched off.") });
    click("debrief");
    await shows("voice-msg", "Voice is switched off.");
    server.routes["GET /sample/debrief.wav"] = refuse("gone", 404);
    click("sample-debrief");
    await shows("voice-msg", "Could not play the sample debrief.");
    expect(Player.all).toHaveLength(0);
  });

  test("lets go of the sound it has finished with", async () => {
    await open(session({ sample: true }), { "GET /sample/debrief.wav": audio() });
    click("sample-debrief");
    await flush();
    click("sample-debrief");
    await flush();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:sound");
  });

  test("plays the recorded sample debrief", async () => {
    await open(session({ sample: true }), { "GET /sample/debrief.wav": audio() });
    click("sample-debrief");
    await play();
    expect(Player.all.at(-1).src).toBe("blob:sound");
  });

  test("lists what left the laptop", async () => {
    const { server, state } = await open(session(), { "GET /api/sessions/s1/egress": { egress: [{ ts: 0, service: "Gemini", purpose: "analysis", bytes: 42 }] } });
    state.enter(session());
    click("debrief");
    await shows("egress", "Gemini: analysis (42 bytes)");
  });

  test("asks for the host's name before clearing a room chain, and says why it was refused", async () => {
    const { server } = await open(session({ private: true }), { "DELETE /api/sessions/s1?host=Dr%20Rao": refuse("only the host") });
    vi.stubGlobal("confirm", vi.fn(() => true));
    vi.stubGlobal("prompt", vi.fn(() => null));
    click("wipe");
    await flush();
    expect(server.calls.filter((c) => c.method === "DELETE")).toHaveLength(0);
    vi.stubGlobal("prompt", vi.fn(() => "Dr Rao"));
    click("wipe");
    await shows("wipe-msg", "only the host");
  });

  const KEY = "abcdefghij_ABCDEFGHIJ-12";
  const deletes = (server) => server.calls.filter((c) => c.method === "DELETE");

  async function room(answer, typed = null) {
    localStorage.clear();
    const out = await open(session({ private: true }), { "DELETE /api/sessions/s1": answer, "DELETE /api/sessions/s1?host=Dr%20Rao": answer });
    vi.stubGlobal("confirm", vi.fn(() => true));
    vi.stubGlobal("prompt", vi.fn(() => typed));
    vi.spyOn(console, "error").mockImplementation(() => {});
    return out;
  }

  test("sends a typed host key in a header and never in the address", async () => {
    const { server } = await room({ deleted: true }, `  ${KEY} `);
    click("wipe");
    await flush();
    expect(deletes(server).map((c) => [c.url, c.headers["X-Host-Key"]])).toEqual([["/api/sessions/s1", KEY]]);
  });

  test("uses the host keys kept in this browser", async () => {
    const { server } = await room({ deleted: true });
    localStorage.setItem("wc-host-keys", JSON.stringify([KEY, "other"]));
    click("wipe");
    await flush();
    expect(deletes(server)[0].headers["X-Host-Key"]).toBe(`${KEY},other`);
    expect(prompt).not.toHaveBeenCalled();
  });

  test("asks for the key when the kept ones are refused, but not after other failures", async () => {
    const { server } = await room(refuse("a room chain can only be removed with the room's host key", 403));
    localStorage.setItem("wc-host-keys", JSON.stringify([KEY]));
    click("wipe");
    await shows("wipe-msg", "host key");
    expect(prompt).toHaveBeenCalledTimes(1);
    server.routes["DELETE /api/sessions/s1"] = refuse("the database cannot be reached", 503);
    click("wipe");
    await shows("wipe-msg", "database");
    expect(prompt).toHaveBeenCalledTimes(1);
  });

  test("asks for the key when the kept ones cannot be read", async () => {
    const { server } = await room({ deleted: true });
    localStorage.setItem("wc-host-keys", "not json");
    click("wipe");
    await flush();
    expect(prompt).toHaveBeenCalledTimes(1);
    expect(deletes(server)).toHaveLength(0);
  });

  test("downloads the report and clears the chain after asking", async () => {
    const reload = vi.fn();
    const { server } = await open(session(), { "GET /api/sessions/s1/report": { title: "x" }, "DELETE /api/sessions/s1": {} });
    const saved = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    click("report");
    await until(() => expect(saved).toHaveBeenCalled());
    expect(saved.mock.contexts[0].download).toBe("whisper-chain-report.json");
    vi.stubGlobal("confirm", vi.fn(() => false));
    click("wipe");
    expect(server.sent("DELETE", "/api/sessions/s1")).toHaveLength(0);
    vi.stubGlobal("confirm", vi.fn(() => true));
    vi.spyOn(console, "error").mockImplementation(() => {});
    click("wipe");
    await flush();
    expect(server.sent("DELETE", "/api/sessions/s1")).toHaveLength(1);
  });
});

describe("live facilitator", () => {
  const ready = async (extra = {}, doc) => {
    const full = doc || session({ consent: consent({ given: true, names: ["Ana"], elevenlabs: true }) });
    const out = await open(full, { "POST /api/sessions/s1/agent": { signed_url: "wss://agent", brief: "brief" }, ...extra });
    out.state.caps = caps({ elevenlabs: true, elevenlabs_agent: true });
    out.state.enter(full);
    return out;
  };
  const connect = async () => {
    click("agent");
    await until(() => expect(text("voice-state")).toBe("Connected"));
    return sdk.sessions.at(-1);
  };

  test("is hidden without an agent or consent", async () => {
    const { state } = await open();
    expect($("agent").hidden).toBe(true);
    state.caps = caps({ elevenlabs_agent: true });
    state.enter(session());
    expect($("agent").hidden).toBe(true);
  });

  test("connects, logs both sides, mutes and ends", async () => {
    await ready();
    expect($("agent").hidden).toBe(false);
    click("agent");
    expect(text("voice-state")).toBe("Connecting");
    const live = await (async () => { await until(() => expect(text("voice-state")).toBe("Connected")); return sdk.sessions[0]; })();
    expect(live.options).toMatchObject({ signedUrl: "wss://agent", dynamicVariables: { session_brief: "brief" } });
    live.options.onMessage({ source: "ai", message: "Hello" });
    live.options.onMessage({ source: "user", message: "Hi" });
    live.options.onError("glitch");
    expect(text("voice-log")).toBe("Facilitator: HelloGroup: HiProblem: glitch");
    click("agent-mute");
    expect(text("agent-mute")).toBe("Unmute");
    click("agent-mute");
    expect(text("agent-mute")).toBe("Mute");
    expect(live.conversation.muted).toEqual([true, false]);
    click("agent-end");
    expect(live.conversation.ended).toBe(1);
    expect($("agent").hidden).toBe(false);
    live.options.onMessage({ source: "ai", message: "late" });
    live.options.onError("late");
    live.options.onDisconnect();
    expect(text("voice-log")).not.toContain("late");
    click("agent-mute");
  });

  test("notices when the other side hangs up", async () => {
    await ready();
    const live = await connect();
    live.options.onDisconnect();
    expect(text("voice-log")).toBe("Conversation ended");
    expect($("agent").hidden).toBe(false);
  });

  test("ends the conversation when another chain is opened", async () => {
    const { state } = await ready();
    const live = await connect();
    state.enter(session({ id: "s2" }));
    expect(live.conversation.ended).toBe(1);
    expect($("agent-end").hidden).toBe(true);
  });

  test("gives up on a connection that was cancelled early", async () => {
    await ready();
    click("agent");
    click("agent-end");
    await flush(20);
    expect(sdk.sessions).toHaveLength(0);
  });

  test("closes a connection that arrives after cancelling", async () => {
    await ready();
    let arrive;
    sdk.next = (_, conversation) => new Promise((done) => { arrive = () => done(conversation); });
    click("agent");
    await until(() => expect(sdk.sessions).toHaveLength(1));
    click("agent-end");
    arrive();
    await flush();
    expect(sdk.sessions[0].conversation.ended).toBe(1);
    expect(text("voice-state")).toBe("");
  });

  test.each([
    [Object.assign(new Error("no"), { name: "NotAllowedError" }), "The microphone is blocked."],
    [new Error("socket closed"), "socket closed"],
    [undefined, "Could not start the conversation."],
    [{}, "Could not start the conversation."],
  ])("explains a failed start (%#)", async (error, message) => {
    await ready();
    sdk.next = () => Promise.reject(error);
    click("agent");
    await shows("voice-msg", message);
    expect($("agent").hidden).toBe(false);
  });

  test("ignores a failure after cancelling", async () => {
    let fail;
    await ready({ "POST /api/sessions/s1/agent": () => new Promise((_, no) => { fail = no; }) });
    click("agent");
    await flush();
    click("agent-end");
    fail(new Error("late"));
    await flush();
    expect(text("voice-msg")).toBe("");
  });

  test("answers the agent's tool calls", async () => {
    const scrolled = vi.fn();
    const doc = session({
      consent: consent({ given: true, names: ["Ana"], elevenlabs: true }),
      steps: [step(), step({ has_audio: false }), step(), step()],
      analysis: analysis([changed(), point("p2"), point("p3", { source_issue: true })]),
    });
    const { server, state } = await ready({
      "GET /api/sessions/s1/brief": { brief: "the report" },
      "POST /api/sessions/s1/challenge": {},
      "POST /api/sessions/s1/repair": { recovered: 1, total: 2, statuses: [{ status: "survived", missing: [] }, { status: "lost", missing: ["power"] }] },
    }, doc);
    const idle = state.voiceTools();
    const quiet = idle.play_recording({ step: 0 });
    await play();
    await expect(quiet).resolves.toBe("Played Lecturer.");
    const live = await connect();
    const tools = live.options.clientTools;
    await expect(tools.get_chain_report()).resolves.toBe("the report");
    await expect(tools.play_recording({ step: 9 })).rejects.toThrow("There is no step 9.");
    await expect(tools.play_recording({ step: -1 })).rejects.toThrow("no step");
    await expect(tools.play_recording({ step: 1 })).resolves.toBe("There is no recording for Student 1.");
    const playing = tools.play_recording({ step: "2" });
    await flush();
    click("agent-mute");
    expect(live.conversation.muted).toEqual([true]);
    await play();
    await expect(playing).resolves.toBe("Played Student 2.");
    expect(live.conversation.muted).toEqual([true, true]);
    server.routes["GET /api/sessions/s1/steps/3/audio"] = () => { throw new TypeError("offline"); };
    click("agent-mute");
    await expect(tools.play_recording({ step: 3 })).rejects.toThrow("offline");
    expect(live.conversation.muted.at(-1)).toBe(false);
    await expect(tools.show_change({ point_id: "zz" })).rejects.toThrow("There is no key point zz.");
    await expect(tools.show_change({ point_id: "p2" })).resolves.toBe("No change is marked for this point.");
    await expect(tools.show_change({ point_id: "p3" })).resolves.toContain("lecturer's recording did not");
    await expect(tools.show_change({ point_id: "p1" })).resolves.toBe("Showing p1: first changed at Student 2, wrong.");
    Element.prototype.scrollIntoView = scrolled;
    await tools.show_change({ point_id: "p1" });
    expect(scrolled).toHaveBeenCalled();
    delete Element.prototype.scrollIntoView;
    await expect(tools.propose_challenge({ point_id: "p1", step: 2, reason: "hm", status: "lost" })).resolves.toContain("Recorded as pending.");
    expect(server.last("POST", "/api/sessions/s1/challenge").body).toEqual({ point_id: "p1", message: "hm", source: "voice", step: 2, status: "lost" });
    await expect(tools.submit_repair({ explanation: "fixed" })).resolves.toBe("p1: survived\np2: lost, not heard: power");
    expect($("repair-text").value).toBe("fixed");
    expect(text("voice-log")).toContain("Repair saved and checked");
    state.enter(session({ analysis: null }));
    await expect(state.voiceTools().show_change({ point_id: "p1" })).rejects.toThrow("no key point");
  });
});
