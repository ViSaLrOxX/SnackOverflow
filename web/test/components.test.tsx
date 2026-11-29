import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { BookIcon, BrandMark, CapIcon, HeroArt } from "../src/components/Academic";
import { CalibrationNote, Compare, ConfidenceGate } from "../src/components/Confidence";
import { ConsentPanel } from "../src/components/ConsentPanel";
import { DnaGrid } from "../src/components/DnaGrid";
import { Findings, ReportTools } from "../src/components/Findings";
import { MediaAudio } from "../src/components/Media";
import { QuestionPicker } from "../src/components/QuestionPicker";
import { ReadAloud } from "../src/components/ReadAloud";
import { SeatsCard } from "../src/components/Seats";
import { ModuleSharing, ShareWithModule } from "../src/components/ShareModule";
import { SpokenInputForm } from "../src/components/SpokenInputForm";
import { Card, ErrorNote, Spinner, useAction, XPToast } from "../src/components/ui";
import { UploadScan } from "../src/components/UploadScan";
import { UserConsent } from "../src/components/UserConsent";
import { installMicrophone, installSpeech, removeMicrophone } from "./fakes";
import {
  backend, cell, change, click, dna, fail, flush, reply, resetWorld, room, stubUrls, submit, turn, type, world,
} from "./helpers";

vi.mock("../src/auth", async () => (await import("./helpers")).authModule);
vi.mock("../src/hooks/useHealth", async (original) => {
  const { world } = await import("./helpers");
  return { ...(await original<object>()), useHealth: () => world.health };
});

beforeEach(() => resetWorld());

const body = () => document.body.textContent!;
const button = (name: string | RegExp) => screen.getByRole("button", { name }) as HTMLButtonElement;
const field = (name: string | RegExp) => screen.getByLabelText(name) as HTMLInputElement;

