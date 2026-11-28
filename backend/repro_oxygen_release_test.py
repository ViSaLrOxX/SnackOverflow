import sys
sys.path.insert(0, ".")
from app.services.heuristics import judge_key_point

KP = "Oxygen is released as a by-product"
CASES = [
    ("Plants use sunlight and water to make sugar, and they give off oxygen.", "retained"),
    ("Plants use sunlight and water to make sugar. Oxygen is released as a by-product.", "retained"),
    ("Plants give off oxygen as a by-product.", "retained"),
]
bad = 0
for text, expected in CASES:
    status, _quote, note = judge_key_point(KP, text)
    flag = "OK  " if status == expected else "FAIL"
    bad += status != expected
    print(f"{flag} expected={expected} got={status} note={note!r}\n     text={text!r}")
print("failures:", bad)
sys.exit(1 if bad else 0)
