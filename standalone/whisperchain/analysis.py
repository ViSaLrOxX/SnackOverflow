import json
import re
from .textutil import tokens, stem, stems, surface_map, NEG, STOP

RANK = {"survived": 0, "weakened": 1, "lost": 2, "distorted": 3}


def parse_key_points(text):
    points = []
    for i, line in enumerate([x.strip() for x in text.splitlines() if x.strip()], 1):
        wrong = []
        body = line
        if "|" in line:
            body, _, rest = line.partition("|")
            rest = rest.strip()
            if rest.lower().startswith("wrong:"):
                rest = rest[6:]
            wrong = [w.strip() for w in rest.split(",") if w.strip()]
        body = body.strip()
        points.append({"id": "p%d" % i, "text": body, "keywords": sorted(set(stems(body))), "wrong": wrong})
    return points


def wrong_present(text, phrase):
    denied = denied_positions(text)
    seq = [stem(w) for i, w in enumerate(tokens(text)) if w not in STOP and i not in denied]
    sub = stems(phrase)
    n = len(sub)
    if n == 0:
        return False
    for i in range(len(seq) - n + 1):
        if seq[i : i + n] == sub and not any(t in NEG for t in seq[max(0, i - 2) : i]):
            return True
    return False


# Phrases that deny the whole statement after them, however far away its words are. Matched against
# space-joined tokens, so apostrophes are already gone.
DENIAL = re.compile(
    r"\b(?:none of (?:this|that|it) (?:means|shows|proves|says|suggests)"
    r"|(?:this|that|it) (?:does not|doesnt) (?:mean|show|prove|say|suggest)"
    r"|(?:(?:it|this|that) (?:is|was) (?:not|never)|(?:its|thats) (?:not|never)|(?:it|this|that) isnt) (?:true|the case|correct) that"
    r"|(?:it is|its|this is|that is|thats) (?:false|untrue|wrong|a myth) (?:that|to say that|to think that)"
    r"|(?:nobody|no one) (?:should )?(?:believes?|thinks?|says?) that)\b")


def denied_positions(text):
    """Positions in tokens(text) of the words a denying phrase covers: from the phrase to the end of its clause."""
    covered: set[int] = set()
    start = 0
    for clause in re.split(r"(?<=[.!?;:,])|(?=\bbut\b)", text, flags=re.IGNORECASE):
        toks = tokens(clause)
        joined = " ".join(toks)
        found = DENIAL.search(joined)
        if found:
            covered.update(range(start + len(joined[:found.end()].split()), start + len(toks)))
        start += len(toks)
    return covered


def negated_keywords(text, keywords):
    toks = tokens(text)
    denied = denied_positions(text)
    flagged = []
    plain = set()
    for i, w in enumerate(toks):
        k = stem(w)
        if k in keywords:
            window = toks[max(0, i - 2) : i]
            if i in denied or any(t in NEG for t in window):
                flagged.append((w, k))
            else:
                plain.add(k)
    return [w for w, k in flagged if k not in plain]


def judge(point, text, reference=""):
    st = stems(text)
    stset = set(st)
    kws = point["keywords"]
    matched = [k for k in kws if k in stset]
    missing = [k for k in kws if k not in stset]
    cover = len(matched) / len(kws) if kws else (1.0 if st else 0.0)
    wrong_found = [ph for ph in point["wrong"] if wrong_present(text, ph)]
    key_neg = set(negated_keywords(point["text"], set(kws)))
    ref_neg = set(negated_keywords(reference, set(kws))) if reference else set()
    negated = [w for w in negated_keywords(text, set(kws)) if w not in key_neg and w not in ref_neg]
    if wrong_found or (negated and cover >= 0.34):
        status = "distorted"
    elif cover >= 0.7:
        status = "survived"
    elif cover >= 0.34:
        status = "weakened"
    else:
        status = "lost"
    shown = surface_map(point["text"])
    missing = [shown.get(k, k) for k in missing]
    return {"status": status, "coverage": round(cover, 2), "matched": matched, "missing": missing,
            "wrong_found": wrong_found, "negated": negated}


def word_delta(prev_text, cur_text, point):
    pm = surface_map(prev_text)
    cm = surface_map(cur_text)
    kws = set(point["keywords"])
    order = [st for st in stems(point["text"])]
    dropped = [pm[k] for k in order if k in pm and k not in cm and k in kws]
    seen = []
    for d in dropped:
        if d not in seen:
            seen.append(d)
    introduced = [cm[s] for s in cm if s not in pm and s not in kws]
    return seen[:2], introduced[:3]


