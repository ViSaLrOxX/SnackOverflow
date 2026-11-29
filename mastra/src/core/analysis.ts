import { length, NEG, sentences, SPACE, stem, stems, STOP, strip, tokens } from "./text.ts";

export type Status = "retained" | "partial" | "omitted" | "distorted";

export interface KeyPoint {
  text: string;
  wrong: string[];
}

export interface Judgement {
  status: Status;
  evidence: string;
  note: string;
}

const STOPWORDS = new Set(`a an the and or but of to in on at by for with from as is are was were be been being it its this that
these those which who what when where how why than then so such into onto over under about also not no can
will would should could may might must do does did has have had you your we our they their he she his her
them us i me my there here just very more most less use uses used using directly`.split(/\s+/));

const GROUPS: Record<string, string> = {
  transfer: "move moves moved moving carry carries carried transfer transfers transferred transferring shift shifts pump pumps pumped",
  create: "produce produces produced producing generate generates generated generating create creates created creating make makes made making",
  convert: "convert converts converted converting turn turns transform transforms",
  release: "release releases released releasing liberate liberates emit emits emitted emitting",
  cold: "cold colder cool cooler coldest",
  warm: "warm warmer hot hotter heat-up",
  energy: "energy work power electricity electrical",
  region: "region regions place places area areas side sides space",
  increase: "increase increases increased increasing rise rises raise raises grow grows speed speeds speeding",
  decrease: "decrease decreases decreased decreasing fall falls drop drops lower lowers shrink shrinks slow slows slowed slowing",
  virus: "virus viruses viral",
  price: "price prices priced pricing",
  supply: "supply supplies supplied supplier suppliers",
  demand: "demand demands demanded",
  consume: "consume consumes consumed use-up uses-up",
  conserve: "conserve conserves conserved conservation",
  closed: "closed",
};

const CANON = new Map(Object.entries(GROUPS).flatMap(([canon, words]) => words.split(" ").map((w) => [w, canon] as const)));

const FLIPS: [string, string][] = [
  ["transfer", "create"], ["transfer", "convert"], ["release", "create"], ["convert", "create"],
  ["conserve", "consume"], ["conserve", "create"], ["increase", "decrease"], ["cold", "warm"],
  ["absorb", "release"], ["attract", "repel"], ["positive", "negative"], ["exothermic", "endothermic"],
  ["some", "all"], ["sometimes", "always"], ["often", "always"], ["may", "must"],
  ["pull", "push"], ["open", "closed"], ["recognise", "ignore"], ["recognize", "ignore"],
  ["oxygen", "carbondioxide"], ["create", "consume"], ["medium", "vacuum"], ["pull", "repel"],
  ["single", "multi"], ["oxygen", "nitrogen"], ["supply", "demand"],
];

