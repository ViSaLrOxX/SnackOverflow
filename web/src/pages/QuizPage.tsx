import { useEffect, useState } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { Card, ErrorNote, Spinner, useAction } from "../components/ui";
import type { CalibrationQuestion, CalibrationReport, CalibrationResult, CalibrationTopic } from "../types";

const VERDICT: Record<string, string> = {
  collecting: "Collecting answers",
  calibrated: "Well calibrated",
  overconfident: "Overconfident",
  underconfident: "Underconfident",
  misconception_risk: "Possible misconception",
};

function TopicRow({ t }: { t: CalibrationTopic }) {
  return (
    <div className={`calib ${t.verdict}`}>
      <div className="row wrap between">
        <h3>{t.topic}</h3>
        <span className={`tag verdict-${t.verdict}`}>{VERDICT[t.verdict]}</span>
      </div>
      <div className="calib-bars">
        <span className="small">Confidence {t.confidence}%</span>
        <div className="bar" aria-hidden><span style={{ width: `${t.confidence}%` }} /></div>
        <span className="small">Accuracy {t.accuracy}%</span>
        <div className="bar acc" aria-hidden><span style={{ width: `${t.accuracy}%` }} /></div>
      </div>
      <p>{t.message}</p>
      {t.confident_errors && t.confident_errors.length > 0 && (
        <p className="small muted">Sure but wrong: {t.confident_errors.join(" / ")}</p>
      )}
      {(t.verdict === "misconception_risk" || t.verdict === "overconfident") && t.lesson && (
        <a className="btn" href={`#/socratic/${t.lesson}`}>Revise with the Socratic tutor</a>
      )}
    </div>
  );
}

export function QuizPage() {
  const { user } = useIdentity();
  const me = user!;
  const [topics, setTopics] = useState<string[]>([]);
  const [example, setExample] = useState<CalibrationTopic[]>([]);
  const [report, setReport] = useState<CalibrationReport | null>(null);
  const [topic, setTopic] = useState<string | null>(null);
  const [queue, setQueue] = useState<CalibrationQuestion[]>([]);
  const [total, setTotal] = useState(0);
  const [confidence, setConfidence] = useState(50);
  const [result, setResult] = useState<CalibrationResult | null>(null);
  const [picked, setPicked] = useState<number | null>(null);
  const load = useAction();
  const start = useAction();
  const answer = useAction();
  const clear = useAction();

  useEffect(() => {
    void load.run(async () => {
      const [t, r] = await Promise.all([api.calibrationTopics(), api.calibrationReport(me.id)]);
      setTopics(t.topics);
      setExample(t.example);
      setReport(r);
    });
  }, [me.id]);

  const begin = (name: string) => start.run(async () => {
    const { questions } = await api.calibrationQuestions(me.id, name);
    setTopic(name);
    setQueue(questions);
    setTotal(questions.length);
    setResult(null);
    setPicked(null);
    setConfidence(50);
  });

  const choose = (questionId: string, index: number) => {
    setPicked(index);
    void answer.run(async () => {
      const r = await api.calibrationAnswer({ user_id: me.id, question_id: questionId, choice: index, confidence });
      setResult(r);
      setReport(r.report);
    });
  };

  const next = () => {
    setQueue((q) => q.slice(1));
    setResult(null);
    setPicked(null);
    setConfidence(50);
  };

  const current = queue[0];

  return (
    <div className="stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">Confidence vs competence</p>
          <h1>How sure are you, and how right are you?</h1>
          <p className="lede">Say how confident you are before each answer. The tutor then compares that with what you actually got right. A big gap in either direction shows where to look. Nothing here reads emotion from your voice.</p>
        </div>
      </header>

      {topic && current ? (
        <Card title={`${topic}: question ${total - queue.length + 1} of ${total}`}>
          <p className="question">{current.question}</p>
          <label className="conf-slider">
            How confident are you that you can answer this? <strong>{confidence}%</strong>
            <input type="range" min={0} max={100} step={5} value={confidence} disabled={!!result}
              onChange={(e) => setConfidence(Number(e.target.value))} aria-label="Confidence" />
          </label>
          <div className="choices">
            {current.choices.map((c, i) => {
              const state = result
                ? i === result.correct_choice ? "right" : i === picked ? "wrong" : ""
                : "";
              return (
                <button key={c} className={`choice ${state}`} disabled={!!result || answer.busy} onClick={() => choose(current.id, i)}>{c}</button>
              );
            })}
          </div>
          {result && (
            <div className={`note ${result.correct ? "note-ok" : ""}`} role="status">
              <p><strong>{result.correct ? "Correct." : "Not quite."}</strong> {result.explanation}</p>
              {result.confident_error && <p>You were sure about this one, which is worth revising properly.</p>}
              <button className="btn primary" onClick={next}>{queue.length > 1 ? "Next question" : "See my results"}</button>
            </div>
          )}
          <ErrorNote error={answer.error} />
        </Card>
      ) : (
        <Card title="Pick a topic">
          {load.busy ? <Spinner label="Loading" /> : (
            <div className="lesson-list">
              {topics.map((t) => (
                <button key={t} className="lesson" onClick={() => begin(t)} disabled={start.busy}>
                  <strong>{t}</strong>
                  <span className="muted small">5 questions</span>
                </button>
              ))}
            </div>
          )}
          <ErrorNote error={load.error ?? start.error} />
        </Card>
      )}

      <Card title="Your results">
        {report && report.topics.length > 0 ? (
          <div className="stack">{report.topics.map((t) => <TopicRow key={t.topic} t={t} />)}</div>
        ) : (
          <p className="muted">Answer a few questions and your confidence and accuracy appear here, topic by topic.</p>
        )}
        {report && report.answered > 0 && (
          <button className="link small" disabled={clear.busy} onClick={() => clear.run(async () => {
            await api.calibrationReset(me.id);
            setReport(await api.calibrationReport(me.id));
          })}>
            Clear my results
          </button>
        )}
        <ErrorNote error={clear.error} />
      </Card>

      {example.length > 0 && (
        <Card title="What the readings look like">
          <p className="muted small">Example results, not yours.</p>
          <div className="stack">{example.map((t) => <TopicRow key={t.topic} t={t} />)}</div>
        </Card>
      )}
    </div>
  );
}