def locate(text, needle):
    low = text.lower()
    n = needle.lower().strip()
    if n.startswith("not "):
        n = n[4:]
    idx = low.find(n) if n else -1
    if idx < 0:
        return None, None
    start = max(low.rfind(". ", 0, idx) + 2, 0) if low.rfind(". ", 0, idx) >= 0 else 0
    end = low.find(". ", idx)
    end = len(text) if end < 0 else end + 1
    return text[start:end].strip(), round(idx / max(len(text), 1), 3)


def split_sentences(text):
    out = []
    for chunk in text.replace("?", ".").replace("!", ".").split("."):
        chunk = chunk.strip()
        if len(chunk.split()) >= 3:
            out.append(chunk)
    return out or [text.strip()]


def cosine(a, b):
    num = sum(x * y for x, y in zip(a, b))
    da = sum(x * x for x in a) ** 0.5
    db = sum(y * y for y in b) ** 0.5
    return num / (da * db) if da and db else 0.0


def speaker(step):
    return "student %d" % step if step else "the lecturer"


def narration_line(step, change):
    d = " ".join(change["dropped"])
    i = change["to_phrase"] or " ".join(change["introduced"])
    if change["to"] == "distorted" and d and i:
        return "Here, between %s and student %d, '%s' became '%s'. Let's test the difference." % (speaker(step - 1), step, d, i)
    if change["to"] == "distorted" and i:
        return "Here, student %d turned the idea into '%s'. Let's test the difference." % (step, i)
    if d:
        return "Here, student %d lost '%s'. Let's find out why it went missing." % (step, d)
    return "Here, student %d changed the idea. Let's compare it with the lecturer's version." % step


def summarize(out_points, n):
    step_summary = []
    for s in range(n):
        ok = sum(1 for p in out_points if p["steps"][s]["status"] == "survived")
        step_summary.append({"step": s, "survived": ok, "total": len(out_points)})
    changes = [p["first_change"] for p in out_points if p["first_change"]]
    if changes:
        earliest = min(c["step"] for c in changes)
        text = "Meaning first changed at student %d. %d of %d key points changed somewhere along the chain." % (
            earliest, len(changes), len(out_points))
    else:
        text = "Every key point survived the chain."
    return step_summary, text


def analyze_offline(points, transcripts, paraphrase=None):
    n = len(transcripts)
    out_points = []
    lec = set(stems(transcripts[0]))
    for p in points:
        steps = []
        first = None
        heard = [k for k in p["keywords"] if k in lec]
        source_issue = bool(p["keywords"]) and len(heard) / len(p["keywords"]) < 0.5
        p = dict(p, keywords=heard or p["keywords"])
        for s in range(n):
            j = judge(p, transcripts[s], transcripts[0])
            j["step"] = s
            if s == 0:
                j["status"] = "survived"
                j["wrong_found"] = []
                j["negated"] = []
            if s >= 1 and paraphrase and j["status"] in ("weakened", "lost") and not j["negated"] and not j["wrong_found"] \
                    and paraphrase(p["id"], s):
                j["status"] = "survived"
                j["paraphrase"] = True
            steps.append(j)
            if s >= 1 and first is None and not source_issue and RANK[j["status"]] > 0:
                dropped, introduced = word_delta(transcripts[s - 1], transcripts[s], p)
                to_phrase = ""
                if j["wrong_found"]:
                    to_phrase = j["wrong_found"][0]
                elif j["negated"]:
                    to_phrase = "not " + j["negated"][0]
                if j["wrong_found"]:
                    dropped = dropped[:1]
                first = {"step": s, "from": steps[s - 1]["status"], "to": j["status"], "dropped": dropped,
                         "introduced": introduced, "to_phrase": to_phrase}
                first["narration"] = narration_line(s, first)
                first["quote"], first["at"] = locate(transcripts[s], to_phrase) if to_phrase else (None, None)
        out_points.append({"id": p["id"], "text": p["text"], "steps": steps, "first_change": first,
                           "source_issue": source_issue})
    step_summary, text = summarize(out_points, n)
    return {"engine": "offline", "points": out_points, "steps": step_summary, "summary": text}


