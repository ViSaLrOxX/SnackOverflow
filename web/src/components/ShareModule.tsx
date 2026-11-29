import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import type { Modules } from "../types";
import { Card, ErrorNote, Spinner, useAction } from "./ui";

function useModules() {
  const { user } = useIdentity();
  const me = user!;
  const [data, setData] = useState<Modules | null>(null);
  const { busy, error, run } = useAction();
  useEffect(() => {
    void run(async () => setData(await api.modules(me.id)));
  }, [me.id, run]);
  const change = useCallback((action: () => Promise<Modules>, after?: () => void) => run(async () => {
    setData(await action());
    after?.();
  }), [run]);
  return { me, data, busy, error, change };
}

export function ShareWithModule() {
  const { me, data, busy, error, change } = useModules();
  const [code, setCode] = useState("");
  const [agree, setAgree] = useState(false);
  const current = data?.joined.find((m) => m.current);

  const join = (e: FormEvent) => {
    e.preventDefault();
    void change(() => api.joinModule(me.id, code), () => {
      setCode("");
      setAgree(false);
    });
  };

  return (
    <Card title="Share with a module">
      {!data ? (!error && <Spinner />) : (
        <>
          {data.joined.length > 0 && (
            <fieldset className="shared">
              <legend>New results are added to</legend>
              {data.joined.map((m) => (
                <div key={m.id} className="row wrap between">
                  <label className="check">
                    <input type="radio" name="shared-module" checked={m.current} disabled={busy}
                      onChange={() => change(() => api.currentModule(me.id, m.id))} />
                    <span><strong>{m.name}</strong> <span className="muted small">{m.lecturer}</span></span>
                  </label>
                  <button type="button" className="btn ghost" disabled={busy} aria-label={`Leave ${m.name}`}
                    onClick={() => window.confirm(`Leave ${m.name}? Your results are removed from its totals.`)
                      && change(() => api.leaveModule(m.id, me.id))}>Leave</button>
                </div>
              ))}
              <label className="check">
                <input type="radio" name="shared-module" checked={!current} disabled={busy}
                  onChange={() => change(() => api.currentModule(me.id, null))} />
                Nowhere: keep new results to myself
              </label>
            </fieldset>
          )}
          <form className="form" onSubmit={join}>
            <label>Module code from your lecturer
              <input value={code} onChange={(e) => setCode(e.target.value)} maxLength={20} placeholder="8 letters and numbers" />
            </label>
            <label className="check">
              <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
              <span>From now on, add my quiz answers, practice, game and interview scores and my confidence ratings to this module's totals. The lecturer, and their organisation if they share the module, see totals only, once at least {data.min_students} students have results. My name and answers aren't shown. I can leave at any time and my results are removed from the totals.</span>
            </label>
            <button className="btn primary" disabled={busy || !agree || code.trim().length < 4}>Join module</button>
          </form>
        </>
      )}
      <ErrorNote error={error} />
    </Card>
  );
}

export function ModuleSharing({ names, onChanged }: { names: string[]; onChanged: () => void }) {
  const { me, data, busy, error, change } = useModules();
  const [name, setName] = useState("");

  const open = (e: FormEvent) => {
    e.preventDefault();
    void change(() => api.openModule(me.id, name), () => {
      setName("");
      onChanged();
    });
  };

  return (
    <Card title="Collect practice, game and interview results">
      <p className="muted">Give students a module code. Once they join and agree, their later results and confidence ratings count in that module's totals.</p>
      <form className="row wrap" onSubmit={open}>
        <datalist id="sharing-names">{names.map((m) => <option key={m} value={m} />)}</datalist>
        <input list="sharing-names" value={name} onChange={(e) => setName(e.target.value)} maxLength={80}
          placeholder="e.g. Thermodynamics" aria-label="Module to collect results for" />
        <button className="btn primary" disabled={busy || !name.trim()}>Get a module code</button>
      </form>
      {data && data.teaching.length > 0 && (
        <ul className="module-rooms">
          {data.teaching.map((m) => (
            <li key={m.id}>
              <span><strong>{m.name}</strong> <code className="join-code">{m.join_code}</code> <span className="muted small">{m.members} joined</span></span>
              <button type="button" className="btn ghost" disabled={busy} aria-label={`Stop collecting for ${m.name}`}
                onClick={() => window.confirm(`Stop collecting for ${m.name}? Shared practice results are removed from your totals.`)
                  && change(() => api.closeModule(m.id, me.id), onChanged)}>Stop collecting</button>
            </li>
          ))}
        </ul>
      )}
      <ErrorNote error={error} />
    </Card>
  );
}
