import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { CalibrationNote, ConfidenceGate } from "../components/Confidence";
import { BossBattle, Daily, DuelCard } from "../components/Games";
import { Card, ErrorNote, Spinner, useAction, XPToast } from "../components/ui";
import type { CaseSeed } from "../hooks/useRoute";
import type { DetectiveCase, DetectiveVerdict, LeaderRow, Profile } from "../types";

export function ArenaPage({ game, id, seed }: { game?: "boss" | "duel"; id?: string; seed?: CaseSeed }) {
  if (game && id) {
    return <div className="stack">{game === "boss" ? <BossBattle id={id} /> : <DuelCard id={id} />}</div>;
  }
  return (
    <div className="stack">
      <header className="page-head">
        
        <div>
          <p className="eyebrow">Whisper Arena</p>
          <h1>Misconception Detective</h1>
          <p className="lede">A statement has an error planted in it. Find the error and explain why it is wrong. Cases target your own recent gaps.</p>
        </div>
      </header>
      <Detective seed={seed} />
      <Daily />
      <div className="grid-2">
        <BossBattle />
        <DuelCard />
      </div>
      <Leaderboards />
    </div>
  );
}

function Detective({ seed }: { seed?: CaseSeed }) {
  const { user } = useIdentity();
  const me = user!;
  const [kase, setKase] = useState<DetectiveCase | null>(null);
  const [verdict, setVerdict] = useState<DetectiveVerdict | null>(null);
  const [answer, setAnswer] = useState("");
  const [topic, setTopic] = useState(seed?.topic ?? "");
  const [fact, setFact] = useState(seed?.fact ?? "");
  // A seeded gap from an offline chain stays offline until the student types their own case.
  const [offline, setOffline] = useState(seed?.offline ?? false);
  const open = useAction();
  const solve = useAction();
  const opened = useRef(false);

  const newCase = () => open.run(async () => {
    setVerdict(null);
    setAnswer("");
    setKase(await api.newDetective(me.id, topic.trim() || undefined, fact.trim() || undefined, offline && !!fact.trim()));
  });

  // Arriving from "Topics to revisit": open that gap's case straight away, once, and drop the
  // query so a refresh or the "New case" button doesn't plant the same case again.
  useEffect(() => {
    if (!seed || opened.current) return;
    opened.current = true;
    window.history.replaceState(null, "", "#/arena");
    void newCase();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seed]);

  const submit = (e: FormEvent, confidence: number | null) => {
    e.preventDefault();
    void solve.run(async () => setVerdict(await api.answerDetective(kase!.id, me.id, answer.trim(), confidence)));
  };

  return (
    <Card title="Case file">
      {!kase ? (
        <div className="form">
          <p className="muted">Leave these empty to get a case on your latest gap, or choose your own.</p>
          <div className="row wrap">
            <label>Topic (optional)<input value={topic} onChange={(e) => { setTopic(e.target.value); setOffline(false); }} placeholder="Series circuits" /></label>
            <label className="grow">Correct fact (optional)<input value={fact} maxLength={1000} onChange={(e) => { setFact(e.target.value); setOffline(false); }} placeholder="Current is the same through every resistor in series" /></label>
          </div>
          <button className="btn primary" onClick={newCase} disabled={open.busy}>{open.busy ? <Spinner label="Planting a wrong sign" /> : "Open a case"}</button>
        </div>
      ) : (
        <>
          <p className="eyebrow">{kase.topic}</p>
          <blockquote className="suspect">“{kase.statement}”</blockquote>
          <p>{kase.prompt}</p>
          {!verdict ? (
            <ConfidenceGate key={kase.id}>
              {(confidence) => (
                <form className="form" onSubmit={(e) => submit(e, confidence)}>
                  <textarea rows={4} maxLength={4000} value={answer} onChange={(e) => setAnswer(e.target.value)}
                    placeholder="What's wrong, why, and what's actually true?" />
                  <button className="btn primary" disabled={solve.busy || answer.trim().length < 5}>{solve.busy ? "Checking…" : "Submit my explanation"}</button>
                </form>
              )}
            </ConfidenceGate>
          ) : (
            <div className={`note ${verdict.found_error && verdict.explained_correctly ? "note-ok" : ""}`}>
              <strong>
                {verdict.found_error && verdict.explained_correctly ? "Case solved: error marked "
                  : verdict.found_error ? "You found it. Now explain why." : "Not quite."}
              </strong>
              <p>{verdict.feedback}</p>
              <p><strong>The error:</strong> {verdict.error_explanation}</p>
              <p><strong>What's true:</strong> {verdict.correct_fact}</p>
              <CalibrationNote result={verdict.calibration} />
              <XPToast awards={verdict.xp_awarded} />
            </div>
          )}
          <ErrorNote error={solve.error} />
          <button className="btn ghost" onClick={() => { setKase(null); setVerdict(null); }}>New case</button>
        </>
      )}
      <ErrorNote error={open.error} />
    </Card>
  );
}