const NUM_WORDS = new Set(["two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]);

const PARTNERS = new Map<string, Set<string>>();
for (const [x, y] of FLIPS) {
  if (!PARTNERS.has(x)) PARTNERS.set(x, new Set());
  if (!PARTNERS.has(y)) PARTNERS.set(y, new Set());
  PARTNERS.get(x)!.add(y);
  PARTNERS.get(y)!.add(x);
}

function roughStem(word: string): string {
  const suffix = ["ation", "ing", "ed", "es", "s", "ly"].find((s) => word.endsWith(s) && word.length > s.length + 3);
  return suffix ? word.slice(0, -suffix.length) : word;
}

const canon = (word: string) => CANON.get(word) ?? roughStem(word);

const DENIABLE: Record<string, string[]> = { create: ["transfer"], convert: ["transfer"], consume: ["conserve"] };

function denialWords(text: string): string[] {
  const lowered = text.toLowerCase()
    .replace(/\b(?:rather\s+than|instead\s+of)\b/g, "not")
    .replace(/\b(?:give|gives|gave|given|giving)\s+off\b/g, "release")
    .replace(/\bby-?\s?products?\b/g, " ")
    .replace(/\bheat[-\s]?pumps?\b/g, "heat")
    .replace(/\bcarbon\s+dioxide\b/g, "carbondioxide")
    .replace(/\bco2\b/g, "carbondioxide")
    .replace(/\bmulticellular\b/g, "multi celled")
    .replace(/\beffective\s+against\b/g, "work against")
    .replace(/\bcures?\b/g, "work");
  return tokens(lowered);
}

function splitDenied(text: string): { kept: Set<string>; denied: Set<string> } {
  const words = denialWords(text);
  const kept = new Set<string>();
  const denied = new Set<string>();
  words.forEach((w, i) => {
    if (STOPWORDS.has(w) || length(w) < 3) return;
    const c = canon(w);
    if (c in DENIABLE && (words.slice(Math.max(0, i - 2), i).some((t) => NEG.has(t)) || words[i + 1] === "none")) denied.add(c);
    else kept.add(c);
  });
  return { kept, denied };
}

export function meaningTokens(text: string): Set<string> {
  const lowered = text.toLowerCase()
    .replace(/\b(?:give|gives|gave|given|giving)\s+off\b/g, "release")
    .replace(/\bby-?\s?products?\b/g, " ")
    .replace(/\bheat[-\s]?pumps?\b/g, "heat")
    .replace(/\bcarbon\s+dioxide\b/g, "carbondioxide")
    .replace(/\bco2\b/g, "carbondioxide")
    .replace(/\bmulticellular\b/g, "multi celled")
    .replace(/\beffective\s+against\b/g, "work against")
    .replace(/\bcures?\b/g, "work");
  const words = lowered.match(/[a-z]+/g) ?? [];
  return new Set(words.filter((w) => !STOPWORDS.has(w) && length(w) >= 3).map(canon));
}

const WRONG_MARKER = new RegExp(String.raw`\|${SPACE}*wrong${SPACE}*:`, "i");

export function parseKeyPoint(line: string): KeyPoint {
  const trimmed = strip(line);
  const marker = WRONG_MARKER.exec(trimmed);
  if (!marker) return { text: trimmed, wrong: [] };
  return {
    text: strip(trimmed.slice(0, marker.index)),
    wrong: trimmed.slice(marker.index + marker[0].length).split(",").map(strip).filter(Boolean),
  };
}

export function wrongPresent(text: string, phrase: string): boolean {
  const seq = tokens(text).filter((w) => !STOP.has(w)).map(stem);
  const sub = stems(phrase);
  const n = sub.length;
  if (!n) return false;
  for (let i = 0; i + n <= seq.length; i++) {
    if (sub.every((s, j) => seq[i + j] === s) && !seq.slice(Math.max(0, i - 2), i).some((t) => NEG.has(t))) return true;
  }
  return false;
}

function negatedKeywords(text: string, keywords: Set<string>): { word: string; window: string[] }[] {
  const flagged: { word: string; key: string; window: string[] }[] = [];
  const plain = new Set<string>();
  for (const sentence of text.split(/[.!?;\n]+/)) {
    const words = tokens(sentence);
    words.forEach((word, i) => {
      const key = stem(word);
      if (!keywords.has(key)) return;
      const window = words.slice(Math.max(0, i - 2), i);
      if (window.some((t) => NEG.has(t))) flagged.push({ word, key, window });
      else plain.add(key);
    });
  }
  return flagged.filter((f) => !plain.has(f.key));
}

function closestSentence(text: string, point: Set<string>): string {
  let best = "";
  let bestScore = 0;
  for (const sentence of sentences(text)) {
    const words = meaningTokens(sentence);
    const score = [...point].filter((w) => words.has(w)).length;
    if (score > bestScore) [best, bestScore] = [sentence, score];
  }
  return best;
}

function flips(before: string, after: string): [string, string][] {
  const { kept: b, denied: bDenied } = splitDenied(before);
  const a = splitDenied(after).kept;
  const found: [string, string][] = [];
  for (const d of bDenied) {
    if (b.has(d)) continue;
    for (const good of DENIABLE[d]) if (b.has(good) && a.has(d)) found.push([good, d]);
  }
  for (const [x, y] of FLIPS) {
    for (const [old, next] of [[x, y], [y, x]]) {
      if (b.has(old) && a.has(next) && !a.has(old) && !b.has(next)) found.push([old, next]);
    }
  }
  const bNum = [...b].filter((w) => NUM_WORDS.has(w)).sort();
  const aNum = [...a].filter((w) => NUM_WORDS.has(w)).sort();
  for (const old of bNum) {
    if (aNum.includes(old)) continue;
    for (const next of aNum) if (!bNum.includes(next)) found.push([old, next]);
  }
  return found;
}

const CLAUSE_BREAK = /[.!?;:,]|\b(?:and|but|while|whereas|which|then|when)\b/i;

function localFlips(keyPoint: string, text: string): [string, string][] {
  const found = flips(keyPoint, text);
  if (!found.length) return found;
  const point = meaningTokens(keyPoint);
  const negHeads = new Set<string>();
  for (const clause of text.split(new RegExp(CLAUSE_BREAK.source, "gi"))) {
    const words = denialWords(clause);
    for (let i = 0; i < words.length; i++) {
      if (!NEG.has(words[i])) continue;
      const head = words.slice(i + 1, i + 4).find((x) => canonOf(x) !== null);
      if (head) negHeads.add(canon(head));
    }
  }
  if ([...negHeads].some((h) => point.has(h))) return [];
  const clauses = text.split(new RegExp(CLAUSE_BREAK.source, "gi")).map(meaningTokens);
  return found.filter(([old, next]) => {
    const anchor = [...point].filter((t) => t !== old && t !== next);
    if (!anchor.length) return true;
    return clauses.some((c) => c.has(next) && !c.has(old) && anchor.some((t) => c.has(t)));
  });
}

function newNegations(keyPoint: string, text: string, reference: string): string[] {
  const keywords = new Set(stems(keyPoint));
  const expected = new Set([...negatedKeywords(keyPoint, keywords), ...negatedKeywords(reference, keywords)].map((f) => f.word));
  const point = meaningTokens(keyPoint);
  const kpDenied = splitDenied(keyPoint).denied;
  const opposites = new Set([
    ...FLIPS.filter(([x]) => point.has(x)).map(([, y]) => y),
    ...FLIPS.filter(([, y]) => point.has(y)).map(([x]) => x),
  ]);
  const { kept, denied } = splitDenied(text);
  if ([...opposites].filter((o) => !point.has(o)).some((o) => kept.has(o))) return [];
  const negClauseStems = new Set<string>();
  for (const clause of keyPoint.split(new RegExp(CLAUSE_BREAK.source, "gi"))) {
    const words = denialWords(clause);
    if (words.some((w) => NEG.has(w))) for (const x of words) if (canonOf(x) !== null) negClauseStems.add(stem(x));
  }
  return negatedKeywords(text, keywords)
    .filter(({ word }) => {
      const c = canon(word);
      if (kpDenied.has(c)) return false;
      if (negClauseStems.has(stem(word))) return false;
      if (denied.has(c) && DENIABLE[c].some((p) => kept.has(p) && point.has(p))) return false;
      return !expected.has(word);
    })
    .map(({ word }) => word);
}

function deniedClaim(keyPoint: string, text: string, reference: string): string | null {
  const point = meaningTokens(keyPoint);
  if (!point.size) return null;
  const kpDenied = splitDenied(keyPoint).denied;
  const keywords = new Set(stems(keyPoint));
  const expected = new Set([...negatedKeywords(keyPoint, keywords), ...negatedKeywords(reference, keywords)].map((f) => f.word));
  const opposites = new Set([
    ...FLIPS.filter(([x]) => point.has(x)).map(([, y]) => y),
    ...FLIPS.filter(([, y]) => point.has(y)).map(([x]) => x),
  ]);
  const textKept = splitDenied(text).kept;
  if ([...opposites].filter((o) => !point.has(o)).some((o) => textKept.has(o))) return null;
  for (const clause of text.split(new RegExp(CLAUSE_BREAK.source, "gi"))) {
    const words = denialWords(clause);
    for (let i = 0; i < words.length; i++) {
      if (!NEG.has(words[i])) continue;
      if (words[i] === "nor" && words.slice(0, i).includes("neither")) continue;
      const head = words.slice(i + 1, i + 4).find((x) => !STOPWORDS.has(x) && length(x) >= 3);
      if (!head) continue;
      const c = canon(head);
      if (kpDenied.has(c) || (opposites.has(c) && !point.has(c)) || expected.has(head)) continue;
      const clauseTokens = meaningTokens(clause);
      const overlap = [...point].filter((w) => clauseTokens.has(w)).length;
      if (overlap * 5 >= point.size * 2) return head;
    }
  }
  return null;
}

const canonOf = (word: string): string | null => (STOPWORDS.has(word) || length(word) < 3 ? null : canon(word));

function ruledOut(keyPoint: string, text: string, kept: Set<string>): string | null {
  const denied = splitDenied(keyPoint).denied;
  const ruled = [...denied].filter((d) => kept.has(d)).sort();
  if (ruled.length) return ruled[0];
  for (const clause of keyPoint.split(new RegExp(CLAUSE_BREAK.source, "gi"))) {
    const words = denialWords(clause);
    const contentWords = words.filter((x) => canonOf(x) !== null);
    const flagged = new Set(negatedKeywords(text, new Set(contentWords.map(stem))).map((f) => stem(f.word)));
    for (let i = 0; i < words.length; i++) {
      if (!NEG.has(words[i])) continue;
      const head = words.slice(i + 1, i + 4).find((x) => canonOf(x) !== null);
      if (!head) continue;
      const c = canon(head);
      if (!kept.has(c) || flagged.has(stem(head))) continue;
      if (contentWords.some((other) => canon(other) !== c && kept.has(canon(other)) && !flagged.has(stem(other)))) return head;
    }
  }
  return null;
}

export function judge(keyPoint: string, text: string, wrong: string[] = [], reference = "", threshold = 0.5): Judgement {
  const point = meaningTokens(keyPoint);
  const said = meaningTokens(text);
  const { kept, denied } = splitDenied(text);
  const partners = [...denied].flatMap((d) => DENIABLE[d]);
  if (denied.size && !partners.some((p) => kept.has(p))) {
    const own = splitDenied(keyPoint).denied;
    for (const d of denied) if (!own.has(d)) said.delete(d);
  }
  for (const p of point) if ([...(PARTNERS.get(p) ?? [])].some((x) => kept.has(x))) said.add(p);
  const recall = [...point].filter((w) => said.has(w)).length / Math.max(1, point.size);
  const quote = closestSentence(text, point);

  const mistake = wrong.find((p) => wrongPresent(text, p));
  if (mistake) {
    const evidence = sentences(text).find((s) => wrongPresent(s, mistake)) ?? quote;
    return { status: "distorted", evidence, note: `It states the known mistake "${mistake}".` };
  }
  const kpDenied = splitDenied(keyPoint).denied;
  const ruled = ruledOut(keyPoint, text, kept);
  if (ruled) {
    return { status: "distorted", evidence: quote, note: `It states "${ruled}", which the point itself rules out.` };
  }
  const swapped = localFlips(keyPoint, text)[0];
  if (swapped) {
    return { status: "distorted", evidence: quote, note: `"${swapped[0]}" became "${swapped[1]}", which changes the meaning.` };
  }
  const negated = newNegations(keyPoint, text, reference)[0];
  if (negated && recall >= 0.34) {
    return { status: "distorted", evidence: quote, note: `"${negated}" is now denied, which reverses the point.` };
  }
  const deniedHead = deniedClaim(keyPoint, text, reference);
  if (deniedHead) {
    return { status: "distorted", evidence: quote, note: `"${deniedHead}" is now denied, which reverses the point.` };
  }
  if (recall >= threshold) return { status: "retained", evidence: quote, note: "" };
  if (recall >= 0.34) {
    const missing = [...point].filter((w) => !said.has(w)).sort().join(", ") || "part of the point";
    return { status: "partial", evidence: quote, note: `Missing: ${missing}.` };
  }
  return { status: "omitted", evidence: "", note: "This point was not mentioned." };
}

export function compareChain(keyPointLines: string[], reference: string, turns: string[], threshold = 0.5) {
  return keyPointLines.map(parseKeyPoint).filter((k) => k.text).map((k) => {
    const cells = turns.map((text) => judge(k.text, text, k.wrong, reference, threshold));
    const first = cells.findIndex((c) => c.status !== "retained");
    return {
      keyPoint: k.text,
      cells,
      firstChange: first < 0 ? null : {
        turn: first + 1, status: cells[first].status, note: cells[first].note,
        before: first ? turns[first - 1] : reference, after: turns[first],
      },
    };
  });
}
