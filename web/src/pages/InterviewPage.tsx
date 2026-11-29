import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { CalibrationNote, ConfidenceGate } from "../components/Confidence";
import { SpokenInputForm } from "../components/SpokenInputForm";
import { Card, ErrorNote, Spinner, useAction, XPToast } from "../components/ui";
import { useHealth } from "../hooks/useHealth";
import type { Calibration, Interview, InterviewFeedback, InterviewMode } from "../types";

const MODES: { id: InterviewMode; label: string }[] = [
  { id: "technical", label: "Technical" },
  { id: "behavioural", label: "Behavioural" },
  { id: "graduate", label: "Graduate recruitment" },
  { id: "viva", label: "Academic viva" },
];

type Difficulty = "relaxed" | "easy" | "medium" | "hard";
const TIMERS: { id: Difficulty; label: string; seconds: number | null; interruption?: string }[] = [
  { id: "relaxed", label: "No timer", seconds: null },
  { id: "easy", label: "Easy (90s)", seconds: 90 },
  { id: "medium", label: "Medium (60s)", seconds: 60, interruption: "Can you give a concrete example?" },
  { id: "hard", label: "Hard (40s)", seconds: 40, interruption: "Short version, please: what is the single main point?" },
];

function Countdown({ seconds }: { seconds: number }) {
  const [left, setLeft] = useState(seconds);
  useEffect(() => {
    const began = Date.now();
    const timer = window.setInterval(() => setLeft(seconds - Math.floor((Date.now() - began) / 1000)), 500);
    return () => window.clearInterval(timer);
  }, [seconds]);
  return <p className="small muted" role="timer">{left >= 0 ? `${left}s left` : `${-left}s over time. Finish your thought.`}</p>;
}

