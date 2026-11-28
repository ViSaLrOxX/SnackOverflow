import sys

sys.path.insert(0, ".")
from app.services.heuristics import judge_key_point as judge

CASES = [
    ("Heat pumps move heat rather than create it", "Heat pumps never move heat.", "distorted"),
    ("Water evaporates from oceans and condenses into clouds", "Clouds do not form from evaporated water.", "distorted"),
    ("Gravity pulls objects toward the centre of the Earth", "Gravity does not pull objects toward the centre of the Earth.", "distorted"),
    ("Vaccines train the immune system to recognise a pathogen", "Vaccines do not train the immune system.", "distorted"),
    ("Plants release oxygen during photosynthesis", "Plants release carbon dioxide during photosynthesis.", "distorted"),
    ("Vaccines train the immune system to recognise a pathogen", "Vaccines train the immune system to ignore a pathogen.", "distorted"),
    ("Gravity pulls objects toward the centre of the Earth", "Gravity pushes objects away from the Earth.", "distorted"),
    ("DNA is made of four bases", "DNA is made of two bases.", "distorted"),
    ("DNA is made of four bases", "DNA has four bases.", "retained"),
    ("Electricity flows through a closed circuit", "Electricity flows only through an open circuit.", "distorted"),
    ("Electricity flows through a closed circuit", "Current flows around a closed circuit.", "retained"),
    ("A heat pump moves heat", "It does not create heat, it moves heat.", "retained"),
    ("Heat pumps move heat rather than create it", "A heat pump does not create heat, it moves it.", "retained"),
    ("Heat pumps move heat rather than create it", "Heat pumps do not create heat.", "retained"),
    ("Antibiotics kill bacteria but do not work against viruses", "Antibiotics do not work on viruses, only bacteria.", "retained"),
    ("Antibiotics kill bacteria but do not work against viruses", "Antibiotics kill bacteria and have no effect on viruses.", "retained"),
    ("Vaccines train the immune system to recognise a pathogen", "Vaccines do not cure the disease, they train immunity to spot the pathogen.", "retained"),
    ("Vaccines train the immune system to recognise a pathogen", "Vaccines teach your immune system to recognise germs.", "retained"),
    ("Heat pumps move heat rather than create it", "Banana purple heat the of and.", "omitted"),
    ("Heat pumps move heat rather than create it", "pump heat move electricity heat create never", "distorted"),
]
bad = 0
for point, text, expected in CASES:
    got = judge(point, text)[0]
    bad += got != expected
    print("OK  " if got == expected else "FAIL", expected, got, "|", text)
print("failures:", bad)
sys.exit(1 if bad else 0)
