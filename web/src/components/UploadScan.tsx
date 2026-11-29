import { useState } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import type { ScanResult } from "../types";
import { ErrorNote, Spinner, useAction } from "./ui";

function headline(r: ScanResult): string {
  if (r.flagged) return `${r.filename} was flagged and not loaded.`;
  if (r.status === "partial") return `${r.filename}: only partly checked.`;
  if (r.status === "unchecked") return `${r.filename}: images not checked.`;
  return r.text ? `${r.filename}: nothing flagged, text loaded.` : `${r.filename}: nothing flagged, but it has no text to load.`;
}

export function UploadScan({ onText, limit = 30000, offline = false }: { onText: (text: string) => void; limit?: number; offline?: boolean }) {
  const { user } = useIdentity();
  const [web, setWeb] = useState(false);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [loaded, setLoaded] = useState<ScanResult | null>(null);
  const { busy, error, run } = useAction();

  const skipped = (result?.stages ?? []).flatMap((s) => [s.note, s.nsfw_note]).filter(Boolean);

  const choose = (file: File | undefined) => {
    if (!file) return;
    setResult(null);
    void run(async () => {
      const r = await api.scanUpload(user!.id, file, web, offline);
      setResult(r);
      if (r.status === "passed" && r.text) load(r);
    });
  };

  const load = (r: ScanResult) => {
    onText(r.text!.slice(0, limit));
    setLoaded(r);
  };

  return (
    <details className="upload">
      <summary>Load from a file (slides, Word, PDF, text or image)</summary>
      {offline ? (
        <p className="muted small">Offline room: the file is checked on this server only, with no web search.</p>
      ) : (
        <label className="check">
          <input type="checkbox" checked={web} onChange={(e) => setWeb(e.target.checked)} />
          Also search the web for the source (sends a few short phrases from the file to a search site)
        </label>
      )}
      <input type="file" aria-label="File to check" disabled={busy}
        accept=".pptx,.docx,.pdf,.txt,.md,.png,.jpg,.jpeg,.gif,.webp,.bmp"
        onChange={(e) => {
          choose(e.target.files?.[0]);
          e.target.value = "";
        }} />
      {busy && <Spinner label="Checking the file" />}
      <ErrorNote error={error} />
      {result && (
        <div className={`note ${result.flagged ? "note-error" : result.status === "passed" ? "note-ok" : ""}`}>
          <strong>{headline(result)}</strong>
          {[...result.flags, ...result.notices].length > 0 &&
            <ul>{[...result.flags, ...result.notices].map((f, i) => <li key={i}>{f.detail}</li>)}</ul>}
          <p className="small">{result.message}</p>
          {result.status !== "passed" && !result.flagged && !!result.text && loaded !== result && (
            <button type="button" className="btn ghost" onClick={() => load(result)}>
              Load the text anyway
            </button>
          )}
          {loaded === result && (result.truncated || result.text!.length > limit) &&
            <p className="small">Only the first {limit.toLocaleString("en-GB")} characters were loaded.</p>}
          {loaded !== null && loaded !== result &&
            <p className="small">The text from {loaded.filename} is still in the box.</p>}
          {skipped.length > 0 && <p className="small muted">{skipped.join(" ")}</p>}
        </div>
      )}
    </details>
  );
}
