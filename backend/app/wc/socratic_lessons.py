from __future__ import annotations

LESSONS: dict[str, dict] = {
    "resistor": {
        "id": "resistor", "topic": "Electronics", "title": "Current through a resistor", "start": "s0",
        "steps": {
            "s0": {
                "ask": "Why do you think current decreases after passing through a resistor?",
                "good": ["same", "equal", "doesnt decrease", "does not decrease", "not decrease", "conserv",
                         "constant", "not used up", "isnt used up", "not lost", "isnt lost", "voltage drop",
                         "potential drop"],
                "good_reply": "Good, you questioned the premise. In a series loop the current is the same everywhere.",
                "next": "s2",
                "traps": [{
                    "match": ["consum", "used up", "use up", "uses up", "absorb", "lose", "lost", "eats",
                              "less current", "decreases", "reduces", "gets smaller", "drops"],
                    "reply": "If less charge leaves the resistor than enters it, where would the remaining charge accumulate?",
                    "goto": "s1"}],
                "hint": "Count the charge going in and the charge coming out each second. What would have to happen to any charge that did not come out?",
                "reveal": "The premise is wrong: the current is the same before and after the resistor.",
            },
            "s1": {
                "ask": "If less charge leaves the resistor than enters it, where would the remaining charge accumulate?",
                "good": ["nowhere", "no where", "cant accumulate", "cannot accumulate", "not accumulate", "wouldnt",
                         "same", "equal", "it cant", "doesnt accumulate"],
                "good_reply": "Exactly, it cannot pile up anywhere.",
                "next": "s2",
                "traps": [{
                    "match": ["inside", "accumulat", "build", "stays", "stored", "store", "collect", "pile",
                              "stuck", "trapped"],
                    "reply": "That doesn't make sense in a steady-state circuit. Charge piling up would charge the resistor like a capacitor and the current would keep changing. In steady state the current in must equal the current out. So what does the resistor actually dissipate?",
                    "goto": "s2"}],
                "hint": "Steady state means nothing changes with time. Could charge keep building up somewhere and still be steady?",
                "reveal": "In steady state charge cannot pile up, so the current out equals the current in.",
            },
            "s2": {
                "ask": "So what does the resistor actually dissipate?",
                "good": ["energy", "power", "heat", "watt", "joule", "thermal"],
                "good_reply": "Yes. Each charge gives up electrical energy as heat, and that energy loss is the voltage drop across the resistor.",
                "next": "s3",
                "traps": [{
                    "match": ["current", "charge", "electron"],
                    "reply": "The current and the charge carry on through unchanged. Each charge arrives carrying some electrical energy. What happens to that energy inside the resistor?",
                    "goto": "s2"}],
                "hint": "A resistor gets warm when current flows through it. What is warming it up?",
                "reveal": "A resistor dissipates electrical energy as heat while the current stays the same.",
            },
            "s3": {
                "close": "So the current is the same going in and coming out. What changes is the energy each charge carries: it drops, and the resistor dissipates it as heat. You worked that out yourself.",
            },
        },
    },
    "thermo": {
        "id": "thermo", "topic": "Thermodynamics", "title": "Heat and cold", "start": "s0",
        "steps": {
            "s0": {
                "ask": "When an ice cube cools a drink, what do you think is flowing between them?",
                "good": ["heat", "energy", "warmth from the drink", "thermal"],
                "good_reply": "Right, heat flows out of the drink into the ice.",
                "next": "s2",
                "traps": [{
                    "match": ["cold", "chill", "coolness", "freez"],
                    "reply": "If cold were something that flows, what would be the thing that is missing when something is cold? Think about the energy of the molecules in each. Which one has less?",
                    "goto": "s1"}],
                "hint": "Think about the molecules. Which object has molecules with more energy, the drink or the ice?",
                "reveal": "Heat flows from the warmer drink to the colder ice. Cold is only the absence of that energy.",
            },
            "s1": {
                "ask": "As the drink cools, is it gaining coldness or losing something?",
                "good": ["losing", "lose", "loses", "energy", "heat", "less"],
                "good_reply": "Yes, it is losing thermal energy. Cold is just less of it.",
                "next": "s2",
                "traps": [{"match": ["gaining", "gains", "coldness", "cold"],
                           "reply": "Coldness is not a thing we can add. What would you measure to show the drink has changed, and which way did the energy go?",
                           "goto": "s1"}],
                "hint": "Compare the molecules in the drink before and after. What changed about their energy?",
                "reveal": "The drink loses thermal energy. Cold is the absence of heat, not a substance.",
            },
            "s2": {
                "ask": "Which way does heat flow by itself, and what would you need to make it go the other way, like in a fridge?",
                "good": [("work", "hot"), ("work", "cold"), "electric", "compressor", "pump", "power input",
                         "energy input", "needs energy", "needs work"],
                "good_reply": "Exactly. Heat flows from hot to cold by itself, and moving it the other way takes work.",
                "next": "s3",
                "traps": [{"match": ["nothing", "by itself", "just flows", "automatic", "naturally"],
                           "reply": "Heat does flow from hot to cold by itself. Your fridge keeps food colder than the kitchen. What has to be plugged in for that to happen?",
                           "goto": "s2"}],
                "hint": "A fridge moves heat out of cold food into a warm kitchen. What do you have to plug in to make that happen?",
                "reveal": "Heat flows from hot to cold by itself. Moving it from cold to warm needs work, usually from electricity.",
            },
            "s3": {
                "close": "So heat flows from hot to cold on its own, cold is only less thermal energy, and moving heat the other way costs work. That is also why a heat pump needs electricity. You found that yourself.",
            },
        },
    },
    "inertia": {
        "id": "inertia", "topic": "Mechanics", "title": "Force and constant speed", "start": "s0",
        "steps": {
            "s0": {
                "ask": "A puck slides across frictionless ice at a steady speed. What force keeps it moving?",
                "good": ["no force", "nothing", "none", "zero", "doesnt need", "does not need", "inertia",
                         "no net"],
                "good_reply": "Good. Nothing needs to push it to keep it going.",
                "next": "s2",
                "traps": [{
                    "match": ["push", "force", "momentum", "initial", "the hit", "kick"],
                    "reply": "Suppose a force really were pushing it forward all the time. According to F = ma, what would the puck do?",
                    "goto": "s1"}],
                "hint": "Picture the ice with no friction at all. Is anything acting on the puck along its path?",
                "reveal": "No force is needed to keep it moving. Constant velocity means zero net force.",
            },
            "s1": {
                "ask": "If a net force pushed it forward all the time, what would the puck do?",
                "good": ["accelerat", "speed up", "faster", "gets faster", "keep speeding", "increase"],
                "good_reply": "Right, it would keep speeding up.",
                "next": "s2",
                "traps": [{"match": ["constant", "steady", "same speed", "nothing"],
                           "reply": "Look at F = ma again. If the force is not zero and the mass is fixed, what must the acceleration be?",
                           "goto": "s1"}],
                "hint": "F = ma. If F is not zero, can a be zero?",
                "reveal": "A net force on a fixed mass causes acceleration, so the puck would keep speeding up.",
            },
            "s2": {
                "ask": "So what does a steady speed tell you about the net force on it?",
                "good": ["zero", "no net", "balanced", "cancel", "none", "nothing", "equal"],
                "good_reply": "Exactly, the net force is zero.",
                "next": "s3",
                "traps": [{"match": ["forward", "push", "constant force", "small"],
                           "reply": "A steady speed means no acceleration. With a = 0 in F = ma, what is the net force?",
                           "goto": "s2"}],
                "hint": "Steady speed means zero acceleration. Put a = 0 into F = ma.",
                "reveal": "Zero acceleration means zero net force. Forces can still be present if they cancel.",
            },
            "s3": {
                "close": "So a steady speed means zero net force, and motion does not need a force to keep it going. A force changes the motion. You reasoned that out yourself.",
            },
        },
    },
}
