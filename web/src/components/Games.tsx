import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { useLiveGame } from "../hooks/useLiveGame";
import { go } from "../hooks/useRoute";
import type { ArenaCatalog, Boss, DailyCase, DailyVerdict, Duel } from "../types";
import { CalibrationNote, ConfidenceGate } from "./Confidence";
import { Card, ErrorNote, Spinner, useAction, XPToast } from "./ui";

export type GameKind = "boss" | "duel";

/** Accepts a bare ID or a whole pasted invite link. */
export function gameId(raw: string): string {
  const last = raw.trim().split(/[/\s]+/).filter(Boolean).pop() ?? "";
  return last.replace(/[^a-z0-9]/gi, "").toLowerCase();
}

export const inviteLink = (game: GameKind, id: string) =>
  `${window.location.origin}${window.location.pathname}#/arena/${game}/${id}`;

function Share({ game, id }: { game: GameKind; id: string }) {
  const [said, setSaid] = useState("");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(inviteLink(game, id));
      setSaid("Link copied");
    } catch {
      setSaid("Couldn't copy. Select the ID instead");
    }
  };
  return (
    <span className="code-chip" title="Send this to a friend so they can join">
      ID <strong>{id}</strong>
      <button type="button" className="link small" onClick={copy}>Copy invite link</button>
      <span className="muted small" role="status">{said}</span>
    </span>
  );
}

function JoinById({ game }: { game: GameKind }) {
  const [raw, setRaw] = useState("");
  const id = gameId(raw);
  return (
    <form className="row wrap join" onSubmit={(e) => { e.preventDefault(); if (id) go(`#/arena/${game}/${id}`); }}>
      <input className="auto" value={raw} onChange={(e) => setRaw(e.target.value)}
        placeholder={`Friend's ${game} ID or link`} aria-label={`${game} ID`} />
      <button className="btn ghost" disabled={!id}>Join</button>
    </form>
  );
}

function OffGrid({ checked, onChange }: { checked: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className="check">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      Off-grid: mark answers on this server only, never with an AI service
    </label>
  );
}

const Back = () => (
  <button type="button" className="btn ghost" onClick={() => go("#/arena")}>Back to the Arena</button>
);

/** What to show for a game ID before (or instead of) the game itself. */
function Waiting({ game, error }: { game: GameKind; error: string | null }) {
  if (!error) return <Spinner label={`Finding that ${game}`} />;
  return (
    <div className="form">
      <ErrorNote error={error} />
      <JoinById game={game} />
      <Back />
    </div>
  );
}

