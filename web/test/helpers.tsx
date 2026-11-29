import { act, fireEvent, screen } from "@testing-library/react";
import { vi } from "vitest";
import type { ChainSession, Dna, DnaCell, FirstChange, Health, Turn, User } from "../src/types";

export const student: User = { id: "u1", name: "Ana Reid", role: "student", leaderboard_opt_in: false };

export const healthy: Health = {
  ok: true, auth: "off", ai_providers: [], analysis_provider: "offline", interview_provider: "offline",
  speech_to_text: false, voiced_replay: false, voice_tutor: false, youtube: false, paraphrase_check: false,
  nsfw_check: false, offline_only: false, database: "sqlite",
};

export const world = {
  user: { ...student } as User,
  health: healthy as Health | null | undefined,
  setUser: vi.fn(),
  logout: vi.fn(),
  login: vi.fn(),
  devSignIn: vi.fn(async () => {}),
  identity: {} as Record<string, unknown>,
};

export function resetWorld(user: Partial<User> = {}, health: Partial<Health> = {}) {
  world.user = { ...student, ...user };
  world.health = { ...healthy, ...health };
  world.identity = {};
  for (const fn of [world.setUser, world.logout, world.login, world.devSignIn]) fn.mockClear();
}

export const authModule = {
  useIdentity: () => ({
    provider: "local", status: "ready", user: world.user, error: null, setUser: world.setUser,
    logout: world.logout, login: world.login, devSignIn: world.devSignIn, ...world.identity,
  }),
};

export interface Call {
  method: string;
  path: string;
  body: any;
  headers: Record<string, string>;
}

class Reply {
  constructor(public status: number, public body: unknown) {}
}

export const reply = (status: number, body: unknown = {}) => new Reply(status, body);
export const fail = (detail: string, status = 400) => new Reply(status, { detail });

type Route = unknown | ((call: Call) => unknown);

export function backend(routes: Record<string, Route>) {
  const calls: Call[] = [];
  const fetcher = vi.fn(async (url: string, init: RequestInit = {}) => {
    const body = init.body instanceof FormData ? Object.fromEntries(init.body.entries())
      : typeof init.body === "string" ? JSON.parse(init.body) : undefined;
    const call: Call = {
      method: init.method ?? "GET", path: String(url), body,
      headers: (init.headers ?? {}) as Record<string, string>,
    };
    calls.push(call);
    const exact = `${call.method} ${call.path}`;
    const bare = `${call.method} ${call.path.split("?")[0]}`;
    const key = exact in routes ? exact : bare;
    if (!(key in routes)) throw new Error(`unexpected request ${exact}`);
    const route = routes[key];
    let out = typeof route === "function" ? await route(call) : route;
    if (!(out instanceof Reply)) out = new Reply(200, out);
    const { status, body: data } = out as Reply;
    if (data instanceof Blob) return { ok: status < 300, status, blob: async () => data, json: async () => ({}) };
    return new Response(status === 204 ? null : JSON.stringify(data), { status });
  });
  vi.stubGlobal("fetch", fetcher);
  const sent = (method: string, part: string) => calls.filter((c) => c.method === method && c.path.includes(part));
  return { calls, routes, sent, last: (method: string, part: string) => sent(method, part).at(-1)! };
}

export const click = async (name: string | RegExp, role = "button") => {
  const el = await screen.findByRole(role, { name });
  await act(async () => {
    fireEvent.click(el);
  });
  return el;
};

export const type = async (el: Element, value: string) => {
  await act(async () => {
    fireEvent.change(el, { target: { value } });
  });
};

export const submit = async (el: Element) => {
  await act(async () => {
    fireEvent.submit(el.closest("form")!);
  });
};

export const tick = (ms = 0) => act(async () => {
  await vi.advanceTimersByTimeAsync(ms);
});

export const flush = () => act(async () => {
  await new Promise((r) => setTimeout(r, 0));
});

export function stubUrls() {
  const made: string[] = [];
  const revoked: string[] = [];
  vi.spyOn(URL, "createObjectURL").mockImplementation(() => {
    made.push(`blob:${made.length + 1}`);
    return made.at(-1)!;
  });
  vi.spyOn(URL, "revokeObjectURL").mockImplementation((u) => void revoked.push(u));
  return { made, revoked };
}

export const room = (over: Partial<ChainSession> = {}): ChainSession => ({
  id: "s1", code: "AB123", topic: "Heat pumps", mode: "group", seats: null, visibility: "private", status: "active",
  max_turns: 3, owner_id: "u1", is_owner: true, offline: false, reference_text: "Heat moves.",
  reference_audio_url: null, key_points: [{ id: "k1", text: "Heat moves", approved: true, wrong: [] }], turns: [],
  repairs: [], ...over,
  revealed: over.revealed ?? ((over.is_owner ?? true) || over.status === "repair" || over.status === "complete"),
  is_member: over.is_member ?? ((over.is_owner ?? true) || !!over.turns?.some((t) => t.user_id === "u1")
    || !!over.seats?.some((s) => s?.mine)),
});

export const turn = (index: number, over: Partial<Turn> = {}): Turn => ({
  id: `t${index + 1}`, index, speaker: `Speaker ${index + 1}`, user_id: `p${index}`, is_ai: false, ai_style: null,
  input_mode: "text", lang: "en", created_at: "2026-11-28T10:00:00Z", transcript: `Said ${index + 1}`, ...over,
});

export const cell = (turn_index: number, over: Partial<DnaCell> = {}): DnaCell => ({
  turn_id: `t${turn_index + 1}`, turn_index, status: "retained", evidence: null, note: null, verified: null,
  overridden: false, auto_status: null, verdict_reason: null, ...over,
});

export const change = (over: Partial<FirstChange> = {}): FirstChange => ({
  turn_id: "t2", turn_index: 1, status: "distorted", speaker: "Speaker 2", is_ai: false, before: "moves", after: "makes",
  note: "changed", quote: "makes heat", verified: true, overridden: false, uncertain: false, ...over,
});

export const dna = (): Dna => ({
  turns: [{ id: "t1", index: 0, speaker: "Speaker One", is_ai: false }, { id: "t2", index: 1, speaker: "Bot", is_ai: true }],
  key_points: [
    {
      key_point_id: "k1", text: "Heat moves", repair_status: "retained",
      cells: [cell(0), cell(1, { status: "distorted", note: "changed", evidence: "makes heat" })],
      first_change: change(),
    },
    { key_point_id: "k2", text: "Needs work", repair_status: null, cells: [cell(0), cell(1)], first_change: null },
  ],
});
