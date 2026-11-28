import { useCallback, useState, type ReactNode } from "react";
import type { XPAward } from "../types";

export function ErrorNote({ error, onDismiss }: { error: string | null; onDismiss?: () => void }) {
  if (!error) return null;
  return (
    <div className="note note-error" role="alert">
      <span>{error}</span>
      {onDismiss && (
        <button className="link" onClick={onDismiss} aria-label="Dismiss">
          Dismiss
        </button>
      )}
    </div>
  );
}

export function Card({ title, aside, children, className = "" }: {
  title?: ReactNode; aside?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={`card ${className}`}>
      {(title || aside) && (
        <header className="card-head">
          {title && <h2>{title}</h2>}
          {aside}
        </header>
      )}
      {children}
    </section>
  );
}

export const Spinner = ({ label = "Loading" }: { label?: string }) => (
  <span className="spinner" role="status">
    <span className="spinner-dot" aria-hidden /> {label}…
  </span>
);

export function XPToast({ awards }: { awards?: XPAward[] }) {
  const total = (awards ?? []).reduce((s, a) => s + a.points, 0);
  if (!total) return null;
  return (
    <div className="note note-xp">
      +{total} XP · {awards!.map((a) => a.kind.replace(/_/g, " ")).join(", ")}
    </div>
  );
}

export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = useCallback(async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return undefined;
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, error, setError, run };
}

export const statusLabel: Record<string, string> = {
  reference_pending: "At the trailhead",
  active: "On the trail",
  repair: "Regrouping (repair)",
  complete: "Back at camp",
};
