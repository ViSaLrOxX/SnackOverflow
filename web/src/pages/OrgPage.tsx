import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { Card, ErrorNote, Spinner, useAction } from "../components/ui";
import type { Organisation, OrgInsights } from "../types";

type Change = (action: () => Promise<Organisation>) => Promise<unknown>;
type Org = NonNullable<Organisation["org"]>;

export function OrgPage() {
  const { user } = useIdentity();
  const me = user!;
  const [data, setData] = useState<Organisation | null>(null);
  const { busy, error, run } = useAction();

  const refresh = useCallback(() => {
    void run(async () => setData(await api.organisation(me.id)));
  }, [me.id, run]);
  useEffect(refresh, [refresh]);

  const change: Change = (action) => run(async () => setData(await action()));

  return (
    <div className="stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">For institutions</p>
          <h1>{data?.org?.name ?? "Organisation"}</h1>
          <p className="lede">Lecturers share modules and see totals across them. No student names, answers or per-student results appear here.</p>
        </div>
        <button className="btn ghost" disabled={busy} onClick={refresh}>Refresh</button>
      </header>
      <ErrorNote error={error} />
      {!data ? (!error && <Spinner />) : !data.org ? <Start data={data} busy={busy} change={change} /> : (
        <>
          <Totals orgId={data.org.id} version={data} />
          <Shared data={data} org={data.org} busy={busy} change={change} />
          <Plan data={data} org={data.org} />
          <Members org={data.org} busy={busy} change={change} />
        </>
      )}
    </div>
  );
}

function Start({ data, busy, change }: { data: Organisation; busy: boolean; change: Change }) {
  const { user } = useIdentity();
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const submit = (action: () => Promise<Organisation>) => (e: FormEvent) => {
    e.preventDefault();
    void change(action);
  };
  return (
    <>
      <Card title="Start an organisation">
        <form className="form" onSubmit={submit(() => api.createOrganisation(user!.id, name))}>
          <label>Name<input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} placeholder="School of Engineering" /></label>
          <button className="btn primary" disabled={busy || !name.trim()}>Create</button>
        </form>
        <p className="muted small">You become its admin. The free plan has {data.free_seats} lecturer seats; the institution plan has {data.paid_seats}.</p>
      </Card>
      <Card title="Join your colleagues">
        <form className="form" onSubmit={submit(() => api.joinOrganisation(user!.id, code))}>
          <label>Invite code from an admin<input value={code} onChange={(e) => setCode(e.target.value)} maxLength={20} /></label>
          <button className="btn" disabled={busy || code.trim().length < 4}>Join</button>
        </form>
      </Card>
    </>
  );
}

