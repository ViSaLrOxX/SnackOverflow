from __future__ import annotations

from typing import Any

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
]

BOSS_ENTROPY: dict[str, Any] = {
    "name": "Entropy Dragon", "topic": "Thermodynamics", "hp": 100,
    "question": "Why can a heat pump have a coefficient of performance above one?",
    "points": "A heat pump moves heat instead of converting work directly into heat | wrong: creates heat, makes heat, converts electricity into heat\n"
              "The heat delivered equals the work input plus the heat taken from the cold source\n"
              "Coefficient of performance is the heat delivered divided by the work input",
}

BANK: dict[str, list[dict[str, Any]]] = {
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
