import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { HeroArt } from "../components/Academic";
import { Card, ErrorNote, statusLabel, useAction } from "../components/ui";
import { recentSessions, useHealth } from "../hooks/useHealth";
import { go } from "../hooks/useRoute";
import type { Dashboard, Profile, PublicSession } from "../types";
import { ClassDashboard } from "./ClassPage";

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
  const [data, setData] = useState<Dashboard | null>(null);

  useEffect(() => {
    api.dashboard(me.id).then(setData).catch(() => undefined);
  }, [me.id]);

  const drifting = data ? data.points.filter((p) => p.rate >= 0.5).length : 0;

  return (
    <div className="home educator-home">
      <section className="hero">
        <div className="hero-body">
          <div>
            <p className="eyebrow">Lecturer dashboard</p>
            <h1>Good to see you, {me.name}.</h1>
            <p className="lede">Set up a chain for your class, see where ideas change, and follow up on the ones that keep going wrong.</p>
            {data && (
              <div className="stats">
                <div><strong>{data.sessions}</strong><span>finished chains</span></div>
                <div><strong>{data.hardest_turn ?? "–"}</strong><span>usual drift turn</span></div>
                <div><strong>{drifting}</strong><span>ideas drifting</span></div>
              </div>
            )}
            <div className="row wrap">
              <a className="btn" href="#/class">Class tools</a>
              <a className="btn" href="#/insights">Practice insights</a>
              <a className="btn" href="#/org">Organisation</a>
            </div>
          </div>
          <HeroArt size={120} />
        </div>
      </section>

      <div className="grid-2">
        <CreateSession />
        <Card title="From your lecture notes">
          <p className="muted">Paste a few sentences or upload a scan and get a ready chain with labelled AI students who change the idea in known ways.</p>
          <a className="btn" href="#/class">Build a chain from notes</a>
        </Card>
      </div>

      <ClassDashboard />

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

  useEffect(() => {
    api.profile(me.id).then(setProfile).catch(() => undefined);
  }, [me.id]);

  return (
    <div className="home student-home">
      <section className="hero">
        <div className="hero-body">
          <div>
            <p className="eyebrow">Student dashboard</p>
            <h1>Welcome back, {me.name.split(" ")[0]}.</h1>
            <p className="lede">Pass an idea along a chain of students, see exactly where it changed, and fix it together.</p>
            {profile && (
              <div className="stats">
                <div><strong>{profile.xp}</strong><span>XP</span></div>
                <div><strong>{profile.streak_days}</strong><span>day streak</span></div>
                <div><strong>{profile.gaps.length}</strong><span>topics to revisit</span></div>
              </div>
            )}
          </div>
          <HeroArt size={120} />
        </div>
      </section>

      <div className="grid-2">
        <JoinSession />
        <Card title="Practise today">
          <p className="muted">Short activities to build your streak while you wait for a chain.</p>
          <div className="row wrap">
            <a className="btn" href="#/quiz">Quiz</a>
            <a className="btn" href="#/confidence">Confidence check</a>
            <a className="btn" href="#/socratic">Lessons</a>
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
              </li>
            ))}
          </ul>
          <div className="row wrap">
            <a className="btn" href="#/arena">Solve a detective case on it</a>
            <a className="btn ghost" href="#/interview">Practise it in an interview</a>
          </div>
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
          Module (optional, groups results on the Class page)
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
        <p className="muted small">You'll be the lecturer for this session: you record the explanation and mark its key points.</p>
        <button className="btn primary" disabled={busy || !topic.trim()}>{busy ? "Creating…" : "Create the chain"}</button>
        <ErrorNote error={error} />
      </form>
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
      <p className="muted small">Or practise on your own: <a href="#/arena">Arena</a>, <a href="#/interview">Interview</a>, or chat with an <a href="#/coach">assistant</a>.</p>
    </Card>
  );
}

function TryDemo() {
  const { user } = useIdentity();
  const { busy, error, run } = useAction();
  return (
    <Card title="Try a finished chain" className="card-quiet">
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
    ["Speech-to-text", health.speech_to_text],
    ["Voiced replay", health.voiced_replay],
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
