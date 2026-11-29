import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { go } from "../hooks/useRoute";
import type { Boss, DailyCase, DailyVerdict, Duel } from "../types";
import { CalibrationNote, ConfidenceGate } from "./Confidence";
import { Card, ErrorNote, Spinner, useAction, XPToast } from "./ui";

function ShareId({ id }: { id: string }) {
  return (
    <span className="code-chip" title="Send this ID to a friend so they can join">
      ID <strong>{id}</strong>
      <button type="button" className="link small" onClick={() => navigator.clipboard?.writeText(id)}>Copy</button>
    </span>
  );
}

function JoinById({ game }: { game: "boss" | "duel" }) {
  const [id, setId] = useState("");
  return (
    <form className="row wrap join" onSubmit={(e) => { e.preventDefault(); go(`#/arena/${game}/${id.trim()}`); }}>
      <input className="auto" value={id} onChange={(e) => setId(e.target.value.replace(/[^a-z0-9]/gi, ""))}
        placeholder={`Friend's ${game} ID`} aria-label={`${game} ID`} />
      <button className="btn ghost" disabled={!id.trim()}>Join</button>
    </form>
  );
}

function keepAwards<T extends Boss | Duel>(next: T) {
  return (shown: T | null): T => ({ ...next, xp_awarded: next.xp_awarded ?? shown?.xp_awarded });
}

function usePoll(active: boolean, fn: () => void) {
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(fn, 4000);
    return () => window.clearInterval(timer);
  }, [active, fn]);
}

export function Daily() {
  const { user } = useIdentity();
  const [kase, setKase] = useState<DailyCase | null>(null);
  const [verdict, setVerdict] = useState<DailyVerdict | null>(null);
  const [text, setText] = useState("");
  const [first, setFirst] = useState<DailyVerdict["calibration"]>(null);
  const load = useAction();
  const solve = useAction();
  const run = load.run;

  useEffect(() => {
    void run(async () => setKase(await api.daily()));
  }, [run]);

  const submit = (e: FormEvent, confidence: number | null) => {
    e.preventDefault();
    void solve.run(async () => {
      const next = await api.answerDaily(user!.id, text.trim(), confidence);
      setVerdict(next);
      if (next.calibration) setFirst(next.calibration);
    });
  };

  return (
    <Card title="Today's challenge" aside={kase && <span className="muted small">{kase.day}</span>}>
      {!kase ? (load.error ? <ErrorNote error={load.error} /> : <Spinner />) : (
        <div className="form">
          <blockquote className="suspect">“{kase.statement}”</blockquote>
          <p>{kase.task}</p>
          <ConfidenceGate key={kase.id} note="Only your first try today counts towards your confidence record.">
            {(confidence) => (
              <form className="form" onSubmit={(e) => submit(e, verdict ? null : confidence)}>
                <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder="Your correction…" />
                <button className="btn primary" disabled={solve.busy || text.trim().length < 5}>
                  {solve.busy ? "Checking…" : "Submit"}
                </button>
              </form>
            )}
          </ConfidenceGate>
          {verdict && (
            <div className={`note ${verdict.correct ? "note-ok" : ""}`}>
              <strong>{verdict.correct ? "Solved." : "Not all of it yet. Try again."}</strong>
              <ul>{verdict.rows.map((r, i) => <li key={i}><span className={`tag s-${r.status}`}>{r.status}</span> {r.point}</li>)}</ul>
              <XPToast awards={verdict.xp_awarded} />
            </div>
          )}
          <CalibrationNote result={first} />
          <ErrorNote error={solve.error} />
        </div>
      )}
    </Card>
  );
}

export function BossBattle({ id }: { id?: string }) {
  const { user } = useIdentity();
  const me = user!;
  const [boss, setBoss] = useState<Boss | null>(null);
  const [text, setText] = useState("");
  const [attacks, setAttacks] = useState(0);
  const [last, setLast] = useState<Boss["calibration"]>(null);
  const { busy, error, run } = useAction();

  const refresh = useCallback(() => {
    api.boss(id!, me.id).then((next) => setBoss(keepAwards(next))).catch(() => undefined);
  }, [id, me.id]);
  useEffect(() => {
    if (id) void run(async () => setBoss(await api.boss(id, me.id)));
  }, [id, me.id, run]);
  usePoll(!!boss && !boss.won, refresh);

  return (
    <Card title="Boss battle" aside={boss && <ShareId id={boss.id} />}>
      {!boss ? (
        <div className="form">
          <p className="muted">Explain ideas correctly to wear the boss down. Up to six people can fight it together.</p>
          <div className="row wrap">
            <button className="btn primary" disabled={busy}
              onClick={() => run(async () => go(`#/arena/boss/${(await api.newBoss(me.id)).id}`))}>
              Face the Entropy Dragon
            </button>
            <JoinById game="boss" />
          </div>
        </div>
      ) : (
        <div className="form">
          <h3>{boss.boss}</h3>
          <div className="bar" role="meter" aria-label="Boss health" aria-valuenow={boss.hp} aria-valuemin={0} aria-valuemax={100}>
            <span style={{ width: `${boss.hp}%` }} />
          </div>
          <p className="small muted">{boss.hp}/100 health · {boss.players.join(", ")}</p>
          <p className="question">{boss.question}</p>
          {boss.won ? <p className="note note-ok">Defeated. Well fought.</p> : !boss.joined ? (
            <button className="btn primary" disabled={busy} onClick={() => run(async () => setBoss(await api.joinBoss(boss.id, me.id)))}>
              Join this battle
            </button>
          ) : (
            <ConfidenceGate key={attacks}>
              {(confidence) => (
                <form className="form" onSubmit={(e) => {
                  e.preventDefault();
                  void run(async () => {
                    const next = await api.attackBoss(boss.id, me.id, text.trim(), confidence);
                    setBoss(next);
                    setLast(next.calibration ?? null);
                    setAttacks((n) => n + 1);
                    setText("");
                  });
                }}>
                  <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder="Explain it…" />
                  <button className="btn primary" disabled={busy || !text.trim()}>{busy ? "Striking…" : "Attack"}</button>
                </form>
              )}
            </ConfidenceGate>
          )}
          <CalibrationNote result={last} />
          <XPToast awards={boss.xp_awarded?.filter((a) => a.user_id === me.id)} />
          {boss.turns.length > 0 && (
            <ol className="turn-log">
              {boss.turns.map((t, i) => (
                <li key={i}>
                  <strong>{t.player}</strong> dealt {t.damage}.
                  {t.hit.length > 0 && <span className="muted small"> Landed: {t.hit.join("; ")}</span>}
                  {t.wrong > 0 && <div className="small">{t.wrong} idea(s) came out backwards.</div>}
                  {t.follow_up ? <div className="small">{t.follow_up}</div> : t.hint && <div className="muted small">{t.hint}</div>}
                </li>
              ))}
            </ol>
          )}
          <button type="button" className="btn ghost" onClick={() => go("#/arena")}>Leave</button>
        </div>
      )}
      <ErrorNote error={error} />
    </Card>
  );
}

