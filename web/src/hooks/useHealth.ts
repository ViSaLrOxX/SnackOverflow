import { useEffect, useState } from "react";
import { api } from "../api";
import type { Health } from "../types";

let cached: Promise<Health | null> | null = null;

export function useHealth(): Health | null | undefined {
  const [health, setHealth] = useState<Health | null | undefined>(undefined);
  useEffect(() => {
    cached ??= api.health().catch(() => {
      cached = null
      return null;
    });
    let live = true;
    cached.then((h) => live && setHealth(h));
    return () => {
      live = false;
    };
  }, []);
  return health;
}

const RECENT_KEY = "whisper:recent-sessions";

export function rememberSession(code: string, topic: string) {
  try {
    const list = recentSessions().filter((s) => s.code !== code);
    localStorage.setItem(RECENT_KEY, JSON.stringify([{ code, topic }, ...list].slice(0, 6)));
  } catch {
  }
}

export function recentSessions(): { code: string; topic: string }[] {
  try {
    return JSON.parse(localStorage.getItem(RECENT_KEY) ?? "[]");
  } catch {
    return [];
  }
}
