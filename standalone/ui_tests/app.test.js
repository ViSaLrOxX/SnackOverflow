import { describe, test, expect, vi, beforeEach, afterEach } from "vitest";
import { $, text, click, fill, flush, until, shows, load, backend, devices, reply, refuse, audio, buttonNamed, Player, Recorder, Recognition } from "./harness.js";
import { sdk } from "./elevenlabs.js";
import { caps, consent, session, empty, analysis, point, changed, step } from "./fixtures.js";

let kit;
beforeEach(() => { kit = devices(); });
afterEach(() => { vi.useRealTimers(); });

const base = (doc = session(), extra = {}) => ({
  "GET /api/config": caps(),
  "POST /api/sample": doc,
  "GET /api/sessions/s1": doc,
  "GET /api/sessions/s1/egress": { egress: [] },
  ...extra,
});

async function open(doc = session(), extra = {}, options) {
  const server = backend(base(doc, extra));
  const state = await load(options);
  state.enter(doc, "reveal");
  await flush();
  return { server, state };
}

describe("capabilities", () => {
  test("says when only offline analysis is possible", async () => {
    backend({ "GET /api/config": caps() });
    await load();
    expect(text("caps")).toContain("No Gemini key");
    expect(text("caps")).toContain("browser voice");
    expect(text("caps")).not.toContain("No key for");
    expect($("live-check").disabled).toBe(true);
    expect($("live-check").title).toContain("GEMINI_API_KEY");
  });

  test("lists the keys found and the missing ones", async () => {
    backend({ "GET /api/config": caps({ gemini: true, groq: true, cohere: true, elevenlabs: true }) });
    await load();
    expect(text("caps")).toContain("Gemini key found (g-model).");
    expect(text("caps")).toContain("Cohere key found.");
    expect(text("caps")).toContain("No key for Mistral, Cloudflare, OpenRouter.");
    expect($("live-check").disabled).toBe(false);
    expect($("live-check").title).toBe("");
  });

  test("lists nothing as missing when every key is present", async () => {
    const all = Object.fromEntries(["gemini", "groq", "mistral", "cloudflare", "cohere", "openrouter", "elevenlabs"].map((k) => [k, true]));
    backend({ "GET /api/config": caps(all) });
    await load();
    expect(text("caps")).not.toContain("No key for");
    expect(text("caps")).not.toContain("browser voice");
  });

  test("hides the key check in offline only mode", async () => {
    backend({ "GET /api/config": caps({ offline_only: true }) });
    await load();
    expect(text("caps")).toContain("Offline only mode is on");
    expect($("live-check").hidden).toBe(true);
  });

  test("checks the live key with the page token", async () => {
    const server = backend({ "GET /api/config": caps({ gemini: true }), "POST /api/live-check": { ok: true, detail: "ok with g-model" } });
    await load();
    click("live-check");
    await shows("live-msg", "ok with g-model");
    expect(server.last("POST", "/api/live-check").headers["X-Whisper-Token"]).toBe("__LIVE_TOKEN__");
    expect($("live-msg").className).toBe("msg");
    server.routes["POST /api/live-check"] = { ok: false, detail: "HTTP 403" };
    click("live-check");
    await shows("live-msg", "HTTP 403");
    expect($("live-msg").className).toBe("msg error");
    server.routes["POST /api/live-check"] = refuse(undefined, 500);
    click("live-check");
    await shows("live-msg", "request failed");
  });

  test("works without a page token and reports plain text failures", async () => {
    const server = backend({ "GET /api/config": caps({ gemini: true }), "POST /api/live-check": reply("nope", { status: 500, type: "text/plain" }) });
    await load({ token: false });
    click("live-check");
    await shows("live-msg", "request failed");
    expect(server.last("POST", "/api/live-check").headers["X-Whisper-Token"]).toBe("");
    server.routes["POST /api/live-check"] = reply("x", { type: null });
    click("live-check");
    await flush();
    expect($("live-msg").className).toBe("msg error");
  });
});

