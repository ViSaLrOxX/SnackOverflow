import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setTokenGetter } from "../src/api";
import { parseRoute, useRoute, go } from "../src/hooks/useRoute";
import { useRecorder } from "../src/hooks/useRecorder";
import { useSessionSocket } from "../src/hooks/useSessionSocket";
import { useSpeech } from "../src/hooks/useSpeech";
import { backend, flush, healthy, reply, stubUrls, tick } from "./helpers";
import { FakeAudio, FakeRecognition, installMicrophone, installSpeech, FakeSocket } from "./fakes";

afterEach(() => vi.useRealTimers());

describe("health", () => {
  beforeEach(() => vi.resetModules());

  it("asks once and shares the answer", async () => {
    const server = backend({ "GET /api/health": healthy });
    const { useHealth } = await import("../src/hooks/useHealth");
    const a = renderHook(() => useHealth());
    const b = renderHook(() => useHealth());
    expect(a.result.current).toBeUndefined();
    await flush();
    expect([a.result.current, b.result.current]).toEqual([healthy, healthy]);
    expect(server.calls).toHaveLength(1);
  });

  it("reports an unreachable backend and tries again later", async () => {
    const server = backend({ "GET /api/health": reply(500) });
    const { useHealth } = await import("../src/hooks/useHealth");
    const a = renderHook(() => useHealth());
    await flush();
    expect(a.result.current).toBeNull();
    server.routes["GET /api/health"] = healthy;
    const b = renderHook(() => useHealth());
    await flush();
    expect(b.result.current).toEqual(healthy);
  });

  it("ignores an answer that arrives after leaving", async () => {
    backend({ "GET /api/health": healthy });
    const { useHealth } = await import("../src/hooks/useHealth");
    const a = renderHook(() => useHealth());
    a.unmount();
    await flush();
    expect(a.result.current).toBeUndefined();
  });

  it("remembers the six latest rooms, newest first", async () => {
    const { rememberSession, recentSessions } = await import("../src/hooks/useHealth");
    for (const n of [1, 2, 3, 4, 5, 6, 7, 3]) rememberSession(`C${n}`, `t${n}`);
    expect(recentSessions().map((s) => s.code)).toEqual(["C3", "C7", "C6", "C5", "C4", "C2"]);
    localStorage.setItem("whisper:recent-sessions", "{");
    expect(recentSessions()).toEqual([]);
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("full");
    });
    expect(() => rememberSession("C", "t")).not.toThrow();
  });
});

describe("routes", () => {
  it.each([
    ["", { name: "home" }], ["#/", { name: "home" }], ["#/nowhere", { name: "home" }], ["#/s", { name: "home" }],
    ["#/s/ab1", { name: "session", code: "AB1" }], ["#/arena", { name: "arena" }], ["#/arena/other", { name: "arena" }],
    ["#/arena/boss/x", { name: "arena", game: "boss", id: "x" }], ["#/arena/duel", { name: "arena", game: "duel", id: undefined }],
    ["#/class", { name: "class" }], ["#/org", { name: "org" }], ["#/interview", { name: "interview" }],
    ["#/insights", { name: "insights" }], ["#/confidence", { name: "confidence" }], ["#/quiz", { name: "quiz" }],
    ["#/tutor/t1", { name: "tutor", id: "t1" }], ["#/socratic/l", { name: "socratic", lesson: "l" }],
    ["#/coach/arena", { name: "coach", agent: "arena" }],
  ])("reads %s", (hash, route) => expect(parseRoute(hash)).toEqual(route));

  it("follows the address bar", async () => {
    const { result, unmount } = renderHook(() => useRoute());
    expect(result.current).toEqual({ name: "home" });
    await act(async () => {
      go("#/org");
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });
    expect(result.current).toEqual({ name: "org" });
    unmount();
  });
});

describe("room updates", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    FakeSocket.all = [];
    vi.stubGlobal("WebSocket", FakeSocket);
  });

  it("refreshes on updates and after reconnecting, backing off", async () => {
    const onUpdate = vi.fn();
    const { unmount } = renderHook(() => useSessionSocket("AB", onUpdate));
    const first = FakeSocket.all[0];
    expect(first.url).toBe("ws://app.test/ws/sessions/AB");
    first.onopen!();
    await tick();
    expect(first.sent).toEqual([]);
    first.say({ event: "session_updated" });
    first.say({ event: "other" });
    first.onmessage!({ data: "not json" });
    expect(onUpdate).toHaveBeenCalledTimes(1);

    first.onclose!();
    await tick(999);
    expect(FakeSocket.all).toHaveLength(1);
    await tick(1);
    FakeSocket.all[1].onclose!();
    await tick(2000);
    expect(FakeSocket.all).toHaveLength(3);
    FakeSocket.all[2].onopen!();
    expect(onUpdate).toHaveBeenCalledTimes(2);

    for (let i = 0; i < 8; i++) {
      FakeSocket.all.at(-1)!.onclose!();
      await tick(10_000);
    }
    expect(FakeSocket.all).toHaveLength(11);
    unmount();
    expect(FakeSocket.all.at(-1)!.closed).toBe(true);
    FakeSocket.all.at(-1)!.onclose!();
    await tick(20_000);
    expect(FakeSocket.all).toHaveLength(11);
  });

  it("signs the socket in when there is a token, and closes it when none can be had", async () => {
    setTokenGetter(async () => "tok");
    renderHook(() => useSessionSocket("AB", () => {}));
    FakeSocket.all[0].onopen!();
    await tick();
    expect(FakeSocket.all[0].sent).toEqual([{ token: "tok" }]);
    setTokenGetter(async () => {
      throw new Error("login required");
    });
    FakeSocket.all[0].onopen!();
    await tick();
    expect(FakeSocket.all[0].closed).toBe(true);
    setTokenGetter(async () => null);
  });

  it("stops retrying when the server refuses the room", async () => {
    renderHook(() => useSessionSocket("AB", () => {}));
    FakeSocket.all[0].say({ event: "error" });
    FakeSocket.all[0].onclose!();
    await tick(20_000);
    expect(FakeSocket.all).toHaveLength(1);
  });
});

