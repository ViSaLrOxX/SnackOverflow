from __future__ import annotations

from typing import Any

TOPICS = ["Thermodynamics", "Electronics", "Mechanics"]

QUESTIONS: list[dict] = [
    {"id": "th1", "concept": "Conservation of energy", "topic": "Thermodynamics",
     "question": "A closed insulated box holds a hot block and a cold block touching each other. What happens to the total energy?",
     "choices": ["It stays the same", "It falls as the hot block cools", "It rises as the cold block warms", "It is shared out and some disappears"],
     "answer": 0, "explanation": "Energy is conserved. It moves from the hot block to the cold block and the total stays constant."},
    {"id": "th2", "concept": "Direction of heat flow", "topic": "Thermodynamics",
     "question": "Which direction does heat flow by itself between two objects at different temperatures?",
     "choices": ["From cold to hot", "From hot to cold", "In both directions equally", "Towards the larger object"],
     "answer": 1, "explanation": "Heat flows spontaneously from the hotter object to the colder one. Moving it the other way takes work."},
    {"id": "th3", "concept": "Why heat pumps need work", "topic": "Thermodynamics",
     "question": "Why does a heat pump need electricity if it only moves heat?",
     "choices": ["It creates heat from the electricity", "It needs work to move heat from cold to warm", "Electricity cools the outside air", "It burns the electricity as fuel"],
     "answer": 1, "explanation": "Heat does not flow from cold to warm by itself, so the compressor does work to move it."},
    {"id": "th4", "concept": "Temperature vs thermal energy", "topic": "Thermodynamics",
     "question": "Two cups hold water at the same temperature, one 100 ml and one 400 ml. Which holds more thermal energy?",
     "choices": ["The 100 ml cup", "The 400 ml cup", "They hold the same", "It depends on the cup material only"],
     "answer": 1, "explanation": "Temperature is not the same as thermal energy. More water at the same temperature holds more energy."},
    {"id": "th5", "concept": "Entropy and the second law", "topic": "Thermodynamics",
     "question": "Which statement about entropy of an isolated system is correct?",
     "choices": ["It always decreases", "It never changes", "It never decreases", "It equals the temperature"],
     "answer": 2, "explanation": "The second law says the entropy of an isolated system never decreases."},

    {"id": "el1", "concept": "Current in series", "topic": "Electronics",
     "question": "Two resistors are in series. How does the current in the first compare with the current in the second?",
     "choices": ["The first has more", "The second has more", "They are equal", "It depends on the larger resistor"],
     "answer": 2, "explanation": "Charge cannot pile up, so the current is the same at every point in a series loop."},
    {"id": "el2", "concept": "Ohm's law", "topic": "Electronics",
     "question": "A 10 ohm resistor carries 2 A. What is the voltage across it?",
     "choices": ["5 V", "12 V", "20 V", "0.2 V"],
     "answer": 2, "explanation": "V = I x R = 2 A x 10 ohm = 20 V."},
    {"id": "el3", "concept": "What a resistor dissipates", "topic": "Electronics",
     "question": "What does a resistor mainly do with the electrical energy it receives?",
     "choices": ["Stores it as charge", "Turns it into heat", "Uses up the current", "Sends it back to the battery"],
     "answer": 1, "explanation": "A resistor dissipates electrical energy as heat. The current is not used up."},
    {"id": "el4", "concept": "Resistors in parallel", "topic": "Electronics",
     "question": "Two equal resistors are connected in parallel. How does the combined resistance compare with one of them?",
     "choices": ["Double", "The same", "Half", "Zero"],
     "answer": 2, "explanation": "Two equal resistors in parallel give half the resistance of one."},
    {"id": "el5", "concept": "Open circuits", "topic": "Electronics",
     "question": "If the circuit is open, what is the current?",
     "choices": ["Zero", "Very large", "Equal to V divided by R", "It depends on the battery only"],
     "answer": 0, "explanation": "An open circuit has no complete path, so no steady current flows."},

    {"id": "me1", "concept": "Net force and constant velocity", "topic": "Mechanics",
     "question": "A puck slides at constant speed on frictionless ice. What is the net force on it?",
     "choices": ["Forward and constant", "Zero", "Equal to its weight", "Equal to its momentum"],
     "answer": 1, "explanation": "Constant velocity means zero net force. Motion does not need a force to keep going."},
    {"id": "me2", "concept": "Mass and free fall", "topic": "Mechanics",
     "question": "Ignoring air resistance, a 1 kg ball and a 10 kg ball are dropped together. Which lands first?",
     "choices": ["The 1 kg ball", "The 10 kg ball", "They land together", "It depends on the height only"],
     "answer": 2, "explanation": "Both accelerate at g, so they land together when air resistance is ignored."},
    {"id": "me3", "concept": "Force, mass and acceleration", "topic": "Mechanics",
     "question": "A 2 kg mass is pushed with a net force of 6 N. What is its acceleration?",
     "choices": ["12 m/s^2", "3 m/s^2", "0.33 m/s^2", "8 m/s^2"],
     "answer": 1, "explanation": "a = F / m = 6 N / 2 kg = 3 m/s^2."},
    {"id": "me4", "concept": "Action and reaction pairs", "topic": "Mechanics",
     "question": "A book rests on a table. Which force is the reaction partner of the book's weight?",
     "choices": ["The table pushing up on the book", "The book pulling up on the Earth", "The table pushing down on the floor", "Friction from the table"],
     "answer": 1, "explanation": "Action and reaction act on different objects. The Earth pulls the book down and the book pulls the Earth up."},
    {"id": "me5", "concept": "Kinetic energy and speed", "topic": "Mechanics",
     "question": "A car doubles its speed. By what factor does its kinetic energy change?",
     "choices": ["2", "4", "8", "It stays the same"],
     "answer": 1, "explanation": "Kinetic energy is proportional to speed squared, so doubling speed gives four times the energy."},
]

BY_ID = {q["id"]: q for q in QUESTIONS}

EXAMPLE: list[dict[str, Any]] = [
    {"topic": "Thermodynamics", "confidence": 95, "accuracy": 40},
    {"topic": "Electronics", "confidence": 50, "accuracy": 90},
    {"topic": "Mechanics", "confidence": 85, "accuracy": 85},
]


def public(question: dict) -> dict:
    return {"id": question["id"], "topic": question["topic"], "question": question["question"],
            "choices": question["choices"]}