describe("navigation", () => {
  test("switches tabs and focuses the title", async () => {
    backend({ "GET /api/config": caps(), "GET /api/dashboard": { sessions: 0, hardest_step: null, points: [] } });
    await load();
    for (const tab of ["reveal", "repair", "arena", "record"]) {
      click(`tab-${tab}`);
      expect($(`panel-${tab}`).hidden).toBe(false);
      expect($(`tab-${tab}`).getAttribute("aria-selected")).toBe("true");
    }
    click("tab-arena");
    click("hero-start");
    expect($("panel-record").hidden).toBe(false);
    expect(document.activeElement.id).toBe("title");
    click("tab-class");
    await shows("class-summary", "0 chains compared.");
    expect($("class-empty").hidden).toBe(false);
    expect($("class-table").hidden).toBe(true);
  });

  test("shows the class table", async () => {
    const server = backend({
      "GET /api/config": caps(),
      "GET /api/dashboard": { sessions: 1, hardest_step: 0, points: [
        { text: "Heat moves", sessions: 1, drifted: 1, rate: 1, usual_step: 2, usual_kind: "distorted" },
        { text: "Power", sessions: 1, drifted: 0, rate: 0, usual_step: null, usual_kind: null },
      ] },
    });
    await load();
    click("tab-class");
    await shows("class-summary", "1 chain compared. Most first changes happen at the lecturer.");
    const rows = [...$("class-table").tBodies[0].rows].map((r) => [...r.cells].map((c) => c.textContent));
    expect(rows).toEqual([["Heat moves", "1", "1 (100%)", "student 2", "distorted"], ["Power", "1", "0 (0%)", "-", "-"]]);
    server.routes["GET /api/dashboard"] = { sessions: 2, hardest_step: 3, points: [] };
    click("tab-class");
    await shows("class-summary", "2 chains compared. Most first changes happen at student 3.");
    server.routes["GET /api/dashboard"] = refuse("down");
    click("tab-class");
    await flush();
    expect(text("class-summary")).toContain("2 chains");
  });

  test("tells the reader when the timeline can be swiped", async () => {
    let observed;
    vi.stubGlobal("ResizeObserver", class { constructor(fn) { this.fn = fn; } observe(el) { observed = { el, fn: this.fn }; } });
    backend({ "GET /api/config": caps() });
    await load();
    expect(observed.el.id).toBe("timeline");
    Object.defineProperty($("timeline"), "scrollWidth", { configurable: true, value: 900 });
    Object.defineProperty($("timeline"), "clientWidth", { configurable: true, value: 300 });
    observed.fn();
    expect($("timeline-hint").hidden).toBe(false);
    Object.defineProperty($("timeline"), "scrollWidth", { configurable: true, value: 300 });
    window.dispatchEvent(new Event("resize"));
    expect($("timeline-hint").hidden).toBe(true);
  });

  test("works without a resize observer", async () => {
    vi.stubGlobal("ResizeObserver", undefined);
    delete window.ResizeObserver;
    backend({ "GET /api/config": caps() });
    await load();
    expect($("timeline-hint").hidden).toBe(true);
  });
});

