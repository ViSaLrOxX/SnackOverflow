import { NEG, STOP, stem, stems, surfaceMap, tokens } from "./text.ts";

export type Point = { id: string; text: string; keywords: string[]; wrong: string[] };
export type Judge = { status: string; coverage: number; matched: string[]; missing: string[]; wrong_found: string[]; negated: string[] };

export function parseKeyPoints(text: string): Point[] {
  const points: Point[] = [];
  const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
  lines.forEach((line, i) => {
    let wrong: string[] = [];
    let body = line;
    const bar = line.indexOf("|");
    if (bar >= 0) {
      body = line.slice(0, bar);
      let rest = line.slice(bar + 1).trim();
      if (rest.toLowerCase().startsWith("wrong:")) rest = rest.slice(6);
      wrong = rest.split(",").map((w) => w.trim()).filter(Boolean);
    }
    body = body.trim();
    points.push({ id: `p${i + 1}`, text: body, keywords: [...new Set(stems(body))].sort(), wrong });
  });
  return points;
}

export function wrongPresent(text: string, phrase: string): boolean {
  const seq = tokens(text).filter((w) => !STOP.has(w)).map(stem);
  const sub = stems(phrase);
  const n = sub.length;
  if (n === 0) return false;
  for (let i = 0; i + n <= seq.length; i++) {
    if (seq.slice(i, i + n).join("\u0000") === sub.join("\u0000") && !seq.slice(Math.max(0, i - 2), i).some((t) => NEG.has(t))) return true;
  }
  return false;
}

export function negatedKeywords(text: string, keywords: Set<string>): string[] {
  const toks = tokens(text);
  const flagged: Array<[string, string]> = [];
  const plain = new Set<string>();
  toks.forEach((w, i) => {
    const k = stem(w);
    if (keywords.has(k)) {
      const window = toks.slice(Math.max(0, i - 2), i);
      if (window.some((t) => NEG.has(t))) flagged.push([w, k]);
      else plain.add(k);
    }
  });
  return flagged.filter(([, k]) => !plain.has(k)).map(([w]) => w);
}

export function judge(point: Point, text: string, reference = ""): Judge {
  const stset = new Set(stems(text));
  const kws = point.keywords;
  const matched = kws.filter((k) => stset.has(k));
  let missing = kws.filter((k) => !stset.has(k));
  const cover = kws.length ? matched.length / kws.length : stset.size ? 1.0 : 0.0;
  const wrongFound = point.wrong.filter((ph) => wrongPresent(text, ph));
  const kwSet = new Set(kws);
  const keyNeg = new Set(negatedKeywords(point.text, kwSet));
  const refNeg = reference ? new Set(negatedKeywords(reference, kwSet)) : new Set<string>();
  const negated = negatedKeywords(text, kwSet).filter((w) => !keyNeg.has(w) && !refNeg.has(w));
  let status: string;
  if (wrongFound.length || (negated.length && cover >= 0.34)) status = "distorted";
  else if (cover >= 0.7) status = "survived";
  else if (cover >= 0.34) status = "weakened";
  else status = "lost";
  const shown = surfaceMap(point.text);
  missing = missing.map((k) => shown.get(k) ?? k);
  return { status, coverage: Math.round(cover * 100 + 1e-9) / 100, matched, missing, wrong_found: wrongFound, negated };
}

export const RANK: Record<string, number> = { survived: 0, weakened: 1, lost: 2, distorted: 3 };

export function wordDelta(prev: string, cur: string, point: Point): [string[], string[]] {
  const pm = surfaceMap(prev);
  const cm = surfaceMap(cur);
  const kws = new Set(point.keywords);
  const dropped: string[] = [];
  for (const st of stems(point.text)) {
    if (pm.has(st) && !cm.has(st) && kws.has(st)) dropped.push(pm.get(st)!);
  }
  const seen: string[] = [];
  for (const d of dropped) if (!seen.includes(d)) seen.push(d);
  const introduced: string[] = [];
  for (const [s, w] of cm) if (!pm.has(s) && !kws.has(s)) introduced.push(w);
  return [seen.slice(0, 2), introduced.slice(0, 3)];
}