function Leaderboards() {
  const { user, setUser } = useIdentity();
  const me = user!;
  const [scope, setScope] = useState<"individual" | "group">("individual");
  const [days, setDays] = useState(7);
  const [rows, setRows] = useState<LeaderRow[] | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const { busy, error, run } = useAction();

  useEffect(() => {
    setRows(null);
    let current = true;
    void run(async () => {
      const next = await api.leaderboard(scope, days);
      if (current) setRows(next);
    });
    return () => {
      current = false;
    };
  }, [scope, days, run, me.leaderboard_opt_in]);

  useEffect(() => {
    api.profile(me.id).then(setProfile).catch(() => undefined);
  }, [me.id]);

  const toggleOptIn = () => run(async () => setUser(await api.updateUser(me.id, { leaderboard_opt_in: !me.leaderboard_opt_in })));

  return (
    <Card title="Group leaderboards" aside={profile && <span className="muted small">You: {profile.xp} XP · {profile.streak_days}-day streak</span>}>
      <div className="row wrap">
        <div className="seg">
          <button className={scope === "individual" ? "on" : ""} onClick={() => setScope("individual")}>Individual</button>
          <button className={scope === "group" ? "on" : ""} onClick={() => setScope("group")}>Groups</button>
        </div>
        <select value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Period">
          <option value={7}>This week</option>
          <option value={30}>30 days</option>
          <option value={365}>This year</option>
        </select>
      </div>
      {profile && profile.badges.length > 0 && (
        <p className="small">Your badges: {profile.badges.map((b) => <span key={b.id} className="tag">{b.label}</span>)}</p>
      )}
      {scope === "individual" && (
        <label className="check">
          <input type="checkbox" checked={me.leaderboard_opt_in} onChange={toggleOptIn} disabled={busy} />
          Show me on the individual leaderboard (opt-in; ranks XP for taking part and improving, never mistakes)
        </label>
      )}
      {scope === "group" && <p className="muted small">Groups are ranked by XP per member, so bigger groups don't win by size.</p>}
      {!rows ? <Spinner /> : rows.length === 0 ? <p className="muted">No one's on the board yet. Be the first on it.</p> : (
        <ol className="board">
          {rows.map((r, i) => "user_id" in r ? (
            <li key={r.user_id} className={r.user_id === me.id ? "mine" : ""}>
              <span className="rank">{i + 1}</span><span className="grow">{r.name}</span><strong>{r.xp} XP</strong>
            </li>
          ) : (
            <li key={r.session_code}>
              <span className="rank">{i + 1}</span>
              <span className="grow">{r.topic} <span className="muted small">· {r.members} members</span></span>
              <strong>{Math.round(r.xp_per_member)} XP/member</strong>
            </li>
          ))}
        </ol>
      )}
      <ErrorNote error={error} />
    </Card>
  );
}
