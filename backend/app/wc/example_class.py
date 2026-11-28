from __future__ import annotations

from ..services.insights import ClassData, Heard, Material

MODULE = "Thermodynamics"
ROOM_SIZE = 4
STUDENTS = 48

CONCEPTS = [
    ("Heat transfer vs generation", 0, 25, [
        ("A heat pump creates heat from electricity", 10),
        ("A fridge makes cold", 5),
        ("Heat is used up as it moves", 2)]),
    ("Coefficient of performance", 24, 24, [
        ("A coefficient of performance above 1 breaks energy conservation", 7),
        ("Coefficient of performance is the same as efficiency", 4),
        ("It is the same in any weather", 2)]),
    ("Entropy", 0, 24, [
        ("Entropy can never fall anywhere", 6),
        ("Entropy is a kind of energy", 3),
        ("Entropy only applies to gases", 1)]),
    ("Conservation of energy", 22, 22, [
        ("Energy is used up", 2),
        ("Energy is created by the compressor", 1),
        ("Friction destroys energy", 1)]),
]

MATERIALS = [
    ("Heat pumps and refrigerators", "A heat pump moves heat from a colder place to a warmer one, using work.", range(0, 6)),
    ("Entropy and the second law", "The total entropy of an isolated system never decreases.", range(6, 9)),
    ("The first law", "Energy is conserved: it moves between stores but is never created or destroyed.", range(9, 12)),
]

BROKEN = 36
REPAIRED = 30


def data() -> ClassData:
    result = ClassData(students={f"example:{i}" for i in range(STUDENTS)},
                       chained={f"example:{i}" for i in range(STUDENTS)},
                       rooms={f"room:{i}" for i in range(STUDENTS // ROOM_SIZE)}, broken=BROKEN, repaired=REPAIRED)
    for concept, start, counted, mistakes in CONCEPTS:
        said = [claim for claim, n in mistakes for _ in range(n)]
        for offset in range(counted):
            student = start + offset
            chosen = (offset * 7) % counted
            wrong = chosen < len(said)
            result.heard.append(Heard(
                concept, f"example:{student}", "distorted" if wrong else "retained",
                f"room:{student // ROOM_SIZE}", said[chosen] if wrong else None, student % ROOM_SIZE == 0))
    for title, excerpt, rooms in MATERIALS:
        result.materials[title] = Material(title, excerpt, {f"room:{i}" for i in rooms})
    return result
