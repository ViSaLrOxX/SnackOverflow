import { useEffect, useState, type FormEvent } from "react";
import { useRecorder } from "../hooks/useRecorder";
import type { SpokenInput } from "../types";

export function SpokenInputForm({
  submitLabel, placeholder, busy, maxSeconds = 45, minChars = 3, onSubmit, voiceAvailable = true, keepAudio = true, fill,
}: {
  submitLabel: string;
  placeholder: string;
  busy?: boolean;
  maxSeconds?: number;
  minChars?: number;
  voiceAvailable?: boolean;
  keepAudio?: boolean;
  fill?: { text: string } | null;
  consentNote?: string;
  onSubmit: (input: SpokenInput) => Promise<unknown> | void;
}) {
  const rec = useRecorder(maxSeconds);
  const [text, setText] = useState("");
  const [consent, setConsent] = useState(false);
  const [mode, setMode] = useState<"voice" | "text">(voiceAvailable && rec.state !== "unsupported" ? "voice" : "text");

  useEffect(() => {
    if (!fill) return;
    rec.reset();
    setText(fill.text);
    setMode("text");
  }, [fill, rec.reset]);

  const hasAudio = mode === "voice" && !!rec.blob;
  const hasText = text.trim().length >= minChars;
  const canSubmit = !busy && (mode === "voice" ? hasAudio && consent && (voiceAvailable || hasText) : hasText);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    const result = await onSubmit({
      audio: hasAudio ? rec.blob! : undefined,
      text: hasAudio && voiceAvailable ? "" : text,
      consent: hasAudio && consent,
    });
    if (result !== undefined) {
      setText("");
      rec.reset();
    }
  };

  return (
    <form className="spoken" onSubmit={submit}>
      <div className="seg" role="tablist" aria-label="Input mode">
        <button type="button" role="tab" aria-selected={mode === "voice"} className={mode === "voice" ? "on" : ""}
          onClick={() => setMode("voice")} disabled={rec.state === "unsupported"}>
          Record
        </button>
        <button type="button" role="tab" aria-selected={mode === "text"} className={mode === "text" ? "on" : ""}
          onClick={() => { rec.reset(); setMode("text"); }}>
          Type
        </button>
      </div>

      {mode === "voice" ? (
        <div className="recorder">
          {!voiceAvailable && (
            <p className="muted small">Automatic transcription is unavailable here. Record, then type what you said below.</p>
          )}
          {rec.state === "recording" ? (
            <button type="button" className="btn rec-btn live" onClick={rec.stop}>
              ■ Stop · {rec.seconds}s / {rec.maxSeconds}s
            </button>
          ) : rec.state === "done" ? (
            <div className="row wrap">
              {rec.url && <audio controls src={rec.url} className="audio" />}
              <button type="button" className="btn ghost" onClick={rec.reset}>Re-record</button>
            </div>
          ) : (
            <button type="button" className="btn rec-btn" onClick={rec.start}>● Start recording (max {rec.maxSeconds}s)</button>
          )}
          {rec.state === "denied" && <p className="note note-error">Microphone access was blocked. Allow it in your browser, or type instead.</p>}
          {!voiceAvailable && rec.blob && (
            <textarea dir="auto" value={text} onChange={(e) => setText(e.target.value)} rows={3} placeholder="What you said (fallback transcript)" />
          )}
          <label className="check">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            {keepAudio ? (voiceAvailable
              ? "I consent to this recording being stored and transcribed for this session. The room owner can delete it."
              : "I consent to saving this recording and its transcript for this session. The room owner can delete them.")
              : "I consent to transcribing this recording for my interview. Only the transcript is saved."}
          </label>
        </div>
      ) : (
        <textarea dir="auto" value={text} onChange={(e) => setText(e.target.value)} rows={4} placeholder={placeholder} />
      )}

      <button className="btn primary" disabled={!canSubmit}>{busy ? "Sending…" : submitLabel}</button>
    </form>
  );
}
