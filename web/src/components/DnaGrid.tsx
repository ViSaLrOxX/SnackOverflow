import { useState } from "react";
import type { ConceptStatus, Dna, DnaCell, Turn } from "../types";

const LETTER: Record<ConceptStatus | "pending", string> = {
  retained: "R", partial: "P", omitted: "O", distorted: "D", pending: "·",
};

const VERDICT: Record<ConceptStatus | "pending", string> = {
  retained: "Retained",
  partial: "Partly retained",
  omitted: "Omitted",
  distorted: "Distorted",
  pending: "Not yet read",
};

type Row = Dna["key_points"][number];
type Pick = { kp: string; turn: string };

const cellTitle = (c: DnaCell) => [
  c.status,
  c.overridden && `group verdict (automatic reading: ${c.auto_status})`,
  c.note,
  c.evidence && `“${c.evidence}”`,
].filter(Boolean).join(" — ");

function firstPick(dna: Dna): Pick | null {
  const changed = dna.key_points.find((k) => k.first_change);
  if (changed?.first_change) return { kp: changed.key_point_id, turn: changed.first_change.turn_id };
  const k = dna.key_points.find((r) => r.cells.length);
  return k ? { kp: k.key_point_id, turn: k.cells[0].turn_id } : null;
}

/**
 * The Knowledge DNA: key points down the side, turns across the top.
 * Selecting a cell opens the evidence for it: the original point, what was said,
 * and the reading. A fine outline marks where each idea first changed.
 */
