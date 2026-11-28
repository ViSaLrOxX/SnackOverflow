import { ConversationProvider, useConversation } from "@elevenlabs/react";
import { useRef, useState } from "react";
import { api } from "../api";
import type { Practice } from "../types";
import { ErrorNote, useAction } from "./ui";

interface Props {
  practice: Practice;
  userId: string;
  onUpdate: (p: Practice) => void;
  onEnd: () => void;
}

export default function SocraticVoiceCard(props: Props) {
  return (
    <ConversationProvider>
      <SocraticVoice {...props} />
    </ConversationProvider>
  );
}

function SocraticVoice({ practice, userId, onUpdate, onEnd }: Props) {
  const convo = useConversation();
  const { busy, error, run } = useAction();
  const [caption, setCaption] = useState("");
  const latest = useRef(practice);
  latest.current = practice;
  const live = convo.status === "connected" || convo.status === "connecting";

  const update = (next: Practice) => {
    latest.current = next;
    onUpdate(next);
  };

  const tools = {
    check_answer: async (params: Record<string, unknown>) => {
      const said = String(params.answer ?? "").trim();
      if (!said) return "No answer was heard. Ask them to say it again.";
      try {
        const next = await api.replyPractice(latest.current.id, userId, said.slice(0, 4000), "voice");
        update(next);
        if (next.status === "resolved") {
          return `resolved: yes. They have now expressed every idea: ${next.answer?.join("; ")}. Congratulate them.`;
        }
        return `resolved: no. ideas reached: ${next.reached.length} of ${next.ideas}. next_question: ${next.history.at(-1)?.text}`;
      } catch (e) {
        return `That did not work: ${(e as Error).message}`;
      }
    },
    reveal_answer: async () => {
      try {
        const next = await api.revealPractice(latest.current.id, userId);
        update(next);
        return next.history.at(-1)?.text ?? "Shown on screen.";
      } catch (e) {
        return `Not yet: ${(e as Error).message}. Encourage one more try.`;
      }
    },
  };

  const start = () => run(async () => {
    await navigator.mediaDevices.getUserMedia({ audio: true });
    const { signed_url, variables } = await api.practiceVoice(practice.id, userId);
    setCaption("");
    convo.startSession({
      signedUrl: signed_url,
      dynamicVariables: variables,
      clientTools: tools,
      onMessage: ({ message, role }) => role === "agent" && setCaption(message),
      onDisconnect: onEnd,
    });
  });

  return (
    <div className="voice-tutor">
      {live ? (
        <>
          <div className={`orb ${convo.isSpeaking ? "speaking" : "listening"}`} aria-hidden />
          <p>{convo.status === "connecting" ? "Connecting…" : convo.isSpeaking ? "Tutor is speaking" : "Listening…"}</p>
          <button type="button" className="btn danger" onClick={() => convo.endSession()}>End conversation</button>
        </>
      ) : practice.status === "active" && (
        <>
          <button type="button" className="btn primary" onClick={start} disabled={busy}>Talk it through (voice)</button>
          <p className="muted small">A spoken conversation through ElevenLabs. It hears your microphone only while connected, and judges what you say, not how you sound.</p>
        </>
      )}
      {live && caption && <p className="voice-caption small" aria-live="polite">Tutor: {caption}</p>}
      <ErrorNote error={error ?? (convo.status === "error" ? convo.message ?? "Voice connection failed" : null)} />
    </div>
  );
}
