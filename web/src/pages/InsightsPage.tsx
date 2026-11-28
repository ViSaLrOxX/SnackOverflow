import { useEffect, useState } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { Card, ErrorNote, Spinner, useAction } from "../components/ui";
import type { InsightConcept, InsightRecommendation, InsightTopic, LecturerInsights } from "../types";

function ConceptBars({ concepts, topic }: { concepts: InsightConcept[]; topic?: boolean }) {
  return (
    <ul className="insight-bars">
      {concepts.map((c) => (
        <li key={`${c.topic ?? ""}${c.concept}`}>
          <div className="row between">
            <span>{topic && c.topic ? `${c.topic}: ` : ""}{c.concept}</span>
            <strong>{c.pct}%</strong>
          </div>
          <div className="bar" aria-hidden><span style={{ width: `${c.pct}%` }} /></div>
        </li>
      ))}
    </ul>
  );
}

function TopicCard({ t }: { t: InsightTopic }) {
  return (
    <div className="insight-topic">
      <h3>{t.topic}</h3>
      <div className="insight-stats">
        <div><strong>{t.students}</strong><span>students</span></div>
        <div><strong>{t.misconceptions}</strong><span>misconceptions</span></div>
        <div><strong>{t.repair_rate === null ? "–" : `${t.repair_rate}%`}</strong><span>repair rate</span></div>
      </div>
      {t.calibration && (
        <p className="small muted">
          Class confidence {t.calibration.confidence}% against accuracy {t.calibration.accuracy}%. {t.calibration.message}
        </p>
      )}
      <ConceptBars concepts={t.concepts} />
    </div>
  );
}

function Recommendation({ r }: { r: InsightRecommendation }) {
  const label = r.source === "ai" ? "AI teaching recommendation" : r.source === "example" ? "Example recommendation" : "Teaching recommendation";
  return (
    <div className="note note-ok" role="status">
      <p className="eyebrow">{label}</p>
      <p>{r.text}</p>
    </div>
  );
}

export function InsightsPage() {
  const { user } = useIdentity();
  const me = user!;
  const [data, setData] = useState<LecturerInsights | null>(null);
  const [showExample, setShowExample] = useState(false);
  const { error, run } = useAction();

  useEffect(() => {
    if (me.role !== "educator") return;
    void run(async () => setData(await api.lecturerInsights(me.id)));
  }, [me.id, me.role, run]);

  if (me.role !== "educator") {
    return (
      <div className="stack narrow">
        <Card title="Lecturer insights">
          <p>This dashboard is for lecturer accounts. It shows class-level results only.</p>
        </Card>
      </div>
    );
  }

  const live = data?.live;
  const hasLive = !!live && live.topics.length > 0;
  const example = showExample || (!!data && !hasLive);

  return (
    <div className="stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">Lecturer practice insights</p>
          <h1>Practice, duels and confidence</h1>
          <p className="lede">The Class page covers finished chains in detail. This page pools your chains, duels, boss fights and confidence checks. You see ideas and class totals, never individual students, and a topic only appears once at least {live?.min_cohort ?? 3} students contributed.</p>
        </div>
      </header>

      {!data ? (error ? <ErrorNote error={error} /> : <Spinner />) : (
        <>
          {hasLive && live && (
            <>
              <Card title="Your class" aside={<span className="muted small">{live.students} students · {live.sources.chains} chains, {live.sources.duels} duels, {live.sources.boss} boss fights, {live.sources.answers} confidence answers</span>}>
                {live.recommendation && <Recommendation r={live.recommendation} />}
                <h3>Most misunderstood concepts</h3>
                <ConceptBars concepts={live.misunderstood} topic />
              </Card>
              <Card title="Topics">
                <div className="grid-2">{live.topics.map((t) => <TopicCard key={t.topic} t={t} />)}</div>
              </Card>
            </>
          )}
          {!hasLive && (
            <Card title="Your class">
              <p className="muted">Not enough class results yet. Once at least {live?.min_cohort ?? 3} students have taken part in your chains, duels or confidence checks, their pooled results appear here.</p>
            </Card>
          )}
          {hasLive && (
            <label className="check">
              <input type="checkbox" checked={showExample} onChange={(e) => setShowExample(e.target.checked)} />
              Show example data
            </label>
          )}
          {example && (
            <Card title="Example data" aside={<span className="tag">example</span>}>
              <p className="muted small">Illustrative numbers, not from your class.</p>
              <Recommendation r={data.example.recommendation} />
              <div className="grid-2">{data.example.topics.map((t) => <TopicCard key={t.topic} t={t} />)}</div>
              <h3>Most misunderstood concepts</h3>
              <ConceptBars concepts={data.example.topics.flatMap((t) => t.concepts)} />
            </Card>
          )}
        </>
      )}
    </div>
  );
}