describe("recording", () => {
  it("says when the browser cannot record", async () => {
    const { result } = renderHook(() => useRecorder());
    expect(result.current.state).toBe("unsupported");
    await act(() => result.current.start());
    act(() => result.current.reset());
    expect(result.current.state).toBe("unsupported");
  });

  it("says when the microphone is refused", async () => {
    installMicrophone({ deny: true });
    const { result } = renderHook(() => useRecorder());
    await act(() => result.current.start());
    expect(result.current.state).toBe("denied");
  });

  it("records, stops at the limit and replaces the old recording", async () => {
    vi.useFakeTimers();
    const urls = stubUrls();
    const mic = installMicrophone({});
    const { result, unmount } = renderHook(() => useRecorder(2));
    await act(() => result.current.start());
    expect(result.current.state).toBe("recording");
    await tick(1000);
    expect(result.current.seconds).toBe(1);
    await tick(1000);
    expect(result.current.state).toBe("done");
    expect(result.current.blob!.type).toBe("audio/ogg");
    expect(result.current.blob!.size).toBe(3);
    expect(result.current.url).toBe(urls.made[0]);
    expect(mic.stopped()).toBe(1);

    mic.mime = "";
    await act(() => result.current.start());
    act(() => result.current.stop());
    expect(result.current.blob!.type).toBe("audio/webm");
    expect(urls.revoked).toEqual([urls.made[0]]);
    act(() => result.current.stop());
    act(() => result.current.reset());
    expect([result.current.state, result.current.blob, result.current.url, result.current.seconds]).toEqual(["idle", null, null, 0]);
    expect(urls.revoked).toEqual(urls.made);
    act(() => result.current.reset());
    unmount();
  });

  it("throws away a recording that was reset", async () => {
    installMicrophone({});
    const { result } = renderHook(() => useRecorder());
    await act(() => result.current.start());
    act(() => result.current.reset());
    expect([result.current.state, result.current.blob]).toEqual(["idle", null]);
  });

  it("releases the microphone if it arrives after leaving", async () => {
    const mic = installMicrophone({ hold: true });
    const { result, unmount } = renderHook(() => useRecorder());
    let started!: Promise<void>;
    act(() => {
      started = result.current.start();
    });
    unmount();
    mic.release();
    await act(() => started);
    expect(mic.stopped()).toBe(1);
  });

  it("stops recording when leaving", async () => {
    const mic = installMicrophone({});
    const { result, unmount } = renderHook(() => useRecorder());
    await act(() => result.current.start());
    unmount();
    expect(mic.stopped()).toBe(1);
  });
});

function speechHook(onHeard = vi.fn()) {
  return renderHook(() => useSpeech("u1", onHeard));
}