describe("starting a chain", () => {
  test("opens the sample and reports failures", async () => {
    const server = backend(base(session({ sample: true, instructions: undefined })));
    await load();
    server.routes["POST /api/sample"] = refuse("no samples");
    click("sample");
    await shows("setup-msg", "no samples");
    server.routes["POST /api/sample"] = session({ sample: true, instructions: "" });
    click("sample");
    await shows("reveal-title", "Heat pumps");
    expect($("sample-tag").hidden).toBe(false);
    expect($("sample-debrief").hidden).toBe(false);
    expect($("chain").hidden).toBe(false);
    expect(text("instr-show")).toBe("");
  });

  test("loads the example, starts a chain and fills the transcripts", async () => {
    const doc = empty();
    const demo = { title: "Demo", key_points: "A\nB", transcripts: ["one", "two"] };
    const server = backend(base(doc, {
      "GET /api/demo": demo,
      "POST /api/sessions": doc,
      "PUT /api/sessions/s1/steps/0/transcript": {},
      "PUT /api/sessions/s1/steps/1/transcript": {},
    }));
    await load();
    click("demo");
    await shows("setup-msg", "Example loaded.");
    expect($("keypoints").value).toBe("A\nB");
    click("start");
    await shows("setup-msg", "Chain started.");
    expect(server.last("POST", "/api/sessions").body).toMatchObject({ title: "Demo", students: 4 });
    expect($("fill-demo")).not.toBeNull();
    click("start");
    await flush();
    expect(document.querySelectorAll("#fill-demo")).toHaveLength(1);
    server.routes["PUT /api/sessions/s1/steps/1/transcript"] = refuse("too long");
    click("fill-demo");
    await shows("setup-msg", "too long");
    server.routes["PUT /api/sessions/s1/steps/1/transcript"] = {};
    server.routes["GET /api/sessions/s1"] = session({ analysis: null });
    click("fill-demo");
    await until(() => expect($("fill-demo")).toBeNull());
    expect($("tr-0").value).toBe("A heat pump moves heat.");
  });

  test("offers no example transcripts for edited key points and reports a refused chain", async () => {
    const server = backend(base(empty(), { "GET /api/demo": { title: "D", key_points: "A", transcripts: [] }, "POST /api/sessions": refuse("Add a key point.") }));
    await load();
    click("start");
    await shows("setup-msg", "Add a key point.");
    server.routes["POST /api/sessions"] = empty();
    click("start");
    await shows("setup-msg", "Chain started.");
    expect($("fill-demo")).toBeNull();
    click("demo");
    await shows("setup-msg", "Example loaded.");
    fill("keypoints", "mine");
    click("start");
    await shows("setup-msg", "Chain started.");
    expect($("fill-demo")).toBeNull();
  });

  test("builds a practice chain from notes", async () => {
    const server = backend(base(session(), { "POST /api/lecture": refuse("Paste more.") }));
    await load();
    click("lecture-go");
    await shows("lecture-msg", "Paste more.");
    server.routes["POST /api/lecture"] = session();
    click("lecture-go");
    await until(() => expect($("panel-reveal").hidden).toBe(false));
    expect(text("lecture-msg")).toBe("");
  });

  function pick(file) {
    Object.defineProperty($("upload-file"), "files", { configurable: true, value: file ? [file] : [] });
  }

  test("scans uploads", async () => {
    const result = (extra) => ({ flagged: false, message: "ok", flags: [], stages: [], caveat: "Only a check.", text: "", ...extra });
    const server = backend(base(session()));
    await load();
    pick(null);
    click("upload-go");
    await shows("lecture-msg", "Choose a file first.");
    pick(new File(["notes"], "notes.txt"));
    server.routes["POST /api/scan"] = result({ text: "extracted words", stages: [
      { stage: "local scan" }, { stage: "web search", done: false }, { stage: "final", result: "clear" },
    ] });
    click("upload-go");
    await shows("lecture-msg", "check it and build a chain");
    expect(server.last("POST", "/api/scan").body).toEqual({ filename: "notes.txt", data: "bm90ZXM=", web_consent: false });
    expect($("lecture-notes").value).toBe("extracted words");
    expect(text("scan-stages")).toBe("Local scan: done. Web search: skipped.  Final scan: clear.");
    server.routes["POST /api/scan"] = result({ stages: [{ stage: "local scan", nsfw_note: "No images." }, { stage: "web search", done: true, note: "Two pages." }] });
    click("upload-go");
    await shows("lecture-msg", "no text to build a chain from");
    expect(text("scan-stages")).toBe("Local scan: done. No images. Web search: done. Two pages.");
    server.routes["POST /api/scan"] = result({ flagged: true, status: "flagged", message: "Looks copied.", flags: [{ detail: "Copyright line" }] });
    click("upload-go");
    await shows("lecture-msg", "This upload was not loaded. Looks copied. The text already in the box has not changed.");
    expect(text("scan-head")).toBe("Flagged for review");
    expect(text("scan-list")).toBe("Copyright line");
    server.routes["POST /api/scan"] = result({ status: "partial", message: "One picture was not checked.", text: "slide words", truncated: true,
      notices: [{ detail: "Overlaps with an earlier upload" }] });
    click("upload-go");
    await shows("lecture-msg", "This upload has not passed, so nothing was loaded.");
    expect(text("scan-head")).toBe("Partly checked");
    expect(text("scan-list")).toBe("Overlaps with an earlier upload");
    expect($("lecture-notes").value).toBe("extracted words");
    click("upload-anyway");
    expect($("lecture-notes").value).toBe("slide words");
    expect($("upload-anyway").hidden).toBe(true);
    expect(text("lecture-msg")).toContain("Only the first 30000 characters were loaded.");
    fill("lecture-notes", "");
    server.routes["POST /api/scan"] = result({ status: "unchecked", message: "No image check ran." });
    click("upload-go");
    await shows("lecture-msg", "This upload has not passed, so nothing was loaded. No image check ran.");
    expect(text("lecture-msg")).not.toContain("already in the box");
    expect(text("scan-head")).toBe("Images not checked");
    expect($("upload-anyway").hidden).toBe(true);
    server.routes["POST /api/scan"] = refuse("Too big.");
    click("upload-go");
    await shows("lecture-msg", "Too big.");
  });

  test("reports a file that cannot be read", async () => {
    backend(base());
    await load();
    vi.stubGlobal("FileReader", class { readAsDataURL() { this.onerror(); } });
    pick(new File(["x"], "x.txt"));
    click("upload-go");
    await shows("lecture-msg", "could not read that file");
  });
});