export function InterviewPage() {
  const { user } = useIdentity();
  const me = user!;
  const health = useHealth();
  const [interview, setInterview] = useState<Interview | null>(null);
  const [question, setQuestion] = useState<string>("");
  const [answered, setAnswered] = useState(0);
  const [feedback, setFeedback] = useState<InterviewFeedback | null>(null);
  const [calibration, setCalibration] = useState<Calibration | null>(null);
  const [mode, setMode] = useState<InterviewMode>("technical");
  const [topic, setTopic] = useState("");
  const [pressure, setPressure] = useState(false);
  const [difficulty, setDifficulty] = useState<Difficulty>("relaxed");
  const start = useAction();
  const answer = useAction();
  const end = useAction();

  const begin = (e: FormEvent) => {
    e.preventDefault();
    void start.run(async () => {
      const iv = await api.startInterview({ user_id: me.id, mode, topic: topic.trim() || undefined, pressure });
      setInterview(iv);
      setFeedback(null);
      setCalibration(null);
      setAnswered(0);
      setQuestion(iv.turns.at(-1)?.question ?? "");
    });
  };

  if (!interview) {
    return (
      <div className="stack">
        <header className="page-head">
          
          <div>
            <p className="eyebrow">Whisper Interview</p>
            <h1>Practise explaining out loud</h1>
            <p className="lede">Answer out loud. You get feedback on clarity, relevance, reasoning and accuracy. This is formative practice, not a prediction of hiring outcomes.</p>
          </div>
        </header>
        <Card title="Pack for the trip">
          <form className="form" onSubmit={begin}>
            <div className="seg">
              {MODES.map((m) => <button type="button" key={m.id} className={mode === m.id ? "on" : ""} onClick={() => setMode(m.id)}>{m.label}</button>)}
            </div>
            <label>Topic (optional: leave empty to target your latest gap)
              <input value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="Thermodynamics" />
            </label>
            <label className="check">
              <input type="checkbox" checked={pressure} onChange={(e) => setPressure(e.target.checked)} />
              Pressure mode: tougher follow-ups. You can switch it off any time.
            </label>
            <label>Answer timer
              <select value={difficulty} onChange={(e) => setDifficulty(e.target.value as Difficulty)}>
                {TIMERS.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
              </select>
            </label>
            <button className="btn primary" disabled={start.busy}>{start.busy ? <Spinner label="Preparing" /> : "Start the interview"}</button>
            <ErrorNote error={start.error} />
          </form>
        </Card>
      </div>
    );
  }

  if (interview.status === "complete") {
    const s = interview.summary;
    return (
      <div className="stack">
        <Card title="Debrief">
          {s && (
            <>
              <div className="stats">
                <div><strong>{s.average_score?.toFixed(1) ?? "–"}</strong><span>average / 5</span></div>
                <div><strong>{s.questions_answered}</strong><span>answered</span></div>
              </div>
              {s.improvements.length > 0 && <><h3>Work on</h3><ul>{s.improvements.map((x) => <li key={x}>{x}</li>)}</ul></>}
              <p className="muted">{s.note}</p>
            </>
          )}
          <XPToast awards={interview.xp_awarded} />
          <button className="btn primary" onClick={() => setInterview(null)}>New interview</button>
        </Card>
      </div>
    );
  }

  const timer = TIMERS.find((t) => t.id === difficulty)!;
  const maxSeconds = timer.seconds ?? (interview.pressure ? 60 : 120);

  const answerForm = (confidence: number | null) => (
    <>
      {timer.seconds && <Countdown key={`timer-${answered}-${timer.seconds}`} seconds={timer.seconds} />}
      <SpokenInputForm
        key={`answer-${answered}`}
        consentNote="I consent to this recording being transcribed. Only the words are kept: the recording is deleted straight away."
        submitLabel="Submit answer"
        placeholder="Your answer…"
        maxSeconds={maxSeconds}
        busy={answer.busy}
        voiceAvailable={(health?.speech_to_text ?? true) && !interview.offline}
        onSubmit={(input) => answer.run(async () => {
          const r = await api.answerInterview(interview.id, me.id, input, confidence);
          setFeedback(r.feedback);
          setCalibration(r.calibration);
          setQuestion(r.next_question);
          setAnswered((n) => n + 1);
          return r;
        })}
      />
    </>
  );

  return (
    <div className="stack">
      <header className="row wrap between">
        <div>
          <p className="eyebrow">{MODES.find((m) => m.id === interview.mode)?.label} · {interview.topic}</p>
          <h1>Question {answered + 1}</h1>
        </div>
        <div className="row">
          <button className="btn ghost" disabled={end.busy} onClick={() => end.run(async () => {
            const iv = await api.setInterviewPressure(interview.id, me.id, !interview.pressure);
            setInterview(iv);
          })}>
            {interview.pressure ? "Turn off pressure mode" : "Turn on pressure mode"}
          </button>
          <button className="btn" disabled={end.busy} onClick={() => end.run(async () => setInterview(await api.endInterview(interview.id, me.id)))}>
            Finish interview
          </button>
        </div>
      </header>

      {feedback && <FeedbackCard feedback={feedback} />}
      <CalibrationNote result={calibration} />

      <Card>
        {feedback && timer.interruption && <p className="note">Interviewer cuts in: “{timer.interruption}”</p>}
        <p className="question">{question}</p>
        {interview.pressure && <p className="muted small">Pressure mode on: follow-ups get tougher, and recordings stop at {maxSeconds} seconds.</p>}
        {interview.mode === "technical" || interview.mode === "viva" ? (
          <ConfidenceGate key={`confidence-${answered}`}>{(confidence) => answerForm(confidence)}</ConfidenceGate>
        ) : answerForm(null)}
        <ErrorNote error={answer.error ?? end.error} />
      </Card>
    </div>
  );
}

function FeedbackCard({ feedback: f }: { feedback: InterviewFeedback }) {
  const scores: [string, number][] = [["Clarity", f.clarity], ["Relevance", f.relevance], ["Reasoning", f.reasoning], ["Accuracy", f.technical_accuracy]];
  return (
    <Card title="Feedback on your last answer">
      <div className="scores">
        {scores.map(([k, v]) => (
          <div key={k}>
            <span className="small">{k}</span>
            <div className="bar"><span style={{ width: `${(v / 5) * 100}%` }} /></div>
            <strong>{v}/5</strong>
          </div>
        ))}
      </div>
      <div className="grid-2">
        <div><h4>Strengths</h4><ul>{f.strengths.map((s) => <li key={s}>{s}</li>)}</ul></div>
        <div><h4>Improve</h4><ul>{f.improvements.map((s) => <li key={s}>{s}</li>)}</ul></div>
      </div>
      <p><strong>Try this:</strong> {f.targeted_exercise}</p>
    </Card>
  );
}
