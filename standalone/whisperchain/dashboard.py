from collections import Counter, defaultdict
from typing import Any


def build(docs):
    sessions = [d for d in docs if d.get("analysis")]
    points: defaultdict[str, dict[str, Any]] = defaultdict(lambda: {"text": "", "sessions": 0, "drifted": 0, "steps": Counter(), "kinds": Counter()})
    step_hits: Counter = Counter()
    for d in sessions:
        for p in d["analysis"]["points"]:
            row = points[p["text"]]
            row["text"] = p["text"]
            row["sessions"] += 1
            fc = p.get("first_change")
            if fc:
                row["drifted"] += 1
                row["steps"][fc["step"]] += 1
                row["kinds"][fc["to"]] += 1
                step_hits[fc["step"]] += 1
    rows = []
    for r in points.values():
        rows.append({"text": r["text"], "sessions": r["sessions"], "drifted": r["drifted"],
                     "rate": round(r["drifted"] / r["sessions"], 2),
                     "usual_step": r["steps"].most_common(1)[0][0] if r["steps"] else None,
                     "usual_kind": r["kinds"].most_common(1)[0][0] if r["kinds"] else None})
    rows.sort(key=lambda r: (-r["rate"], -r["sessions"], r["text"]))
    hardest = step_hits.most_common(1)[0][0] if step_hits else None
    return {"sessions": len(sessions), "points": rows,
            "steps": [{"step": s, "first_changes": n} for s, n in sorted(step_hits.items())],
            "hardest_step": hardest,
            "titles": [{"id": d["id"], "title": d["title"]} for d in sessions if not d.get("private")][:10]}
