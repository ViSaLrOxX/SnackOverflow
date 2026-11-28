import { judge, parseKeyPoint, type Status } from "./analysis.ts";
import { pyRound } from "./text.ts";

const WEIGHTS: Record<Status, number> = { retained: 1, partial: 0.5, omitted: 0, distorted: 0 };

export function duelScore(keyPointLines: string[], text: string) {
  const points = keyPointLines.map(parseKeyPoint).filter((k) => k.text);
  const rows = points.map((k) => ({ point: k.text, status: judge(k.text, text, k.wrong).status }));
  const score = pyRound(rows.reduce((sum, r) => sum + WEIGHTS[r.status], 0) / Math.max(1, rows.length), 2);
  return { score, rows };
}

export function bossTurn(keyPointLines: string[], cleared: number[], text: string) {
  const points = keyPointLines.map(parseKeyPoint).filter((k) => k.text);
  const hit = points
    .map((k, i) => ({ k, i }))
    .filter(({ k, i }) => !cleared.includes(i) && judge(k.text, text, k.wrong).status === "retained")
    .map(({ i }) => i);
  const next = [...cleared, ...hit];
  const hp = (done: number) => pyRound((100 * (points.length - done)) / Math.max(1, points.length));
  return { cleared: next, hp: hp(next.length), damage: hp(cleared.length) - hp(next.length), won: hp(next.length) === 0 };
}
