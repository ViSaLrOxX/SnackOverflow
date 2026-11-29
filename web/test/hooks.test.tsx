import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setTokenGetter } from "../src/api";
import { parseRoute, useRoute, go } from "../src/hooks/useRoute";
import { useRecorder } from "../src/hooks/useRecorder";
import { useSessionSocket } from "../src/hooks/useSessionSocket";
import { backend, flush, healthy, reply, stubUrls, tick } from "./helpers";
import { installMicrophone, FakeSocket } from "./fakes";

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
    ["#/class", { name: "home" }], ["#/interview", { name: "home" }], ["#/coach/arena", { name: "home" }],
    ["#/tutor", { name: "tutor", id: undefined }], ["#/tutor/t1", { name: "tutor", id: "t1" }],
  ])("reads %s", (hash, route) => expect(parseRoute(hash)).toEqual(route));

  it("follows the address bar", async () => {
    const { result, unmount } = renderHook(() => useRoute());
    expect(result.current).toEqual({ name: "home" });
    await act(async () => {
      go("#/arena");
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });
    expect(result.current).toEqual({ name: "arena" });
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