GEMINI_PROMPT = """You compare a chain of spoken explanations against a lecturer's checked key points.
Step 0 is the lecturer. Steps 1 to %d are students, each hearing only the previous step.
For each key point give the status at every step: survived, weakened, lost or distorted.
distorted means the meaning became wrong, not just missing.
For the first step where the status is not survived, give the phrase before and after.
Return JSON only: {"points":[{"id":"p1","statuses":["survived"],"first_change_step":3,"from_phrase":"moves heat","to_phrase":"creates heat","explanation":"one sentence","test_question":"a question that exposes the difference","expected_answer":"short answer","quote":"the exact words from that step's transcript where it changed"}],"summary":"one or two sentences"}
Key points:
%s
Transcripts:
%s
"""


def build_gemini_prompt(points, transcripts):
    kp = "\n".join("%s: %s" % (p["id"], p["text"]) for p in points)
    tr = "\n".join("Step %d: %s" % (i, t) for i, t in enumerate(transcripts))
    return GEMINI_PROMPT % (len(transcripts) - 1, kp, tr)


def model_text(value):
    return value if isinstance(value, str) else ""


def from_gemini(points, transcripts, raw):
    """Turns a model's reply into an analysis. A reply of the wrong shape raises ValueError; a field that
    should be text and is not counts as empty."""
    data = raw if isinstance(raw, dict) else json.loads(raw)
    rows = data.get("points", []) if isinstance(data, dict) else None
    if not isinstance(rows, list) or not all(isinstance(p, dict) and isinstance(p.get("id"), str) for p in rows):
        raise ValueError("the model answer has the wrong shape")
    by_id = {p["id"]: p for p in rows}
    off = analyze_offline(points, transcripts)
    out_points = []
    for idx, p in enumerate(points):
        g = by_id.get(p["id"])
        if not g or not isinstance(g.get("statuses"), list) or len(g["statuses"]) != len(transcripts):
            raise ValueError("incomplete model answer")
        steps = []
        for s, status in enumerate(g["statuses"]):
            if not isinstance(status, str) or status not in RANK:
                raise ValueError("bad status")
            base = dict(off["points"][idx]["steps"][s])
            base["status"] = status
            steps.append(base)
        first = None
        fs = g.get("first_change_step")
        if isinstance(fs, int) and 1 <= fs < len(transcripts):
            first = {"step": fs, "from": steps[fs - 1]["status"], "to": steps[fs]["status"],
                     "dropped": [model_text(g.get("from_phrase"))] if model_text(g.get("from_phrase")) else [],
                     "introduced": [], "to_phrase": model_text(g.get("to_phrase")),
                     "explanation": model_text(g.get("explanation")),
                     "test_question": model_text(g.get("test_question")),
                     "expected_answer": model_text(g.get("expected_answer"))}
            q = model_text(g.get("quote")).strip()
            at = transcripts[fs].lower().find(q.lower()) if q else -1
            if at >= 0:
                first["quote"] = transcripts[fs][at:at + len(q)]
                first["at"] = round(at / len(transcripts[fs]), 3)
            else:
                first["quote"], first["at"] = locate(transcripts[fs], first["to_phrase"]) if first["to_phrase"] else (None, None)
            if first["dropped"] and first["to_phrase"]:
                first["narration"] = "Here, between %s and student %d, '%s' became '%s'. Let's test the difference." % (
                    speaker(fs - 1), fs, first["dropped"][0], first["to_phrase"])
            else:
                first["narration"] = narration_line(fs, first)
        elif any(RANK[x["status"]] > 0 for x in steps[1:]):
            first = off["points"][idx]["first_change"]
        out_points.append({"id": p["id"], "text": p["text"], "steps": steps, "first_change": first})
    step_summary, text = summarize(out_points, len(transcripts))
    return {"engine": "gemini", "points": out_points, "steps": step_summary, "summary": model_text(data.get("summary")) or text}


def offline_challenge_reply(analysis, point_id, message):
    pt = next((p for p in analysis["points"] if p["id"] == point_id), None) if analysis else None
    if not pt:
        return "There is no analysis for that key point yet. Run the analysis first."
    fc = pt["first_change"]
    if not fc:
        return "By the offline comparison this point survived all the way along. If you heard a change, say which words, and the group can mark it as disputed."
    st = pt["steps"][fc["step"]]
    parts = ["The offline comparison flags student %d for this point, marked %s." % (fc["step"], fc["to"])]
    if st["missing"]:
        parts.append("Key words not heard: %s." % ", ".join(st["missing"]))
    if st["wrong_found"]:
        parts.append("It matched the known mistake '%s'." % st["wrong_found"][0])
    parts.append("This is word matching, not understanding, so your reading may be right. It is recorded as disputed for the group to settle.")
    return " ".join(parts)


