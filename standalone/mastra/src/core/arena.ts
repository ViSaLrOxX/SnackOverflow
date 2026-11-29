import { judge, type Point } from "./analysis.ts";
import { pyRound } from "./text.ts";

export function duelScore(points: Point[], text: string) {
  const rows = points.map((p) => ({ ...judge(p, text), id: p.id, text: p.text }));
  const weight: Record<string, number> = { survived: 1.0, weakened: 0.5 };
  const sum = rows.reduce((a, r) => a + (weight[r.status] ?? 0.0), 0);
  return { rows, score: pyRound(sum / rows.length, 2) };
}

export type Boss = { points: Point[]; cleared: string[]; hp: number; max_hp: number };

export function bossTurn(d: Boss, text: string) {
  const state: Boss = { points: d.points, cleared: [...d.cleared], hp: d.hp, max_hp: d.max_hp };
  const hit: string[] = [];
  const wrong: string[] = [];
  const missing: Point[] = [];
  for (const p of state.points) {
    if (state.cleared.includes(p.id)) continue;
    const j: any = judge(p, text);
    if (j.status === "survived") {
      state.cleared.push(p.id);
      hit.push(p.text);
    } else {
      if (j.status === "distorted") wrong.push(p.text);
      missing.push(p);
    }
  }
  // Health left is in proportion to the ideas still standing, as in boss_health in whisperchain/arena.py.
  state.hp = pyRound((state.max_hp * (state.points.length - state.cleared.length)) / state.points.length);
  const hint = missing.length ? "Still standing: " + missing[0].text.split(" ")[0] + " ... think about the key idea there." : null;
  return { state, hit, wrong, hint, damage: d.hp - state.hp, missing: missing.map((p) => p.text), won: state.hp === 0 };
}
