import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import type { ArenaCatalog, CaseReveal, DetectiveCase, DetectiveVerdict } from "../types";
import { CalibrationNote, ConfidenceGate } from "./Confidence";
import { Card, ErrorNote, Spinner, useAction, XPToast } from "./ui";

type Mode = "auto" | "gaps" | "bank" | "own";

const MODES: [Mode, string][] = [
  ["auto", "Surprise me (my gaps first)"],
  ["gaps", "Only ideas I lost in a chain"],
  ["bank", "Built-in cases"],
  ["own", "My own correct fact"],
];

const SOURCE_LABEL: Record<DetectiveCase["source"], string> = {
  gaps: "From your gaps", bank: "Built-in case", own: "Your own fact",
};

export function headline(v: DetectiveVerdict): string {
  if (v.solved) return "Case solved.";
  if (v.found_error) return "You found it. Now explain what really happens.";
  if (v.explained_correctly) return "Right idea. Now say what is wrong with the statement.";
  return "Not quite.";
}

export function Detective({ catalog, onScored }: { catalog: ArenaCatalog | null; onScored: () => void }) {
  const { user } = useIdentity();
  const me = user!;
  const [kase, setKase] = useState<DetectiveCase | null>(null);
  const [verdict, setVerdict] = useState<DetectiveVerdict | null>(null);
  const [reveal, setReveal] = useState<CaseReveal | null>(null);
  const [answer, setAnswer] = useState("");
  const [mode, setMode] = useState<Mode>("auto");
  const [topic, setTopic] = useState("");
  const [ownTopic, setOwnTopic] = useState("");
  const [fact, setFact] = useState("");
  const open = useAction();
  const solve = useAction();

  // A case that was left unanswered is picked up where it was.
  useEffect(() => {
    let current = true;
    api.openDetective(me.id)
      .then((found) => current && setKase((shown) => shown ?? found.case))
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, [me.id]);

  const clear = () => {
    setVerdict(null);
    setReveal(null);
    setAnswer("");
    solve.setError(null);
  };

  const options = () => {
    if (mode === "own") return { topic: ownTopic.trim() || undefined, fact: fact.trim() };
    if (mode === "bank" && topic) return { topic };
    return { source: mode };
  };

  const newCase = () => open.run(async () => {
    const next = await api.newDetective(me.id, options());
    clear();
    setKase(next);
    onScored();
  });

  const submit = (e: FormEvent, confidence: number | null) => {
    e.preventDefault();
    void solve.run(async () => {
      setVerdict(await api.answerDetective(kase!.id, me.id, answer.trim(), confidence));
      onScored();
    });
  };

  const skip = () => solve.run(async () => {
    setReveal(await api.skipDetective(kase!.id, me.id));
    onScored();
  });

  const settings = () => {
    clear();
    open.setError(null);
    setKase(null);
  };

  const needsFact = mode === "own" && !fact.trim();
  const shown = verdict ?? reveal;

  return (
    <Card title="Misconception Detective">
      {!kase ? (
        <form className="form" onSubmit={(e) => { e.preventDefault(); void newCase(); }}>
          <p className="muted">A statement has one error planted in it. Find it, then explain what really happens.</p>
          <label>Where should the case come from?
            <select value={mode} onChange={(e) => setMode(e.target.value as Mode)}>
              {MODES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          {mode === "bank" && (
            <label>Case topic
              <select value={topic} onChange={(e) => setTopic(e.target.value)}>
                <option value="">Any topic</option>
                {catalog?.case_topics.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </label>
          )}
          {mode === "own" && (
            <div className="row wrap">
              <label>Topic (optional)
                <input value={ownTopic} maxLength={200} onChange={(e) => setOwnTopic(e.target.value)} placeholder="Series circuits" />
              </label>
              <label className="grow">Correct fact
                <input value={fact} maxLength={1000} onChange={(e) => setFact(e.target.value)}
                  placeholder="Current is the same through every resistor in series" />
              </label>
              <p className="muted small">The case is made from your fact, so it is practice only and earns no XP.</p>
            </div>
          )}
          <button className="btn primary" disabled={open.busy || needsFact}>
            {open.busy ? <Spinner label="Planting a wrong sign" /> : "Open a case"}
          </button>
        </form>
      ) : (
        <div className="form">
          <p className="eyebrow">{kase.topic}</p>
          <p className="small muted">
            {SOURCE_LABEL[kase.source]} ·{" "}
            {kase.xp_available ? `+${catalog?.rules.xp.detective_solved ?? 20} XP if you solve it` : "practice only, no XP"}
          </p>
          <blockquote className="suspect">“{kase.statement}”</blockquote>
          <p>{kase.prompt}</p>
          {!shown && (
            <>
              <ConfidenceGate key={kase.id}>
                {(confidence) => (
                  <form className="form" onSubmit={(e) => submit(e, confidence)}>
                    <textarea rows={4} maxLength={4000} value={answer} onChange={(e) => setAnswer(e.target.value)}
                      aria-label="Your explanation" placeholder="What's wrong, why, and what's actually true?" />
                    <button className="btn primary" disabled={solve.busy || answer.trim().length < 5}>
                      {solve.busy ? "Checking…" : "Submit my explanation"}
                    </button>
                  </form>
                )}
              </ConfidenceGate>
              <button type="button" className="link small" disabled={solve.busy} onClick={skip}>
                Give up and show the answer
              </button>
            </>
          )}
          {shown && (
            <div className={`note ${verdict?.solved ? "note-ok" : ""}`} role="status">
              <strong>{verdict ? headline(verdict) : "Here is the answer."}</strong>
              {verdict && <p>{verdict.feedback}</p>}
              <p><strong>The error:</strong> {shown.error_explanation}</p>
              <p><strong>What's true:</strong> {shown.correct_fact}</p>
              <CalibrationNote result={verdict?.calibration} />
              <XPToast awards={verdict?.xp_awarded} />
            </div>
          )}
          <ErrorNote error={solve.error} />
          <div className="row wrap">
            {shown && (
              <button type="button" className="btn primary" disabled={open.busy} onClick={newCase}>Next case</button>
            )}
            <button type="button" className="btn ghost" onClick={settings}>Choose another kind of case</button>
          </div>
        </div>
      )}
      <ErrorNote error={open.error} />
    </Card>
  );
}
