import sys

sys.path.insert(0, ".")
from app.services.heuristics import judge_key_point as judge

POINT = "Heat pumps move heat rather than create it"
CASES = [
    ("A heat pump does not create heat, it moves it.", "retained"),
    ("Heat pumps never make heat, they transfer it.", "retained"),
    ("Heat pumps don't generate heat; they carry it from outside to inside.", "retained"),
    ("A heat pump doesn't produce heat, it shifts existing heat.", "retained"),
    ("Heat pumps move heat using external work, they do not create it from nothing.", "retained"),
    ("Heat pumps move heat from cold to warm; they never create heat.", "retained"),
    ("Heat pumps move heat instead of creating it.", "retained"),
    ("Heat pumps move heat rather than make it.", "retained"),
    ("Heat pumps create heat.", "distorted"),
    ("A heat pump makes heat.", "distorted"),
    ("Heat pumps generate heat from electricity.", "distorted"),
    ("Heat pumps do not move heat, they create it.", "distorted"),
    ("Heat pumps produce heat, not move it.", "distorted"),
    ("Heat pumps do not create heat.", "retained"),
]
SIBLINGS = [
    ("Energy is conserved and not created", "Energy is created from nothing.", "distorted"),
    ("Energy is conserved and not created", "Energy is never created or destroyed.", "retained"),
    ("Oxygen is released as a by-product", "Plants do not release oxygen.", "distorted"),
    ("Oxygen is released as a by-product", "Plants give off oxygen.", "retained"),
    ("Heat flows from hot to cold", "Heat does not flow from hot to cold.", "distorted"),
    ("Heat flows from hot to cold", "Heat flows from hot to cold.", "retained"),
]
bad = 0
for text, expected in CASES:
    got = judge(POINT, text)[0]
    bad += got != expected
    print("OK  " if got == expected else "FAIL", expected, got, text)
for point, text, expected in SIBLINGS:
    got = judge(point, text)[0]
    bad += got != expected
    print("OK  " if got == expected else "FAIL", expected, got, text)
print("failures:", bad)
sys.exit(1 if bad else 0)
