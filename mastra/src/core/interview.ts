import { pyRound, sentences, stem, stems, tokens } from "./text.ts";

const CONNECT = ["because", "therefore", "so", "since", "however", "which", "means", "thus", "hence", "while"];
const FILLER = new Set(["um", "uh", "erm", "like", "basically", "actually", "literally"]);

const clamp = (n: number) => Math.max(1, Math.min(5, n));

export function clarity(text: string) {
  const parts = sentences(text);
  const words = tokens(text);
  return {
    words: words.length,
    average_sentence_words: pyRound(words.length / (parts.length || 1), 1),
    filler_words: words.filter((w) => FILLER.has(w)).length,
  };
}

export function scoreAnswer(question: string, keywords: string[], followUp: string, text: string) {
  const words = tokens(text);
  const seen = new Set(words);
  const measure = clarity(text);
  let clear = 5;
  if (measure.average_sentence_words > 28) clear -= 2;
  else if (measure.average_sentence_words < 5) clear -= 1;
  clear -= Math.min(2, Math.floor(measure.filler_words / 2));
  if (measure.words < 12) clear -= 1;
  const asked = new Set(stems(question));
  const answered = new Set(stems(text));
  const shared = [...asked].filter((w) => answered.has(w)).length;
  const links = CONNECT.filter((w) => seen.has(w)).length;
  const all = new Set(words.map(stem));
  const covered = keywords.filter((k) => all.has(stem(k)));
  const missed = keywords.filter((k) => !covered.includes(k));
  const notes: string[] = [];
  if (measure.filler_words) notes.push(`Cut filler words (${measure.filler_words} found).`);
  if (!links) notes.push("Link your points with because or therefore to show reasoning.");
  if (missed.length) notes.push(`Not covered: ${missed.slice(0, 4).join(", ")}.`);
  return {
    clarity: Math.max(1, clear),
    relevance: clamp(pyRound(1 + (shared / Math.max(asked.size, 1)) * 8)),
    reasoning: clamp(1 + links + (measure.words >= 40 ? 1 : 0)),
    technical_accuracy: clamp(pyRound(1 + (4 * covered.length) / Math.max(1, keywords.length))),
    covered,
    missed,
    notes,
    exercises: missed.slice(0, 2).map((k) => `Explain ${k} in one sentence of your own.`),
    follow_up: followUp,
  };
}