export function DuelCard({ id }: { id?: string }) {
  const { user } = useIdentity();
  const me = user!;
  const [duel, setDuel] = useState<Duel | null>(null);
  const [topic, setTopic] = useState("");
  const [points, setPoints] = useState("");
  const [text, setText] = useState("");
  const { busy, error, run } = useAction();

  const refresh = useCallback(() => {
    api.duel(id!, me.id).then((next) => setDuel(keepAwards(next))).catch(() => undefined);
  }, [id, me.id]);
  useEffect(() => {
    if (id) void run(async () => setDuel(await api.duel(id, me.id)));
  }, [id, me.id, run]);
  usePoll(!!duel && !duel.done, refresh);

  const lines = points.split("\n").map((p) => p.trim()).filter(Boolean);
  const create = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => go(`#/arena/duel/${(await api.newDuel(me.id, topic.trim(), lines)).id}`));
  };

  return (
    <Card title="Explanation duel" aside={duel && <ShareId id={duel.id} />}>
      {!duel ? (
        <>
          <form className="form" onSubmit={create}>
            <p className="muted">Two people explain the same topic. Neither sees any result until both have answered.</p>
            <label>Topic<input value={topic} onChange={(e) => setTopic(e.target.value)} maxLength={120} placeholder="How a heat pump works" /></label>
            <label>Key points to cover (one per line, up to 5)
              <textarea rows={3} value={points} onChange={(e) => setPoints(e.target.value)} />
            </label>
            <button className="btn primary" disabled={busy || !topic.trim() || !lines.length || lines.length > 5}>Start a duel</button>
          </form>
          <JoinById game="duel" />
        </>
      ) : (
        <div className="form">
          <h3>{duel.topic}</h3>
          <p className="small muted">{duel.players.length ? `Answered: ${duel.players.join(", ")}` : "Nobody has answered yet."}</p>
          {!duel.you && !duel.done && (
            <ConfidenceGate key={duel.id}>
              {(confidence) => (
                <form className="form" onSubmit={(e) => {
                  e.preventDefault();
                  void run(async () => setDuel(await api.submitDuel(duel.id, me.id, text.trim(), confidence)));
                }}>
                  <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} placeholder="Your explanation…" />
                  <button className="btn primary" disabled={busy || !text.trim()}>Submit my explanation</button>
                </form>
              )}
            </ConfidenceGate>
          )}
          {duel.you && !duel.done && <p className="note">Saved. Send your opponent the ID; results appear when they answer.</p>}
          {duel.feedback && duel.you && (
            <div className="note note-ok">
              <strong>{duel.feedback.summary}{duel.you.improved ? " Better than your last duel on this topic." : ""}</strong>
              <ul>{duel.you.rows.map((r, i) => <li key={i}><span className={`tag s-${r.status}`}>{r.status}</span> {r.point}</li>)}</ul>
              {duel.you.confidence !== null && duel.you.confidence !== undefined && (
                <p className="small">You rated your confidence {duel.you.confidence}% and scored {Math.round(duel.you.score * 100)}%.</p>
              )}
              {duel.feedback.ask_your_opponent_about.length > 0 && (
                <p>Ask your opponent about: {duel.feedback.ask_your_opponent_about.join("; ")}</p>
              )}
              <p className="small muted">
                {duel.feedback.clarity.words} words, {duel.feedback.clarity.average_sentence_words} per sentence,{" "}
                {duel.feedback.clarity.filler_words} filler words.
              </p>
              {duel.feedback.coach && <p>{duel.feedback.coach}</p>}
            </div>
          )}
          <XPToast awards={duel.xp_awarded} />
          <button type="button" className="btn ghost" onClick={() => go("#/arena")}>Leave</button>
        </div>
      )}
      <ErrorNote error={error} />
    </Card>
  );
}
