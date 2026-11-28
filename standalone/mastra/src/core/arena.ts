import { judge, type Point } from "./analysis.ts";
import { pyRound } from "./interview.ts";

export function duelScore(points: Point[], text: string) {
  const rows = points.map((p) => ({ ...judge(p, text), id: p.id, text: p.text }));
  const weight: Record<string, number> = { survived: 1.0, weakened: 0.5 };
  const sum = rows.reduce((a, r) => a + (weight[r.status] ?? 0.0), 0);
  return { rows, score: Math.round((sum / rows.length) * 100) / 100 };
}

export type Boss = { points: Point[]; cleared: string[]; hp: number; max_hp: number };

export function bossTurn(d: Boss, text: string) {
  const state: Boss = { points: d.points, cleared: [...d.cleared], hp: d.hp, max_hp: d.max_hp };
  const per = state.max_hp / state.points.length;
  const hit: string[] = [];
  const wrong: string[] = [];
  const missing: Point[] = [];
  let dmg = 0;
  for (const p of state.points) {
    if (state.cleared.includes(p.id)) continue;
    const j: any = judge(p, text);
    if (j.status === "survived") {
      state.cleared.push(p.id);
      hit.push(p.text);
      dmg += per;
    } else {
      if (j.status === "distorted") wrong.push(p.text);
      missing.push(p);
    }
  }
  state.hp = state.cleared.length < state.points.length ? Math.max(0, pyRound(state.hp - dmg)) : 0;
  const hint = missing.length ? "Still standing: " + missing[0].text.split(" ")[0] + " ... think about the key idea there." : null;
  return { state, hit, wrong, hint, damage: pyRound(dmg), missing: missing.map((p) => p.text), won: state.hp === 0 };
}
