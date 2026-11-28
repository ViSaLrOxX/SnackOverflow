import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import type { ChainSession, ConceptStatus, DataLogEntry, Dna } from "../types";
import { ReadAloud } from "./ReadAloud";
import { Card, ErrorNote, useAction } from "./ui";

const STATUSES: ConceptStatus[] = ["retained", "partial", "omitted", "distorted"];

export function Findings({ session, dna, onDna }: { session: ChainSession; dna: Dna; onDna: (d: Dna) => void }) {
  const { user } = useIdentity();
  const me = user!;
  const [keyPoint, setKeyPoint] = useState("");
  const [turn, setTurn] = useState("");
  const [question, setQuestion] = useState("Where did it change, and how sure are you?");
  const [reply, setReply] = useState<{ reply: string; answered_by: string } | null>(null);
  const [status, setStatus] = useState<ConceptStatus>("retained");
  const [reason, setReason] = useState("");
  const ask = useAction();
  const judge = useAction();

  const row = dna.key_points.find((k) => k.key_point_id === keyPoint) ?? dna.key_points[0];
  const turnId = turn || row?.first_change?.turn_id || dna.turns[0]?.id;
  const cell = row?.cells.find((c) => c.turn_id === turnId);
  const member = session.is_owner || session.turns.some((t) => t.user_id === me.id);
  if (!member || !row || !cell) return null;

  const rule = (next: ConceptStatus | null) => judge.run(async () => {
    setKeyPoint(row.key_point_id);
    setTurn(cell.turn_id);
    onDna(await api.verdict(session.code, {
      user_id: me.id, turn_id: cell.turn_id, key_point_id: row.key_point_id, status: next, reason: reason.trim(),
    }));
    setReason("");
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void ask.run(async () => setReply(await api.askGuide(session.code, me.id, row.key_point_id, question.trim())));
  };

  return (
    <Card title="Question a finding">
      <p className="muted small">The automatic reading can be wrong. Ask about it, then record what your group decides.</p>
      <div className="form">
        <div className="row wrap">
          <label className="grow">Key point
            <select value={row.key_point_id} onChange={(e) => { setKeyPoint(e.target.value); setTurn(""); setReply(null); }}>
              {dna.key_points.map((k) => <option key={k.key_point_id} value={k.key_point_id}>{k.text}</option>)}
            </select>
          </label>
          <label>Turn
            <select value={cell.turn_id} onChange={(e) => setTurn(e.target.value)}>
              {dna.turns.map((t) => <option key={t.id} value={t.id}>{t.index + 1}. {t.speaker}</option>)}
            </select>
          </label>
        </div>
        <p>
          <span className={`tag s-${cell.status}`}>{cell.status}</span> {cell.note}
          {cell.evidence && <span className="muted"> “{cell.evidence}”</span>}
        </p>
        {cell.overridden && (
          <p className="small">
            Group verdict in place (automatic reading: {cell.auto_status}). Reason: {cell.verdict_reason}{" "}
            <button type="button" className="link" disabled={judge.busy} onClick={() => rule(null)}>Undo</button>
          </p>
        )}
        <form className="row wrap" onSubmit={submit}>
          <input className="grow auto" value={question} onChange={(e) => setQuestion(e.target.value)} aria-label="Question" maxLength={500} />
          <button className="btn" disabled={ask.busy || !question.trim()}>{ask.busy ? "Asking…" : "Ask the guide"}</button>
        </form>
        {reply && (
          <div className="quote">
            <p>{reply.reply}</p>
            <span className="muted small">Answered by {reply.answered_by}. </span>
            <ReadAloud text={reply.reply} />
          </div>
        )}
        <div className="row wrap">
          <select className="auto" value={status} onChange={(e) => setStatus(e.target.value as ConceptStatus)} aria-label="Group verdict">
            {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <input className="grow auto" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300}
            placeholder="Why the group reads it differently" aria-label="Reason" />
          <button type="button" className="btn" disabled={judge.busy || !reason.trim()} onClick={() => rule(status)}>
            Record group verdict
          </button>
        </div>
        <ErrorNote error={ask.error ?? judge.error} />
      </div>
    </Card>
  );
}

export function ReportTools({ session }: { session: ChainSession }) {
  const { user } = useIdentity();
  const me = user!;
  const [log, setLog] = useState<DataLogEntry[] | null>(null);
  const { busy, error, run } = useAction();

  const download = () => run(async () => {
    const report = await api.report(session.code, me.id);
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `whisper-chain-${session.code}.json`;
    a.click();
    URL.revokeObjectURL(url);
  });

  return (
    <Card title="Report and data log" className="card-quiet">
      <div className="row wrap">
        <button className="btn" disabled={busy} onClick={download}>Download report (JSON)</button>
        {session.is_owner && (
          <button className="btn ghost" disabled={busy}
            onClick={() => run(async () => setLog(await api.dataLog(session.code, me.id)))}>
            Show what left the server
          </button>
        )}
      </div>
      {log && (log.length === 0 ? (
        <p className="muted small">Nothing from this room was sent to a cloud service by the backend.</p>
      ) : (
        <ul className="small">
          {log.map((e, i) => (
            <li key={i}><strong>{e.service}</strong>: {e.purpose} ({e.bytes} bytes, {new Date(e.at).toLocaleString()})</li>
          ))}
        </ul>
      ))}
      <ErrorNote error={error} />
    </Card>
  );
}
