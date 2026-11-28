import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import type { ChainSession } from "../types";
import { Card, ErrorNote, useAction } from "./ui";

export function SeatsCard({ session, onChange }: { session: ChainSession; onChange: () => void }) {
  const { user } = useIdentity();
  const [name, setName] = useState("");
  const { busy, error, run } = useAction();
  const seats = session.seats ?? [];
  const open = seats.some((s, i) => !s && i >= session.turns.length);

  const join = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      await api.takeSeat(session.code, user!.id, name.trim());
      setName("");
      onChange();
    });
  };

  return (
    <Card title="Seats">
      <p className="muted small">Each seat belongs to a name. Join from your own device, or add everyone on one laptop and pass it round.</p>
      <ol className="seats">
        {seats.map((s, i) => {
          const turn = session.turns[i];
          return (
            <li key={i}>
              <strong>{turn?.is_ai ? "AI participant" : s?.name ?? "Empty"}</strong>{" "}
              {turn ? <span className="tag s-retained">done</span> : i === session.turns.length && <span className="tag">next</span>}
              {!turn && s && (s.mine || session.is_owner) && (
                <button className="link small" disabled={busy} onClick={() => run(async () => {
                  await api.leaveSeat(session.code, i, user!.id);
                  onChange();
                })}>
                  Free this seat
                </button>
              )}
            </li>
          );
        })}
      </ol>
      {open && (
        <form className="row wrap" onSubmit={join}>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} aria-label="Name for the seat" placeholder="Name" />
          <button className="btn" disabled={busy || !name.trim()}>Take the next free seat</button>
        </form>
      )}
      <ErrorNote error={error} />
    </Card>
  );
}
