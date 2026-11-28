import type { ConceptStatus, Dna } from "../types";

const LETTER: Record<ConceptStatus | "pending", string> = {
  retained: "R", partial: "P", omitted: "O", distorted: "D", pending: "·",
};

export function DnaGrid({ dna }: { dna: Dna }) {
  const hasRepair = dna.key_points.some((k) => k.repair_status);
  return (
    <div className="dna">
      <div className="dna-scroll">
        <table>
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
                  return (
                    <td key={c.turn_id}>
                      <span className={`pill s-${c.status}${first ? " first" : ""}`}
                        title={[
                          c.status,
                          c.overridden && `group verdict (automatic reading: ${c.auto_status})`,
                          c.note,
                          c.evidence && `“${c.evidence}”`,
                        ].filter(Boolean).join(" — ")}>
                        {LETTER[c.status]}
                      </span>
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
      <p className="legend small">
        <span className="pill s-retained">R</span> retained <span className="pill s-partial">P</span> partial{" "}
        <span className="pill s-omitted">O</span> omitted <span className="pill s-distorted">D</span> distorted{" "}
        <span className="pill s-distorted first">D</span> first change. Accurate paraphrases count as retained.
      </p>

      <h3>Where each idea first changed</h3>
      <ul className="changes">
        {dna.key_points.map((k) => (
          <li key={k.key_point_id} id={`kp-${k.key_point_id}`}>
            <strong>{k.text}</strong>
            {k.first_change ? (
              <div>
                Turn {k.first_change.turn_index + 1} ({k.first_change.is_ai ? "AI participant" : k.first_change.speaker}):{" "}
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
                    {k.first_change.verified ? "(quote found in the transcript)"
                      : "(not found word for word: check the recording)"}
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
    </div>
  );
}
