import { useCallback, useEffect, useRef, useState } from "react";
import { useAction } from "../components/ui";

export const POLL_MS = 4000;

/** A game other people can change: loaded at once, refreshed while it is still going, and never
 *  overwritten by an answer that is older than the one on screen. */
export function useLiveGame<T>(load: () => Promise<T>, over: (game: T) => boolean) {
  const [game, setGame] = useState<T | null>(null);
  const issued = useRef(0);
  const shown = useRef(0);
  const { busy, error, run } = useAction();

  const show = useCallback((ticket: number, next: T) => {
    if (ticket < shown.current) return;
    shown.current = ticket;
    setGame(next);
  }, []);

  const refresh = useCallback(() => {
    const ticket = ++issued.current;
    load().then((next) => show(ticket, next)).catch(() => undefined);
  }, [load, show]);

  /** Our own move: its reply replaces anything fetched before it came back. */
  const act = useCallback((move: () => Promise<T>) => run(async () => {
    const next = await move();
    show(++issued.current, next);
    return next;
  }), [run, show]);

  useEffect(() => {
    void act(load);
  }, [load, act]);

  const live = !!game && !over(game);
  useEffect(() => {
    if (!live) return;
    const timer = window.setInterval(refresh, POLL_MS);
    return () => window.clearInterval(timer);
  }, [live, refresh]);

  return { game, busy, error, act, refresh };
}
