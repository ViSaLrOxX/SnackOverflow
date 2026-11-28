import { lazy, Suspense, useState } from "react";
import { api } from "../api";
import type { TutorPack } from "../types";
import { AgentChat } from "./AgentChat";
import { ErrorNote, Spinner, useAction } from "./ui";

const VoiceTutorPanel = lazy(() => import("./VoiceTutor"));

export function TutorPanel({ code, turnId, userId, topic, offline = false }: {
  code: string; turnId: string; userId: string; topic: string; offline?: boolean;
}) {
  const [pack, setPack] = useState<TutorPack | null>(null);
  const [tab, setTab] = useState<"notes" | "chat" | "voice">("notes");
  const { busy, error, run } = useAction();

  const open = () => run(async () => setPack(await api.tutor(code, turnId, userId)));

  if (!pack) {
    return (
      <div className="tutor">
        <button className="btn" onClick={open} disabled={busy}>{busy ? <Spinner label="Preparing" /> : "Open the tutor for my turn"}</button>
        <ErrorNote error={error} />
      </div>
    );
  }

  return (
    <div className="tutor">
      <div className="seg">
        <button className={tab === "notes" ? "on" : ""} onClick={() => setTab("notes")}>Notes</button>
        {!offline && <button className={tab === "chat" ? "on" : ""} onClick={() => setTab("chat")}>Chat</button>}
        {pack.voice_agent_available && (
          <button className={tab === "voice" ? "on" : ""} onClick={() => setTab("voice")}>Voice</button>
        )}
      </div>
      {tab === "notes" && (
        <div className="tutor-notes">
          <h3>{pack.notes.headline}</h3>
          <p>{pack.notes.explanation}</p>
          <h4>Remember</h4>
          <ul>{pack.notes.key_points.map((k) => <li key={k}>{k}</li>)}</ul>
          <p className="check-q"><strong>Check yourself:</strong> {pack.notes.check_question}</p>
          {pack.videos.length > 0 && (
            <>
              <h4>Watch</h4>
              <ul>
                {pack.videos.map((v) => (
                  <li key={v.url}>
                    <a href={v.url} target="_blank" rel="noreferrer">{v.title}</a>
                    {v.channel && <span className="muted small"> · {v.channel}</span>}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
      {tab === "chat" && (
        <AgentChat agent="tutor" scope={`${code}:${turnId}`} compact
          context={`[App context] Session code ${code}, my turn id ${turnId}, topic "${topic}". Help me with what changed in this turn.`} />
      )}
      {tab === "voice" && (
        <Suspense fallback={<Spinner label="Loading voice" />}>
          <VoiceTutorPanel variables={pack.agent_variables} />
        </Suspense>
      )}
    </div>
  );
}
