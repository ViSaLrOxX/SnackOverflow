import json
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
from whisperchain import analysis
from whisperchain.server import SAMPLE
kp = SAMPLE["key_points"]
kp = kp if isinstance(kp, str) else "\n".join(kp)
pts = analysis.parse_key_points(kp)
extra = ["A heat pump does not create heat, it moves it.", "A heat pump creates heat using electricity", "It is a heater", "", "Heat naturally flows hot to cold without help, not from cold to hot."]
cases = []
for t in SAMPLE["transcripts"] + extra:
    for p in pts:
        cases.append({"point": p, "text": t, "ref": SAMPLE["transcripts"][0], "judge": analysis.judge(p, t, SAMPLE["transcripts"][0])})
json.dump({"kp": kp, "points": pts, "cases": cases}, open("" + __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "parity.json") + "", "w"))
print(len(cases))

chains = [SAMPLE["transcripts"],
          ["A heat pump moves heat from a cold place to a warm place. It needs electricity.", "It moves heat using electricity.", "It is a heater.", "A heater makes heat."],
          [SAMPLE["transcripts"][0]] * 3]
out = [{"points": pts, "transcripts": c, "result": analysis.analyze_offline(pts, c)} for c in chains]
sixteenth = ["Pumps move heat.", ("zzzz zzzz creates heat " + "q" * 200)[:160]]
for lines, c in [("Pumps move heat | wrong: creates heat", sixteenth),
                 ("Pumps move heat", ["Pumps move heat.", "Pumps do not move heat. \U0001F600 Pumps do not move heat."])]:
    own = analysis.parse_key_points(lines)
    out.append({"points": own, "transcripts": c, "result": analysis.analyze_offline(own, c)})
json.dump({"points": pts, "chains": out}, open(__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "parity_chain.json"), "w"))

import whisperchain.arena as ar
cands = [v for k, v in vars(ar).items() if isinstance(v, (list, dict)) and k.isupper()]
pool = []
def walk(o):
    if isinstance(o, dict):
        if "kw" in o and "q" in o and "follow" in o:
            pool.append(o)
        else:
            for v in o.values():
                walk(v)
    elif isinstance(o, list):
        for v in o:
            walk(v)
walk(cands)
answers = ["", "um basically it moves heat", "A heat pump moves heat from cold to warm using electricity because the compressor does work, which means it is efficient and so on and so forth for many more words to pass forty tokens in total here okay yes.", "Last in first out, you push and pop in order. Hash key index bucket collision array.", "I do not know."]
answers.append("One two three four five six seven eight nine ten eleven twelve. " * 3 + "One two three four five six seven eight nine ten eleven twelve thirteen.")
answers.append("Heat moves.\x1cPumps work.\x85Heat moves.")
iv = []
for q in pool:
    for a in answers:
        iv.append({"q": {"q": q["q"], "kw": q["kw"], "follow": q["follow"]}, "text": a, "result": ar.interview_feedback(q, a, "technical")})
json.dump(iv, open(__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "parity_interview.json"), "w"))
print("interview cases", len(iv))

import copy
texts = [SAMPLE["transcripts"][0], SAMPLE["transcripts"][2], "nothing relevant here at all", ""]
words = "alpha bravo carbon delta ember falcon granite harbor".split()
eight = analysis.parse_key_points("\n".join(words))


def duel_case(points, text):
    judged = [dict(analysis.judge(p, text), id=p["id"], text=p["text"]) for p in points]
    score = round(sum({"survived": 1.0, "weakened": 0.5}.get(j["status"], 0.0) for j in judged) / len(judged), 2)
    return {"points": points, "text": text, "result": {"rows": judged, "score": score}}


duel = [duel_case(pts, t) for t in texts] + [duel_case(eight, " ".join(words[:n])) for n in (1, 3, 5)]
boss = []
for hp0 in (100, 90):
    d = {"points": pts, "cleared": [], "hp": hp0, "max_hp": hp0}
    for t in texts[:3] + [texts[0]]:
        per = d["max_hp"] / len(d["points"])
        hit, wrong, dmg, missing = [], [], 0, []
        before = copy.deepcopy(d)
        for p in d["points"]:
            if p["id"] in d["cleared"]:
                continue
            j = analysis.judge(p, t)
            if j["status"] == "survived":
                d["cleared"].append(p["id"])
                hit.append(p["text"])
                dmg += per
            else:
                if j["status"] == "distorted":
                    wrong.append(p["text"])
                missing.append(p)
        d["hp"] = max(0, round(d["hp"] - dmg)) if len(d["cleared"]) < len(d["points"]) else 0
        hint = "Still standing: " + missing[0]["text"].split(" ")[0] + " ... think about the key idea there." if missing else None
        boss.append({"before": before, "text": t, "after": {"cleared": d["cleared"], "hp": d["hp"]}, "hit": hit, "wrong": wrong, "hint": hint, "damage": round(dmg)})
json.dump({"duel": duel, "boss": boss}, open(__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "parity_arena.json"), "w"))

defect_cases = [
    ("A heat pump moves heat from a cold place to a warm place | wrong: creates heat, makes heat", "The pump does not create heat, it moves heat from the cold place to the warm place", "A heat pump moves heat from a cold place to a warm place"),
    ("A heat pump moves heat from a cold place to a warm place | wrong: creates heat, makes heat", "it does not really makes heat", ""),
    ("The pump moves heat", "Der Pumpe bewegt Wärme café", ""),
    ("the a an", "", ""),
    ("the a an", "anything at all", ""),
    ("The pump moves heat", "The pump never moves heat", ""),
    ("The pump moves heat", "It does not move heat but the pump moves heat", ""),
]
defect_cases += [(" ".join("alpha bravo carbon delta ember falcon granite harbor".split()), " ".join("alpha bravo carbon delta ember".split()[:n]), "") for n in (1, 5)]
defect_cases.append(("\U0001D41A\U0001D41Bs move", "\U0001D41A\U0001D41B moves", ""))
defect_cases += [
    ("Pumps move heat\x85now | wrong: makes heat\x1c", "Pumps\x85make heat. \ufeffPumps move heat\x1cnow.", ""),
    ("\ufb01re \U0001D41A\U0001D41Bs warm", "\ufb01re warm", ""),
]
creates = "A heat pump creates new heat | wrong: creates heat"
defect_cases += [(creates, said, "") for said in (
    "None of this means a heat pump creates new heat.",
    "This does not mean that a heat pump creates new heat.",
    "It is not true that a heat pump creates heat.",
    "It's false to say that a heat pump creates new heat.",
    "Nobody should believe that a heat pump creates new heat.",
    "That isn\u2019t the case that a heat pump creates new heat",
    "It is true that a heat pump creates new heat.",
    "It's not true that pumps stop, but a heat pump creates new heat.",
    "This does not mean it is loud. A heat pump creates new heat.",
    "None of this means much, a heat pump creates new heat.",
    "Caf\u00e9 owners: none of that proves heat_but pumps create heat; ThIs DoEsNt MeAn a heat pump creates new heat",
    "None of this means \U0001D41A\U0001D41B heat pump creates new heat BUT a heat pump creates heat",
)]
dj = []
for kp, text, ref in defect_cases:
    pt = analysis.parse_key_points(kp)[0]
    dj.append({"line": kp, "point": pt, "text": text, "reference": ref, "result": analysis.judge(pt, text, ref)})
json.dump(dj, open(__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "parity_defects.json"), "w"))
