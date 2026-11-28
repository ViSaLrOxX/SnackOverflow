import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { calibrationLabel, CalibrationNote, Compare, ConfidenceGate } from "../components/Confidence";
import { QuestionPicker } from "../components/QuestionPicker";
import { ShareWithModule } from "../components/ShareModule";
import { UserConsent } from "../components/UserConsent";
import { Card, ErrorNote, Spinner, useAction } from "../components/ui";
import { go } from "../hooks/useRoute";
import type { ConfidenceReport, Practice } from "../types";

const SOURCES: Record<string, string> = {
  check: "Check yourself", detective: "Detective", daily: "Daily challenge", boss: "Boss battle", duel: "Duel",
  interview: "Interview", socratic: "Socratic tutor",
};

export function ConfidencePage() {
  const { user } = useIdentity();
  const me = user!;
  const [report, setReport] = useState<ConfidenceReport | null>(null);
  const load = useAction();
  const tutor = useAction();
  const run = load.run;

  const refresh = useCallback(() => {
    void run(async () => setReport(await api.confidenceReport(me.id)));
  }, [me.id, run]);
  useEffect(refresh, [refresh]);

  const revise = (recordId: string) => tutor.run(async () => {
    const item = await api.newPractice({ user_id: me.id, mode: "tutor", record_id: recordId });
    go(`#/tutor/${item.id}`);
  });

  return (
    <div className="stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">Confidence vs competence</p>
          <h1>Do you know what you know?</h1>
          <p className="lede">Rate your confidence before you answer. Afterwards it is compared with how accurate the answer was. Nothing is guessed from your voice or how you sound.</p>
        </div>
      </header>

      <CheckYourself onAnswered={refresh} />
      <ShareWithModule />

      <Card title="Your topics" aside={report?.overall && <span className="muted small">{report.overall.answers} rated answer(s)</span>}>
        {!report ? (load.error ? <ErrorNote error={load.error} /> : <Spinner />) : report.topics.length === 0 ? (
          <p className="muted">Nothing yet. Answer a question above, or rate your confidence in the Arena, the tutor or a technical interview.</p>
        ) : (
          <>
            <ul className="topics">
              {report.topics.map((t) => (
                <li key={t.topic} className={`cal cal-${t.calibration}`}>
                  <h3>
                    {t.topic}
                    <span className={`tag cal cal-${t.calibration}`}>{calibrationLabel[t.calibration]}</span>
                    {t.revise && <span className="tag s-distorted">Revise</span>}
                  </h3>
                  <Compare confidence={t.confidence} accuracy={t.accuracy} />
                  <p className="muted small">Average of the last {t.counted} of {t.answers} answer(s).</p>
                </li>
              ))}
            </ul>
            <p className="muted small">
              A gap of {report.rules.gap} points or more counts as over or underconfident. Confidence of {report.rules.high_confidence}% or
              more with accuracy under {report.rules.low_accuracy}% is flagged for revision. A few answers are an early signal, not a verdict.
            </p>
          </>
        )}
      </Card>

      {report && report.revision.length > 0 && (
        <Card title="Targeted revision">
          <p className="muted">You were confident here but the answer missed. The tutor will lead you there with questions.</p>
          <ul className="topics">
            {report.revision.map((r) => (
              <li key={r.record_id} className="cal cal-overconfident">
                <h3>{r.topic}<span className="tag">{SOURCES[r.source] ?? r.source}</span></h3>
                <p>{r.question}</p>
                <p className="muted small">Confidence {r.confidence}% · accuracy {r.accuracy}%</p>
                {r.can_tutor ? (
                  <button className="btn primary" disabled={tutor.busy} onClick={() => revise(r.record_id)}>Work it out with the tutor</button>
                ) : (
                  <p className="muted small">Add the correct idea for this topic on the Tutor page to revise it without an AI provider.</p>
                )}
              </li>
            ))}
          </ul>
          <ErrorNote error={tutor.error} />
        </Card>
      )}
      <UserConsent />
    </div>
  );
}

function CheckYourself({ onAnswered }: { onAnswered: () => void }) {
  const { user } = useIdentity();
  const me = user!;
  const [item, setItem] = useState<Practice | null>(null);
  const [text, setText] = useState("");
  const start = useAction();
  const rate = useAction();
  const answer = useAction();

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void answer.run(async () => {
      setItem(await api.answerPractice(item!.id, me.id, text.trim()));
      onAnswered();
    });
  };

  const guide = () => start.run(async () => {
    const next = await api.newPractice({ user_id: me.id, mode: "tutor", record_id: item!.result!.record_id });
    go(`#/tutor/${next.id}`);
  });

  return (
    <Card title="Check yourself">
      {!item ? (
        <QuestionPicker action="Show me the question" busy={start.busy} onPick={(choice) => start.run(async () => {
          setText("");
          setItem(await api.newPractice({ user_id: me.id, mode: "check", ...choice }));
        })} />
      ) : (
        <div className="form">
          <p className="eyebrow">{item.topic}</p>
          <p className="question">{item.question}</p>
          {!item.result ? (
            <ConfidenceGate key={item.id} required busy={rate.busy}
              onLock={async (value) => !!(await rate.run(() => api.ratePractice(item.id, me.id, value)))}>
              {() => (
                <form className="form" onSubmit={submit}>
                  <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} placeholder="Your answer, with the reason…" />
                  <button className="btn primary" disabled={answer.busy || !text.trim()}>{answer.busy ? "Checking…" : "Submit answer"}</button>
                </form>
              )}
            </ConfidenceGate>
          ) : (
            <>
              <CalibrationNote result={item.result} />
              <ul>{item.result.rows?.map((r, i) => <li key={i}><span className={`tag s-${r.status}`}>{r.status}</span> {r.point}</li>)}</ul>
              <p className="muted small">
                {item.result.marked_by === "rules"
                  ? "Marked by the offline rules, which match key ideas and known mistakes and can misread unusual wording."
                  : `Marked by ${item.result.marked_by}. Automatic marking can be wrong.`}
              </p>
              <div className="row wrap">
                {item.result.accuracy < 100 && (
                  <button className="btn primary" disabled={start.busy} onClick={guide}>Work it out with the tutor</button>
                )}
                <button className="btn ghost" onClick={() => setItem(null)}>Another question</button>
              </div>
            </>
          )}
          {!item.result && <button type="button" className="link small" onClick={() => setItem(null)}>Choose a different question</button>}
        </div>
      )}
      <ErrorNote error={start.error ?? rate.error ?? answer.error} />
    </Card>
  );
}