def label(step, students=4):
    return "Lecturer" if step == 0 else "Student %d" % step


def recompute_first(point):
    first = None
    for s in range(1, len(point["steps"])):
        st = point["steps"][s]["status"]
        if RANK[st] > 0:
            prev = point["steps"][s - 1]["status"]
            base = point.get("auto_first") if point.get("auto_first") and point["auto_first"]["step"] == s else None
            first = dict(base) if base else {"step": s, "dropped": [], "introduced": [], "to_phrase": ""}
            first.update({"step": s, "from": prev, "to": st})
            if not base or base.get("to") != st:
                first["narration"] = narration_line(s, first)
                first["test_question"] = ""
                first["expected_answer"] = ""
            break
    return first


def apply_verdicts(analysis, verdicts):
    if not analysis:
        return analysis
    for p in analysis["points"]:
        if "auto_first" not in p:
            p["auto_first"] = p["first_change"]
        for st in p["steps"]:
            if "auto_status" not in st:
                st["auto_status"] = st["status"]
            st["status"] = st["auto_status"]
            st["overridden"] = False
        for v in verdicts:
            if v["point_id"] == p["id"]:
                p["steps"][v["step"]]["status"] = v["status"]
                p["steps"][v["step"]]["overridden"] = True
        if p.get("source_issue"):
            p["first_change"] = None
        elif any(st["overridden"] for st in p["steps"]):
            p["first_change"] = recompute_first(p)
        else:
            p["first_change"] = p["auto_first"]
    n = len(analysis["points"][0]["steps"]) if analysis["points"] else 0
    analysis["steps"], analysis["summary"] = summarize(analysis["points"], n)
    return analysis


def session_brief(doc):
    a = doc.get("analysis")
    if not a:
        return "No trace yet."
    lines = ["Concept: %s" % doc["title"], "Engine: %s" % a["engine"], "", "Key points:"]
    if a.get("stale"):
        lines.insert(2, "A transcript or recording changed after this comparison, so it may be out of date.")
    for p in a["points"]:
        lines.append("%s: %s" % (p["id"], p["text"]))
        if p.get("source_issue"):
            lines.append("  The lecturer's recording did not get this across.")
        elif p["first_change"]:
            fc = p["first_change"]
            lines.append("  First changed at step %d (%s)." % (fc["step"], fc["to"]))
            if fc.get("dropped") or fc.get("to_phrase"):
                lines.append("  Moved from '%s' to '%s'." % (" ".join(fc.get("dropped", [])), fc.get("to_phrase") or " ".join(fc.get("introduced", []))))
            if fc.get("test_question"):
                lines.append("  Test question: %s Expected answer (hold back at first): %s" % (fc["test_question"], fc.get("expected_answer", "")))
        else:
            lines.append("  Survived the whole chain.")
        lines.append("  Path: " + ", ".join("%d=%s%s" % (i, st["status"], " (group verdict)" if st.get("overridden") else "") for i, st in enumerate(p["steps"])))
    lines.append("")
    lines.append("Transcripts:")
    for i, st in enumerate(doc["steps"]):
        lines.append("%s: %s" % (label(i), st["transcript"] or "(none)"))
    pend = [c for c in doc.get("challenges", []) if c.get("state") == "pending"]
    if pend:
        lines.append("")
        lines.append("%d challenge(s) are waiting for the group to confirm on screen." % len(pend))
    return "\n".join(lines)[:12000]


def offline_answer(analysis, point_id, question):
    pt = next((p for p in analysis["points"] if p["id"] == point_id), None) if analysis else None
    if not pt:
        return "Run the comparison first, then pick a finding to ask about."
    fc = pt["first_change"]
    if pt.get("source_issue"):
        return "The lecturer's own recording did not get this point across, so no student is marked for it."
    if not fc:
        return "This point survived the whole chain by the word comparison. Ask the group whether anyone heard it differently."
    st = pt["steps"][fc["step"]]
    parts = ["The first change is at %s, marked %s." % (label(fc["step"]), fc["to"])]
    if fc.get("quote"):
        parts.append("The words were: %s" % fc["quote"])
    if st["missing"]:
        parts.append("Key words not heard: %s." % ", ".join(st["missing"]))
    if st["wrong_found"]:
        parts.append("It matches the known mistake '%s'." % st["wrong_found"][0])
    parts.append("This is word matching, so listen to the recording before you trust it.")
    return " ".join(parts)
