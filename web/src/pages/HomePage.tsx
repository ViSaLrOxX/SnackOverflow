import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { UploadScan } from "../components/UploadScan";
import { Card, ErrorNote, Spinner, statusLabel, useAction } from "../components/ui";
import { recentSessions, useHealth } from "../hooks/useHealth";
import { caseHash, go } from "../hooks/useRoute";
import type { Dashboard, Profile, PublicSession } from "../types";

export function HomePage() {
  const { user } = useIdentity();
  return user!.role === "educator" ? <EducatorHome /> : <StudentHome />;
}

function RecentAndOpen() {
  const [publicList, setPublicList] = useState<PublicSession[]>([]);
  const recent = recentSessions();

  useEffect(() => {
    api.publicSessions().then(setPublicList).catch(() => undefined);
  }, []);

  return (
    <div className="grid-2">
      {recent.length > 0 && (
        <Card title="Your recent sessions">
          <ul className="list-links">
            {recent.map((s) => (
              <li key={s.code}><a href={`#/s/${s.code}`}><strong>{s.code}</strong> {s.topic}</a></li>
            ))}
          </ul>
        </Card>
      )}
      <Card title="Open sessions">
        {publicList.length === 0 ? (
          <p className="muted">No open sessions right now. Make yours public to list it here.</p>
        ) : (
          <ul className="list-links">
            {publicList.map((s) => (
              <li key={s.code}>
                <a href={`#/s/${s.code}`}>
                  <strong>{s.code}</strong> {s.topic}
                  <span className="muted small"> · {statusLabel[s.status]} · {s.turns}/{s.max_turns} turns</span>
                </a>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function EducatorHome() {
  const { user } = useIdentity();
  const me = user!;
  const dashboard = useDashboard();
  const { data } = dashboard;

  const drifting = data ? data.points.filter((p) => p.rate >= 0.5).length : 0;

  return (
    <div className="home educator-home">
      <header className="page-top">
        <div>
          <p className="eyebrow">Teaching desk · {me.name}</p>
          <h1>Your chains</h1>
        </div>
        {data && (
          <p className="quiet-line">
            <span><b>{data.sessions}</b> finished chains</span>
            <span>usual drift turn <b>{data.hardest_turn ?? "–"}</b></span>
            <span><b>{drifting}</b> ideas drifting</span>
          </p>
        )}
      </header>

      <div className="grid-2">
        <CreateSession />
        <LectureToChain />
      </div>

      <ClassDashboard {...dashboard} />

      <RecentAndOpen />

      <TryDemo />
      <ServiceStatus />
    </div>
  );
}

function StudentHome() {
  const { user } = useIdentity();
  const me = user!;
  const [profile, setProfile] = useState<Profile | null>(null);
  const tutor = useAction();
  const [startingTutor, setStartingTutor] = useState<number | null>(null);

  useEffect(() => {
    api.profile(me.id).then(setProfile).catch(() => undefined);
  }, [me.id]);

  return (
    <div className="home student-home">
      <header className="page-top">
        <div>
          <p className="eyebrow">{me.name.split(" ")[0]}'s trail log</p>
          <h1>Join a chain, or keep practising</h1>
        </div>
        {profile && (
          <p className="quiet-line">
            <span><b>{profile.xp}</b> XP</span>
            <span><b>{profile.streak_days}</b>-day streak</span>
            <span><b>{profile.gaps.length}</b> topics to revisit</span>
          </p>
        )}
      </header>

      <div className="grid-2">
        <JoinSession />
        <Card title="Practise today">
          <p className="muted">Short activities to build your streak while you wait for a chain.</p>
          <div className="row wrap">
            <a className="btn" href="#/arena">Arena</a>
            <a className="btn" href="#/tutor">Tutor</a>
          </div>
        </Card>
      </div>

      {profile && profile.gaps.length > 0 && (
        <Card title="Topics to revisit" aside={<span className="muted small">Only you can see these</span>}>
          <ul className="gaps">
            {profile.gaps.slice(0, 5).map((g, i) => (
              <li key={i}>
                <span className={`tag s-${g.status}`}>{g.status}</span> <strong>{g.key_point}</strong>
                <span className="muted small"> · {g.topic}</span>
                {g.note && <div className="muted small">{g.note}</div>}
                <div className="row wrap">
                  <a className="btn small" href={caseHash({ topic: g.topic, fact: g.key_point, offline: g.offline })}>
                    Solve a detective case on it
                  </a>
                  <button type="button" className="btn ghost small" disabled={tutor.busy}
                    onClick={() => {
                      setStartingTutor(i);
                      void tutor.run(async () => {
                        const item = await api.newPractice({
                          user_id: me.id, mode: "tutor", topic: g.topic, fact: g.key_point, offline: g.offline,
                        });
                        go(`#/tutor/${item.id}`);
                      });
                    }}>
                    {tutor.busy && startingTutor === i ? <Spinner label="Asking the tutor" /> : "Work through it with the tutor"}
                  </button>
                </div>
              </li>
            ))}
          </ul>
          <ErrorNote error={tutor.error} />
        </Card>
      )}

      <RecentAndOpen />

      <details className="service">
        <summary className="muted small">Set up a chain of your own</summary>
        <CreateSession />
      </details>

      <TryDemo />
      <ServiceStatus />
    </div>
  );
}

function CreateSession() {
  const { user } = useIdentity();
  const { busy, error, run } = useAction();
  const [topic, setTopic] = useState("");
  const [mode, setMode] = useState<"group" | "individual" | "seats">("group");
  const [visibility, setVisibility] = useState<"private" | "public">("private");
  const [maxTurns, setMaxTurns] = useState(4);
  const [offline, setOffline] = useState(false);
  const [course, setCourse] = useState("");

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const s = await api.createSession({
        owner_id: user!.id, topic: topic.trim(), mode, visibility, max_turns: maxTurns, offline, course,
      });
      go(`#/s/${s.code}`);
    });
  };

  return (
    <Card title="Set up a new chain">
      <form className="form" onSubmit={submit}>
        <label>
          Topic
          <input value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="e.g. How a heat pump works" required maxLength={120} />
        </label>
        <label>
          Module (optional, groups results on your dashboard)
          <input value={course} onChange={(e) => setCourse(e.target.value)} placeholder="e.g. Thermodynamics" maxLength={80} />
        </label>
        <div className="row wrap">
          <label>
            Mode
            <select value={mode} onChange={(e) => setMode(e.target.value as typeof mode)}>
              <option value="group">Group</option>
              <option value="individual">Individual (with AI players)</option>
              <option value="seats">Named seats (one laptop or many)</option>
            </select>
          </label>
          <label>
            Room
            <select value={visibility} onChange={(e) => setVisibility(e.target.value as typeof visibility)}>
              <option value="private">Private (code only)</option>
              <option value="public">Public</option>
            </select>
          </label>
          <label>
            Turns
            <input type="number" min={1} max={12} value={maxTurns} onChange={(e) => setMaxTurns(Number(e.target.value))} />
          </label>
        </div>
        <label className="check">
          <input type="checkbox" checked={offline} onChange={(e) => setOffline(e.target.checked)} />
          Offline room: no cloud AI, voice or search services for anything in this chain
        </label>
        <p className="muted small">You'll be the lecturer for this session: you write the explanation and mark its key points.</p>
        <button className="btn primary" disabled={busy || !topic.trim()}>{busy ? "Creating…" : "Create the chain"}</button>
        <ErrorNote error={error} />
      </form>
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
        <UploadScan onText={setNotes} limit={12000} />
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

function useDashboard() {
  const { user } = useIdentity();
  const [data, setData] = useState<Dashboard | null>(null);
  const { error, run } = useAction();

  useEffect(() => {
    void run(async () => setData(await api.dashboard(user!.id)));
  }, [user, run]);

  return { data, error };
}

const MIN_CHAINS = 3;

function ClassDashboard({ data, error }: ReturnType<typeof useDashboard>) {
  const sorted = data ? [...data.points].sort((a, b) => b.rate - a.rate) : [];
  const worst = sorted[0];
  return (
    <Card title="Class dashboard" aside={data && <span className="muted small">{data.sessions} finished chain(s)</span>}>
      {!data ? (error ? <ErrorNote error={error} /> : <Spinner />) : data.sessions === 0 ? (
        <p className="muted">Finish a chain you're guiding and its drift shows up here.</p>
      ) : (
        <>
          {data.sessions < MIN_CHAINS && (
            <p className="note">
              <span className="sample-flag">Early signal</span>{" "}
              Based on {data.sessions} finished chain{data.sessions === 1 ? "" : "s"}. Treat these rates as anecdotal until
              at least {MIN_CHAINS} chains have run.
            </p>
          )}
          {data.hardest_turn && <p>Ideas most often first change at <strong>turn {data.hardest_turn}</strong>.</p>}
          {worst && worst.rate >= 0.5 && (
            <p className="advice">
              Next step: revisit “{worst.text}” with the class{worst.usual_turn ? `, it usually slips by turn ${worst.usual_turn}` : ""}.
            </p>
          )}
          <div className="dna dna-scroll">
            <table>
              <thead>
                <tr><th scope="col">Key point</th><th scope="col">Drifted</th><th scope="col">Rate</th><th scope="col">Usual turn</th><th scope="col">Usual change</th></tr>
              </thead>
              <tbody>
                {sorted.map((p) => (
                  <tr key={p.text}>
                    <th scope="row">{p.text}</th>
                    <td>{p.drifted} / {p.sessions}</td>
                    <td>
                      <span className="rate">
                        <span className="concept-track" aria-hidden><span style={{ width: `${Math.round(p.rate * 100)}%` }} /></span>
                        {Math.round(p.rate * 100)}%
                      </span>
                    </td>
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

function JoinSession() {
  const [code, setCode] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (code.trim().length === 5) go(`#/s/${code.trim().toUpperCase()}`);
  };
  return (
    <Card title="Join a session">
      <form className="form" onSubmit={submit}>
        <label>
          Session code
          <input className="code-input" value={code} maxLength={5} placeholder="K3P9Q"
            onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ""))} />
        </label>
        <button className="btn primary" disabled={code.length !== 5}>Join session</button>
      </form>
      <p className="muted small">Or practise on your own in the <a href="#/arena">Arena</a> or with the <a href="#/tutor">Tutor</a>.</p>
    </Card>
  );
}

function TryDemo() {
  const { user } = useIdentity();
  const { busy, error, run } = useAction();
  return (
    <Card title="Try a finished chain" className="card-quiet" aside={<span className="sample-flag">Example data</span>}>
      <p className="muted small">A sample heat pump chain with synthetic voices, ready to explore. No microphone or keys needed.</p>
      <button className="btn" disabled={busy} onClick={() => run(async () => go(`#/s/${(await api.sample(user!.id)).code}`))}>
        {busy ? "Loading…" : "Load the sample chain"}
      </button>
      <ErrorNote error={error} />
    </Card>
  );
}

function ServiceStatus() {
  const health = useHealth();
  if (health === undefined) return null;
  if (health === null) return <ErrorNote error="Can't reach the Whisper Chain backend. Start it with: uvicorn app.main:app --port 8000" />;
  const items: [string, boolean][] = [
    [health.ai_providers.length ? `AI analysis (${health.ai_providers.join(", ")})` : "AI analysis: off-grid mode (offline heuristics, no keys needed)", health.ai_providers.length > 0],
    ["Voice tutor", health.voice_tutor],
    ["Paraphrase check (Cohere)", health.paraphrase_check],
    ["Image upload check (local model)", health.nsfw_check],
    [`Sign-in (${health.auth === "auth0" ? "Auth0" : "dev mode"})`, health.auth === "auth0"],
  ];
  return (
    <details className="service">
      <summary className="muted small">Signal check (service status)</summary>
      <ul>
        {items.map(([label, ok]) => (
          <li key={label} className="small"><span className={`dot ${ok ? "ok" : "off"}`} /> {label}</li>
        ))}
      </ul>
    </details>
  );
}
