import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api";
import { useIdentity } from "../auth";
import { AgentChat } from "../components/AgentChat";
import { ConsentPanel } from "../components/ConsentPanel";
import { DnaGrid } from "../components/DnaGrid";
import { Findings, ReportTools } from "../components/Findings";
import { MediaAudio } from "../components/Media";
import { ReadAloud } from "../components/ReadAloud";
import { SeatsCard } from "../components/Seats";
import { UploadScan } from "../components/UploadScan";
import { SpokenInputForm } from "../components/SpokenInputForm";
import { BookIcon, CapIcon } from "../components/Academic";
import { TutorPanel } from "../components/TutorPanel";
import { Card, ErrorNote, Spinner, statusLabel, useAction, XPToast } from "../components/ui";
import { rememberSession, useHealth } from "../hooks/useHealth";
import { go } from "../hooks/useRoute";
import { useSessionSocket } from "../hooks/useSessionSocket";
import type {
  AIStyle, ChainSession, Change, Dna, Handoff, KeyPoint, Lang, RepairResult, ReplayItem, Turn,
} from "../types";

const AI_STYLES: { id: AIStyle; label: string }[] = [
  { id: "faithful", label: "Faithful" },
  { id: "oversimplify", label: "Oversimplifier" },
  { id: "omit", label: "Leaves things out" },
  { id: "jargon", label: "Jargon-heavy" },
  { id: "wrong_assumption", label: "Wrong assumption" },
  { id: "sceptic", label: "Sceptic" },
];

const LANGS: { id: Lang; label: string }[] = [
  { id: "en", label: "English" },
  { id: "es", label: "Español" },
  { id: "fr", label: "Français" },
  { id: "de", label: "Deutsch" },
  { id: "zh", label: "中文" },
  { id: "hi", label: "हिन्दी" },
  { id: "ar", label: "العربية" },
  { id: "bn", label: "বাংলা" },
  { id: "pt", label: "Português" },
  { id: "ru", label: "Русский" },
  { id: "ur", label: "اردو" },
];

const keyPointLine = (k: KeyPoint) => (k.wrong.length ? `${k.text} | wrong: ${k.wrong.join(", ")}` : k.text);

const FacilitatorCard = lazy(() => import("../components/Facilitator"));

export function SessionPage({ code }: { code: string }) {
  const { user } = useIdentity();
  const me = user!;
  const [session, setSession] = useState<ChainSession | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [showHost, setShowHost] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const s = await api.session(code, me.id);
      setSession(s);
      setLoadError(null);
      rememberSession(s.code, s.topic);
    } catch (e) {
      const gone = e instanceof ApiError && e.status === 404;
      if (gone) setSession(null);
      setLoadError(gone ? `No session with code ${code}.` : (e as Error).message);
    }
  }, [code, me.id]);

  useEffect(() => {
    setSession(null);
    void refresh();
  }, [refresh]);
  useSessionSocket(code, refresh);

  if (loadError && !session) {
    return (
      <Card title="Session">
        <ErrorNote error={loadError} />
        <button className="btn" onClick={() => go("#/")}>Back home</button>
      </Card>
    );
  }
  if (!session) return <Spinner label="Loading session" />;

  return (
    <div className="session">
      <header className="session-head">
        <div>
          <p className="eyebrow">{session.mode === "individual" ? "Solo study" : session.mode === "seats" ? "Named seats" : "Group session"} · {session.visibility === "public" ? "Open session" : "Private session"}</p>
          <h1>{session.topic}</h1>
          <div className="row wrap">
            <span className={`status st-${session.status}`}>{statusLabel[session.status]}</span>
            <span className="code-chip" title="Share this code so others can join">
              Code <strong>{session.code}</strong>
              <button className="link small" onClick={() => navigator.clipboard?.writeText(session.code)}>Copy</button>
            </span>
            {session.is_owner && <span className="muted small">You're the lecturer for this session</span>}
            {session.offline && <span className="tag" title="No cloud services are used for this room">Offline room</span>}
          </div>
        </div>
        {!session.offline && (
          <button className="btn ghost" onClick={() => setShowHost((v) => !v)}>
            {showHost ? "Hide the" : "Ask the"} session host
          </button>
        )}
      </header>

      <ErrorNote error={loadError} />
      <ChainProgress session={session} meId={me.id} />

      <div className={showHost && !session.offline ? "with-side" : ""}>
        <div className="stack">
          {session.status === "reference_pending" && <Setup session={session} onChange={setSession} />}
          {session.mode === "seats" && (session.status === "reference_pending" || session.status === "active") && (
            <SeatsCard session={session} onChange={refresh} />
          )}
          {session.status === "active" && <ActiveChain session={session} onChange={refresh} />}
          {(session.status === "repair" || session.status === "complete") && (session.revealed
            ? <Results session={session} onChange={refresh} />
            : (
              <Card title="Results">
                <p className="muted">This is a private session, so only the lecturer and the people in this chain can see its results.</p>
              </Card>
            ))}
          {session.is_owner && <OwnerTools session={session} onChange={refresh} />}
          {session.is_owner && <ConsentPanel code={session.code} />}
        </div>
        {showHost && !session.offline && (
          <aside className="side">
            <AgentChat agent="whisper-chain-host" scope={session.code} compact
              context={`[App context] I'm in session ${session.code} ("${session.topic}"), status ${session.status}.`} />
          </aside>
        )}
      </div>
    </div>
  );
}