describe("speech", () => {
  it("does nothing audible in a browser without speech", async () => {
    backend({ "POST /api/socratic/speak": reply(204) });
    const { result, unmount } = speechHook();
    expect([result.current.canListen, result.current.canSpeak]).toEqual([false, false]);
    act(() => result.current.listen());
    expect(result.current.listening).toBe(false);
    await act(async () => expect(await result.current.speak("hi")).toBe(true));
    act(() => result.current.stopSpeaking());
    unmount();
  });

  it("hears an answer", () => {
    installSpeech();
    const heard = vi.fn();
    const { result, unmount } = speechHook(heard);
    act(() => result.current.listen());
    const rec = FakeRecognition.all[0];
    expect([rec.lang, rec.interimResults, rec.continuous, rec.started]).toEqual(["en-US", false, false, true]);
    expect(result.current.listening).toBe(true);
    act(() => rec.hear("heat", "flows"));
    expect(heard).toHaveBeenCalledWith("heat flows");
    act(() => rec.hear(" "));
    expect(heard).toHaveBeenCalledTimes(1);
    act(() => rec.onend!());
    expect(result.current.listening).toBe(false);
    act(() => result.current.listen());
    act(() => FakeRecognition.all[1].onerror!());
    expect(result.current.listening).toBe(false);
    unmount();
  });

  it("keeps listening when an earlier attempt ends late", () => {
    installSpeech();
    vi.spyOn(navigator, "language", "get").mockReturnValue("");
    const { result, unmount } = speechHook();
    act(() => result.current.listen());
    act(() => result.current.listen());
    expect(FakeRecognition.all[0].stopped).toBe(true);
    expect(FakeRecognition.all[1].lang).toBe("en-GB");
    act(() => FakeRecognition.all[0].onend!());
    expect(result.current.listening).toBe(true);
    act(() => result.current.stopListening());
    expect(result.current.listening).toBe(false);
    unmount();
  });

  it("plays the cloud voice and cleans up when it ends", async () => {
    installSpeech();
    const urls = stubUrls();
    backend({ "POST /api/socratic/speak": new Blob(["mp3"]) });
    const { result } = speechHook();
    let done!: Promise<boolean>;
    await act(async () => {
      done = result.current.speak("hi");
    });
    await flush();
    expect([result.current.speaking, result.current.engine]).toEqual([true, "elevenlabs"]);
    await act(async () => FakeAudio.all[0].onended!());
    expect(await done).toBe(true);
    expect(result.current.speaking).toBe(false);
    expect(urls.revoked).toEqual(urls.made);
  });

  it("carries on if the browser blocks playback", async () => {
    installSpeech({ blockPlayback: true });
    stubUrls();
    backend({ "POST /api/socratic/speak": new Blob(["mp3"]) });
    const { result } = speechHook();
    await act(async () => expect(await result.current.speak("hi")).toBe(true));
    expect(result.current.speaking).toBe(false);
  });

  it("reports an interrupted reply as unfinished and releases it", async () => {
    installSpeech();
    const urls = stubUrls();
    backend({ "POST /api/socratic/speak": new Blob(["mp3"]) });
    const { result, unmount } = speechHook();
    let first!: Promise<boolean>;
    await act(async () => {
      first = result.current.speak("one");
    });
    await flush();
    await act(async () => result.current.stopSpeaking());
    expect(await first).toBe(false);
    expect(urls.revoked).toEqual(urls.made);
    expect(result.current.speaking).toBe(false);

    let second!: Promise<boolean>;
    await act(async () => {
      second = result.current.speak("two");
    });
    await flush();
    unmount();
    expect(await second).toBe(false);
  });

  it("stays silent if stopped before the cloud voice answers", async () => {
    installSpeech();
    const synth = window.speechSynthesis;
    backend({ "POST /api/socratic/speak": reply(204) });
    const { result } = speechHook();
    await act(async () => {
      const done = result.current.speak("hi");
      result.current.stopSpeaking();
      expect(await done).toBe(false);
    });
    expect((synth as unknown as { spoken: unknown[] }).spoken).toEqual([]);
  });

  it("never plays two replies at once", async () => {
    installSpeech();
    const urls = stubUrls();
    backend({ "POST /api/socratic/speak": new Blob(["mp3"]) });
    const { result } = speechHook();
    let first!: Promise<boolean>;
    let second!: Promise<boolean>;
    await act(async () => {
      first = result.current.speak("one");
      second = result.current.speak("two");
    });
    await flush();
    expect(FakeAudio.all).toHaveLength(1);
    expect(await first).toBe(false);
    await act(async () => FakeAudio.all[0].onerror!());
    expect(await second).toBe(true);
    expect(urls.revoked.sort()).toEqual(urls.made.sort());
  });

  it("falls back to the browser voice", async () => {
    const synth = installSpeech();
    vi.stubGlobal("fetch", async () => {
      throw new Error("offline");
    });
    const { result, unmount } = speechHook();
    let done!: Promise<boolean>;
    await act(async () => {
      done = result.current.speak("hi");
    });
    await flush();
    expect([result.current.speaking, result.current.engine, synth.spoken[0].text]).toEqual([true, "browser", "hi"]);
    await act(async () => synth.spoken[0].onend!());
    expect(await done).toBe(true);
    await act(async () => {
      done = result.current.speak("again");
    });
    await flush();
    await act(async () => result.current.stopSpeaking());
    expect(await done).toBe(false);
    unmount();
  });
});


it("ignores a microphone rejection that arrives after resetting", async () => {
  installMicrophone({});
  let reject!: (error: Error) => void;
  vi.spyOn(navigator.mediaDevices, "getUserMedia").mockImplementationOnce(() => new Promise((_, fail) => {
    reject = fail;
  }));
  const { result } = renderHook(() => useRecorder());
  let request!: Promise<void>;
  act(() => { request = result.current.start(); });
  act(() => result.current.reset());
  await act(async () => {
    reject(new Error("Permission dismissed"));
    await request;
  });
  expect(result.current.state).toBe("idle");
});

it("releases the completed recording URL when leaving the page", async () => {
  const urls = stubUrls();
  installMicrophone({});
  const { result, unmount } = renderHook(() => useRecorder());
  await act(() => result.current.start());
  act(() => result.current.stop());
  const preview = result.current.url;
  expect(preview).toBeTruthy();
  unmount();
  expect(urls.revoked).toContain(preview);
});
