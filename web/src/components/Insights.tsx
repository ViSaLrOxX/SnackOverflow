import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { useHealth } from "../hooks/useHealth";
import type { Advice, Insights } from "../types";
import { Card, ErrorNote, Spinner, statusLabel, useAction } from "./ui";
import { UserConsent } from "./UserConsent";

export function LecturerInsights() {
  const { user } = useIdentity();
  const me = user!;
  const health = useHealth();
  const [module, setModule] = useState("");
  const [example, setExample] = useState(false);
  const [data, setData] = useState<Insights | null>(null);
  const [advice, setAdvice] = useState<Advice | null>(null);
  const load = useAction();
  const ask = useAction();
  const { run } = load;

  const refresh = useCallback(() => run(async () => {
    setData(await (example ? api.insightsExample() : api.insights(me.id, module)));
  }), [example, module, me.id, run]);

  useEffect(() => {
    setData(null);
    setAdvice(null);
    void refresh();
  }, [refresh]);

  const canAsk = !!health?.ai_providers.length && !health.offline_only;
  const shown = advice ?? data?.recommendation ?? null;

  return (
    <>
      <Card title="Lecturer intelligence"
        aside={<button type="button" className="btn ghost" aria-pressed={example} onClick={() => setExample(!example)}>
          {example ? "Back to my classes" : "Show example class"}
        </button>}>
        <p className="muted">What your class misunderstands, added up across your finished chains. Totals only: no names, quotes or per-student results.</p>
        {example && <p className="note" role="status">Example data: a made-up Thermodynamics class, not real students.</p>}
        {!example && data && data.modules.length > 0 && (
          <label>Module
            <select value={module} onChange={(e) => setModule(e.target.value)}>
              <option value="">All my rooms</option>
              {data.modules.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </label>
        )}
        <ErrorNote error={load.error} />
        {!data ? (!load.error && <Spinner />) : !data.enough ? (
          <p>
            {data.students === 0 ? "No student results yet." : `${data.students} student(s) so far.`} Results appear once at least {data.min_students} students have taken part in finished chains. AI participants and your own turns aren't counted.
            {data.running > 0 && ` ${data.running} chain(s) still running will count when they finish.`}
          </p>
        ) : (
          <>
            <h3 className="insight-title">{data.module ?? "All my rooms"}</h3>
            <Tiles data={data} />
            {data.running > 0 && <p className="muted small">{data.running} chain(s) still running aren't counted yet.</p>}
          </>
        )}
      </Card>

      {data?.enough && (
        <>
          <Card title="Most misunderstood concepts">
            <Concepts data={data} />
          </Card>

          {shown && (
            <Card title="Teaching recommendation"
              aside={<span className="tag">{shown.by === "rules" ? "Built-in rules" : `AI: ${shown.by}`}</span>}>
              <p className="advice">{shown.text}</p>
              {shown.why && <p className="muted">{shown.why}</p>}
              {advice?.note && <p className="muted small">{advice.note}</p>}
              {canAsk ? (
                <button type="button" className="btn primary" disabled={ask.busy}
                  onClick={() => ask.run(async () => setAdvice(await api.insightsAdvice(me.id, module, example)))}>
                  {ask.busy ? "Asking…" : "Ask AI for a recommendation"}
                </button>
              ) : <p className="muted small">Add an AI provider key to get a recommendation written by a model.</p>}
              <ErrorNote error={ask.error} />
            </Card>
          )}
          {canAsk && <UserConsent />}

          {data.recurring.length > 0 && (
            <Card title="Recurring misconceptions">
              <ul className="recurring">
                {data.recurring.map((r) => (
                  <li key={`${r.concept}|${r.claim}`}>
                    <div><strong>{r.claim}</strong><span className="muted small">{r.concept}</span></div>
                    <span>{r.students} students</span>
                  </li>
                ))}
              </ul>
              <p className="muted small">Listed once {data.min_students} or more students share it. Add <code>| wrong: …</code> to a key point to name a mistake.</p>
            </Card>
          )}

          {data.materials.length > 0 && (
            <Card title="Teaching materials to check">
              <div className="dna dna-scroll">
                <table>
                  <thead>
                    <tr><th scope="col">Explanation</th><th scope="col">Chains</th><th scope="col">Students counted</th><th scope="col">Lost at first listen</th><th scope="col">Lost overall</th></tr>
                  </thead>
                  <tbody>
                    {data.materials.map((m) => (
                      <tr key={`${m.title}|${m.excerpt}`}>
                        <th scope="row">{m.title}<span className="muted small excerpt">{m.excerpt}</span></th>
                        <td>{m.rooms}</td>
                        <td>{m.students}</td>
                        <td>{m.first_listen === null ? "–" : `${m.first_listen}%`}</td>
                        <td>{m.changed}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="muted small">Lost means changed, left out or only partly explained. A high figure at first listen, straight after your explanation, suggests the explanation itself needs work.</p>
            </Card>
          )}
        </>
      )}

      {!example && data && data.room_list.length > 0 && <Modules data={data} onSaved={refresh} />}
    </>
  );
}

function Tiles({ data }: { data: Insights }) {
  const repair = data.repair!;
  return (
    <dl className="tiles">
      <div><dt>Students</dt><dd>{data.students}</dd><dd className="tile-note">in {data.rooms} finished chain(s)</dd></div>
      <div><dt>Misconceptions</dt><dd>{data.misconceptions}</dd><dd className="tile-note">different ways ideas were changed</dd></div>
      <div>
        <dt>Repair rate</dt>
        <dd>{repair.rate === null ? "–" : `${repair.rate}%`}</dd>
        <dd className="tile-note">
          {repair.rate === null ? "no repairs to measure yet" : `${repair.repaired} of ${repair.broken} lost ideas recovered`}
          {repair.unrepaired_rooms > 0 && `; ${repair.unrepaired_rooms} chain(s) haven't tried`}
        </dd>
      </div>
    </dl>
  );
}

function Concepts({ data }: { data: Insights }) {
  return (
    <>
      {data.concepts.length === 0 && <p className="muted">No concept has reached {data.min_students} students yet.</p>}
      <ol className="concept-bars">
        {data.concepts.map((c) => (
          <li key={c.concept} title={`${c.concept}: ${c.misunderstood}% of ${c.students} students changed the meaning`}>
            <div className="concept-head"><strong>{c.concept}</strong><span>{c.misunderstood}%</span></div>
            <div className="concept-track" aria-hidden><span style={{ width: `${c.misunderstood}%` }} /></div>
            <p className="muted small">
              {c.students} students
              {c.incomplete > 0 && ` · ${c.incomplete}% left it out or only part-explained it`}
              {c.common_mistake && ` · common mix-up: “${c.common_mistake}”`}
            </p>
          </li>
        ))}
      </ol>
      <p className="muted small">
        Share of students who heard the idea correctly and then changed its meaning.
        {data.hidden_concepts > 0 && ` ${data.hidden_concepts} concept(s) with fewer than ${data.min_students} students are hidden.`}
      </p>
    </>
  );
}

function Modules({ data, onSaved }: { data: Insights; onSaved: () => void }) {
  return (
    <Card title="Group rooms into modules">
      <details>
        <summary>Set the module for your latest rooms</summary>
        <datalist id="module-names">{data.modules.map((m) => <option key={m} value={m} />)}</datalist>
        <ul className="module-rooms">
          {data.room_list.map((r) => <ModuleRow key={`${r.code}|${r.module}`} room={r} onSaved={onSaved} />)}
        </ul>
      </details>
    </Card>
  );
}

function ModuleRow({ room, onSaved }: { room: Insights["room_list"][number]; onSaved: () => void }) {
  const { user } = useIdentity();
  const [value, setValue] = useState(room.module ?? "");
  const { busy, error, run } = useAction();
  const save = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      await api.setCourse(room.code, user!.id, value);
      onSaved();
    });
  };
  return (
    <li>
      <span><a href={`#/s/${room.code}`}><strong>{room.code}</strong> {room.topic}</a> <span className="muted small">{statusLabel[room.status]}</span></span>
      <form onSubmit={save}>
        <input list="module-names" value={value} maxLength={80} placeholder="e.g. Thermodynamics"
          aria-label={`Module for room ${room.code}`} onChange={(e) => setValue(e.target.value)} />
        <button className="btn ghost" disabled={busy || value.trim() === (room.module ?? "")}>Save</button>
      </form>
      <ErrorNote error={error} />
    </li>
  );
}
