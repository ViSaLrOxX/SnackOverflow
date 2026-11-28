import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { Campfire, Ridgeline } from "../components/Scenery";
import { Card, ErrorNote, statusLabel, useAction } from "../components/ui";
import { recentSessions, useHealth } from "../hooks/useHealth";
import { go } from "../hooks/useRoute";
import type { Profile, PublicSession } from "../types";

export function HomePage() {
  const { user } = useIdentity();
  const me = user!;
  const [profile, setProfile] = useState<Profile | null>(null);
  const [publicList, setPublicList] = useState<PublicSession[]>([]);
  const recent = recentSessions();

  useEffect(() => {
    api.profile(me.id).then(setProfile).catch(() => undefined);
    api.publicSessions().then(setPublicList).catch(() => undefined);
  }, [me.id]);

  return (
    <div className="home">
      <section className="hero">
        <div className="hero-body">
          <div>
            <p className="eyebrow">Basecamp</p>
            <h1>Welcome back to camp, {me.name.split(" ")[0]}.</h1>
            <p className="lede">Send an idea down the trail, see exactly where it wandered off, and bring it back together.</p>
            {profile && (
              <div className="stats">
                <div><strong>{profile.xp}</strong><span>XP</span></div>
                <div><strong>{profile.streak_days}</strong><span>day streak</span></div>
                <div><strong>{profile.gaps.length}</strong><span>trails to revisit</span></div>
              </div>
            )}
          </div>
          <Campfire size={130} />
        </div>
        <Ridgeline />
      </section>

      <div className="grid-2">
        <CreateSession />
        <JoinSession />
      </div>

      <TryDemo />

      {profile && profile.gaps.length > 0 && (
        <Card title="Trails to revisit" aside={<span className="muted small">Only you can see these</span>}>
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

      <div className="grid-2">
        {recent.length > 0 && (
          <Card title="Your recent camps">
            <ul className="list-links">
              {recent.map((s) => (
                <li key={s.code}><a href={`#/s/${s.code}`}><strong>{s.code}</strong> {s.topic}</a></li>
              ))}
            </ul>
          </Card>
        )}
        <Card title="Open campsites">
          {publicList.length === 0 ? (
            <p className="muted">No open campsites right now. Make yours public to list it here.</p>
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
    <Card title="Pitch a new chain">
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
        <p className="muted small">You'll be the guide (lecturer): you record the explanation and mark its key points.</p>
        <button className="btn primary" disabled={busy || !topic.trim()}>{busy ? "Pitching…" : "Pitch the chain"}</button>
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
    <Card title="Join a camp">
      <form className="form" onSubmit={submit}>
        <label>
          Session code
          <input className="code-input" value={code} maxLength={5} placeholder="K3P9Q"
            onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ""))} />
        </label>
        <button className="btn primary" disabled={code.length !== 5}>Join camp</button>
      </form>
      <p className="muted small">Or head out solo: <a href="#/arena">Arena</a>, <a href="#/interview">Interview</a>, or chat with a <a href="#/coach">guide</a>.</p>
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
