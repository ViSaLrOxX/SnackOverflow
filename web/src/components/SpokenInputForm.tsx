import { useEffect, useState, type FormEvent } from "react";
import type { SpokenInput } from "../types";

export function SpokenInputForm({
  submitLabel, placeholder, busy, minChars = 3, onSubmit, fill,
}: {
  submitLabel: string;
  placeholder: string;
  busy?: boolean;
  minChars?: number;
  fill?: { text: string } | null;
  onSubmit: (input: SpokenInput) => Promise<unknown> | void;
}) {
  const [text, setText] = useState("");

  useEffect(() => {
    if (fill) setText(fill.text);
  }, [fill]);

  const canSubmit = !busy && text.trim().length >= minChars;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    const result = await onSubmit({ text, consent: false });
    if (result !== undefined) setText("");
  };

  return (
    <form className="spoken" onSubmit={submit}>
      <textarea dir="auto" value={text} onChange={(e) => setText(e.target.value)} rows={5} placeholder={placeholder} />
      <div>
        <button className="btn primary" disabled={!canSubmit}>{busy ? "Sending…" : submitLabel}</button>
      </div>
    </form>
  );
}
