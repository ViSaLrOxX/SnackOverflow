import { tokens, stem, stems } from "./text.ts";

export type Question = { q: string; kw: string[]; follow: string };

const CONNECT = new Set(["because", "therefore", "so", "since", "however", "which", "means", "thus", "hence", "while"]);
const FILLER = new Set(["um", "uh", "erm", "like", "basically", "actually", "literally"]);

export function pyRound(x: number): number {
  const f = Math.floor(x);
  const d = x - f;
  if (d < 0.5) return f;
  if (d > 0.5) return f + 1;
  return f % 2 === 0 ? f : f + 1;
}

export function sentences(text: string): string[] {
  return text.trim().split(/(?<=[.!?])\s+/).map((s) => s.trim()).filter(Boolean);
}

export function clarity(text: string) {
  const ss = sentences(text);
  const count = ss.length || 1;
  const words = tokens(text);
  const avg = words.length / count;
  const filler = words.filter((w) => FILLER.has(w)).length;
  return { words: words.length, average_sentence_words: Math.round(avg * 10) / 10, filler_words: filler };
}

export function interviewFeedback(q: Question, text: string) {
  const words = tokens(text);
  const ws = new Set(words);
  const sts = new Set(stems(text));
  const cl = clarity(text);
  let clarityScore = 5;
  if (cl.average_sentence_words > 28) clarityScore -= 2;
  else if (cl.average_sentence_words < 5) clarityScore -= 1;
  clarityScore -= Math.min(2, Math.floor(cl.filler_words / 2));
  if (cl.words < 12) clarityScore -= 1;
  const qstems = new Set(stems(q.q));
  let overlap = 0;
  for (const s of qstems) if (sts.has(s)) overlap++;
  const rel = overlap / Math.max(qstems.size, 1);
  const relevance = Math.max(1, Math.min(5, pyRound(1 + rel * 8)));
  let conn = 0;
  for (const w of ws) if (CONNECT.has(w)) conn++;
  const reasoning = Math.max(1, Math.min(5, 1 + conn + (cl.words >= 40 ? 1 : 0)));
  const allst = new Set(words.map(stem));
  const hit = q.kw.filter((k) => allst.has(stem(k)));
  const miss = q.kw.filter((k) => !hit.includes(k));
  const accuracy = Math.max(1, Math.min(5, pyRound(1 + (4 * hit.length) / q.kw.length)));
  const exercises = miss.slice(0, 2).map((k) => `Explain ${k} in one sentence of your own.`);
  const notes: string[] = [];
  if (cl.filler_words) notes.push(`Cut filler words (${cl.filler_words} found).`);
  if (conn === 0) notes.push("Link your points with because or therefore to show reasoning.");
  if (miss.length) notes.push("Not covered: " + miss.slice(0, 4).join(", ") + ".");
  const fb: any = {
    scores: { clarity: Math.max(1, clarityScore), relevance, reasoning, accuracy },
    covered: hit, missed: miss, notes, exercises,
  };
  if (miss.length) fb.follow_up = q.follow;
  return fb;
}
