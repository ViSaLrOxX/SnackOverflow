import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.services import heuristics
from app.wc import interview_rules
from app.wc.content import BANK, BOSS_ENTROPY, DETECTIVE
from app.wc.judge import parse_key_point
from app.wc.sample import SAMPLE

WORDS = """a the heat pump moves existing from cold outdoor air to warm indoor space using electricity work energy
creates produces generates converts releases absorbs transfers carries region not no never without doesn't isn't
cannot increases decreases rises falls conserved consumed some all always sometimes often may must because therefore
so um uh like basically actually current resistor voltage drops pressure compressor it's won't hotter colder
naïve café 3 100 positive negative attract repel exothermic endothermic""".split()


NEGATION_CASES = [
    "A heat pump does not create heat, it moves it.",
    "Heat pumps never make heat, they transfer it.",
    "Heat pumps don't generate heat; they carry it from outside to inside.",
    "Heat pumps move heat using external work, they do not create it from nothing.",
    "Heat pumps move heat instead of creating it.",
    "Heat pumps create heat.",
    "A heat pump makes heat.",
    "Heat pumps do not move heat, they create it.",
    "Heat pumps produce heat, not move it.",
]

EDGE_CASES = [
    ("A cell has two parts", "A cell has three parts.", ""),
    ("It has two or three parts", "It has three or four parts.", ""),
    ("Plants consume carbon dioxide", "Plants do not consume carbon dioxide.", ""),
    ("Current is conserved, not consumed", "Current is consumed.", ""),
    ("Current is conserved, not consumed", "Current is not consumed, none of it is conserved.", ""),
    ("Heat moves, it is not created", "Heat is created and moved.", ""),
    ("A vaccine does not cure the virus", "The vaccine cures the virus quickly.", ""),
    ("The load is not zero because current flows", "The load flows because current is zero.", ""),
    ("It is the", "It is not the one.", ""),
    ("Neither heat nor work is created", "Neither heat nor work is created here.", ""),
    ("Heat moves from cold to warm", "Neither heat nor work moves from cold to warm.", ""),
    ("Heat moves from cold to warm", "Heat does not move from cold to warm.", "Heat does not move on its own."),
    ("Heat moves from cold to warm", "Heat never moves. Heat moves from cold to warm.", ""),
    ("Heat moves from cold to warm", "It is not heat that moves from cold places to warm places.", ""),
    ("Prices rise when demand rises", "Prices fall when demand rises, and supply does not fall.", ""),
    ("Prices rise when demand rises", "", ""),
    ("hi", "hi", ""),
    ("x | wrong: the, ", "the the.", ""),
    ("Air carries heat | wrong: no heat", "There is no heat.", ""),
    ("The pump creates movement", "The pump does not create movement, it moves it.", ""),
    ("Heat is not created, the pump creates movement", "Heat is created.", ""),
    ("It increases", "It decreases.", ""),
    ("Heat moves\x85|\x1cwrong\x1c: makes heat\x1c", "Heat moves.\x1cPumps make heat.\x85\ufeff", ""),
    ("Heat moves", "\ufeffHeat moves \ufeff", ""),
]

EDGE_ANSWERS = [
    ("Explain heat", [], "", ""),
    ("Explain heat", ["heat"], "Why?", "Heat moves.\x1cPumps work.\x85Heat moves."),
    ("Explain heat", ["pump", "compressor"], "Why?", "Heat moves because of pressure."),
    ("Explain heat", ["heat"], "Why?", "Heat."),
    ("Explain heat", ["heat"], "Why?", " ".join(["um heat moves"] * 20)),
]