export function Daily({ onScored }: { onScored: () => void }) {
  const { user } = useIdentity();
  const me = user!;
  const [kase, setKase] = useState<DailyCase | null>(null);
  const [verdict, setVerdict] = useState<DailyVerdict | null>(null);
  const [text, setText] = useState("");
  const [first, setFirst] = useState<DailyVerdict["calibration"]>(null);
  const load = useAction();
  const solve = useAction();
  const run = load.run;

  const fetchCase = useCallback(
    () => run(async () => setKase(await api.daily(me.id))),
    [run, me.id],
  );
  useEffect(() => {
    void fetchCase();
  }, [fetchCase]);

  const submit = (e: FormEvent, confidence: number | null) => {
    e.preventDefault();
    void solve.run(async () => {
      try {
        const next = await api.answerDaily(me.id, text.trim(), confidence, kase!.day);
        setVerdict(next);
        if (next.calibration) setFirst(next.calibration);
        if (next.solved) setKase({ ...kase!, solved: true });
        onScored();
      } catch (error) {
        // Past midnight: swap in the new statement so the next try counts.
        if ((error as { status?: number }).status === 409) {
          setVerdict(null);
          setFirst(null);
          setText("");
          await fetchCase();
        }
        throw error;
      }
    });
  };

  return (
    <Card title="Today's challenge" aside={kase && <span className="muted small">{kase.day}</span>}>
      {!kase ? (load.error ? <ErrorNote error={load.error} /> : <Spinner />) : (
        <div className="form">
          <p className="eyebrow">{kase.topic}</p>
          {kase.solved && <p className="note note-ok">Solved today. A new statement arrives tomorrow (UTC).</p>}
          <blockquote className="suspect">“{kase.statement}”</blockquote>
          <p>{kase.task}</p>
          <ConfidenceGate key={`${kase.id}-${kase.day}`} note="Only your first try today counts towards your confidence record.">
            {(confidence) => (
              <form className="form" onSubmit={(e) => submit(e, verdict ? null : confidence)}>
                <textarea rows={3} maxLength={4000} value={text} onChange={(e) => setText(e.target.value)}
                  aria-label="Your correction" placeholder="Your correction…" />
                <button className="btn primary" disabled={solve.busy || text.trim().length < 5}>
                  {solve.busy ? "Checking…" : "Submit"}
                </button>
              </form>
            )}
          </ConfidenceGate>
          {verdict && (
            <div className={`note ${verdict.correct ? "note-ok" : ""}`} role="status">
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

export function BossLobby({ catalog }: { catalog: ArenaCatalog | null }) {
  const { user } = useIdentity();
  const me = user!;
  const [offline, setOffline] = useState(false);
  const { busy, error, run } = useAction();
  const fight = (boss: string) =>
    run(async () => go(`#/arena/boss/${(await api.newBoss(me.id, { boss, offline })).id}`));

  return (
    <Card title="Boss battle">
      <div className="form">
        <p className="muted">
          Explain ideas correctly to wear a boss down. A move that lands nothing costs the team a heart.
          Up to {catalog?.rules.boss_players ?? 6} people can fight together; everyone who lands a hit shares the win.
        </p>
        {!catalog ? <Spinner label="Waking the bosses" /> : (
          <ul className="picks">
            {catalog.bosses.map((b) => (
              <li key={b.id}>
                <div className="grow">
                  <strong>{b.name}</strong> <span className="muted small">· {b.topic} · {b.ideas} ideas</span>
                  <div className="small">{b.question}</div>
                </div>
                <button type="button" className="btn primary" disabled={busy} onClick={() => fight(b.id)}
                  aria-label={`Fight the ${b.name}`}>Fight</button>
              </li>
            ))}
          </ul>
        )}
        <OffGrid checked={offline} onChange={setOffline} />
        <p className="small muted">You can also summon a boss from the lost ideas at the end of a chain.</p>
        <JoinById game="boss" />
        <ErrorNote error={error} />
      </div>
    </Card>
  );
}

function Hearts({ left, max }: { left: number; max: number }) {
  return (
    <span className="hearts" role="img" aria-label={`${left} of ${max} hearts left`}>
      {"♥".repeat(left)}<span className="spent">{"♡".repeat(max - left)}</span>
    </span>
  );
}

export function BossBattle({ id }: { id: string }) {
  const { user } = useIdentity();
  const me = user!;
  const load = useCallback(() => api.boss(id, me.id), [id, me.id]);
  const { game: boss, busy, error, act, refresh } = useLiveGame<Boss>(load, (b) => b.status !== "active");
  const [text, setText] = useState("");
  const [moves, setMoves] = useState(0);
  const [last, setLast] = useState<Boss["calibration"]>(null);

  const attack = (e: FormEvent, confidence: number | null) => {
    e.preventDefault();
    void act(async () => {
      try {
        const next = await api.attackBoss(boss!.id, me.id, text.trim(), confidence);
        setLast(next.calibration ?? null);
        setMoves((n) => n + 1);
        setText("");
        return next;
      } catch (failed) {
        refresh(); // someone else may have ended the battle
        throw failed;
      }
    });
  };

  let controls: ReactNode = null;
  if (boss) {
    if (boss.status === "won") {
      controls = (
        <p className="note note-ok">
          Defeated. Well fought{boss.contributors.length ? `, ${boss.contributors.join(", ")}` : ""}.
        </p>
      );
    } else if (boss.status === "lost") {
      controls = (
        <div className="note">
          <strong>The boss won this time.</strong>
          <p>Ideas still standing, worth going over before a rematch:</p>
          <ul>{boss.revealed.map((idea) => <li key={idea}>{idea}</li>)}</ul>
        </div>
      );
    } else if (!boss.joined) {
      controls = (
        <button type="button" className="btn primary" disabled={busy} onClick={() => act(() => api.joinBoss(boss.id, me.id))}>
          Join this battle
        </button>
      );
    } else {
      controls = (
        <ConfidenceGate key={moves}>
          {(confidence) => (
            <form className="form" onSubmit={(e) => attack(e, confidence)}>
              <textarea rows={3} maxLength={4000} value={text} onChange={(e) => setText(e.target.value)}
                aria-label="Your explanation" placeholder="Explain it…" />
              <button className="btn primary" disabled={busy || !text.trim()}>{busy ? "Striking…" : "Attack"}</button>
            </form>
          )}
        </ConfidenceGate>
      );
    }
  }

  return (
    <Card title="Boss battle" aside={boss && <Share game="boss" id={boss.id} />}>
      {!boss ? <Waiting game="boss" error={error} /> : (
        <div className="form">
          <h3>{boss.boss}</h3>
          <div className="bar" role="meter" aria-label="Boss health" aria-valuenow={boss.hp} aria-valuemin={0} aria-valuemax={100}>
            <span style={{ width: `${boss.hp}%` }} />
          </div>
          <p className="small muted">
            {boss.hp}/100 health · {boss.remaining} of {boss.ideas} ideas standing · <Hearts left={boss.hearts} max={boss.max_hearts} />
          </p>
          <p className="small muted">Fighting: {boss.players.join(", ")}</p>
          <p className="question">{boss.question}</p>
          {controls}
          <CalibrationNote result={last} />
          <XPToast awards={boss.earned} />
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
          <ErrorNote error={error} />
          <Back />
        </div>
      )}
    </Card>
  );
}

export function DuelLobby({ catalog }: { catalog: ArenaCatalog | null }) {
  const { user } = useIdentity();
  const me = user!;
  const [own, setOwn] = useState(false);
  const [preset, setPreset] = useState("");
  const [topic, setTopic] = useState("");
  const [points, setPoints] = useState("");
  const [offline, setOffline] = useState(false);
  const { busy, error, run } = useAction();

  const lines = points.split("\n").map((p) => p.trim()).filter(Boolean);
  const chosen = preset || catalog?.duel_topics[0]?.id || "";
  const ready = own ? !!topic.trim() && lines.length >= 1 && lines.length <= 5 : !!chosen;
  const create = (e: FormEvent) => {
    e.preventDefault();
    const setup = own ? { topic: topic.trim(), key_points: lines } : { preset: chosen };
    void run(async () => go(`#/arena/duel/${(await api.newDuel(me.id, { ...setup, offline })).id}`));
  };

  return (
    <Card title="Explanation duel">
      <p className="muted">Two people explain the same topic. Neither sees any result until both have answered.</p>
      <div className="seg">
        <button type="button" className={own ? "" : "on"} aria-pressed={!own} onClick={() => setOwn(false)}>Ready-made topic</button>
        <button type="button" className={own ? "on" : ""} aria-pressed={own} onClick={() => setOwn(true)}>Write your own</button>
      </div>
      <form className="form" onSubmit={create}>
        {own ? (
          <>
            <label>Topic<input value={topic} onChange={(e) => setTopic(e.target.value)} maxLength={120} placeholder="How a heat pump works" /></label>
            <label>Key points to cover (one per line, up to 5)
              <textarea rows={3} value={points} onChange={(e) => setPoints(e.target.value)} />
            </label>
            <p className="muted small">You will have seen the key points, and your opponent is told that you wrote them.</p>
          </>
        ) : !catalog ? <Spinner label="Fetching topics" /> : (
          <label>Duel topic
            <select value={chosen} onChange={(e) => setPreset(e.target.value)}>
              {catalog.duel_topics.map((t) => <option key={t.id} value={t.id}>{t.topic} ({t.ideas} key points)</option>)}
            </select>
          </label>
        )}
        <OffGrid checked={offline} onChange={setOffline} />
        <button className="btn primary" disabled={busy || !ready}>Start a duel</button>
      </form>
      <JoinById game="duel" />
      <ErrorNote error={error} />
    </Card>
  );
}

function DuelResult({ duel }: { duel: Duel }) {
  const { you, feedback } = duel;
  if (!you || !feedback) return null;
  return (
    <div className="note note-ok" role="status">
      <strong>{feedback.summary}{you.improved ? " Better than your last duel on this topic." : ""}</strong>
      <ul>{you.rows.map((r, i) => <li key={i}><span className={`tag s-${r.status}`}>{r.status}</span> {r.point}</li>)}</ul>
      <p>Between you, {feedback.together.covered} of {feedback.together.total} key points were covered.</p>
      {feedback.ask_your_opponent_about.length > 0 && (
        <p>Ask your opponent about: {feedback.ask_your_opponent_about.join("; ")}</p>
      )}
      <p className="small muted">
        {feedback.clarity.words} words, {feedback.clarity.average_sentence_words} per sentence,{" "}
        {feedback.clarity.filler_words} filler words.
      </p>
      {feedback.coach && <p>{feedback.coach}</p>}
      <CalibrationNote result={you.calibration} />
    </div>
  );
}

export function DuelCard({ id }: { id: string }) {
  const { user } = useIdentity();
  const me = user!;
  const load = useCallback(() => api.duel(id, me.id), [id, me.id]);
  const { game: duel, busy, error, act, refresh } = useLiveGame<Duel>(load, (d) => d.done);
  const [text, setText] = useState("");

  const submit = (e: FormEvent, confidence: number | null) => {
    e.preventDefault();
    void act(async () => {
      try {
        return await api.submitDuel(duel!.id, me.id, text.trim(), confidence);
      } catch (failed) {
        refresh(); // the other place may have been taken meanwhile
        throw failed;
      }
    });
  };

  return (
    <Card title="Explanation duel" aside={duel && <Share game="duel" id={duel.id} />}>
      {!duel ? <Waiting game="duel" error={error} /> : (
        <div className="form">
          <h3>{duel.topic}</h3>
          <p className="small muted">
            {duel.ideas} key points to cover.{" "}
            {duel.players.length ? `Answered: ${duel.players.join(", ")}` : "Nobody has answered yet."}
          </p>
          {duel.checklist_by && <p className="small muted">Checklist written by {duel.checklist_by}, who has seen it.</p>}
          {!duel.you && (duel.full ? (
            <p className="note">This duel already has its two explanations. Start your own from the Arena.</p>
          ) : (
            <ConfidenceGate key={duel.id}>
              {(confidence) => (
                <form className="form" onSubmit={(e) => submit(e, confidence)}>
                  <textarea rows={5} maxLength={4000} value={text} onChange={(e) => setText(e.target.value)}
                    aria-label="Your explanation" placeholder="Your explanation…" />
                  <button className="btn primary" disabled={busy || !text.trim()}>
                    {busy ? "Sending…" : "Submit my explanation"}
                  </button>
                </form>
              )}
            </ConfidenceGate>
          ))}
          {duel.you && !duel.done && (
            <p className="note">Saved. Send your opponent the invite link; results appear when they answer.</p>
          )}
          <DuelResult duel={duel} />
          <XPToast awards={duel.earned} />
          <ErrorNote error={error} />
          <Back />
        </div>
      )}
    </Card>
  );
}