function Totals({ orgId, version }: { orgId: string; version: Organisation }) {
  const { user } = useIdentity();
  const [data, setData] = useState<OrgInsights | null>(null);
  const { error, run } = useAction();
  useEffect(() => {
    void run(async () => setData(await api.orgInsights(orgId, user!.id)));
  }, [orgId, version, user, run]);
  const percent = (value: number | null) => (value === null ? "–" : `${value}%`);

  return (
    <Card title="Across shared modules">
      {!data ? (error ? <ErrorNote error={error} /> : <Spinner />) : data.modules.length === 0 ? (
        <p className="muted">No modules are shared yet. Share one of yours below.</p>
      ) : (
        <>
          {data.totals ? (
            <dl className="tiles">
              <div><dt>Students</dt><dd>{data.totals.students}</dd><dd className="tile-note">in {data.totals.modules} module(s)</dd></div>
              <div><dt>Misconceptions</dt><dd>{data.totals.misconceptions}</dd><dd className="tile-note">counted per module</dd></div>
              <div><dt>Repair rate</dt><dd>{percent(data.totals.repair_rate)}</dd><dd className="tile-note">across finished chains</dd></div>
            </dl>
          ) : <p>Totals appear once a shared module has results from at least {data.min_students} students.</p>}
          <div className="dna dna-scroll">
            <table>
              <thead>
                <tr><th scope="col">Module</th><th scope="col">Students</th><th scope="col">Misconceptions</th><th scope="col">Repair rate</th><th scope="col">Most misunderstood</th><th scope="col">Sure but wrong</th></tr>
              </thead>
              <tbody>
                {data.modules.map((m) => (
                  <tr key={m.id}>
                    <th scope="row">{m.module}<span className="muted small excerpt">{m.lecturer}</span></th>
                    <td>{m.enough ? m.students : `Under ${data.min_students}`}</td>
                    <td>{m.misconceptions ?? "–"}</td>
                    <td>{percent(m.repair_rate)}</td>
                    <td>{m.concepts[0] ? <>{m.concepts[0].concept} <strong>{m.concepts[0].misunderstood}%</strong></> : "–"}</td>
                    <td>{m.confidently_wrong ? <>{m.confidently_wrong.topic} <strong>{m.confidently_wrong.percent}%</strong></> : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted small">Modules under {data.min_students} students show no figures and are left out of the totals. A student in two modules counts once.</p>
        </>
      )}
    </Card>
  );
}

function Shared({ data, org, busy, change }: { data: Organisation; org: Org; busy: boolean; change: Change }) {
  const { user } = useIdentity();
  return (
    <Card title="Your modules">
      {data.modules.length === 0 ? (
        <p className="muted">Get a module code on the <a href="#/class">Class page</a> first, then share that module here.</p>
      ) : data.modules.map((m) => (
        <label key={m.id} className="check">
          <input type="checkbox" checked={m.shared} disabled={busy}
            onChange={(e) => change(() => api.shareWithOrg(org.id, m.id, user!.id, e.target.checked))} />
          Share {m.name} totals with {org.name}
        </label>
      ))}
    </Card>
  );
}

function Plan({ data, org }: { data: Organisation; org: Org }) {
  const { user } = useIdentity();
  const { busy, error, run } = useAction();
  const open = (action: () => Promise<{ url: string }>) => run(async () => window.location.assign((await action()).url));
  const paid = org.plan === "institution";
  return (
    <Card title="Plan" aside={<span className="tag">{paid ? "Institution" : "Free"}</span>}>
      <p>{org.members.length} of {org.seats} lecturer seats used.</p>
      {!paid && <p className="muted">The institution plan raises this to {data.paid_seats} seats.</p>}
      {!paid && org.subscription_status && !org.can_upgrade && org.role === "admin" && (
        <p className="note">The subscription is {org.subscription_status.replace(/_/g, " ")}, so the free seat limit applies to new members.</p>
      )}
      {!data.billing_available ? <p className="muted small">Billing isn't set up on this server.</p>
        : org.role !== "admin" ? <p className="muted small">An admin manages billing.</p> : (
          <div className="row wrap">
            {org.can_upgrade && <button className="btn primary" disabled={busy} onClick={() => open(() => api.checkout(org.id, user!.id))}>Upgrade with Stripe</button>}
            {org.can_manage_billing && <button className="btn" disabled={busy} onClick={() => open(() => api.billingPortal(org.id, user!.id))}>Manage billing</button>}
          </div>
        )}
      <ErrorNote error={error} />
    </Card>
  );
}

function Members({ org, busy, change }: { org: Org; busy: boolean; change: Change }) {
  const { user } = useIdentity();
  const admin = org.role === "admin";
  return (
    <Card title="Lecturers">
      {org.invite_code && (
        <p className="row wrap">
          <span>Invite code <code className="join-code">{org.invite_code}</code></span>
          <button className="btn ghost" disabled={busy} onClick={() => change(() => api.newInviteCode(org.id, user!.id))}>New code</button>
        </p>
      )}
      <ul className="module-rooms">
        {org.members.map((m) => (
          <li key={m.id}>
            <span><strong>{m.name}</strong>{m.you && " (you)"} <span className="tag">{m.role}</span></span>
            <span className="row wrap">
              {admin && !m.you && (
                <button className="btn ghost" disabled={busy}
                  onClick={() => change(() => api.setOrgRole(org.id, m.id, user!.id, m.role === "admin" ? "lecturer" : "admin"))}>
                  {m.role === "admin" ? "Make lecturer" : "Make admin"}
                </button>
              )}
              {(admin || m.you) && (
                <button className="btn ghost" disabled={busy} aria-label={m.you ? "Leave organisation" : `Remove ${m.name}`}
                  onClick={() => window.confirm(m.you ? `Leave ${org.name}? Your shared modules leave with you.` : `Remove ${m.name}?`)
                    && change(() => api.removeOrgMember(org.id, m.id, user!.id))}>{m.you ? "Leave" : "Remove"}</button>
              )}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
