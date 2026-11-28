import { ConversationProvider, useConversation } from "@elevenlabs/react";
import { useEffect, useRef, useState } from "react";
import { api, fetchMediaBlobUrl } from "../api";
import { useIdentity } from "../auth";
import type { ChainSession, ConceptStatus, Dna, FacilitatorTrace } from "../types";
import { Card, ErrorNote, useAction } from "./ui";

const STATUSES: ConceptStatus[] = ["retained", "partial", "omitted", "distorted"];

interface Props {
  session: ChainSession;
  dna: Dna;
  onDna: (d: Dna) => void;
  onChange: () => void;
}

interface Proposal {
  id: number;
  turnId: string;
  turn: number;
  keyPointId: string;
  text: string;
  status: ConceptStatus;
  reason: string;
}

export default function FacilitatorCard(props: Props) {
  return (
    <ConversationProvider>
      <Facilitator {...props} />
    </ConversationProvider>
  );
}

function Facilitator({ session, dna, onDna, onChange }: Props) {
  const me = useIdentity().user!;
  const convo = useConversation();
  const { busy, error, run } = useAction();
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const latest = useRef({ session, dna });
  latest.current = { session, dna };
  const player = useRef<HTMLAudioElement | null>(null);
  const proposed = useRef(0);
  const live = convo.status === "connected" || convo.status === "connecting";

  useEffect(() => () => {
    player.current?.pause();
  }, []);

  const play = async (step: number) => {
    const s = latest.current.session;
    const turn = step > 0 ? s.turns[step - 1] : null;
    if (!Number.isInteger(step) || step < 0 || (step > 0 && !turn)) return "There is no recording with that number.";
    const src = turn ? turn.audio_url : s.reference_audio_url;
    const text = turn ? turn.transcript : s.reference_text;
    player.current?.pause();
    if (!src) return `That version has no audio. The words were: ${text ?? "not available"}`;
    const url = await fetchMediaBlobUrl(src);
    const audio = new Audio(url);
    player.current = audio;
    try {
      await audio.play();
      await new Promise<void>((done) => {
        audio.onended = audio.onpause = audio.onerror = () => done();
      });
      return "Played.";
    } finally {
      URL.revokeObjectURL(url);
    }
  };

  const tools = (trace: FacilitatorTrace) => {
    const keyPoint = (id: unknown) => trace.points.find((p) => p.point_id === String(id));
    const guard = (fn: (p: Record<string, unknown>) => Promise<string>) => (p: Record<string, unknown>) =>
      fn(p).catch((e: Error) => `That did not work: ${e.message}`);
    return {
      get_chain_report: guard(async () => (await api.brief(session.code, me.id)).brief),
      play_recording: guard((p) => play(Number(p.step))),
      show_change: guard(async (p) => {
        const point = keyPoint(p.point_id);
        const row = point && document.getElementById(`kp-${point.key_point_id}`);
        if (!row) return "There is no such key point.";
        row.scrollIntoView({ behavior: "smooth", block: "center" });
        row.classList.add("flash");
        window.setTimeout(() => row.classList.remove("flash"), 4000);
        return "Highlighted on screen.";
      }),
      propose_challenge: guard(async (p) => {
        const point = keyPoint(p.point_id);
        const turn = latest.current.session.turns[Number(p.step) - 1];
        const status = String(p.status) as ConceptStatus;
        const reason = String(p.reason ?? "").trim().slice(0, 300);
        if (!point || !turn || !STATUSES.includes(status) || !reason) return "Give a key point, a turn, a status and a reason.";
        const id = ++proposed.current;
        setProposals((list) => [...list, {
          id, turnId: turn.id, turn: turn.index + 1, keyPointId: point.key_point_id, text: point.text, status, reason,
        }]);
        return "Noted as pending. The group has to confirm it on screen.";
      }),
      submit_repair: guard(async (p) => {
        const result = await api.repair(session.code, me.id, "group_repair",
          { text: String(p.explanation ?? ""), consent: false });
        onChange();
        return `Score ${Math.round(result.score * 100)} percent. ${result.summary ?? ""} ` +
          result.results.map((r) => `${r.status}: ${r.note ?? ""}`).join("; ");
      }),
    };
  };

  const start = () => run(async () => {
    await navigator.mediaDevices.getUserMedia({ audio: true });
    const trace = await api.facilitator(session.code, me.id);
    convo.startSession({
      signedUrl: trace.signed_url,
      dynamicVariables: { session_brief: trace.brief },
      clientTools: tools(trace),
    });
  });

  const settle = (p: Proposal, accept: boolean) => run(async () => {
    if (accept) {
      onDna(await api.verdict(session.code, {
        user_id: me.id, turn_id: p.turnId, key_point_id: p.keyPointId, status: p.status, reason: p.reason,
      }));
    }
    setProposals((list) => list.filter((x) => x.id !== p.id));
  });

  return (
    <Card title="Live facilitator">
      <p className="muted small">
        A spoken facilitator from ElevenLabs. While it is on, the trace, the transcripts and the group's voices go to ElevenLabs.
      </p>
      {live ? (
        <>
          <div className={`orb ${convo.isSpeaking ? "speaking" : "listening"}`} aria-hidden />
          <p>{convo.status === "connecting" ? "Connecting…" : convo.isSpeaking ? "The facilitator is speaking" : "Listening…"}</p>
          <button className="btn danger" onClick={() => convo.endSession()}>End conversation</button>
        </>
      ) : (
        <button className="btn primary" onClick={start} disabled={busy}>Start the facilitator</button>
      )}
      {proposals.map((p) => (
        <div key={p.id} className="note">
          <strong>Pending challenge:</strong> turn {p.turn}, “{p.text}” should read <em>{p.status}</em>. Reason: {p.reason}
          <div className="row">
            <button className="btn" disabled={busy} onClick={() => settle(p, true)}>Confirm</button>
            <button className="btn ghost" disabled={busy} onClick={() => settle(p, false)}>Dismiss</button>
          </div>
        </div>
      ))}
      <ErrorNote error={error ?? (convo.status === "error" ? convo.message ?? "Voice connection failed" : null)} />
    </Card>
  );
}
