from __future__ import annotations

DETECTIVE = [
    {"id": "d1", "topic": "Electronics", "statement": "Resistors consume current in a series circuit.",
     "points": "Current is conserved around a series circuit | wrong: consume current, use up current, current is used up\n"
               "Resistors dissipate energy as heat"},
    {"id": "d2", "topic": "Thermodynamics", "statement": "A heat pump creates heat from electricity, so it can never be more than 100 percent efficient.",
     "points": "A heat pump moves existing heat | wrong: creates heat, makes heat, generates heat\n"
               "The heat delivered can exceed the electrical work put in\nCoefficient of performance can be above one"},
    {"id": "d3", "topic": "Mechanics", "statement": "Heavier objects fall faster in a vacuum.",
     "points": "In a vacuum all objects fall with the same acceleration | wrong: heavier falls faster, heavy objects fall faster\n"
               "Air resistance causes the difference seen in air"},
    {"id": "d4", "topic": "Electronics", "statement": "Adding another resistor in parallel increases the total resistance.",
     "points": "Adding a parallel resistor decreases the total resistance | wrong: increases the total resistance\n"
               "A parallel resistor gives the current another path"},
    {"id": "d5", "topic": "Thermodynamics", "statement": "Heat flows by itself from a cold object to a hot object.",
     "points": "Heat flows by itself from a hot object to a cold object | wrong: from a cold object to a hot object\n"
               "Moving heat from cold to hot needs work"},
    {"id": "d6", "topic": "Mechanics", "statement": "An object needs a constant force to keep moving at a constant velocity.",
     "points": "An object keeps a constant velocity when the net force is zero | wrong: needs a constant force, needs a force to keep moving\n"
               "A net force changes the velocity"},
]

BOSS_ENTROPY = {
    "name": "Entropy Dragon", "topic": "Thermodynamics", "hp": 100,
    "question": "Why can a heat pump have a coefficient of performance above one?",
    "points": "A heat pump moves heat instead of converting work directly into heat | wrong: creates heat, makes heat, converts electricity into heat\n"
              "The heat delivered equals the work input plus the heat taken from the cold source\n"
              "Coefficient of performance is a ratio of useful warmth to electricity consumed",
}

BOSSES = {
    "entropy": BOSS_ENTROPY,
    "ohm": {
        "name": "Ohm Wraith", "topic": "Electronics",
        "question": "What happens to current and energy as charge goes round a series circuit?",
        "points": "Current is the same at every point in a series circuit | wrong: current gets used up, resistors consume current\n"
                  "Resistors transfer electrical energy into heat\n"
                  "The voltage drops across the resistors add up to the supply voltage",
    },
    "golem": {
        "name": "Inertia Golem", "topic": "Mechanics",
        "question": "How are force, mass and motion connected?",
        "points": "An object keeps a constant velocity when the net force is zero | wrong: needs a constant force, needs a force to keep moving\n"
                  "Acceleration equals the net force divided by the mass\n"
                  "Forces between two objects are equal in size and opposite in direction",
    },
}

CASES = [
    {"id": "c1", "topic": "Electronics", "fact": "Current is conserved around a series circuit",
     "statement": "Current is consumed as it goes around a series circuit.",
     "wrong": ["current is consumed", "current is used up", "consume current"]},
    {"id": "c2", "topic": "Thermodynamics", "fact": "A heat pump moves existing heat from outside to inside",
     "statement": "A heat pump creates new heat from outside to inside.",
     "wrong": ["creates heat", "creates new heat", "makes heat", "generates heat"]},
    {"id": "c3", "topic": "Mechanics", "fact": "Gravity pulls every object towards the centre of the Earth",
     "statement": "Gravity pushes every object towards the centre of the Earth.",
     "wrong": ["gravity pushes"]},
    {"id": "c4", "topic": "Biology", "fact": "Plants release oxygen during photosynthesis",
     "statement": "Plants consume oxygen during photosynthesis.",
     "wrong": ["consume oxygen", "oxygen is consumed", "absorb oxygen"]},
    {"id": "c5", "topic": "Chemistry", "fact": "An exothermic reaction releases heat to its surroundings",
     "statement": "An endothermic reaction releases heat to its surroundings.",
     "wrong": ["endothermic reaction releases heat"]},
    {"id": "c6", "topic": "Economics", "fact": "Prices tend to rise when demand increases and supply stays fixed",
     "statement": "Prices tend to fall when demand increases and supply stays fixed.",
     "wrong": ["prices fall when demand increases"]},
]

