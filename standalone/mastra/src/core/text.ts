export const STOP = new Set(
  `a an the and or but of to in on at for from with by as is are was were be been being it its this that
these those i you he she we they them his her their our your my me do does did done so if then than too very can could
would should will just also into onto about over under up down out off some any each more most such`.split(/\s+/),
);
export const NEG = new Set(["not", "no", "never", "cannot", "dont", "doesnt", "isnt", "arent", "wont", "without", "nothing", "neither", "nor", "none"]);
const SUFFIXES = ["ing", "ed", "es", "s", "e", "ly"];

const SPACE = String.raw`[\t-\r\x1c-\x20\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]`;
const EDGES = new RegExp(`^${SPACE}+|${SPACE}+$`, "g");
const SENTENCE_END = new RegExp(`(?<=[.!?])${SPACE}+`);
const LINE_BREAK = /[\n-\r\x1c-\x1e\x85\u2028\u2029]/;

export const strip = (text: string): string => text.replace(EDGES, "");

export const lines = (text: string): string[] => text.split(LINE_BREAK).map(strip).filter(Boolean);

export const sentences = (text: string): string[] => strip(text).split(SENTENCE_END).map(strip).filter(Boolean);

export function tokens(text: string): string[] {
  return text.toLowerCase().replace(/'/g, "").replace(/\u2019/g, "").match(/[\p{L}\p{N}]+/gu) ?? [];
}

export const length = (text: string): number => [...text].length;

export const byCodePoint = (a: string, b: string): number => Buffer.compare(Buffer.from(a), Buffer.from(b));

export function stem(word: string): string {
  const suffix = SUFFIXES.find((s) => word.endsWith(s) && length(word) - s.length >= 3);
  return suffix ? word.slice(0, -suffix.length) : word;
}

export function content(text: string): Array<[string, string]> {
  const out: Array<[string, string]> = [];
  for (const w of tokens(text)) {
    if (STOP.has(w) || NEG.has(w)) continue;
    out.push([w, stem(w)]);
  }
  return out;
}

export const stems = (text: string): string[] => content(text).map(([, s]) => s);

export function pyRound(value: number, digits = 0): number {
  const [whole, fraction = ""] = value.toFixed(20).split(".");
  if (fraction[digits] === "5" && /^0*$/.test(fraction.slice(digits + 1))) {
    const kept = whole + fraction.slice(0, digits);
    const down = Number(digits ? `${whole}.${fraction.slice(0, digits)}` : whole);
    return Number(kept.slice(-1)) % 2 === 0 ? down : Number((down + 10 ** -digits).toFixed(digits));
  }
  return Number(value.toFixed(digits));
}

export function surfaceMap(text: string): Map<string, string> {
  const m = new Map<string, string>();
  for (const [w, s] of content(text)) if (!m.has(s)) m.set(s, w);
  return m;
}