describe("consent and transcripts", () => {
  test("records consent and shows where data may go", async () => {
    const doc = empty();
    const after = empty({ consent: consent({ given: true, names: ["Ana", "Ben"], gemini: true }) });
    const server = backend(base(doc, { "POST /api/sessions/s1/consent": refuse("Name who agreed.") }));
    const state = await load();
    state.enter(doc);
    click("save-consent");
    await shows("consent-msg", "Name who agreed.");
    server.routes["POST /api/sessions/s1/consent"] = {};
    server.routes["GET /api/sessions/s1"] = after;
    fill("names", " Ana , Ben ,, ");
    $("c-gemini").checked = true;
    click("save-consent");
    await shows("consent-msg", "Consent recorded.");
    expect(server.last("POST", "/api/sessions/s1/consent").body).toMatchObject({ names: ["Ana", "Ben"], gemini: true, groq: false });
    expect(text("mode")).toBe("Cloud allowed");
    expect(text("foot-state")).toBe("Cloud use allowed for Ana, Ben");
    expect(text("consent-state")).toBe("Recorded for Ana, Ben");
  });

  test.each(["openrouter", "elevenlabs", "groq", "mistral", "cloudflare", "cohere"])("marks %s consent as cloud use", async (name) => {
    backend(base());
    const state = await load();
    state.enter(empty({ consent: consent({ given: true, names: ["Ana"], [name]: true }) }));
    expect(text("mode")).toBe("Cloud allowed");
  });

  test("stays local when consent covers no analysis service", async () => {
    backend(base());
    const state = await load();
    state.enter(empty({ consent: consent({ given: true, names: ["Ana"], crawl: true }) }));
    expect(text("mode")).toBe("Local mode");
    expect($("c-crawl").checked).toBe(true);
  });

  test("saves a typed transcript", async () => {
    const doc = empty();
    const server = backend(base(doc, { "PUT /api/sessions/s1/steps/1/transcript": {} }));
    const state = await load();
    state.enter(doc);
    expect(text("card-1")).toContain("hears only Lecturer");
    fill("tr-1", "typed");
    click("save-1");
    await shows("tm-1", "Saved");
    expect(server.last("PUT", "/api/sessions/s1/steps/1/transcript").body).toEqual({ text: "typed" });
    state.enter(doc);
    server.routes["PUT /api/sessions/s1/steps/1/transcript"] = refuse("Too long.");
    click("save-1");
    await shows("tm-1", "Too long.");
  });

  test.each([
    ["gemini", { gemini: true, elevenlabs: true }, "Gemini"],
    ["elevenlabs", { elevenlabs: true }, "ElevenLabs"],
  ])("transcribes with %s", async (provider, keys, label) => {
    const doc = session({ analysis: null, consent: consent({ given: true, names: ["Ana"], ...keys }) });
    const server = backend(base(doc, { "GET /api/config": caps(keys), "POST /api/sessions/s1/steps/0/transcribe": { text: "heard" } }));
    const state = await load();
    state.enter(doc);
    expect(text("tx-0")).toBe(`Transcribe with ${label}`);
    click("tx-0");
    expect(text("tm-0")).toBe(`Sending this recording to ${label}...`);
    await shows("tm-0", "Transcribed");
    expect($("tr-0").value).toBe("heard");
    expect(server.last("POST", "/api/sessions/s1/steps/0/transcribe").body).toEqual({ provider });
    server.routes["POST /api/sessions/s1/steps/0/transcribe"] = refuse("quota");
    click("tx-0");
    await shows("tm-0", "quota");
  });

  test("offers no transcription without a consented provider", async () => {
    backend(base(session(), { "GET /api/config": caps({ gemini: true }) }));
    const state = await load();
    state.enter(session());
    expect($("tx-0")).toBeNull();
    expect($("audio-0").src).toContain("/api/sessions/s1/steps/0/audio?t=");
  });

  test("goes to the result or runs the comparison", async () => {
    const done = session();
    const { server, state } = await open(empty(), { "POST /api/sessions/s1/analyze": refuse("Transcripts missing.") });
    click("go-reveal");
    await shows("analyze-msg", "Transcripts missing.");
    server.routes["POST /api/sessions/s1/analyze"] = {};
    server.routes["GET /api/sessions/s1"] = done;
    fill("engine", "offline");
    click("analyze");
    await until(() => expect($("reveal-body").hidden).toBe(false));
    expect(server.last("POST", "/api/sessions/s1/analyze").body).toEqual({ engine: "offline" });
    expect(text("analyze-msg")).toBe("");
    click("tab-record");
    click("go-reveal");
    expect($("panel-reveal").hidden).toBe(false);
    expect(server.sent("POST", "/api/sessions/s1/analyze")).toHaveLength(2);
    expect(state.doc.analysis).toBeTruthy();
  });
});

