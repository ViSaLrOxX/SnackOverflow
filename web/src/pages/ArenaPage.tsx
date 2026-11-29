import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { Detective } from "../components/Detective";
import { BossBattle, BossLobby, Daily, DuelCard, DuelLobby, type GameKind } from "../components/Games";
import { Card, ErrorNote, Spinner, useAction } from "../components/ui";
import type { ArenaCatalog, ArenaGame, ArenaSummary, LeaderRow } from "../types";

export function ArenaPage({ game, id }: { game?: GameKind; id?: string }) {
  if (game && id) {
    return <div className="stack">{game === "boss" ? <BossBattle id={id} /> : <DuelCard id={id} />}</div>;
  }
  return <Hub />;
}

function Hub() {
  const [catalog, setCatalog] = useState<ArenaCatalog | null>(null);
  // Goes up after anything that can change XP, so the totals and boards are read again.
  const [played, setPlayed] = useState(0);
  const onScored = useCallback(() => setPlayed((n) => n + 1), []);
  const { error, run } = useAction();

  useEffect(() => {
    void run(async () => setCatalog(await api.arenaCatalog()));
  }, [run]);

  return (
    <div className="stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">Whisper Arena</p>
          <h1>Arena</h1>
          <p className="lede">
            Four ways to test what you understand: catch a planted mistake, crack today's challenge, fight a boss
            together or duel a friend. XP is for taking part and improving, never for beating anyone.
          </p>
        </div>
      </header>
      <ErrorNote error={error} />
      <Progress played={played} />
      <Detective catalog={catalog} onScored={onScored} />
      <Daily onScored={onScored} />
      <div className="grid-2">
        <BossLobby catalog={catalog} />
        <DuelLobby catalog={catalog} />
      </div>
      <Leaderboards played={played} onChanged={onScored} />
    </div>
  );
}

const STATUS: Record<ArenaGame["status"], string> = {
  active: "In progress", won: "Won", lost: "Lost", done: "Results ready", waiting: "Waiting for your opponent",
  "your turn": "Your turn",
};

function Progress({ played }: { played: number }) {
  const { user } = useIdentity();
  const me = user!;
  const [summary, setSummary] = useState<ArenaSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    api.arenaSummary(me.id)
      .then((next) => {
        if (!current) return;
        setSummary(next);
        setError(null);
      })
      .catch((e: Error) => current && setError(e.message));
    return () => {
      current = false;
    };
  }, [me.id, me.leaderboard_opt_in, played]);

  return (
    <Card title="Your progress" aside={summary && <span className="muted small">Level {summary.level}</span>}>
      {!summary ? (error ? <ErrorNote error={error} /> : <Spinner />) : (
        <div className="form">
          <div className="bar" role="meter" aria-label="Progress to the next level" aria-valuemin={0}
            aria-valuemax={summary.level_size} aria-valuenow={summary.into_level}>
            <span style={{ width: `${(100 * summary.into_level) / summary.level_size}%` }} />
          </div>
          <p className="small muted">{summary.level_size - summary.into_level} XP to level {summary.level + 1}</p>
          <dl className="tiles">
            <div><dt>Total XP</dt><dd>{summary.xp}</dd></div>
            <div><dt>Day streak</dt><dd>{summary.streak_days}</dd></div>
            <div><dt>Cases solved</dt><dd>{summary.cases_solved}</dd></div>
            <div>
              <dt>This week</dt>
              <dd>{summary.weekly_rank ? `#${summary.weekly_rank}` : "–"}</dd>
              <dd className="tile-note">
                {summary.weekly_rank ? `of ${summary.weekly_ranked} on the board`
                  : summary.leaderboard_opt_in ? "Earn XP to appear" : "Join the board below to be ranked"}
              </dd>
            </div>
          </dl>
          <p className="small">{summary.daily.solved ? "Today's challenge: solved." : "Today's challenge is waiting for you."}</p>
          {summary.badges.length > 0 ? (
            <p className="small">Your badges: {summary.badges.map((b) => <span key={b.id} className="tag">{b.label}</span>)}</p>
          ) : <p className="small muted">No badges yet. Finish any game to earn your first.</p>}
          {summary.games.length > 0 && (
            <>
              <h3>Your games</h3>
              <ul className="picks">
                {summary.games.map((g) => (
                  <li key={g.id}>
                    <a className="grow" href={`#/arena/${g.kind}/${g.id}`}>{g.kind === "boss" ? "Boss" : "Duel"}: {g.title}</a>
                    <span className="tag">{STATUS[g.status]}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          <ErrorNote error={error} />
        </div>
      )}
    </Card>
  );
}

function Leaderboards({ played, onChanged }: { played: number; onChanged: () => void }) {
  const { user, setUser } = useIdentity();
  const me = user!;
  const [scope, setScope] = useState<"individual" | "group">("individual");
  const [days, setDays] = useState(7);
  const [board, setBoard] = useState<{ key: string; rows: LeaderRow[] } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const { busy, error, run } = useAction();
  const key = `${scope}-${days}`;

  useEffect(() => {
    let current = true;
    setLoadError(null);
    api.leaderboard(scope, days)
      .then((rows) => current && setBoard({ key: `${scope}-${days}`, rows }))
      .catch((e: Error) => current && setLoadError(e.message));
    return () => {
      current = false;
    };
  }, [scope, days, played, me.leaderboard_opt_in]);

  const toggleOptIn = () => run(async () => {
    setUser(await api.updateUser(me.id, { leaderboard_opt_in: !me.leaderboard_opt_in }));
    onChanged();
  });
  // Rows for an earlier choice are never shown under the new one.
  const rows = board?.key === key ? board.rows : null;

  return (
    <Card title="Leaderboards">
      <div className="row wrap">
        <div className="seg">
          <button type="button" className={scope === "individual" ? "on" : ""} onClick={() => setScope("individual")}>Individual</button>
          <button type="button" className={scope === "group" ? "on" : ""} onClick={() => setScope("group")}>Groups</button>
        </div>
        <select className="auto" value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Period">
          <option value={7}>This week</option>
          <option value={30}>30 days</option>
          <option value={365}>This year</option>
        </select>
      </div>
      {scope === "individual" && (
        <label className="check">
          <input type="checkbox" checked={me.leaderboard_opt_in} onChange={toggleOptIn} disabled={busy} />
          Show me on the individual leaderboard (opt-in; ranks XP for taking part and improving, never mistakes)
        </label>
      )}
      {scope === "group" && <p className="muted small">Groups are ranked by XP per member, so bigger groups don't win by size.</p>}
      {!rows ? (!loadError && <Spinner />) : rows.length === 0 ? <p className="muted">No one's on the board yet. Be the first on it.</p> : (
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
      <ErrorNote error={loadError ?? error} />
    </Card>
  );
}
