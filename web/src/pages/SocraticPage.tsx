import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { Card, ErrorNote, Spinner, useAction } from "../components/ui";
import { go } from "../hooks/useRoute";
import { useSpeech } from "../hooks/useSpeech";
import type { SocraticLesson, SocraticTalk } from "../types";

const storeKey = (userId: string) => `whisper:socratic:${userId}`;

function savedTalks(userId: string): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(storeKey(userId)) ?? "{}");
  } catch {
    return {};
  }
}

function saveTalk(userId: string, lesson: string, talkId: string | null) {
  try {
    const all = savedTalks(userId);
    if (talkId) all[lesson] = talkId;
    else delete all[lesson];
    localStorage.setItem(storeKey(userId), JSON.stringify(all));
  } catch {
  }
}

export function SocraticPage({ lesson }: { lesson?: string }) {
  const { user } = useIdentity();
  const me = user!;
  const [lessons, setLessons] = useState<SocraticLesson[]>([]);
  const [talk, setTalk] = useState<SocraticTalk | null>(null);
  const [text, setText] = useState("");
  const [voiceMode, setVoiceMode] = useState(false);
  const load = useAction();
  const begin = useAction();
  const send = useAction();
  const log = useRef<HTMLDivElement>(null);
  const talkRef = useRef<SocraticTalk | null>(null);
  talkRef.current = talk;
  const voiceRef = useRef(false);
  voiceRef.current = voiceMode;

  const submit = useCallback(async (message: string) => {
    const current = talkRef.current;
    if (!current || !message.trim() || current.status === "complete") return;
    const next = await send.run(() => api.replySocratic(current.id, me.id, message.trim()));
    if (!next) return;
    setText("");
    setTalk(next);
    return next;
  }, [me.id, send]);

  const speech = useSpeech(me.id, (heard) => {
    void handleHeard(heard);
  });

  const afterTutor = useCallback(async (t: SocraticTalk) => {
    if (!voiceRef.current) return;
    const last = t.messages.at(-1);
    if (!last || last.role !== "tutor") return;
    await speech.speak(last.text);
    if (voiceRef.current && t.status === "active" && speech.canListen) speech.listen();
  }, [speech]);

  const handleHeard = async (heard: string) => {
    setText(heard);
    const next = await submit(heard);
    if (next) void afterTutor(next);
  };

  useEffect(() => {
    void load.run(async () => setLessons((await api.socraticLessons()).lessons));
  }, []);

  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [talk?.messages.length]);

  const open = (id: string, fresh = true) => {
    speech.stopSpeaking();
    void begin.run(async () => {
      const savedId = fresh ? undefined : savedTalks(me.id)[id];
      const restored = savedId ? await api.getSocratic(savedId, me.id).catch(() => null) : null;
      if (restored && restored.status === "active") {
        setTalk(restored);
        go(`#/socratic/${id}`);
        return;
      }
      const t = await api.startSocratic(me.id, id);
      saveTalk(me.id, id, t.id);
      setTalk(t);
      go(`#/socratic/${id}`);
      if (voiceRef.current) void afterTutor(t);
    });
  };

  useEffect(() => {
    if (lesson && !talk) open(lesson, false);
  }, [lesson]);

  const typed = async (e: FormEvent) => {
    e.preventDefault();
    const next = await submit(text);
    if (next) void afterTutor(next);
  };

  const toggleVoice = () => {
    if (voiceMode) {
      setVoiceMode(false);
      voiceRef.current = false;
      speech.stopSpeaking();
      speech.stopListening();
      return;
    }
    setVoiceMode(true);
    voiceRef.current = true;
    const last = talk?.messages.at(-1);
    if (talk && last?.role === "tutor" && talk.status === "active") void speech.speak(last.text).then(() => {
      if (voiceRef.current && speech.canListen) speech.listen();
    });
  };

  if (!talk) {
    return (
      <div className="stack">
        <header className="page-head">
          <div>
            <p className="eyebrow">Socratic tutor</p>
            <h1>Work out the answer yourself</h1>
            <p className="lede">The tutor asks questions instead of handing over answers. It listens to your reasoning, challenges what does not hold up, and lets you find the idea.</p>
          </div>
        </header>
        <Card title="Pick a conversation">
          {load.busy || begin.busy ? <Spinner label="Opening" /> : (
            <div className="lesson-list">
              {lessons.map((l) => (
                <button key={l.id} className="lesson" onClick={() => open(l.id, false)}>
                  <strong>{l.title}</strong>
                  <span className="muted small">{l.topic}</span>
                </button>
              ))}
            </div>
          )}
          <ErrorNote error={load.error ?? begin.error} />
        </Card>
      </div>
    );
  }

  return (
    <div className="stack">
      <header className="row wrap between">
        <div>
          <p className="eyebrow">Socratic tutor · {talk.topic}</p>
          <h1>{talk.title}</h1>
        </div>
        <div className="row">
          <button className={`btn ${voiceMode ? "primary" : ""}`} onClick={toggleVoice} aria-pressed={voiceMode}>
            {voiceMode ? "Voice conversation on" : "Start voice conversation"}
          </button>
          <button className="btn ghost" onClick={() => { speech.stopSpeaking(); speech.stopListening(); setTalk(null); go("#/socratic"); }}>
            Other topics
          </button>
        </div>
      </header>

      <Card>
        {voiceMode && (
          <p className="muted small" role="status">
            {speech.speaking ? "Tutor is speaking" : speech.listening ? "Listening, go ahead and answer" : "Voice conversation is on"}
            {speech.engine === "browser" && " · using your browser voice because ElevenLabs is not configured"}
            {speech.engine === "elevenlabs" && " · voice by ElevenLabs"}
            {!speech.canListen && " · this browser cannot hear you, so type your answers"}
          </p>
        )}
        <div className="talk" ref={log} aria-live="polite">
          {talk.messages.map((m, i) => (
            <div key={i} className={`bubble ${m.role}`}>
              <span className="small muted">{m.role === "tutor" ? "Tutor" : "You"}</span>
              <p>{m.text}</p>
            </div>
          ))}
        </div>
        {talk.status === "complete" ? (
          <div className="row wrap">
            <button className="btn primary" onClick={() => open(talk.lesson, true)}>Go again</button>
            <a className="btn ghost" href="#/quiz">Check my confidence</a>
          </div>
        ) : (
          <form className="spoken" onSubmit={typed}>
            <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2}
              placeholder="Think it through and answer in your own words" aria-label="Your answer" />
            <div className="row wrap">
              <button className="btn primary" disabled={send.busy || !text.trim()}>{send.busy ? "Sending…" : "Answer"}</button>
              {speech.canListen && (
                <button type="button" className="btn" onClick={() => (speech.listening ? speech.stopListening() : speech.listen())}>
                  {speech.listening ? "Stop listening" : "Speak your answer"}
                </button>
              )}
            </div>
          </form>
        )}
        <ErrorNote error={send.error ?? begin.error} />
      </Card>
    </div>
  );
}