def sentence(rng, base):
    words = base.split() if base and rng.random() < 0.6 else []
    if words:
        for _ in range(rng.randint(0, 4)):
            i = rng.randrange(len(words) + 1)
            if rng.random() < 0.35 and words:
                words.pop(min(i, len(words) - 1))
            elif rng.random() < 0.5 and words:
                words[min(i, len(words) - 1)] = rng.choice(WORDS)
            else:
                words.insert(i, rng.choice(WORDS))
    else:
        words = [rng.choice(WORDS) for _ in range(rng.randint(1, 18))]
    text = " ".join(words)
    return text + rng.choice([".", "", "?", "!"])


def main():
    rng = random.Random(11)
    lines = list(SAMPLE["key_points"]) + BOSS_ENTROPY["points"].split("\n")
    for case in DETECTIVE:
        lines += case["points"].split("\n")
    lines += ["A heat pump moves heat | wrong: creates heat, makes heat", "Current is not used up | WRONG : consumes current",
              "Heat flows from hot to cold", "Air still carries heat when cold", "x | y"]
    texts = list(SAMPLE["transcripts"])
    judged = []
    for _ in range(700):
        line = rng.choice(lines)
        point, wrong = parse_key_point(line)
        reference = rng.choice(texts)
        text = " ".join(sentence(rng, rng.choice([point, reference, *(wrong or [""])])) for _ in range(rng.randint(1, 3)))
        status, evidence, note = heuristics.judge_key_point(point, text, wrong, reference)
        judged.append({"line": line, "point": point, "wrong": wrong, "text": text, "reference": reference,
                       "expected": {"status": status, "evidence": evidence, "note": note}})
    kp = "Heat pumps move heat rather than create it"
    for text in NEGATION_CASES:
        status, evidence, note = heuristics.judge_key_point(kp, text, [], "")
        judged.append({"line": kp, "point": kp, "wrong": [], "text": text, "reference": "",
                       "expected": {"status": status, "evidence": evidence, "note": note}})
    for line, text, reference in EDGE_CASES:
        point, wrong = parse_key_point(line)
        status, evidence, note = heuristics.judge_key_point(point, text, wrong, reference)
        judged.append({"line": line, "point": point, "wrong": wrong, "text": text, "reference": reference,
                       "expected": {"status": status, "evidence": evidence, "note": note}})
    questions = [q for items in BANK.values() for q in items]
    answers = []
    for _ in range(250):
        q = rng.choice(questions)
        text = " ".join(sentence(rng, rng.choice([q["q"], " ".join(q.get("keywords", []))])) for _ in range(rng.randint(1, 5)))
        keywords = list(q.get("keywords", []))
        follow = q.get("follow_up", "")
        answers.append({"question": q["q"], "keywords": keywords, "followUp": follow, "text": text,
                        "expected": interview_rules.score(q["q"], keywords, follow, text)})
    for question, keywords, follow, text in EDGE_ANSWERS:
        answers.append({"question": question, "keywords": keywords, "followUp": follow, "text": text,
                        "expected": interview_rules.score(question, keywords, follow, text)})
    weights = {"retained": 1.0, "partial": 0.5, "omitted": 0.0, "distorted": 0.0}
    duels = []
    for _ in range(150):
        chosen = rng.sample(lines, rng.randint(1, 5))
        text = " ".join(sentence(rng, parse_key_point(rng.choice(chosen))[0]) for _ in range(rng.randint(1, 4)))
        statuses = [heuristics.judge_key_point(p, text, w)[0] for p, w in map(parse_key_point, chosen)]
        score = round(sum(weights[s] for s in statuses) / len(statuses), 2)
        hit = [i for i, s in enumerate(statuses) if s == "retained"]
        duels.append({"lines": chosen, "text": text, "score": score, "statuses": statuses, "hit": hit,
                      "hp": round(100 * (len(chosen) - len(hit)) / len(chosen))})
    out = Path(__file__).with_name("parity.json")
    out.write_text(json.dumps({"judged": judged, "answers": answers, "duels": duels}, ensure_ascii=False))
    print(len(judged), "judgements,", len(answers), "answers,", len(duels), "duels ->", out.name)


if __name__ == "__main__":
    main()
