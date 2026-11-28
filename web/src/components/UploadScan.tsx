import { useState } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import type { ScanResult } from "../types";
import { ErrorNote, Spinner, useAction } from "./ui";

export function UploadScan({ onText }: { onText: (text: string) => void }) {
  const { user } = useIdentity();
  const [web, setWeb] = useState(false);
  const [result, setResult] = useState<ScanResult | null>(null);
  const { busy, error, run } = useAction();

  const skipped = (result?.stages ?? []).flatMap((s) => [s.note, s.nsfw_note]).filter(Boolean);

  const choose = (file: File | undefined) => {
    if (!file) return;
    setResult(null);
    void run(async () => {
      const r = await api.scanUpload(user!.id, file, web);
      setResult(r);
      if (r.text) onText(r.text);
    });
  };

  return (
    <details className="upload">
      <summary>Load from a file (slides, Word, PDF, text or image)</summary>
      <label className="check">
        <input type="checkbox" checked={web} onChange={(e) => setWeb(e.target.checked)} />
        Also search the web for the source (sends a few short phrases from the file to a search site)
      </label>
      <input type="file" aria-label="File to check" disabled={busy}
        accept=".pptx,.docx,.pdf,.txt,.md,.png,.jpg,.jpeg,.gif,.webp,.bmp"
        onChange={(e) => {
          choose(e.target.files?.[0]);
          e.target.value = "";
        }} />
      {busy && <Spinner label="Checking the file" />}
      <ErrorNote error={error} />
      {result && (
        <div className={`note ${result.flagged ? "note-error" : "note-ok"}`}>
          <strong>{result.flagged ? `${result.filename} was flagged and not loaded.` : `${result.filename}: no problems found.`}</strong>
          {result.flags.length > 0 && <ul>{result.flags.map((f, i) => <li key={i}>{f.detail}</li>)}</ul>}
          <p className="small">{result.message}</p>
          {skipped.length > 0 && <p className="small muted">{skipped.join(" ")}</p>}
        </div>
      )}
    </details>
  );
}
