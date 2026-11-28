export const STOP = new Set(
  `a an the and or but of to in on at for from with by as is are was were be been being it its this that
these those i you he she we they them his her their our your my me do does did done so if then than too very can could
would should will just also into onto about over under up down out off some any each more most such`.split(/\s+/),
);
export const NEG = new Set(["not", "no", "never", "cannot", "dont", "doesnt", "isnt", "arent", "wont", "without", "nothing"]);
const SUFFIXES = ["ing", "ed", "es", "s", "e", "ly"];

export function tokens(text: string): string[] {
  return text.toLowerCase().replace(/'/g, "").replace(/\u2019/g, "").match(/[\p{L}\p{N}]+/gu) ?? [];
}

export function stem(word: string): string {
  for (const suf of SUFFIXES) {
    if (word.endsWith(suf) && word.length - suf.length >= 3) return word.slice(0, word.length - suf.length);
  }
  return word;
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

export function surfaceMap(text: string): Map<string, string> {
  const m = new Map<string, string>();
  for (const [w, s] of content(text)) if (!m.has(s)) m.set(s, w);
  return m;
}