describe("building blocks", () => {
  it("shows errors that can be dismissed", async () => {
    const dismiss = vi.fn();
    const view = render(<ErrorNote error={null} />);
    expect(view.container.innerHTML).toBe("");
    view.rerender(<ErrorNote error="Broke" onDismiss={dismiss} />);
    await click("Dismiss");
    expect(dismiss).toHaveBeenCalled();
    view.rerender(<ErrorNote error="Broke" />);
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("draws cards, spinners, XP and the academic marks", () => {
    const view = render(<><Card title="T" aside="A">x</Card><Card aside="only">y</Card><Card>z</Card><Spinner />
      <XPToast awards={[{ kind: "boss_win", points: 5 }, { kind: "daily", points: 10 }]} /><XPToast /><XPToast awards={[]} />
      <BrandMark /><HeroArt /><BookIcon /><CapIcon /></>);
    expect(view.container.querySelectorAll("header")).toHaveLength(2);
    expect(body()).toContain("+15 XP · boss win, daily");
    expect(body()).toContain("Loading…");
    expect(view.container.querySelectorAll("svg")).toHaveLength(4);
  });

  it("tracks a slow action and its failure", async () => {
    let api!: ReturnType<typeof useAction>;
    function Probe() {
      api = useAction();
      return <p>{String(api.busy)} {api.error}</p>;
    }
    render(<Probe />);
    await act(async () => expect(await api.run(async () => 5)).toBe(5));
    await act(async () => expect(await api.run(async () => { throw new Error("boom"); })).toBeUndefined());
    expect(body()).toBe("false boom");
    await act(() => api.run(async () => { throw "text"; }));
    expect(body()).toBe("false text");
    act(() => api.setError(null));
    expect(body()).toBe("false ");
  });
});

describe("read aloud", () => {
  it("is hidden without a browser voice", () => {
    const view = render(<ReadAloud text="hi" />);
    expect(view.container.innerHTML).toBe("");
    view.unmount();
  });

  it("starts, stops and finishes", async () => {
    const synth = installSpeech();
    const view = render(<ReadAloud text="hi" label="Listen" />);
    await click("Listen");
    expect(synth.spoken[0].text).toBe("hi");
    synth.spoken.length = 0;
    await click("■ Stop");
    expect(button("Listen")).toBeTruthy();
    await click("Listen");
    await act(async () => synth.spoken[0].onend!());
    expect(button("Listen")).toBeTruthy();
    const before = synth.cancelled;
    view.unmount();
    expect(synth.cancelled).toBe(before + 1);
  });
});

describe("recordings", () => {
  it("shows nothing without a recording", () => {
    expect(render(<MediaAudio src={null} />).container.innerHTML).toBe("");
  });

  it("loads, plays and releases a recording", async () => {
    const urls = stubUrls();
    backend({ "GET /a": new Blob(["a"]), "GET /b": new Blob(["b"]) });
    const view = render(<MediaAudio src="/a" label="Mine" />);
    expect(body()).toContain("Loading recording");
    await flush();
    expect(screen.getByLabelText("Mine").getAttribute("src")).toBe(urls.made[0]);
    view.rerender(<MediaAudio src="/b" />);
    await flush();
    expect(screen.getByLabelText("Recording").getAttribute("src")).toBe(urls.made[1]);
    view.unmount();
    expect(urls.revoked).toEqual(urls.made);
  });

  it("reports a missing recording", async () => {
    backend({ "GET /a": reply(404) });
    render(<MediaAudio src="/a" />);
    await flush();
    expect(body()).toContain("Couldn't load the recording");
  });

  it("releases a recording that arrives after leaving", async () => {
    const urls = stubUrls();
    backend({ "GET /a": new Blob(["a"]) });
    render(<MediaAudio src="/a" />).unmount();
    await flush();
    expect(urls.revoked).toEqual(urls.made);
    backend({ "GET /a": reply(404) });
    render(<MediaAudio src="/a" />).unmount();
    await flush();
  });
});

describe("knowledge DNA", () => {
  it("shows each idea's journey", () => {
    const data = dna();
    data.key_points[0].cells[1] = cell(1, { status: "omitted", overridden: true, auto_status: "partial" });
    data.key_points[0].first_change = change({ verified: false, uncertain: true, is_ai: true });
    data.key_points.push({
      key_point_id: "k3", text: "Third", repair_status: "partial", cells: [cell(0)],
      first_change: change({ before: null, after: null, note: null, quote: null }),
    });
    data.key_points.push({
      key_point_id: "k4", text: "Fourth", repair_status: null, cells: [cell(0, { status: "pending" })],
      first_change: change({ before: null, after: "x" }),
    });
    data.key_points.push({
      key_point_id: "k5", text: "Fifth", repair_status: null, cells: [],
      first_change: change({ before: "y", after: null }),
    });
    const view = render(<DnaGrid dna={data} />);
    expect(view.container.querySelectorAll("thead th")).toHaveLength(4);
    expect(screen.getByTitle("Speaker One").textContent).toBe("1Speaker");
    expect(screen.getByTitle("omitted — group verdict (automatic reading: partial)").textContent).toBe("O");
    expect(screen.getByTitle("Changed by a group verdict")).toBeTruthy();
    expect(view.container.querySelector("#kp-k1")!.textContent).toContain("(AI participant)");
    expect(body()).toContain("not found word for word");
    expect(body()).toContain("Translated turn");
    expect(body()).toContain("“…” → “x”");
    expect(body()).toContain("“y” → “(left out)”");
    expect(body()).toContain("Reached the end intact.");
  });

  it("leaves out the repair column until there is a repair", () => {
    const data = dna();
    data.key_points[0].repair_status = null;
    render(<DnaGrid dna={data} />);
    expect(screen.queryByText("Repair")).toBeNull();
    expect(body()).toContain("(quote found in the transcript)");
  });
});

describe("confidence", () => {
  it("asks for a rating before showing the answer box", async () => {
    render(<ConfidenceGate note="Note.">{(c) => <p>answer {String(c)}</p>}</ConfidenceGate>);
    expect(button("Lock it in").disabled).toBe(true);
    expect(body()).toContain("?");
    fireEvent.pointerDown(field("Confidence from 0 to 100 percent"));
    expect(body()).toContain("50%");
    await type(field("Confidence from 0 to 100 percent"), "80");
    await click("Lock it in");
    expect(body()).toBe("Confidence locked in at 80%.answer 80");
  });

  it("can be skipped", async () => {
    const skip = vi.fn();
    render(<ConfidenceGate onSkip={skip}>{(c) => <p>answer {String(c)}</p>}</ConfidenceGate>);
    await click("Answer without rating");
    expect([body(), skip.mock.calls.length]).toEqual(["answer null", 1]);
  });

  it("waits for the rating to be saved", async () => {
    const save = vi.fn().mockResolvedValueOnce(false).mockResolvedValueOnce(true);
    render(<ConfidenceGate required onLock={save} />);
    expect(screen.queryByText("Answer without rating")).toBeNull();
    await type(field("Confidence from 0 to 100 percent"), "30");
    await click("Lock it in");
    expect(button("Lock it in")).toBeTruthy();
    await click("Lock it in");
    expect(body()).toBe("Confidence locked in at 30%.");
    expect(save).toHaveBeenCalledWith(30);
  });

  it("compares confidence with accuracy", () => {
    const view = render(<><Compare confidence={90} accuracy={40} /><CalibrationNote /></>);
    expect(body()).toBe("Confidence90%Accuracy40%");
    view.rerender(<CalibrationNote result={{ confidence: 90, accuracy: 40, gap: 50, calibration: "overconfident", revise: true }} />);
    expect(body()).toContain("revision list");
    view.rerender(<CalibrationNote result={{ confidence: 10, accuracy: 90, gap: -80, calibration: "underconfident", revise: false }} />);
    expect(body()).toContain("Underconfident");
    expect(body()).not.toContain("revision list");
  });
});

describe("choosing a question", () => {
  const list = [{ id: "q1", topic: "Heat", question: "Why?" }, { id: "q2", topic: "Ohm", question: "How?" }];

  it("offers built-in questions", async () => {
    backend({ "GET /api/practice/questions": list });
    const pick = vi.fn();
    const view = render(<QuestionPicker action="Go" busy={false} onPick={pick} />);
    await flush();
    await submit(button("Go"));
    expect(pick).toHaveBeenLastCalledWith({ bank_id: "q1", offline: false });
    await type(field("Question"), "q2");
    await click(/Offline only/, "checkbox");
    await submit(button("Go"));
    expect(pick).toHaveBeenLastCalledWith({ bank_id: "q2", offline: true });
    view.rerender(<QuestionPicker action="Go" busy onPick={pick} />);
    expect(button("Go").disabled).toBe(true);
  });

  it("accepts your own topic", async () => {
    backend({ "GET /api/practice/questions": [] });
    const pick = vi.fn();
    render(<QuestionPicker action="Go" busy={false} onPick={pick} />);
    await flush();
    expect(button("Go").disabled).toBe(true);
    await click("My own topic");
    await type(field("Topic"), " Cells ");
    await submit(button("Go"));
    expect(pick).toHaveBeenLastCalledWith({ topic: "Cells", fact: undefined, offline: false });
    await type(field(/The correct idea/), " They divide ");
    await submit(button("Go"));
    expect(pick).toHaveBeenLastCalledWith({ topic: "Cells", fact: "They divide", offline: false });
    await click("Built-in question");
    expect(field("Question")).toBeTruthy();
  });
});

describe("loading a file", () => {
  const upload = async (files: File[]) => {
    await act(async () => {
      fireEvent.change(field("File to check"), { target: { files } });
    });
    await flush();
  };
  const file = new File(["x"], "notes.txt");
  const scanned = (over: object = {}) => ({
    filename: "notes.txt", flagged: false, status: "passed", can_use: true, unchecked_images: 0, flags: [], notices: [],
    stages: [{ stage: "a", done: true }], message: "Fine", truncated: false, ...over,
  });

  it("fills the text from a clean file", async () => {
    const server = backend({
      "POST /api/scan": scanned({ text: "Heat" }),
    });
    const text = vi.fn();
    render(<UploadScan onText={text} />);
    await upload([]);
    expect(server.calls).toHaveLength(0);
    await click(/Also search the web/, "checkbox");
    await upload([file]);
    expect(server.calls[0].body.web_consent).toBe("true");
    expect(text).toHaveBeenCalledWith("Heat");
    expect(body()).toContain("notes.txt: nothing flagged, text loaded.");
  });

  it("never offers the web search for an offline room", async () => {
    const server = backend({ "POST /api/scan": scanned({ text: "Heat" }) });
    render(<UploadScan onText={() => {}} roomCode="ROOM" offline />);
    expect(screen.queryByText(/Also search the web/)).toBeNull();
    await upload([file]);
    expect([server.calls[0].body.web_consent, server.calls[0].body.room_code]).toEqual(["false", "ROOM"]);
  });

  it("explains a flagged file and skipped checks", async () => {
    backend({
      "POST /api/scan": {
        ...scanned({ filename: "bad.pdf", flagged: true, status: "flagged", can_use: false, message: "Blocked" }),
        flags: [{ type: "x", detail: "Hidden script" }],
        stages: [{ stage: "a", done: false, note: "Web check skipped." }, { stage: "b", done: false, nsfw_note: "No image model." }],
      },
    });
    const text = vi.fn();
    render(<UploadScan onText={text} />);
    await upload([file]);
    expect(body()).toContain("bad.pdf was flagged and not loaded.");
    expect(body()).toContain("Hidden script");
    expect(body()).toContain("Web check skipped. No image model.");
    expect(text).not.toHaveBeenCalled();
  });

  it("keeps unchecked text back until asked, and says what is still in the box", async () => {
    const server = backend({ "POST /api/scan": scanned({ text: "Heat" }) });
    const text = vi.fn();
    render(<UploadScan onText={text} limit={5} />);
    await upload([file]);
    expect(text).toHaveBeenLastCalledWith("Heat");
    expect(body()).not.toContain("characters were loaded");
    server.routes["POST /api/scan"] = scanned({
      filename: "deck.pptx", status: "partial", can_use: false, unchecked_images: 1, message: "One image unchecked",
      text: "Compressors", notices: [{ type: "near_duplicate", detail: "Overlaps an earlier upload" }],
    });
    await upload([file]);
    expect(body()).toContain("deck.pptx: only partly checked.");
    expect(body()).toContain("Overlaps an earlier upload");
    expect(body()).toContain("The text from notes.txt is still in the box.");
    expect(text).toHaveBeenCalledTimes(1);
    await click("Load the text anyway");
    expect(text).toHaveBeenLastCalledWith("Compr");
    expect(body()).toContain("Only the first 5 characters were loaded.");
    expect(body()).not.toContain("is still in the box");
    expect(screen.queryByRole("button", { name: "Load the text anyway" })).toBeNull();
    server.routes["POST /api/scan"] = scanned({
      filename: "deck.pptx", flagged: true, status: "flagged", can_use: false, message: "Blocked", text: undefined,
    });
    await upload([file]);
    expect(body()).toContain("deck.pptx was flagged and not loaded.");
    expect(body()).toContain("The text from deck.pptx is still in the box.");
  });

  it("names an unchecked picture and an empty file, and notes a cut the server made", async () => {
    const server = backend({ "POST /api/scan": scanned({ status: "unchecked", can_use: false, text: "" }) });
    render(<UploadScan onText={() => {}} />);
    await upload([file]);
    expect(body()).toContain("notes.txt: images not checked.");
    expect(screen.queryByRole("button", { name: "Load the text anyway" })).toBeNull();
    server.routes["POST /api/scan"] = scanned({ text: "" });
    await upload([file]);
    expect(body()).toContain("notes.txt: nothing flagged, but it has no text to load.");
    server.routes["POST /api/scan"] = scanned({ text: "Heat", truncated: true });
    await upload([file]);
    expect(body()).toContain("Only the first 30,000 characters were loaded.");
  });

  it("shows why a file could not be checked", async () => {
    backend({ "POST /api/scan": fail("Too big") });
    render(<UploadScan onText={() => {}} />);
    await upload([file]);
    expect(screen.getByRole("alert").textContent).toBe("Too big");
  });
});

describe("seats", () => {
  const seats = [{ name: "Ana", mine: true }, { name: "Bo", mine: false }, null];

  it("lets people take and free seats", async () => {
    const server = backend({ "POST /api/sessions/AB123/seats": {}, "DELETE /api/sessions/AB123/seats/1": {} });
    const changed = vi.fn();
    const session = room({ mode: "seats", seats, turns: [turn(0, { is_ai: true })] });
    const view = render(<SeatsCard session={session} onChange={changed} />);
    expect(view.container.querySelectorAll("li")[0].textContent).toBe("AI participant done");
    expect(view.container.querySelectorAll("li")[1].textContent).toContain("Bo next");
    expect(view.container.querySelectorAll("li")[2].textContent).toBe("Empty ");
    await click("Free this seat");
    await type(field("Name for the seat"), " Cy ");
    await submit(field("Name for the seat"));
    expect(server.last("POST", "seats").body).toEqual({ user_id: "u1", name: "Cy" });
    expect(field("Name for the seat").value).toBe("");
    expect(changed).toHaveBeenCalledTimes(2);
  });

  it("only offers to free your own seat and hides a full form", () => {
    backend({});
    const view = render(<SeatsCard session={room({ is_owner: false, seats: seats.slice(0, 2) })} onChange={() => {}} />);
    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(screen.queryByLabelText("Name for the seat")).toBeNull();
    view.rerender(<SeatsCard session={room({ seats: null })} onChange={() => {}} />);
    expect(view.container.querySelectorAll("li")).toHaveLength(0);
  });
});

describe("consent for your own practice", () => {
  const withConsent = { cloud_consent_required: true, ai_providers: ["gemini"], voiced_replay: true };

  it.each([
    [{}, "not required"],
    [{ ...withConsent, offline_only: true }, "offline"],
    [{ cloud_consent_required: true }, "no providers"],
  ])("stays hidden when %s (%s)", async (health, _why) => {
    resetWorld({}, health);
    backend({ "GET /api/consent": { given: false, names: [], providers: [] } });
    const view = render(<UserConsent />);
    await flush();
    expect(view.container.innerHTML).toBe("");
  });

  it("stays hidden while the server is unknown", () => {
    world.health = undefined;
    expect(render(<UserConsent />).container.innerHTML).toBe("");
  });

  it("records and withdraws consent", async () => {
    resetWorld({}, withConsent);
    let given = false;
    const server = backend({
      "GET /api/consent": () => ({ given, names: [], providers: given ? ["elevenlabs", "gemini"] : [] }),
      "PUT /api/consent": () => ((given = true), {}),
      "DELETE /api/consent": () => ((given = false), {}),
    });
    const changed = vi.fn();
    render(<UserConsent onChange={changed} />);
    await click("I agree");
    expect(server.last("PUT", "consent").body).toEqual({ user_id: "u1", names: ["Ana Reid"], providers: ["elevenlabs", "gemini"] });
    expect(body()).toContain("You allow: elevenlabs, gemini.");
    await click("Withdraw consent");
    expect(button("I agree")).toBeTruthy();
    expect(changed).toHaveBeenCalledTimes(2);
  });

  it("works without a change listener, and for the voice tutor alone", async () => {
    resetWorld({}, { cloud_consent_required: true, socratic_voice: true });
    backend({ "GET /api/consent": { given: false, names: [], providers: [] }, "PUT /api/consent": fail("No") });
    render(<UserConsent />);
    await click("I agree");
    expect(screen.getByRole("alert").textContent).toBe("No");
  });
});

describe("room consent", () => {
  it("records named providers and lists what left", async () => {
    let given = false;
    const server = backend({
      "GET /api/sessions/AB123/consent": () => ({ given, names: given ? ["Ana", "Bo"] : [], providers: given ? ["gemini"] : [] }),
      "GET /api/sessions/AB123/data-log": () => (given ? [{ service: "gemini", purpose: "analysis", bytes: 40, at: "2026-11-28T10:00:00Z" },
        { service: "cohere", purpose: "check", bytes: 2, at: "2026-11-28T10:00:01Z" }] : []),
      "PUT /api/sessions/AB123/consent": () => ((given = true), {}),
      "DELETE /api/sessions/AB123/consent": () => ((given = false), {}),
    });
    render(<ConsentPanel code="AB123" />);
    await flush();
    expect(body()).toContain("Nothing yet.");
    expect(button("Record consent").disabled).toBe(true);
    await click("gemini", "checkbox");
    await click("cohere", "checkbox");
    await click("cohere", "checkbox");
    await type(field(/Who agrees/), "Ana, Bo, ");
    await submit(button("Record consent"));
    await flush();
    expect(server.last("PUT", "consent").body).toEqual({ user_id: "u1", names: ["Ana", "Bo"], providers: ["gemini"] });
    expect(body()).toContain("Consent recorded for Ana, Bo.");
    expect(body()).toContain("42 bytes in total");
    await click("Withdraw consent");
    await flush();
    expect(button("Record consent")).toBeTruthy();
  });

  it("shows the form while loading fails", async () => {
    backend({ "GET /api/sessions/AB123/consent": fail("Not yours", 403) });
    render(<ConsentPanel code="AB123" />);
    await flush();
    expect(screen.getByRole("alert").textContent).toBe("Not yours");
    expect(body()).toContain("Nothing yet.");
  });
});

describe("typing or recording an answer", () => {
  it("sends typed text and clears it once accepted", async () => {
    const send = vi.fn().mockResolvedValueOnce(undefined).mockResolvedValueOnce({});
    const view = render(<SpokenInputForm submitLabel="Send" placeholder="Say" onSubmit={send} />);
    expect((screen.getByRole("tab", { name: "Record" }) as HTMLButtonElement).disabled).toBe(true);
    await submit(button("Send"));
    expect(send).not.toHaveBeenCalled();
    await type(screen.getByPlaceholderText("Say"), "hello");
    await submit(button("Send"));
    expect(send).toHaveBeenLastCalledWith({ audio: undefined, text: "hello", consent: false });
    expect((screen.getByPlaceholderText("Say") as HTMLTextAreaElement).value).toBe("hello");
    await submit(button("Send"));
    expect((screen.getByPlaceholderText("Say") as HTMLTextAreaElement).value).toBe("");
    view.rerender(<SpokenInputForm submitLabel="Send" placeholder="Say" onSubmit={send} busy />);
    expect(button("Sending…").disabled).toBe(true);
    view.rerender(<SpokenInputForm submitLabel="Send" placeholder="Say" onSubmit={send} fill={{ text: "from file" }} />);
    expect((screen.getByPlaceholderText("Say") as HTMLTextAreaElement).value).toBe("from file");
    await click("Type", "tab");
  });

  it("records, asks for consent and sends the audio", async () => {
    stubUrls();
    installMicrophone({});
    const send = vi.fn(async () => ({}));
    render(<SpokenInputForm submitLabel="Send" placeholder="Say" onSubmit={send} maxSeconds={9} />);
    await click("● Start recording (max 9s)");
    await click("■ Stop · 0s / 9s");
    expect(button("Send").disabled).toBe(true);
    await click(/I consent/, "checkbox");
    await submit(button("Send"));
    expect(send).toHaveBeenCalledWith({ audio: expect.any(Blob), text: "", consent: true });
    expect(button(/Start recording/)).toBeTruthy();
    await click(/Start recording/);
    await click(/Stop/);
    await click("Re-record");
    await click("Type", "tab");
    await click("Record", "tab");
    expect(button(/Start recording/)).toBeTruthy();
    removeMicrophone();
  });

  it("asks for a fallback transcript when the server cannot transcribe", async () => {
    stubUrls();
    installMicrophone({});
    render(<SpokenInputForm submitLabel="Send" placeholder="Say" voiceAvailable={false} onSubmit={() => {}} />);
    await click("Record", "tab");
    expect(body()).toContain("Automatic transcription is unavailable here");
    expect(screen.queryByPlaceholderText(/fallback/)).toBeNull();
    await click(/Start recording/);
    await click(/Stop/);
    await type(screen.getByPlaceholderText("What you said (fallback transcript)"), "words");
    removeMicrophone();
  });

  it("stops the microphone when switching to typing", async () => {
    stubUrls();
    const mic = installMicrophone({});
    render(<SpokenInputForm submitLabel="Send" placeholder="Say" onSubmit={() => {}} />);
    await click(/Start recording/);
    expect(button(/Stop/)).toBeTruthy();
    await click("Type", "tab");
    await click("Record", "tab");
    expect(button(/Start recording/)).toBeTruthy();
    expect(mic.stopped()).toBe(1);
    removeMicrophone();
  });

  it("says when the microphone is blocked", async () => {
    installMicrophone({ deny: true });
    render(<SpokenInputForm submitLabel="Send" placeholder="Say" onSubmit={() => {}} />);
    await click(/Start recording/);
    expect(body()).toContain("Microphone access was blocked");
    removeMicrophone();
  });
});

const modules = {
  min_students: 3,
  teaching: [{ id: "m1", name: "Thermo", join_code: "ABCD1234", members: 2 }],
  joined: [{ id: "j1", name: "Maths", lecturer: "Dr A", current: true }, { id: "j2", name: "Physics", lecturer: "Dr B", current: false }],
};

describe("sharing results with a module", () => {
  it("joins, switches and leaves modules", async () => {
    const server = backend({
      "GET /api/modules": modules, "POST /api/modules/join": modules, "PUT /api/modules/current": modules,
      "DELETE /api/modules/j1/membership": modules,
    });
    render(<ShareWithModule />);
    expect(body()).toContain("Loading");
    await flush();
    await click(/Physics/, "radio");
    expect(server.last("PUT", "current").body.module_id).toBe("j2");
    await click(/Nowhere/, "radio");
    expect(server.last("PUT", "current").body.module_id).toBeNull();
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
    await click("Leave Maths");
    expect(server.sent("DELETE", "membership")).toHaveLength(0);
    await click("Leave Maths");
    expect(server.sent("DELETE", "membership")).toHaveLength(1);
    expect(confirm).toHaveBeenCalledTimes(2);
    expect(button("Join module").disabled).toBe(true);
    await type(field(/Module code/), "ZZZZ");
    await click(/From now on/, "checkbox");
    await submit(button("Join module"));
    expect(server.last("POST", "join").body).toEqual({ user_id: "u1", code: "ZZZZ", agree: true });
    expect(field(/Module code/).value).toBe("");
  });

  it("shows only the form before joining, or the error", async () => {
    backend({ "GET /api/modules": { ...modules, joined: [] } });
    const view = render(<ShareWithModule />);
    await flush();
    expect(screen.queryByRole("radio")).toBeNull();
    view.unmount();
    backend({ "GET /api/modules": fail("Down", 500) });
    render(<ShareWithModule />);
    await flush();
    expect(screen.getByRole("alert").textContent).toBe("Down");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("gets and stops module codes", async () => {
    const server = backend({ "GET /api/modules": modules, "POST /api/modules": modules, "DELETE /api/modules/m1": modules });
    const changed = vi.fn();
    render(<ModuleSharing names={["Thermo"]} onChanged={changed} />);
    await flush();
    await type(field("Module to collect results for"), "Thermo");
    await submit(button("Get a module code"));
    expect(server.last("POST", "modules").body).toEqual({ user_id: "u1", name: "Thermo" });
    vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
    await click("Stop collecting for Thermo");
    await click("Stop collecting for Thermo");
    expect(server.sent("DELETE", "/api/modules/m1")).toHaveLength(1);
    expect(changed).toHaveBeenCalledTimes(2);
  });

  it("hides the list when nothing is collected", async () => {
    backend({ "GET /api/modules": { ...modules, teaching: [] } });
    render(<ModuleSharing names={[]} onChanged={() => {}} />);
    await flush();
    expect(screen.queryByRole("list")).toBeNull();
  });
});

describe("questioning a finding", () => {
  const session = room({ turns: [turn(0, { user_id: "u1" }), turn(1, { is_ai: true })] });

  it("is only for people in the room, with something to question", () => {
    const view = render(<Findings session={room({ is_owner: false })} dna={dna()} onDna={() => {}} />);
    expect(view.container.innerHTML).toBe("");
    view.rerender(<Findings session={session} dna={{ turns: [], key_points: [] }} onDna={() => {}} />);
    expect(view.container.innerHTML).toBe("");
    view.rerender(<Findings session={room({ is_owner: false, turns: session.turns })} dna={dna()} onDna={() => {}} />);
    expect(body()).toContain("Question a finding");
  });

  it("asks the guide and records the group's verdict", async () => {
    const server = backend({
      "POST /api/sessions/AB123/ask": { reply: "Because", answered_by: "rules" },
      "PUT /api/sessions/AB123/verdicts": dna(),
    });
    const onDna = vi.fn();
    const view = render(<Findings session={session} dna={dna()} onDna={onDna} />);
    expect(body()).toContain("changed “makes heat”");
    await type(field("Question"), " Why? ");
    await submit(field("Question"));
    expect(server.last("POST", "ask").body).toEqual({ user_id: "u1", key_point_id: "k1", question: "Why?" });
    expect(body()).toContain("Because");
    await type(field("Key point"), "k2");
    expect(body()).not.toContain("Because");
    await type(field("Turn"), "t2");
    await type(field("Group verdict"), "partial");
    expect(button("Record group verdict").disabled).toBe(true);
    await type(field("Reason"), " we heard it ");
    await click("Record group verdict");
    expect(server.last("PUT", "verdicts").body).toEqual({
      user_id: "u1", turn_id: "t2", key_point_id: "k2", status: "partial", reason: "we heard it",
    });
    expect(onDna).toHaveBeenCalled();
    expect(field("Reason").value).toBe("");

    const overridden = dna();
    overridden.key_points[1].cells[1] = cell(1, { overridden: true, auto_status: "omitted", verdict_reason: "heard" });
    view.rerender(<Findings session={session} dna={overridden} onDna={onDna} />);
    expect(body()).toContain("automatic reading: omitted");
    await click("Undo");
    expect(server.last("PUT", "verdicts").body.status).toBeNull();
  });

  it("starts at the first turn when nothing changed", () => {
    const data = dna();
    data.key_points[0].first_change = null;
    render(<Findings session={session} dna={data} onDna={() => {}} />);
    expect(field("Turn").value).toBe("t1");
  });
});

describe("reports", () => {
  it("downloads the report", async () => {
    const urls = stubUrls();
    const clicked: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      clicked.push(`${this.download} ${this.getAttribute("href")}`);
    });
    backend({ "GET /api/sessions/AB123/report": { a: 1 } });
    render(<ReportTools session={room({ is_owner: false })} />);
    expect(screen.queryByText("Show what left the server")).toBeNull();
    await click("Download report (JSON)");
    expect(clicked).toEqual([`whisper-chain-AB123.json ${urls.made[0]}`]);
    expect(urls.revoked).toEqual(urls.made);
  });

  it("shows what left the server", async () => {
    const server = backend({ "GET /api/sessions/AB123/data-log": [] });
    render(<ReportTools session={room()} />);
    await click("Show what left the server");
    expect(body()).toContain("Nothing from this room was sent");
    server.routes["GET /api/sessions/AB123/data-log"] = [{ service: "cohere", purpose: "check", bytes: 3, at: "2026-11-28T10:00:00Z" }];
    await click("Show what left the server");
    expect(body()).toContain("cohere: check (3 bytes");
  });
});

it("stops and clears the microphone when leaving Record mode", async () => {
  const mic = installMicrophone({});
  render(<SpokenInputForm submitLabel="Send" placeholder="Type here" onSubmit={() => {}} />);
  await click(/Start recording/);
  await click("Type", "tab");
  expect(mic.stopped()).toBe(1);
  await click("Record", "tab");
  expect(screen.getByRole("button", { name: /Start recording/ })).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Stop/ })).toBeNull();
});
