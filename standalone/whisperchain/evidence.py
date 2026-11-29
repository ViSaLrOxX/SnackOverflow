import re

from .textutil import stems


def sentence_list(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def closest_sentence(text, point_text):
    want = set(stems(point_text))
    best, best_score = None, 0
    for s in sentence_list(text):
        score = len(want & set(stems(s)))
        if score > best_score:
            best, best_score = s, score
    return best


def verified(quote, transcript):
    if not quote:
        return False
    def flat(s):
        return re.sub(r"\s+", " ", s.lower()).strip()
    return flat(quote) in flat(transcript)


def attach(analysis, transcripts):
    for p in analysis["points"]:
        rows = []
        for s, st in enumerate(p["steps"]):
            if st["status"] == "survived":
                continue
            quote = None
            if p.get("first_change") and p["first_change"]["step"] == s:
                quote = p["first_change"].get("quote")
            if not quote and st.get("wrong_found"):
                low = transcripts[s].lower()
                for w in st["wrong_found"]:
                    i = low.find(w.lower())
                    if i >= 0:
                        quote = transcripts[s][i:i + len(w)]
                        break
            if not quote:
                quote = closest_sentence(transcripts[s], p["text"])
            rows.append({"step": s, "status": st["status"], "quote": quote, "verified": verified(quote, transcripts[s]) if quote else None,
                         "missing": list(st.get("missing", [])), "wrong_found": list(st.get("wrong_found", []))})
        p["evidence"] = rows
        fc = p.get("first_change")
        if fc:
            fc["verified"] = verified(fc.get("quote"), transcripts[fc["step"]])
    unverified = sum(1 for p in analysis["points"] for e in p["evidence"] if e["verified"] is False)
    analysis["evidence_unverified"] = unverified
    return analysis