export function DnaGrid({ dna, turns }: { dna: Dna; turns?: Turn[] }) {
  const hasRepair = dna.key_points.some((k) => k.repair_status);
  const [pick, setPick] = useState<Pick | null>(() => firstPick(dna));
  const [mobileTurn, setMobileTurn] = useState<string | null>(null);

  const row = dna.key_points.find((k) => k.key_point_id === pick?.kp);
  const cell = row?.cells.find((c) => c.turn_id === pick?.turn);
  const turnMeta = dna.turns.find((t) => t.id === pick?.turn);
  const shownTurn = mobileTurn ?? pick?.turn ?? dna.turns[0]?.id;

  const choose = (kp: string, turn: string) => setPick({ kp, turn });

  return (
    <div className="dna">
      <div className="dna-layout">
        <div className="stack">
          <div className="dna-scroll dna-matrix">
            <table>
              <caption className="sr-only">Knowledge DNA: how each key point came through each turn</caption>
              <thead>
                <tr>
                  <th scope="col">Key point</th>
                  {dna.turns.map((t) => (
                    <th scope="col" key={t.id} title={t.speaker}>
                      {t.index + 1}
                      <span className="dna-who">{t.is_ai ? "AI" : t.speaker.split(" ")[0]}</span>
                    </th>
                  ))}
                  {hasRepair && <th scope="col">Repair</th>}
                </tr>
              </thead>
              <tbody>
                {dna.key_points.map((k) => (
                  <tr key={k.key_point_id}>
                    <th scope="row">{k.text}</th>
                    {k.cells.map((c) => {
                      const first = k.first_change?.turn_id === c.turn_id;
                      const on = pick?.kp === k.key_point_id && pick.turn === c.turn_id;
                      return (
                        <td key={c.turn_id}>
                          <button type="button" className={`pill s-${c.status}${first ? " first" : ""}`}
                            title={cellTitle(c)} aria-pressed={on}
                            aria-label={`${k.text}, turn ${c.turn_index + 1}: ${VERDICT[c.status]}${first ? ", first change" : ""}`}
                            onClick={() => choose(k.key_point_id, c.turn_id)}>
                            {LETTER[c.status]}
                          </button>
                          {c.overridden && <sup title="Changed by a group verdict">*</sup>}
                        </td>
                      );
                    })}
                    {hasRepair && (
                      <td>{k.repair_status && <span className={`pill s-${k.repair_status}`}>{LETTER[k.repair_status]}</span>}</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <MobileTurn dna={dna} turnId={shownTurn} pick={pick}
            onTurn={setMobileTurn} onPick={(kp) => shownTurn && choose(kp, shownTurn)} />

          <p className="legend">
            <span><span className="pill s-retained" aria-hidden>R</span> retained</span>
            <span><span className="pill s-partial" aria-hidden>P</span> partial</span>
            <span><span className="pill s-omitted" aria-hidden>O</span> omitted</span>
            <span><span className="pill s-distorted" aria-hidden>D</span> distorted</span>
            <span><span className="pill s-distorted first" aria-hidden>D</span> first change</span>
            <span>Accurate paraphrases count as retained.</span>
          </p>
        </div>

        {row && cell && turnMeta && (
          <Evidence row={row} cell={cell} turn={turnMeta} detail={turns?.find((t) => t.id === cell.turn_id)} />
        )}
      </div>

      <section>
        <h3>Where each idea first changed</h3>
        <ul className="changes">
          {dna.key_points.map((k) => (
            <li key={k.key_point_id} id={`kp-${k.key_point_id}`}>
              <strong>{k.text}</strong>
              {k.first_change ? (
                <div>
                  <span className="mono">
                    Turn {k.first_change.turn_index + 1} ({k.first_change.is_ai ? "AI participant" : k.first_change.speaker}):
                  </span>{" "}
                  <span className={`tag s-${k.first_change.status}`}>{k.first_change.status}</span>
                  {(k.first_change.before || k.first_change.after) && (
                    <div className="before-after">
                      <span>“{k.first_change.before ?? "…"}”</span> → <span>“{k.first_change.after ?? "(left out)"}”</span>
                    </div>
                  )}
                  {k.first_change.note && <div className="muted small">{k.first_change.note}</div>}
                  {k.first_change.quote && (
                    <div className="muted small">
                      Evidence: “{k.first_change.quote}”{" "}
                      {k.first_change.verified ? "(quote found in the turn)"
                        : "(not found word for word: check the turn)"}
                    </div>
                  )}
                  {k.first_change.uncertain && (
                    <div className="muted small">Translated turn: the difference may come from the translation.</div>
                  )}
                </div>
              ) : (
                <div className="muted">Reached the end intact.</div>
              )}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

/** Phones get one turn at a time instead of a shrunken matrix. */
function MobileTurn({ dna, turnId, pick, onTurn, onPick }: {
  dna: Dna; turnId: string | undefined; pick: Pick | null;
  onTurn: (id: string) => void; onPick: (kp: string) => void;
}) {
  if (!turnId) return null;
  return (
    <div className="dna-mobile">
      <div className="dna-turn-pick" role="group" aria-label="Choose a turn">
        {dna.turns.map((t) => (
          <button key={t.id} type="button" aria-pressed={t.id === turnId} onClick={() => onTurn(t.id)}>
            {t.index + 1}{t.is_ai ? " AI" : ""}
          </button>
        ))}
      </div>
      <ul className="dna-mobile-list">
        {dna.key_points.map((k) => {
          const c = k.cells.find((x) => x.turn_id === turnId);
          if (!c) return null;
          const first = k.first_change?.turn_id === turnId;
          return (
            <li key={k.key_point_id}>
              <button type="button" aria-pressed={pick?.kp === k.key_point_id && pick.turn === turnId}
                onClick={() => onPick(k.key_point_id)}>
                <span className={`pill s-${c.status}${first ? " first" : ""}`} aria-hidden>{LETTER[c.status]}</span>
                <span>
                  <span className="kp">{k.text}</span>
                  <span className="muted small"> · {VERDICT[c.status].toLowerCase()}{first ? ", first change" : ""}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function Evidence({ row, cell, turn, detail }: {
  row: Row; cell: DnaCell; turn: Dna["turns"][number]; detail?: Turn;
}) {
  const first = row.first_change?.turn_id === cell.turn_id ? row.first_change : null;
  return (
    <aside className={`evidence s-${cell.status}`} aria-live="polite" aria-label="Evidence for the selected cell">
      <div>
        <p className="evidence-label">Turn {turn.index + 1} · {turn.is_ai ? "AI participant" : turn.speaker}</p>
        <div className="verdict">
          <span className={`tag s-${cell.status}`}>{VERDICT[cell.status]}</span>
          {first && <span className="mono muted">first change for this point</span>}
        </div>
      </div>

      <div className="evidence-row">
        <span className="evidence-label">Original key point</span>
        <p className="claim">{row.text}</p>
      </div>

      <div className="evidence-row">
        <span className="evidence-label">What was said</span>
        {cell.evidence ? (
          <blockquote className="quote" dir="auto">“{cell.evidence}”</blockquote>
        ) : (
          <p className="muted small">
            {cell.status === "omitted" ? "Nothing in this turn covers the point." : "No excerpt was quoted for this reading."}
          </p>
        )}
        {cell.evidence && cell.verified === false && (
          <p className="muted small">Not found word for word in the turn: check what was written.</p>
        )}
      </div>

      {cell.note && (
        <div className="evidence-row">
          <span className="evidence-label">Reading</span>
          <p>{cell.note}</p>
        </div>
      )}

      {cell.overridden && (
        <p className="small">
          Group verdict in place. The automatic reading was <em>{cell.auto_status}</em>
          {cell.verdict_reason ? `; the group's reason: ${cell.verdict_reason}` : "."}
        </p>
      )}

      {first?.uncertain && <p className="muted small">Translated turn: the difference may come from the translation.</p>}

    </aside>
  );
}