describe("recording", () => {
  const routes = (extra) => base(empty(), { "PUT /api/sessions/s1/steps/0/audio": {}, ...extra });

  async function ready(extra = {}) {
    const server = backend(routes(extra));
    const state = await load();
    state.enter(empty());
    return { server, state };
  }

  test("records, uploads and rebuilds the cards", async () => {
    const { server, state } = await ready();
    server.routes["GET /api/sessions/s1"] = session({ analysis: null });
    click("rec-0");
    expect(text("rs-0")).toBe("Recording");
    click("rec-0");
    click("rec-1");
    expect(kit.getUserMedia).toHaveBeenCalledTimes(1);
    await until(() => expect(state.rec.mr.state).toBe("recording"));
    click("rec-1");
    expect(text("rs-1")).toBe("No recording yet");
    click("rec-0");
    await until(() => expect(text("rs-0")).toBe("Recording saved on this laptop"));
    const sent = server.last("PUT", "/api/sessions/s1/steps/0/audio");
    expect(sent.headers["Content-Type"]).toBe("audio/webm");
    expect(Number(sent.headers["X-Duration"] ?? 0)).toBeGreaterThanOrEqual(0);
    expect(kit.tracks[0].stopped).toBe(true);
    expect(state.rec).toBeNull();
  });

  test("stops by itself after ninety seconds", async () => {
    vi.useFakeTimers();
    const { server, state } = await ready();
    Recorder.mimeType = "";
    click("rec-0");
    await flush();
    await vi.advanceTimersByTimeAsync(90000);
    expect(state.rec).toBeNull();
    const sent = server.last("PUT", "/api/sessions/s1/steps/0/audio");
    expect(sent.headers["Content-Type"]).toBe("audio/webm");
    expect(sent.headers["X-Duration"]).toBe("90");
    click("rec-1");
    await flush();
    expect(Recorder.all).toHaveLength(2);
    const second = Recorder.all[1];
    second.state = "inactive";
    await vi.advanceTimersByTimeAsync(90000);
    expect(server.sent("PUT", "/api/sessions/s1/steps/1/audio")).toHaveLength(0);
  });

  test("shows an upload failure", async () => {
    const { state } = await ready({ "PUT /api/sessions/s1/steps/0/audio": refuse("Too large.") });
    click("rec-0");
    await until(() => expect(state.rec.mr).toBeTruthy());
    click("rec-0");
    await shows("rs-0", "Too large.");
    expect($("rec-0").disabled).toBe(false);
    expect(text("rec-0")).toBe("Record");
  });

  test("shows a refused microphone", async () => {
    const { state } = await ready();
    kit.getUserMedia.mockRejectedValueOnce(new Error("denied"));
    click("rec-0");
    await shows("rs-0", "Microphone access was refused.");
    expect(state.rec).toBeNull();
  });

  test("says when the browser cannot record", async () => {
    const { state } = await ready();
    vi.stubGlobal("MediaRecorder", undefined);
    click("rec-0");
    expect(text("rs-0")).toBe("This browser cannot record audio.");
    expect(state.rec).toBeNull();
    vi.stubGlobal("MediaRecorder", Recorder);
    Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: undefined });
    click("rec-0");
    expect(text("rs-0")).toBe("This browser cannot record audio.");
  });

  test("drops the microphone if the chain changes before permission arrives", async () => {
    const { server, state } = await ready();
    click("rec-0");
    state.enter(empty({ id: "s2" }));
    await flush();
    expect(kit.tracks[0].stopped).toBe(true);
    expect(Recorder.all).toHaveLength(0);
    expect(server.sent("PUT", "/api/sessions/s1/steps/0/audio")).toHaveLength(0);
  });

  test("ignores a late refusal after the chain changed", async () => {
    const { state } = await ready();
    let deny;
    kit.getUserMedia.mockReturnValueOnce(new Promise((_, no) => { deny = no; }));
    click("rec-0");
    state.enter(empty({ id: "s2" }));
    deny(new Error("denied"));
    await flush();
    expect(text("rs-0")).toBe("No recording yet");
  });

  test("saves a recording to the chain it was made in", async () => {
    const { server, state } = await ready({ "GET /api/sessions/s2": empty({ id: "s2" }) });
    click("rec-0");
    await until(() => expect(state.rec.mr).toBeTruthy());
    state.enter(empty({ id: "s2" }));
    await flush();
    expect(server.sent("PUT", "/api/sessions/s1/steps/0/audio")).toHaveLength(1);
    expect(kit.tracks[0].stopped).toBe(true);
  });
});

