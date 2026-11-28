import { ConversationProvider, useConversation } from "@elevenlabs/react";
import { api } from "../api";
import { ErrorNote, useAction } from "./ui";

interface Props {
  code: string;
  userId: string;
  variables: Record<string, string>;
}

export default function VoiceTutorPanel(props: Props) {
  return (
    <ConversationProvider>
      <VoiceTutor {...props} />
    </ConversationProvider>
  );
}

function VoiceTutor({ code, userId, variables }: Props) {
  const convo = useConversation();
  const { busy, error, run } = useAction();
  const live = convo.status === "connected" || convo.status === "connecting";

  const start = () => run(async () => {
    await navigator.mediaDevices.getUserMedia({ audio: true });
    const { signed_url } = await api.tutorSignedUrl(code, userId);
    convo.startSession({ signedUrl: signed_url, dynamicVariables: variables });
  });

  return (
    <div className="voice-tutor">
      <p className="muted small">A spoken conversation with the ElevenLabs tutor. It hears your microphone only while connected.</p>
      {live ? (
        <>
          <div className={`orb ${convo.isSpeaking ? "speaking" : "listening"}`} aria-hidden />
          <p>{convo.status === "connecting" ? "Connecting…" : convo.isSpeaking ? "Tutor is speaking" : "Listening…"}</p>
          <button className="btn danger" onClick={() => convo.endSession()}>End conversation</button>
        </>
      ) : (
        <button className="btn primary" onClick={start} disabled={busy}>Start voice tutor</button>
      )}
      <ErrorNote error={error ?? (convo.status === "error" ? convo.message ?? "Voice connection failed" : null)} />
    </div>
  );
}
