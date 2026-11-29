const WARM = /natural|neural|enhanced|premium|online/i;

function tag(lang: string) {
  return lang.toLowerCase().replace(/_/g, "-");
}

export function pickVoice(lang: string, voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | undefined {
  const wanted = tag(lang);
  const same = voices.filter((v) => tag(v.lang).split("-")[0] === wanted.split("-")[0]);
  return same.find((v) => WARM.test(v.name)) ?? same.find((v) => tag(v.lang) === wanted) ?? same[0];
}

export function spokenUtterance(text: string, lang?: string): SpeechSynthesisUtterance {
  const language = lang || navigator.language;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = language;
  const voice = pickVoice(language, window.speechSynthesis.getVoices?.() ?? []);
  if (voice) utterance.voice = voice;
  utterance.rate = 0.95;
  return utterance;
}

export function warmVoices() {
  window.speechSynthesis.getVoices?.();
}
