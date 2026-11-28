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
    ("Heat pumps move heat rather than create it", "Heat pumps neither create nor destroy heat, they move it.", "retained"),
    ("Heat pumps move heat rather than create it", "Heat pumps cannot create heat.", "retained"),
    ("Heat pumps move heat rather than create it", "Heat pumps always create heat.", "distorted"),
    ("Heat pumps move heat rather than create it", "Heat pumps create and move heat.", "distorted"),
    ("Mitochondria produce energy for the cell", "Mitochondria consume energy for the cell and make none.", "distorted"),
    ("Sound travels as waves through a medium", "Sound travels fastest in a vacuum.", "distorted"),
    ("Sound travels as waves through a medium", "Sound does not need a medium, it travels through empty space.", "distorted"),
    ("Sound travels as waves through a medium", "Sound moves as waves through air or water.", "retained"),
    ("Bacteria are single-celled organisms", "Bacteria are multicellular organisms.", "distorted"),
    ("Bacteria are single-celled organisms", "Bacteria consist of one cell.", "retained"),
    ("Increasing temperature increases the rate of reaction", "Higher temperature speeds up reactions.", "retained"),
    ("Increasing temperature increases the rate of reaction", "Higher temperature slows reactions down.", "distorted"),
    ("Supply rises when price rises", "When prices go up, suppliers supply more.", "retained"),
    ("Supply rises when price rises", "Demand rises when price rises.", "distorted"),
    ("Plants release oxygen during photosynthesis", "Plants release nitrogen during photosynthesis.", "distorted"),
    ("Plants release oxygen during photosynthesis", "Plants release oxygen, not carbon dioxide, during photosynthesis.", "retained"),
    ("Antibiotics kill bacteria but do not work against viruses", "Antibiotics are effective against viruses.", "distorted"),
    ("Antibiotics kill bacteria but do not work against viruses", "Antibiotics cure viral infections.", "distorted"),
    ("Antibiotics kill bacteria but do not work against viruses", "Antibiotics fail against viruses.", "retained"),
    ("Gravity pulls objects toward the centre of the Earth", "Gravity repels objects from the Earth.", "distorted"),
    ("Electric current only flows through a closed circuit", "If the circuit is open, no current flows.", "retained"),
    ("Electric current only flows through a closed circuit", "Current flows only when the circuit is open.", "distorted"),
    ("Electric current only flows through a closed circuit", "Current flows when the circuit is closed, not open.", "retained"),
    ("Antibiotics kill bacteria but do not work against viruses", "Antibiotics work on bacteria, not viruses.", "retained"),
    ("Antibiotics kill bacteria but do not work against viruses", "Antibiotics work against viruses but not bacteria.", "distorted"),
    ("The heat delivered equals the work input plus the heat taken from the cold source", "A heat pump uses work to take heat from a cold place and deliver the heat taken plus the work to the warm place.", "retained"),
    ("Heat pumps need electricity to run the compressor", "Heat pumps move heat. Electricity runs the compressor.", "retained"),
    ("Heat pumps need electricity to run the compressor", "Heat pumps do not create heat. Electricity runs the compressor.", "retained"),
    ("Heat pumps need electricity to run the compressor", "Heat pumps move heat using external work, they do not create it from nothing. Electricity runs the compressor.", "retained"),
    ("Heat pumps need electricity to run the compressor", "Heat pumps do not create heat. They use electricity to run the compressor.", "retained"),
    ("Heat pumps need electricity to run the compressor", "Heat pumps do not need electricity to run the compressor.", "distorted"),
]
bad = 0
for point, text, expected in CASES:
    got = judge(point, text)[0]
    bad += got != expected
    print("OK  " if got == expected else "FAIL", expected, got, "|", text)
print("failures:", bad)
sys.exit(1 if bad else 0)