DUEL_TOPICS = [
    {"id": "heat-pump", "topic": "How a heat pump works",
     "points": ["A heat pump moves existing heat | wrong: creates heat, makes heat",
                "It uses electricity to run a compressor",
                "It can take heat from cold outdoor air"]},
    {"id": "series", "topic": "Current in a series circuit",
     "points": ["Current is the same at every point in a series circuit | wrong: current gets used up, resistors consume current",
                "Resistors transfer electrical energy into heat"]},
    {"id": "photosynthesis", "topic": "What photosynthesis does",
     "points": ["Plants use light energy to make glucose",
                "Plants take in carbon dioxide and water",
                "Plants release oxygen | wrong: consume oxygen, absorb oxygen"]},
    {"id": "free-fall", "topic": "Falling objects",
     "points": ["In a vacuum all objects fall with the same acceleration | wrong: heavier falls faster, heavy objects fall faster",
                "Air resistance causes the difference seen in air"]},
]

BANK = {
    "technical": [
        {"q": "Explain how a heat pump can deliver more heat than the electrical energy it uses.",
         "kw": ["moves", "heat", "cold", "electricity", "work", "compressor"], "follow": "Which part of the cycle does the work, and where does the extra heat come from?"},
        {"q": "What is the difference between a stack and a queue?",
         "kw": ["last", "first", "out", "push", "pop", "order"], "follow": "Give one place where you would pick a queue over a stack."},
        {"q": "Why does a pull-up resistor stabilise a digital input?",
         "kw": ["floating", "voltage", "resistor", "high", "default", "input"], "follow": "What goes wrong if the resistor value is too small?"},
        {"q": "How does a hash table find a value in constant time on average?",
         "kw": ["hash", "key", "index", "bucket", "collision", "array"], "follow": "How are collisions handled?"},
    ],
    "behavioural": [
        {"q": "Tell me about a time you disagreed with a teammate.",
         "kw": ["situation", "task", "action", "result", "team", "learned"], "follow": "What would you do differently now?"},
        {"q": "Describe a deadline you nearly missed.",
         "kw": ["deadline", "plan", "priority", "action", "result", "learned"], "follow": "What did you tell the people depending on you?"},
        {"q": "Give an example of learning something quickly.",
         "kw": ["learned", "practice", "feedback", "result", "task", "action"], "follow": "How did you check you had understood it?"},
    ],
    "graduate": [
        {"q": "Why do you want to work in this field?",
         "kw": ["interest", "project", "skills", "learn", "team", "company"], "follow": "Which project best shows that interest?"},
        {"q": "Describe a project where you had to work with limited information.",
         "kw": ["assumption", "plan", "test", "result", "team", "risk"], "follow": "How did you decide when you knew enough?"},
        {"q": "How do you prioritise when several tasks are urgent?",
         "kw": ["priority", "impact", "deadline", "communicate", "plan", "trade"], "follow": "Give an example where you got it wrong."},
    ],
    "viva": [
        {"q": "State the aim of your project and the main result in two sentences.",
         "kw": ["aim", "method", "result", "limitation", "evidence", "conclusion"], "follow": "What is the biggest limitation of that result?"},
        {"q": "Why did you choose that method over the alternatives?",
         "kw": ["because", "alternative", "trade", "method", "evidence", "assumption"], "follow": "What would change your mind?"},
        {"q": "What would you do next with more time?",
         "kw": ["next", "limitation", "evidence", "improve", "test", "because"], "follow": "How would you know it worked?"},
    ],
}
