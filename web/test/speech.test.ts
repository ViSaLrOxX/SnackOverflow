import { afterEach, describe, expect, it, vi } from "vitest";
import { pickVoice, spokenUtterance, warmVoices } from "../src/speech";
import { installSpeech } from "./fakes";

const voice = (name: string, lang: string) => ({ name, lang }) as SpeechSynthesisVoice;

afterEach(() => vi.unstubAllGlobals());

describe("pickVoice", () => {
  const list = [
    voice("Alex", "en-US"),
    voice("Daniel", "en-GB"),
    voice("Microsoft Aria Online (Natural)", "en-US"),
    voice("Amelie", "fr-CA"),
    voice("Thomas", "fr_FR"),
  ];

  it("prefers a natural sounding voice in the same language", () => {
    expect(pickVoice("en-GB", list)?.name).toBe("Microsoft Aria Online (Natural)");
  });

  it("falls back to the exact region, then to any voice in the language", () => {
    expect(pickVoice("en-GB", list.slice(0, 2))?.name).toBe("Daniel");
    expect(pickVoice("fr-FR", list)?.name).toBe("Thomas");
    expect(pickVoice("fr-BE", list)?.name).toBe("Amelie");
  });

  it("reads every underscore in a language tag", () => {
    expect(pickVoice("zh-Hans-CN", [voice("Lili", "zh_Hans_CN")])?.name).toBe("Lili");
  });

  it("returns nothing when no voice speaks the language", () => {
    expect(pickVoice("hi", list)).toBeUndefined();
    expect(pickVoice("en", [])).toBeUndefined();
  });
});

describe("spokenUtterance", () => {
  it("slows the pace slightly and uses the best voice for the language", () => {
    const synth = installSpeech();
    synth.voices = [{ name: "Google UK English Female", lang: "en-GB" }, { name: "Premium Anna", lang: "de-DE" }];
    const utterance = spokenUtterance("hello", "de");
    expect(utterance.lang).toBe("de");
    expect(utterance.rate).toBe(0.95);
    expect(utterance.voice).toEqual({ name: "Premium Anna", lang: "de-DE" });
  });

  it("uses the browser language and leaves the default voice when none match or none are listed", () => {
    const synth = installSpeech();
    expect(spokenUtterance("hello").lang).toBe(navigator.language);
    expect(spokenUtterance("hello").voice).toBeNull();
    synth.voices = [{ name: "Anna", lang: "de-DE" }];
    expect(spokenUtterance("hello", "ja").voice).toBeNull();
    vi.stubGlobal("speechSynthesis", { speak: vi.fn(), cancel: vi.fn() });
    expect(spokenUtterance("hello", "en").voice).toBeNull();
  });
});

describe("warmVoices", () => {
  it("asks the browser to start loading its voices, and copes without that call", () => {
    const getVoices = vi.fn(() => []);
    vi.stubGlobal("speechSynthesis", { getVoices });
    warmVoices();
    expect(getVoices).toHaveBeenCalledOnce();
    vi.stubGlobal("speechSynthesis", {});
    expect(() => warmVoices()).not.toThrow();
  });
});