export function locate(text: string, needle: string): [string | null, number | null] {
  const low = text.toLowerCase();
  let n = needle.toLowerCase().trim();
  if (n.startsWith("not ")) n = n.slice(4);
  const idx = n ? low.indexOf(n) : -1;
  if (idx < 0) return [null, null];
  const r = low.lastIndexOf(". ", idx);
  const start = r >= 0 ? Math.max(r + 2, 0) : 0;
  let end = low.indexOf(". ", idx);
  end = end < 0 ? text.length : end + 1;
  return [text.slice(start, end).trim(), Math.round((idx / Math.max(text.length, 1)) * 1000) / 1000];
}

export type Change = {
  step: number; from: string; to: string; dropped: string[]; introduced: string[]; to_phrase: string;
  narration: string; quote: string | null; at: number | null;
};

export function narrationLine(step: number, c: { to: string; dropped: string[]; introduced: string[]; to_phrase: string }): string {
  const d = c.dropped.join(" ");
  const i = c.to_phrase || c.introduced.join(" ");
  if (c.to === "distorted" && d && i) return `Here, between student ${step - 1} and student ${step}, '${d}' became '${i}'. Let's test the difference.`;
  if (c.to === "distorted" && i) return `Here, student ${step} turned the idea into '${i}'. Let's test the difference.`;
  if (d) return `Here, student ${step} lost '${d}'. Let's find out why it went missing.`;
  return `Here, student ${step} changed the idea. Let's compare it with the lecturer's version.`;
}

export function analyzeOffline(points: Point[], transcripts: string[]) {
  const n = transcripts.length;
  const lec = new Set(stems(transcripts[0]));
  const outPoints = points.map((p0) => {
    const heard = p0.keywords.filter((k) => lec.has(k));
    const sourceIssue = p0.keywords.length > 0 && heard.length / p0.keywords.length < 0.5;
    const p: Point = { ...p0, keywords: heard.length ? heard : p0.keywords };
    const steps: any[] = [];
    let first: Change | null = null;
    for (let s = 0; s < n; s++) {
      const j: any = judge(p, transcripts[s], transcripts[0]);
      j.step = s;
      if (s === 0) {
        j.status = "survived";
        j.wrong_found = [];
        j.negated = [];
      }
      steps.push(j);
      if (s >= 1 && first === null && !sourceIssue && RANK[j.status] > 0) {
        let [dropped, introduced] = wordDelta(transcripts[s - 1], transcripts[s], p);
        let toPhrase = "";
        if (j.wrong_found.length) toPhrase = j.wrong_found[0];
        else if (j.negated.length) toPhrase = "not " + j.negated[0];
        if (j.wrong_found.length) dropped = dropped.slice(0, 1);
        const c = { step: s, from: steps[s - 1].status, to: j.status, dropped, introduced, to_phrase: toPhrase };
        const [quote, at] = toPhrase ? locate(transcripts[s], toPhrase) : [null, null];
        first = { ...c, narration: narrationLine(s, c), quote, at };
      }
    }
    return { id: p.id, text: p.text, steps, first_change: first, source_issue: sourceIssue };
  });
  const stepSummary = Array.from({ length: n }, (_, s) => ({
    step: s,
    survived: outPoints.filter((p) => p.steps[s].status === "survived").length,
    total: outPoints.length,
  }));
  const changes = outPoints.map((p) => p.first_change).filter((c): c is Change => c !== null);
  const summary = changes.length
    ? `Meaning first changed at student ${Math.min(...changes.map((c) => c.step))}. ${changes.length} of ${outPoints.length} key points changed somewhere along the chain.`
    : "Every key point survived the chain.";
  return { engine: "offline", points: outPoints, steps: stepSummary, summary };
}