function ChainProgress({ session, meId }: { session: ChainSession; meId: string }) {
  const slots = Array.from({ length: session.max_turns }, (_, i) => session.turns[i]);
  return (
    <ol className="chain" aria-label="Chain progress">
      <li className="link-node lecturer">
        <span className="node"><BookIcon size={20} /></span>
        <span className="small">Lecturer</span>
      </li>
      {slots.map((t, i) => (
        <li key={i} className={`link-node ${t ? (t.is_ai ? "ai" : "done") : "empty"} ${t?.user_id === meId ? "mine" : ""}`}>
          <span className="node">{t ? (t.is_ai ? "AI" : i + 1) : i + 1}</span>
          <span className="small">{t ? (t.user_id === meId ? "You" : t.is_ai ? "AI" : t.speaker) : "Open"}</span>
        </li>
      ))}
      <li className="link-node final">
        <span className="node"><CapIcon /></span>
        <span className="small">{session.status === "complete" ? "Repaired" : "Final"}</span>
      </li>
    </ol>
  );
}


function Setup({ session, onChange }: { session: ChainSession; onChange: (s: ChainSession) => void }) {
  const { user } = useIdentity();
  const health = useHealth();
  const { busy, error, run } = useAction();
  const [points, setPoints] = useState<string[]>([]);
  const [fill, setFill] = useState<{ text: string } | null>(null);

  const savedPoints = JSON.stringify(session.key_points.map(keyPointLine));
  useEffect(() => {
    setPoints(JSON.parse(savedPoints) as string[]);
  }, [savedPoints]);

  if (!session.is_owner) {
    return <Card title="Waiting for the lecturer"><p className="muted">The lecturer is recording the explanation and marking its key points. This page updates automatically.</p></Card>;
  }

  const hasReference = !!session.reference_text;
  return (
    <>
      <Card title="1 · Record your explanation" aside={hasReference && <span className="tag s-retained">Saved</span>}>
        <p className="muted">Explain the idea in about 30 seconds, as you would to a student. The chain starts from this.</p>
        {hasReference && (
          <div className="quote">
            <MediaAudio src={session.reference_audio_url} label="Your reference recording" />
            <p>“{session.reference_text}”</p>
          </div>
        )}
        <UploadScan onText={(text) => setFill({ text })} roomCode={session.code} offline={session.offline} />
        <SpokenInputForm
          fill={fill}
          submitLabel={hasReference ? "Replace explanation" : "Save explanation"}
          placeholder="e.g. A heat pump transfers heat from a colder region to a warmer region using external work…"
          minChars={10}
          busy={busy}
          voiceAvailable={!session.offline && (health?.speech_to_text ?? true)}
          onSubmit={(input) => run(async () => {
            const updated = await api.setReference(session.code, user!.id, input);
            onChange(updated);
            return updated;
          })}
        />
        <ErrorNote error={error} />
      </Card>

      {hasReference && (
        <Card title="2 · Mark the key waypoints" aside={session.extracted_by && <span className="muted small">suggested by {session.extracted_by}</span>}>
          <p className="muted">Each should be one short, checkable idea. Edit, add or remove, then approve to open the chain. They lock once the chain starts. To catch a specific misconception, add it after a bar, e.g. <code>A heat pump moves heat | wrong: creates heat</code>.</p>
          <ol className="kp-edit">
            {points.map((p, i) => (
              <li key={i}>
                <input value={p} maxLength={500} onChange={(e) => setPoints(points.map((x, j) => (j === i ? e.target.value : x)))} />
                <button className="link" onClick={() => setPoints(points.filter((_, j) => j !== i))} aria-label="Remove">Remove</button>
              </li>
            ))}
          </ol>
          <div className="row">
            {points.length < 8 && <button className="btn ghost" onClick={() => setPoints([...points, ""])}>+ Add key point</button>}
            <button className="btn primary" disabled={busy || !points.some((p) => p.trim())}
              onClick={() => run(async () => onChange(await api.approveKeyPoints(session.code, user!.id, points.map((p) => p.trim()).filter(Boolean))))}>
              Approve and open the chain
            </button>
          </div>
        </Card>
      )}
    </>
  );
}


