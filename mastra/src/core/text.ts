export const STOP = new Set(`a an the and or but of to in on at for from with by as is are was were be been being it its this that
these those i you he she we they them his her their our your my me do does did done so if then than too very can could
would should will just also into onto about over under up down out off some any each more most such`.split(/\s+/));

export const NEG = new Set(["not", "no", "never", "cannot", "dont", "doesnt", "isnt", "arent", "wont", "without", "nothing", "neither", "nor", "none"]);

const SUFFIXES = ["ing", "ed", "es", "s", "e", "ly"];

export const length = (word: string) => [...word].length;

export function tokens(text: string): string[] {
  return text.toLowerCase().replace(/['’]/g, "").match(/[\p{L}\p{N}]+/gu) ?? [];
}

export function stem(word: string): string {
  const suffix = SUFFIXES.find((s) => word.endsWith(s) && length(word) - s.length >= 3);
  return suffix ? word.slice(0, -suffix.length) : word;
}

export function stems(text: string): string[] {
  return tokens(text).filter((w) => !STOP.has(w) && !NEG.has(w)).map(stem);
}

export function sentences(text: string): string[] {
  return text.trim().split(/(?<=[.!?])\s+/).map((s) => s.trim()).filter(Boolean);
}

export function pyRound(value: number, digits = 0): number {
  const [whole, fraction = ""] = value.toFixed(20).split(".");
  if (fraction[digits] === "5" && /^0*$/.test(fraction.slice(digits + 1))) {
    const kept = whole + fraction.slice(0, digits);
    const down = Number(digits ? `${whole}.${fraction.slice(0, digits)}` : whole);
    return Number(kept.slice(-1)) % 2 === 0 ? down : Number((down + 10 ** -digits).toFixed(digits));
  }
  return Number(value.toFixed(digits));
}
