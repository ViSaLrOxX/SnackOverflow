import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { LecturerInsights } from "../components/Insights";
import { UploadScan } from "../components/UploadScan";
import { Card, ErrorNote, Spinner, useAction } from "../components/ui";
import { go } from "../hooks/useRoute";
import type { Dashboard, Profile } from "../types";

export function ClassPage() {
  const { user } = useIdentity();
  const educator = user!.role === "educator";
  return (
    <div className="stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">{educator ? "Lecturer desk" : "Study desk"}</p>
          <h1>{educator ? "Class tools" : "Your practice"}</h1>
          <p className="lede">
            {educator
              ? "See what your class misunderstands, turn your notes into a practice chain, and follow which ideas keep changing. It measures ideas, never people."
              : "See the topics you still need to revisit, and turn your own notes into a practice chain to try with friends or AI players."}
          </p>
        </div>
      </header>
      {educator ? (
        <>
          <LecturerInsights />
          <Card title="Organisation">
            <p className="muted">Invite other lecturers and see totals across the modules you each choose to share.</p>
            <a className="btn" href="#/org">Open organisation</a>
          </Card>
          <LectureToChain />
          <OwnDashboard />
        </>
      ) : (
        <>
          <MyProgress />
          <LectureToChain />
          <details className="service">
            <summary className="muted small">Chains you've guided</summary>
            <OwnDashboard />
          </details>
        </>
      )}
    </div>
  );
}

function MyProgress() {
  const { user } = useIdentity();
  const [profile, setProfile] = useState<Profile | null>(null);
  const { error, run } = useAction();

  useEffect(() => {
    void run(async () => setProfile(await api.profile(user!.id)));
  }, [user, run]);

  return (
    <Card title="Your progress" aside={<span className="muted small">Only you can see this</span>}>
      {!profile ? (error ? <ErrorNote error={error} /> : <Spinner />) : (
        <>
          <div className="stats">
            <div><strong>{profile.xp}</strong><span>XP</span></div>
            <div><strong>{profile.streak_days}</strong><span>day streak</span></div>
            <div><strong>{profile.badges.length}</strong><span>badges</span></div>
          </div>
          {profile.gaps.length === 0 ? (
            <p className="muted">No topics to revisit yet. Finish a chain and the ideas that drifted show up here.</p>
          ) : (
            <ul className="gaps">
              {profile.gaps.slice(0, 5).map((g, i) => (
                <li key={i}><span className={`tag s-${g.status}`}>{g.status}</span> <strong>{g.key_point}</strong>
                  <span className="muted small"> · {g.topic}</span></li>
              ))}
            </ul>
          )}
        </>
      )}
    </Card>
  );
}

function LectureToChain() {
  const { user } = useIdentity();
  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");
  const [students, setStudents] = useState(3);
  const [points, setPoints] = useState(4);
  const [offline, setOffline] = useState(false);
  const [course, setCourse] = useState("");
  const { busy, error, run } = useAction();

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const s = await api.lecture({
        user_id: user!.id, title: title.trim() || "Lecture notes", notes: notes.trim(), students, points, offline, course,
      });
      go(`#/s/${s.code}`);
    });
  };

  return (
    <Card title="Lecture to chain">
      <form className="form" onSubmit={submit}>
        <label>Title<input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} placeholder="How heat pumps work" /></label>
        <label>Module (optional)<input value={course} onChange={(e) => setCourse(e.target.value)} maxLength={80} placeholder="Thermodynamics" /></label>
        <label>Notes
          <textarea rows={6} value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={12000}
            placeholder="Paste a few full sentences from your lecture…" />
        </label>
        <UploadScan onText={setNotes} limit={12000} offline={offline} />
        <div className="row wrap">
          <label>AI students
            <input type="number" min={2} max={5} value={students} onChange={(e) => setStudents(Number(e.target.value))} />
          </label>
          <label>Key points
            <input type="number" min={2} max={5} value={points} onChange={(e) => setPoints(Number(e.target.value))} />
          </label>
        </div>
        <label className="check">
          <input type="checkbox" checked={offline} onChange={(e) => setOffline(e.target.checked)} />
          Offline room: keep these notes off cloud services
        </label>
        <p className="muted small">Key sentences become the key points, and clearly labelled AI students change the idea in known ways for your class to find.</p>
        <button className="btn primary" disabled={busy || notes.trim().length < 20}>{busy ? "Building…" : "Build the chain"}</button>
        <ErrorNote error={error} />
      </form>
    </Card>
  );
}

export function useDashboard() {
  const { user } = useIdentity();
  const [data, setData] = useState<Dashboard | null>(null);
  const { error, run } = useAction();

  useEffect(() => {
    void run(async () => setData(await api.dashboard(user!.id)));
  }, [user, run]);

  return { data, error };
}

function OwnDashboard() {
  return <ClassDashboard {...useDashboard()} />;
}

export function ClassDashboard({ data, error }: ReturnType<typeof useDashboard>) {
  return (
    <Card title="Class dashboard" aside={data && <span className="muted small">{data.sessions} finished chain(s)</span>}>
      {!data ? (error ? <ErrorNote error={error} /> : <Spinner />) : data.sessions === 0 ? (
        <p className="muted">Finish a chain you're guiding and its drift shows up here.</p>
      ) : (
        <>
          {data.hardest_turn && <p>Ideas most often first change at <strong>turn {data.hardest_turn}</strong>.</p>}
          <div className="dna dna-scroll">
            <table>
              <thead>
                <tr><th scope="col">Key point</th><th scope="col">Drifted</th><th scope="col">Rate</th><th scope="col">Usual turn</th><th scope="col">Usual change</th></tr>
              </thead>
              <tbody>
                {data.points.map((p) => (
                  <tr key={p.text}>
                    <th scope="row">{p.text}</th>
                    <td>{p.drifted} / {p.sessions}</td>
                    <td>{Math.round(p.rate * 100)}%</td>
                    <td>{p.usual_turn ?? "–"}</td>
                    <td>{p.usual_kind ? <span className={`tag s-${p.usual_kind}`}>{p.usual_kind}</span> : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="list-links">
            {data.recent.map((s) => <li key={s.code}><a href={`#/s/${s.code}`}><strong>{s.code}</strong> {s.topic}</a></li>)}
          </ul>
        </>
      )}
    </Card>
  );
}
