import { readFileSync } from "node:fs";
import path from "node:path";
import { vi, expect } from "vitest";
import { sdk } from "./elevenlabs.js";

const page = readFileSync(path.resolve(import.meta.dirname, "../whisperchain/static/index.html"), "utf8");
const body = page.slice(page.indexOf("<body>") + 6, page.indexOf("<script"));
const head = page.slice(page.indexOf("<head>") + 6, page.indexOf("</head>")).replace(/<link[^>]*>/g, "");

export const $ = (id) => document.getElementById(id);
export const text = (id) => $(id).textContent;
export const click = (id) => $(id).click();
export const fill = (id, value) => { $(id).value = value; };
export const buttonNamed = (name, root = document) => [...root.querySelectorAll("button")].find((b) => b.textContent === name);

export async function flush(times = 8) {
  for (let i = 0; i < times; i++) {
    if (vi.isFakeTimers()) await vi.advanceTimersByTimeAsync(0);
    else await new Promise((r) => setTimeout(r, 0));
  }
}

export const until = (check) => vi.waitFor(check, { timeout: 4000, interval: 5 });
export const shows = (id, part) => until(() => expect(text(id)).toContain(part));


export function reply(data, { status = 200, headers = {}, type = "application/json" } = {}) {
  const all = { "Content-Type": type, ...headers };
  return {
    ok: status < 400,
    status,
    headers: { get: (k) => all[k] ?? null },
    json: async () => structuredClone(data),
    blob: async () => new Blob([typeof data === "string" ? data : JSON.stringify(data)], { type }),
  };
}

export const refuse = (message, status = 400) => reply(message === undefined ? {} : { error: message }, { status });
export const audio = (headers) => reply("RIFF", { type: "audio/mpeg", headers });

export function backend(routes) {
  const calls = [];
  vi.stubGlobal("fetch", vi.fn(async (url, options = {}) => {
    const method = options.method || "GET";
    const call = { method, url, headers: options.headers || {}, raw: options.body };
    call.body = typeof options.body === "string" ? JSON.parse(options.body) : options.body;
    calls.push(call);
    const key = `${method} ${url}`;
    let found = key in routes ? routes[key] : routes[`${method} ${url.split("?")[0]}`];
    if (typeof found === "function") found = await found(call);
    if (found === undefined) return refuse(`no route for ${key}`, 404);
    return found && typeof found.blob === "function" && "ok" in found ? found : reply(found);
  }));
  const sent = (method, url) => calls.filter((c) => c.method === method && c.url.split("?")[0] === url);
  return { routes, calls, sent, last: (method, url) => sent(method, url).at(-1) };
}

export class Player {
  static all = [];
  static fail = false;
  constructor(src) { this.src = src; this.paused = false; this.currentTime = 0; this.listeners = {}; Player.all.push(this); }
  play() { return Player.fail ? Promise.reject(new Error("blocked")) : Promise.resolve(); }
  pause() { this.paused = true; }
  addEventListener(name, fn) { this.listeners[name] = fn; }
}

export class Utterance {
  constructor(line) { this.text = line; }
}

export class Recorder {
  static all = [];
  static mimeType = "audio/webm";
  constructor(stream) { this.stream = stream; this.state = "inactive"; this.mimeType = Recorder.mimeType; this.chunks = ["voice"]; Recorder.all.push(this); }
  start() { this.state = "recording"; }
  stop() {
    this.state = "inactive";
    for (const c of this.chunks) this.ondataavailable({ data: new Blob([c]) });
    this.ondataavailable({ data: new Blob([]) });
    this.onstop();
  }
}

export class Recognition {
  static all = [];
  constructor() { Recognition.all.push(this); }
  start() { this.started = true; }
  hear(transcript) { this.onresult({ results: [[{ transcript }]] }); }
}

export function microphone() {
  const tracks = [];
  const getUserMedia = vi.fn(async () => {
    const track = { stopped: false, stop() { this.stopped = true; } };
    tracks.push(track);
    return { getTracks: () => [track] };
  });
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia } });
  return { tracks, getUserMedia };
}

export function devices() {
  Player.all = [];
  Player.fail = false;
  Recorder.all = [];
  Recorder.mimeType = "audio/webm";
  Recognition.all = [];
  sdk.sessions = [];
  sdk.next = null;
  const spoken = [];
  vi.stubGlobal("Audio", Player);
  vi.stubGlobal("MediaRecorder", Recorder);
  vi.stubGlobal("SpeechSynthesisUtterance", Utterance);
  vi.stubGlobal("speechSynthesis", { speak: (u) => { spoken.push(u.text); u.onend(); } });
  URL.createObjectURL = vi.fn(() => "blob:sound");
  URL.revokeObjectURL = vi.fn();
  window.SpeechRecognition = undefined;
  window.webkitSpeechRecognition = undefined;
  return { spoken, ...microphone() };
}

export async function load({ arena = false, token = true } = {}) {
  document.head.innerHTML = token ? head : "";
  document.body.innerHTML = body;
  delete window.__wc;
  vi.resetModules();
  await import("../whisperchain/static/app.js");
  if (arena) await import("../whisperchain/static/arena.js");
  await flush();
  return window.__wc;
}