function ActiveChain({ session, onChange }: { session: ChainSession; onChange: () => void }) {
  const { user } = useIdentity();
  const me = user!;
  const health = useHealth();
  const [handoff, setHandoff] = useState<Handoff | null>(null);
  const [showText, setShowText] = useState(false);
  const [aiStyle, setAiStyle] = useState<AIStyle>("wrong_assumption");
  const [lang, setLang] = useState<Lang>("en");
  const listen = useAction();
  const turnAction = useAction();
  const aiAction = useAction();

  const seated = session.mode === "seats";
  const seat = session.seats?.[session.turns.length] ?? null;
  const myTurns = seated && session.is_owner ? [] : session.turns.filter((t) => t.user_id === me.id);
  const last = session.turns.at(-1);
  const blocked = session.mode === "group" && last?.user_id === me.id;
  const waiting = seated && !(seat && (seat.mine || session.is_owner));
  const hidden = myTurns.some((t) => !t.changes);
  const solo = session.mode === "individual" && !session.is_owner;
  const [guideView, setGuideView] = useState(false);

  useEffect(() => {
    setHandoff(null);
    setShowText(false);
    setGuideView(false);
  }, [session.turns.length, seat?.name]);

  return (
    <>
      <Card title={`Turn ${session.turns.length + 1} of ${session.max_turns}`}>
        {solo ? (
          <p className="muted">This is a solo study room, so only the person who opened it takes turns.</p>
        ) : waiting ? (
          <p className="muted">
            {seat ? `Waiting for ${seat.name} to take this turn.`
              : session.is_member ? "This seat is empty. Give it a name below, or fill it with an AI participant."
                : "This seat is empty. Give it a name below."}
          </p>
        ) : blocked ? (
          <p className="muted">You took the last turn. Wait for someone else to go next, or fill the slot with an AI participant below.</p>
        ) : !handoff ? (
          <>
            {seated && <p><strong>Pass the screen to {seat?.name}.</strong> Everyone else looks away or steps out.</p>}
            <p>You'll hear <strong>only</strong> the person before you. Listen closely, then pass it on in your own words.</p>
            <button className="btn primary" disabled={listen.busy}
              onClick={() => listen.run(async () => {
                setHandoff(await api.handoff(session.code, me.id));
                turnAction.setError(null);
              })}>
              {listen.busy ? "Loading…" : "Hear the previous whisper"}
            </button>
            <ErrorNote error={listen.error} />
          </>
        ) : (
          <>
            <div className="handoff">
              <p className="eyebrow">From {handoff.is_ai ? <span className="tag ai">AI participant</span> : handoff.from}</p>
              {handoff.translated_from && (
                <p className="muted small">
                  They explained it in {LANGS.find((l) => l.id === handoff.translated_from)?.label ?? handoff.translated_from}.
                  {handoff.lang === handoff.translated_from
                    ? " It couldn't be translated, so this is their own wording."
                    : " You're getting a machine translation into English, so it may not be word-perfect."}
                </p>
              )}
              {handoff.audio_url ? (
                <>
                  <MediaAudio src={handoff.audio_url} label="Previous turn" />
                  <button className="link small" onClick={() => setShowText((v) => !v)}>{showText ? "Hide" : "Show"} transcript</button>
                  {showText && <p className="quote" dir="auto">“{handoff.transcript}”</p>}
                </>
              ) : (
                <p className="quote" dir="auto">“{handoff.transcript}”</p>
              )}
              {!handoff.audio_url && handoff.transcript && <ReadAloud text={handoff.transcript} lang={handoff.lang} />}
            </div>
            <h3>Your turn: pass it on</h3>
            <label className="inline">
              I'm explaining in
              <select value={lang} onChange={(e) => setLang(e.target.value as Lang)}>
                {LANGS.map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
              </select>
            </label>
            {lang !== "en" && <p className="muted small">It's translated to English for comparison and flagged for a person to check. The next person gets the English translation, not your recording.</p>}
            <SpokenInputForm
              submitLabel="Pass it on "
              placeholder="Explain it in your own words…"
              busy={turnAction.busy}
              voiceAvailable={!session.offline && (health?.speech_to_text ?? true)}
              onSubmit={(input) => turnAction.run(async () => {
                const t = await api.submitTurn(session.code, me.id, input, handoff.turn_index, lang).catch((error: unknown) => {
                  if (error instanceof ApiError && error.status === 409) onChange();
                  throw error;
                });
                onChange();
                return t;
              })}
            />
          </>
        )}
        <ErrorNote error={turnAction.error} />
      </Card>

      {myTurns.map((t) => <MyTurn key={t.id} turn={t} session={session} />)}
      {hidden && <p className="muted small">How each turn compared stays hidden until the chain finishes, so nobody sees the original early.</p>}

      {session.is_member && (
        <Card title="Add an AI student">
          <p className="muted small">Clearly labelled AI players keep the chain moving. Any deliberate change they make is revealed after the chain ends.</p>
          <div className="row wrap">
            <select value={aiStyle} onChange={(e) => setAiStyle(e.target.value as AIStyle)} aria-label="AI style">
              {AI_STYLES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
            </select>
            <button className="btn" disabled={aiAction.busy}
              onClick={() => aiAction.run(async () => {
                await api.aiTurn(session.code, me.id, aiStyle);
                onChange();
              })}>
              {aiAction.busy ? "AI is taking its turn…" : "Add AI turn"}
            </button>
          </div>
          {session.is_owner && (
            <button className="btn ghost fill-ai" disabled={aiAction.busy}
              onClick={() => aiAction.run(async () => {
                await api.fillAi(session.code, me.id);
                onChange();
              })}>
              Fill every {seated ? "empty seat" : "remaining turn"} with AI participants
            </button>
          )}
          <ErrorNote error={aiAction.error} />
        </Card>
      )}

      {session.is_owner && seated && session.turns.length > 0 && (
        <button className="link small" onClick={() => setGuideView((v) => !v)}>
          {guideView ? "Hide the lecturer view" : "Show the lecturer view (not while a student is looking)"}
        </button>
      )}
      {session.is_owner && session.turns.length > 0 && (!seated || guideView) && <OwnerTurnLog session={session} />}
    </>
  );
}

function ChangeList({ changes, session }: { changes: Change[]; session: ChainSession }) {
  const kpText = (id: string) => session.key_points.find((k) => k.id === id)?.text ?? "Key point";
  return (
    <ul className="kp-results">
      {changes.map((c) => (
        <li key={c.key_point_id}>
          <span className={`tag s-${c.status}`}>{c.status}</span> {kpText(c.key_point_id)}
          {c.note && <div className="muted small">{c.note}</div>}
        </li>
      ))}
    </ul>
  );
}

function MyTurn({ turn, session }: { turn: Turn; session: ChainSession }) {
  const { user } = useIdentity();
  const slipped = turn.changes?.some((c) => c.status === "distorted" || c.status === "omitted");
  return (
    <Card title={turn.changes ? `How your turn (${turn.index + 1}) came through` : `Your turn (${turn.index + 1}) is in`}>
      {turn.transcript && <p className="quote" dir="auto">“{turn.transcript}”</p>}
      {turn.translation && <p className="muted small" dir="auto">Compared as: “{turn.translation}”</p>}
      {turn.transcription_concerns && (
        <p className="note">Possible transcription issue (not counted against you): {turn.transcription_concerns}</p>
      )}
      {turn.changes && session.key_points.length > 0 && <ChangeList changes={turn.changes} session={session} />}
      <p className="muted small">A turn that touches at least one key point earns 30 XP.{slipped && " Something shifted. That's how the game works, and the tutor can help."}</p>
      {slipped && <TutorPanel code={session.code} turnId={turn.id} userId={user!.id} topic={session.topic} offline={session.offline} />}
    </Card>
  );
}

function OwnerTurnLog({ session }: { session: ChainSession }) {
  return (
    <Card title="Lecturer view: every turn so far">
      <p className="muted small">Only you can see this while the chain runs.</p>
      <ol className="turn-log">
        {session.turns.map((t) => (
          <li key={t.id}>
            <strong>{t.index + 1}. {t.speaker}</strong> {t.is_ai && <span className="tag ai">AI</span>}
            {t.transcript && <p className="quote" dir="auto">“{t.transcript}”</p>}
            {t.audio_url && <MediaAudio src={t.audio_url} />}
          </li>
        ))}
      </ol>
    </Card>
  );
}


function Results({ session, onChange }: { session: ChainSession; onChange: () => void }) {
  const { user } = useIdentity();
  const me = user!;
  const health = useHealth();
  const [dna, setDna] = useState<Dna | null>(null);
  const [replay, setReplay] = useState<{ items: ReplayItem[]; voiced: boolean } | null>(null);
  const [kind, setKind] = useState<"group_repair" | "reverse_whisper">("group_repair");
  const [lastRepair, setLastRepair] = useState<RepairResult | null>(null);
  const dnaAction = useAction();
  const boss = useAction();
  const replayAction = useAction();
  const repairAction = useAction();

  const loadDna = dnaAction.run;
  useEffect(() => {
    void loadDna(async () => setDna(await api.dna(session.code, me.id)));
  }, [session, me.id, loadDna]);

  const facilitator = !!health?.facilitator && !session.offline && session.is_member;
  const planted = session.turns.filter((t) => t.is_ai && t.planted_change);
  const myTurns = session.turns.filter((t) => t.user_id === me.id);
  const finalTurn = session.turns.at(-1);

  return (
    <>
      <Card title="Knowledge DNA">
        {dna ? <DnaGrid dna={dna} /> : dnaAction.error ? <ErrorNote error={dnaAction.error} /> : <Spinner label="Analysing" />}
        {session.reference_text && (
          <details>
            <summary>The lecturer's original explanation</summary>
            <MediaAudio src={session.reference_audio_url} />
            <p className="quote">“{session.reference_text}”</p>
          </details>
        )}
        <details>
          <summary>Every turn</summary>
          <ol className="turn-log">
            {session.turns.map((t) => (
              <li key={t.id}>
                <strong>{t.index + 1}. {t.speaker}</strong> {t.is_ai && <span className="tag ai">AI</span>}
                {t.transcript && <p className="quote" dir="auto">“{t.transcript}”</p>}
                {t.translation && <p className="muted small" dir="auto">Compared as: “{t.translation}”</p>}
                {t.audio_url && <MediaAudio src={t.audio_url} />}
                {t.transcription_concerns && <p className="muted small">Transcription note: {t.transcription_concerns}</p>}
              </li>
            ))}
          </ol>
        </details>
      </Card>

      {dna && facilitator && (
        <Suspense fallback={<Spinner label="Loading voice" />}>
          <FacilitatorCard session={session} dna={dna} onDna={setDna} onChange={onChange} />
        </Suspense>
      )}

      {dna && <Findings session={session} dna={dna} onDna={setDna} />}

      {planted.length > 0 && (
        <Card title="What the AI participants changed on purpose">
          <ul>
            {planted.map((t) => (
              <li key={t.id}><strong>Turn {t.index + 1}</strong> ({t.ai_style}): {t.planted_change}</li>
            ))}
          </ul>
        </Card>
      )}

      {session.is_member && (
        <Card title="Voiced replay">
          {!replay ? (
            <>
              <p className="muted">Hear where each idea changed, with a question to think about.</p>
              <button className="btn primary" disabled={replayAction.busy}
                onClick={() => replayAction.run(async () => setReplay(await api.replay(session.code, me.id)))}>
                {replayAction.busy ? <Spinner label="Narrating" /> : "Play the replay"}
              </button>
            </>
          ) : replay.items.length === 0 ? (
            <p>Every key point came through intact. Nothing to replay.</p>
          ) : (
            <ol className="replay">
              {replay.items.map((r) => (
                <li key={r.key_point_id}>
                  <p>{r.text}</p>
                  <MediaAudio src={r.audio_url} label="Narration" />
                  {!r.audio_url && <ReadAloud text={r.text} />}
                </li>
              ))}
            </ol>
          )}
          {replay && !replay.voiced && <p className="muted small">Cloud narration isn't available, so use your browser's voice with "Read aloud".</p>}
          <ErrorNote error={replayAction.error} />
        </Card>
      )}

      <Card title={session.status === "complete" ? "Repair (done, but you can keep practising)" : "Find the way back: repair the explanation"}>
        {session.is_member ? (
          <>
            <div className="seg">
              <button className={kind === "group_repair" ? "on" : ""} onClick={() => setKind("group_repair")}>Group repair</button>
              <button className={kind === "reverse_whisper" ? "on" : ""} onClick={() => setKind("reverse_whisper")}>Reverse whisper</button>
            </div>
            <p className="muted">
              {kind === "group_repair"
                ? "Together, write the corrected explanation. Every key point must come back for the repair to succeed."
                : "Rebuild the lecturer's original from the final turn alone, then compare."}
            </p>
            {kind === "reverse_whisper" && finalTurn?.transcript && <p className="quote" dir="auto">Final turn: “{finalTurn.transcript}”</p>}
            <SpokenInputForm
              submitLabel="Check our repair"
              placeholder="The corrected explanation…"
              minChars={10}
              busy={repairAction.busy}
              voiceAvailable={!session.offline && (health?.speech_to_text ?? true)}
              onSubmit={(input) => repairAction.run(async () => {
                const r = await api.repair(session.code, me.id, kind, input);
                setLastRepair(r);
                onChange();
                return r;
              })}
            />
            <ErrorNote error={repairAction.error} />
            {lastRepair && (
              <div className={`note ${lastRepair.success ? "note-ok" : ""}`}>
                <strong>{lastRepair.success ? "Back on track. " : `Score ${Math.round(lastRepair.score * 100)}%. Close, keep going.`}</strong>
                <p>{lastRepair.summary}</p>
                {lastRepair.kind === "reverse_whisper" && (
                  <p>Your rebuild recovered {lastRepair.recovered} key point(s); the final turn had kept {lastRepair.final_recording_kept}.</p>
                )}
                <ChangeList changes={lastRepair.results} session={session} />
                <XPToast awards={lastRepair.xp_awarded.filter((a) => !a.user_id || a.user_id === me.id)} />
              </div>
            )}
          </>
        ) : (
          <p className="muted">Only the lecturer and the people in this chain can submit a repair.</p>
        )}
        {session.repairs.length > 0 && (
          <details>
            <summary>Earlier attempts ({session.repairs.length})</summary>
            <ul>
              {session.repairs.map((r) => (
                <li key={r.id}>
                  <span className={`tag ${r.success ? "s-retained" : "s-partial"}`}>{Math.round(r.score * 100)}%</span>{" "}
                  {r.kind === "reverse_whisper" ? "Reverse whisper" : "Group repair"}: “{r.text}”
                </li>
              ))}
            </ul>
          </details>
        )}
      </Card>

      {myTurns.length > 0 && (
        <Card title="Work on your turns">
          {myTurns.map((t) => (
            <div key={t.id} className="my-turn">
              <p><strong>Turn {t.index + 1}</strong></p>
              {t.changes && <ChangeList changes={t.changes} session={session} />}
              <TutorPanel code={session.code} turnId={t.id} userId={me.id} topic={session.topic} offline={session.offline} />
            </div>
          ))}
          <p className="muted small">Your gaps also feed your next <a href="#/arena">detective case</a> and <a href="#/interview">interview</a>.</p>
        </Card>
      )}

      {session.is_member && (
        <>
          {dna?.key_points.some((k) => k.cells.some((c) => c.status === "distorted" || c.status === "omitted")) && (
            <Card title="Fight what got lost">
              <p className="muted">Turn this chain's lost and distorted ideas into a boss battle for the group.</p>
              <button className="btn" disabled={boss.busy}
                onClick={() => boss.run(async () => go(`#/arena/boss/${(await api.newBoss(me.id, session.code)).id}`))}>
                Summon the boss
              </button>
              <ErrorNote error={boss.error} />
            </Card>
          )}
          <ReportTools session={session} />
        </>
      )}
    </>
  );
}


function OwnerTools({ session, onChange }: { session: ChainSession; onChange: () => void }) {
  const { user } = useIdentity();
  const { busy, error, run } = useAction();
  const [confirming, setConfirming] = useState(false);

  return (
    <Card title="Lecturer tools" className="card-quiet">
      <div className="row wrap">
        {session.status === "active" && session.turns.length > 0 && (
          <button className="btn" disabled={busy} onClick={() => run(async () => {
            await api.finish(session.code, user!.id);
            onChange();
          })}>
            End the session and reveal the results
          </button>
        )}
        {!confirming ? (
          <button className="btn ghost danger-text" onClick={() => setConfirming(true)}>Delete session…</button>
        ) : (
          <span className="row">
            <span>Delete this room, its transcripts and every recording? This can't be undone.</span>
            <button className="btn danger" disabled={busy} onClick={() => run(async () => {
              await api.deleteSession(session.code, user!.id);
              go("#/");
            })}>Delete</button>
            <button className="btn ghost" onClick={() => setConfirming(false)}>Cancel</button>
          </span>
        )}
      </div>
      <ErrorNote error={error} />
    </Card>
  );
}
