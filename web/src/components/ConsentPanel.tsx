import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { Card, ErrorNote, useAction } from "./ui";
import type { ConsentState, DataLogEntry } from "../types";

const PROVIDERS = ["gemini", "openai", "anthropic", "openrouter", "groq", "mistral", "cloudflare", "cohere", "elevenlabs", "youtube"];

export function ConsentPanel({ code }: { code: string }) {
  const { user } = useIdentity();
  const me = user!;
  const [consent, setConsent] = useState<ConsentState | null>(null);
  const [log, setLog] = useState<DataLogEntry[] | null>(null);
  const [names, setNames] = useState(me.name);
  const [chosen, setChosen] = useState<string[]>([]);
  const { busy, error, run } = useAction();

  const refresh = useCallback(async () => {
    setConsent(await api.sessionConsent(code, me.id));
    setLog(await api.dataLog(code, me.id));
  }, [code, me.id]);

  useEffect(() => {
    void run(refresh);
  }, [run, refresh]);

  const toggle = (p: string) => setChosen((c) => (c.includes(p) ? c.filter((x) => x !== p) : [...c, p]));

  const save = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      await api.giveSessionConsent(code, me.id, names.split(",").map((n) => n.trim()).filter(Boolean), chosen);
      await refresh();
    });
  };

  const withdraw = () => run(async () => {
    await api.withdrawSessionConsent(code, me.id);
    await refresh();
  });

  return (
    <Card title="Cloud use and data log" aside={<span className="muted small">Owner only</span>}>
      {consent?.given ? (
        <div className="stack">
          <p>Consent recorded for {consent.names.join(", ")}. Cloud providers allowed: {consent.providers.join(", ")}.</p>
          <button className="btn ghost" onClick={withdraw} disabled={busy}>Withdraw consent</button>
        </div>
      ) : (
        <form className="form" onSubmit={save}>
          <p className="muted">When the server requires consent, nothing in this room leaves the server until the people taking part agree to named providers.</p>
          <label>Who agrees (comma separated)<input value={names} onChange={(e) => setNames(e.target.value)} /></label>
          <div className="row wrap">
            {PROVIDERS.map((p) => (
              <label key={p} className="check">
                <input type="checkbox" checked={chosen.includes(p)} onChange={() => toggle(p)} />
                {p}
              </label>
            ))}
          </div>
          <button className="btn primary" disabled={busy || chosen.length === 0}>Record consent</button>
        </form>
      )}
      <h3>What has left the server</h3>
      {!log || log.length === 0 ? <p className="muted">Nothing yet.</p> : (
        <>
          <table className="table">
            <thead><tr><th>When</th><th>Provider</th><th>Purpose</th><th>Bytes</th></tr></thead>
            <tbody>
              {log.map((r, i) => (
                <tr key={i}><td>{new Date(r.at).toLocaleString()}</td><td>{r.service}</td><td>{r.purpose}</td><td>{r.bytes}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="muted small">{log.reduce((n, r) => n + r.bytes, 0)} bytes in total. Only sizes and purposes are logged, never the content.</p>
        </>
      )}
      <ErrorNote error={error} />
    </Card>
  );
}
