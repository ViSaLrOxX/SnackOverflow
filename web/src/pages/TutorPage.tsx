import { lazy, Suspense, useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { CalibrationNote, ConfidenceGate } from "../components/Confidence";
import { QuestionPicker } from "../components/QuestionPicker";
import { UserConsent } from "../components/UserConsent";
import { Card, ErrorNote, Spinner, useAction } from "../components/ui";
import { go } from "../hooks/useRoute";
import type { Practice } from "../types";

const SocraticVoice = lazy(() => import("../components/SocraticVoice"));

export function TutorPage({ id }: { id?: string }) {
  const { user } = useIdentity();
  const me = user!;
  const start = useAction();

  return (
    <div className="stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">AI Socratic tutor</p>
          <h1>Work it out, one question at a time</h1>
          <p className="lede">The tutor doesn't hand you the answer. It asks questions until you reach it yourself, by typing or in a spoken conversation.</p>
        </div>
      </header>
      {id ? <Dialogue id={id} /> : (
        <>
          <Card title="Pick something to work out">
            <QuestionPicker action="Start" busy={start.busy} onPick={(choice) => start.run(async () => {
              const item = await api.newPractice({ user_id: me.id, mode: "tutor", ...choice });
              go(`#/tutor/${item.id}`);
            })} />
            <ErrorNote error={start.error} />
          </Card>
          <UserConsent />
        </>
      )}
    </div>
  );
}

function Dialogue({ id }: { id: string }) {
  const { user } = useIdentity();
  const me = user!;
  const [item, setItem] = useState<Practice | null>(null);
  const [text, setText] = useState("");
  const [skipped, setSkipped] = useState(false);
  const load = useAction();
  const rate = useAction();
  const send = useAction();
  const run = load.run;
  const end = useRef<HTMLLIElement | null>(null);

  const refresh = useCallback(() => {
    void run(async () => setItem(await api.practice(id, me.id)));
  }, [id, me.id, run]);
  useEffect(refresh, [refresh]);
  const turns = item?.history.length ?? 0;
  useEffect(() => {
    if (turns > 1) end.current?.scrollIntoView({ block: "nearest" });
  }, [turns]);

  if (!item) return load.error ? <ErrorNote error={load.error} /> : <Spinner />;
  if (item.mode !== "tutor") return <ErrorNote error="That question isn't a tutor conversation." />;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void send.run(async () => {
      setItem(await api.replyPractice(item.id, me.id, text.trim()));
      setText("");
    });
  };

  const active = item.status === "active";
  const ready = skipped || item.confidence !== null || item.attempts > 0;
  const voiceUsable = item.voice.configured && !item.offline;

  return (
    <>
      <Card title={item.topic} aside={
        <span className="muted small">
          {item.confidence !== null && `Confidence ${item.confidence}% · `}{item.reached.length} of {item.ideas} idea(s) reached
        </span>
      }>
        <ul className="dialogue" aria-live="polite">
          {item.history.map((h, i) => (
            <li key={i} className={`bubble ${h.role === "student" ? "user" : "assistant"}`}>
              {h.text}{h.via === "voice" && <span className="tag">voice</span>}
            </li>
          ))}
          <li ref={end} aria-hidden />
        </ul>
        {active && !ready && (
          <ConfidenceGate key={item.id} busy={rate.busy} note="Your first answer is compared with this."
            onSkip={() => setSkipped(true)}
            onLock={async (value) => {
              const next = await rate.run(() => api.ratePractice(item.id, me.id, value));
              if (next) setItem(next);
              return !!next;
            }} />
        )}
        {ready && voiceUsable && item.voice.consented && (
          <Suspense fallback={<Spinner label="Loading voice" />}>
            <SocraticVoice practice={item} userId={me.id} onUpdate={setItem} onEnd={refresh} />
          </Suspense>
        )}
        {active && ready && (
          <>
            {voiceUsable && !item.voice.consented && (
              <p className="note">
                {item.consent_scope === "room"
                  ? "Voice needs the room owner to record consent for ElevenLabs on the room page."
                  : "Voice needs your consent for ElevenLabs, below."}
              </p>
            )}
            {!item.voice.configured && !item.offline && (
              <p className="muted small">Voice isn't set up on this server (it needs an ElevenLabs key and <code>python -m app.socratic_agent</code>). Type your answers instead.</p>
            )}
            {item.offline && <p className="muted small">Offline only: this conversation stays on the server, so there is no voice.</p>}
            <form className="form" onSubmit={submit}>
              <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} aria-label="Your answer"
                placeholder="Think out loud. A half-formed idea is fine." />
              <div className="row wrap">
                <button className="btn primary" disabled={send.busy || !text.trim()}>{send.busy ? "Thinking…" : "Reply"}</button>
                {item.can_reveal && (
                  <button type="button" className="btn ghost" disabled={send.busy}
                    onClick={() => send.run(async () => setItem(await api.revealPractice(item.id, me.id)))}>
                    Show me the idea
                  </button>
                )}
              </div>
            </form>
          </>
        )}
        {!active && (
          <div className={`note ${item.status === "resolved" ? "note-ok" : ""}`}>
            <strong>{item.status === "resolved" ? "You got there yourself." : "Here's the idea. Try another question to practise."}</strong>
            <ul>{item.answer?.map((a) => <li key={a}>{a}</li>)}</ul>
          </div>
        )}
        <ErrorNote error={send.error ?? rate.error ?? load.error} />
        <button type="button" className="link small" onClick={() => go("#/tutor")}>New question</button>
      </Card>
      {item.result && (
        <Card title="Your first answer, before any help"><CalibrationNote result={item.result} /></Card>
      )}
      {item.consent_scope === "you" && !item.offline && <UserConsent onChange={refresh} />}
    </>
  );
}