describe("screen-free mode", () => {
  async function ready(doc = empty(), extra = {}) {
    const server = backend(base(doc, extra));
    const state = await load();
    state.enter(doc);
    return { server, state };
  }
  const recorded = (n) => empty({ steps: [0, 1, 2, 3].map((i) => step({ has_audio: i < n })) });

  test("walks the room through listening and recording", async () => {
    vi.useFakeTimers();
    const { server, state } = await ready(empty(), {
      "PUT /api/sessions/s1/steps/0/audio": {}, "PUT /api/sessions/s1/steps/1/audio": {},
      "GET /api/sessions/s1/steps/0/audio": audio(),
    });
    click("focus");
    expect(text("ov-step")).toBe("Lecturer");
    server.routes["GET /api/sessions/s1"] = recorded(1);
    click("ov-btn");
    expect(text("ov-btn")).toBe("Stop");
    click("ov-btn");
    expect(Recorder.all).toHaveLength(0);
    await flush();
    await vi.advanceTimersByTimeAsync(1000);
    expect(text("ov-time")).toBe("1 s");
    click("ov-btn");
    await flush();
    expect(text("ov-step")).toBe("Student 1");
    expect(text("ov-btn")).toBe("Play Lecturer's recording");
    click("ov-btn");
    expect(text("ov-time")).toBe("Listening");
    await flush();
    Player.all.at(-1).onended();
    await flush();
    expect(text("ov-btn")).toBe("Start recording");
    server.routes["GET /api/sessions/s1"] = recorded(4);
    click("ov-btn");
    await flush();
    click("ov-btn");
    await flush();
    expect($("overlay").hidden).toBe(true);
    expect(text("setup-msg")).toBe("Every step is recorded.");
    expect(state.rec).toBeNull();
  });

  test("can be left while recording", async () => {
    const { server, state } = await ready(empty(), { "PUT /api/sessions/s1/steps/0/audio": {} });
    click("focus");
    click("ov-btn");
    await until(() => expect(state.rec.mr).toBeTruthy());
    click("ov-exit");
    await flush();
    expect($("overlay").hidden).toBe(true);
    expect(kit.tracks[0].stopped).toBe(true);
    expect(server.sent("PUT", "/api/sessions/s1/steps/0/audio")).toHaveLength(1);
  });

  test("releases the microphone when left before permission arrives", async () => {
    const { state } = await ready();
    click("focus");
    click("ov-btn");
    click("ov-exit");
    await flush();
    expect(state.rec).toBeNull();
    expect(kit.tracks[0].stopped).toBe(true);
    expect(Recorder.all).toHaveLength(0);
  });

  test("keeps a recording error on screen", async () => {
    await ready();
    kit.getUserMedia.mockRejectedValueOnce(new Error("denied"));
    click("focus");
    click("ov-btn");
    await shows("ov-time", "Microphone access was refused.");
    expect($("ov-btn").disabled).toBe(false);
    expect(text("ov-btn")).toBe("Start recording");
  });

  test("lets a failed playback be retried", async () => {
    const { server } = await ready(recorded(1));
    server.routes["GET /api/sessions/s1/steps/0/audio"] = () => { throw new TypeError("offline"); };
    click("focus");
    expect(text("ov-step")).toBe("Student 1");
    click("ov-btn");
    await shows("ov-time", "Could not play that recording.");
    expect($("ov-btn").disabled).toBe(false);
  });

  test("closes at once when everything is recorded", async () => {
    await ready(recorded(4));
    click("focus");
    expect($("overlay").hidden).toBe(true);
    expect(text("setup-msg")).toBe("Every step is recorded.");
  });
});

