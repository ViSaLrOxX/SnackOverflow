import { vi } from "vitest";

export class FakeSocket {
  static all: FakeSocket[] = [];
  onopen: (() => void) | null = null;
  onclose: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  closed = false;
  sent: unknown[] = [];
  constructor(public url: string) {
    FakeSocket.all.push(this);
  }
  say(message: object) {
    this.onmessage!({ data: JSON.stringify(message) });
  }
  send(data: string) {
    this.sent.push(JSON.parse(data));
  }
  close() {
    this.closed = true;
  }
}

export function installMicrophone(options: { deny?: boolean; hold?: boolean }) {
  let stopped = 0;
  let release = () => {};
  const state = { mime: "audio/ogg" };
  const stream = { getTracks: () => [{ stop: () => void stopped++ }] };
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: {
      getUserMedia: async () => {
        if (options.deny) throw new Error("denied");
        if (options.hold) await new Promise<void>((r) => (release = r));
        return stream;
      },
    },
  });
  class Recorder {
    state = "inactive";
    ondataavailable: ((e: { data: Blob }) => void) | null = null;
    onstop: (() => void) | null = null;
    mimeType = state.mime;
    start() {
      this.state = "recording";
    }
    stop() {
      this.state = "inactive";
      this.ondataavailable!({ data: new Blob([]) });
      this.ondataavailable!({ data: new Blob(["abc"]) });
      this.onstop!();
    }
  }
  vi.stubGlobal("MediaRecorder", Recorder);
  return {
    stopped: () => stopped,
    release: () => release(),
    set mime(value: string) {
      state.mime = value;
    },
  };
}

export function removeMicrophone() {
  delete (navigator as { mediaDevices?: unknown }).mediaDevices;
}

export class FakeRecognition {
  static all: FakeRecognition[] = [];
  lang = "";
  interimResults = true;
  continuous = true;
  onresult: ((e: any) => void) | null = null;
  onerror: (() => void) | null = null;
  onend: (() => void) | null = null;
  started = false;
  stopped = false;
  constructor() {
    FakeRecognition.all.push(this);
  }
  start() {
    this.started = true;
  }
  stop() {
    this.stopped = true;
  }
  hear(...parts: string[]) {
    this.onresult!({ results: parts.map((transcript) => [{ transcript }]) });
  }
}

export class FakeAudio {
  static all: FakeAudio[] = [];
  static blocked = false;
  onended: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onpause: (() => void) | null = null;
  playing = false;
  constructor(public src: string) {
    FakeAudio.all.push(this);
  }
  async play() {
    if (FakeAudio.blocked) throw new Error("blocked");
    this.playing = true;
  }
  pause() {
    if (!this.playing) return;
    this.playing = false;
    queueMicrotask(() => this.onpause?.());
  }
}

interface Utterance {
  lang: string;
  rate: number;
  voice: unknown;
  text: string;
  onend: (() => void) | null;
  onerror: (() => void) | null;
}

export function installSpeech(options: { blockPlayback?: boolean; recognition?: boolean } = {}) {
  FakeRecognition.all = [];
  FakeAudio.all = [];
  FakeAudio.blocked = !!options.blockPlayback;
  const synth = {
    spoken: [] as Utterance[],
    voices: [] as { name: string; lang: string }[],
    cancelled: 0,
    getVoices() {
      return this.voices;
    },
    speak(u: Utterance) {
      this.spoken.push(u);
    },
    cancel() {
      this.cancelled++;
      for (const u of this.spoken) u.onend?.();
    },
  };
  vi.stubGlobal("speechSynthesis", synth);
  vi.stubGlobal("SpeechSynthesisUtterance", class {
    lang = "";
    rate = 1;
    voice: unknown = null;
    onend = null;
    onerror = null;
    constructor(public text: string) {}
  });
  vi.stubGlobal("Audio", FakeAudio);
  if (options.recognition !== false) vi.stubGlobal("SpeechRecognition", FakeRecognition);
  return synth;
}