test("plays a room result but only offers editing for the browser's seats", async () => {
  const doc = session({ editable_steps: [1], consent: consent({ given: true, names: ["Ana"], gemini: true }) });
  backend(base(doc, { "GET /api/config": caps({ gemini: true }) }));
  const state = await load();
  state.enter(doc);
  expect($("audio-0")).toBeTruthy();
  expect($("rec-0")).toBeNull();
  expect($("save-0")).toBeNull();
  expect($("tx-0")).toBeNull();
  expect($("tr-0").readOnly).toBe(true);
  expect($("rec-1")).toBeTruthy();
  expect($("save-1")).toBeTruthy();
  expect($("tr-1").readOnly).toBe(false);
});

describe("unsaved typing", () => {
  const draft = () => session({ analysis: null, steps: [step(), step(), step({ has_audio: false }), step()] });

  test("survives a recording that rebuilds the cards", async () => {
    const doc = draft();
    const server = backend(base(doc, { "PUT /api/sessions/s1/steps/0/audio": {} }));
    const state = await load();
    state.enter(doc);
    fill("tr-1", "half typed");
    fill("tr-2", "overtaken");
    const newer = draft();
    newer.steps[2] = step({ transcript: "Changed elsewhere." });
    server.routes["GET /api/sessions/s1"] = newer;
    click("rec-0");
    await until(() => expect(state.rec.mr.state).toBe("recording"));
    click("rec-0");
    await until(() => expect($("tr-2").value).toBe("Changed elsewhere."));
    expect($("tr-1").value).toBe("half typed");
    expect(text("tm-1")).toBe("Not saved yet");
    expect(text("tm-2")).toBe("");
    state.enter(session({ id: "s2", analysis: null }));
    expect($("tr-1").value).toBe(step().transcript);
  });

  test("is no longer reported once saved", async () => {
    const doc = draft();
    const server = backend(base(doc, { "PUT /api/sessions/s1/steps/1/transcript": {} }));
    const state = await load();
    state.enter(doc);
    fill("tr-1", "typed");
    const saved = draft();
    saved.steps[1] = step({ transcript: "typed" });
    server.routes["GET /api/sessions/s1"] = saved;
    click("save-1");
    await shows("tm-1", "Saved");
    state.enter(saved);
    expect($("tr-1").value).toBe("typed");
    expect(text("tm-1")).toBe("");
  });

  test("is left alone when another chain is opened during a save", async () => {
    const doc = draft();
    const other = session({ id: "s2", analysis: null });
    let finish;
    const server = backend(base(doc, {
      "PUT /api/sessions/s1/steps/1/transcript": () => new Promise((done) => { finish = done; }),
      "GET /api/sessions/s2": other,
    }));
    const state = await load();
    state.enter(doc);
    click("save-1");
    await flush();
    const card = $("tm-1");
    state.enter(other);
    finish({});
    await until(() => expect(card.textContent).toBe("Saved"));
    expect(server.sent("GET", "/api/sessions/s2").length).toBeGreaterThan(0);
    expect($("tr-1").dataset.saved).toBe(step().transcript);
  });

  test("an old comparison says so", async () => {
    backend(base());
    const state = await load();
    state.enter(session(), "reveal");
    expect($("stale")).toBeNull();
    state.enter(session({ analysis: analysis(undefined, { stale: true }) }), "reveal");
    expect(text("stale")).toContain("Compare again");
  });
});
