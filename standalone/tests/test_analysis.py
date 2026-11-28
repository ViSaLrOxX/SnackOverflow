import unittest
from whisperchain import analysis

KP = ("A heat pump moves heat from a cold place to a warm place | wrong: creates heat, makes heat\n"
      "It needs electricity to move heat against its natural direction\n"
      "Heat naturally flows from hot to cold without help")
CHAIN = [
    "A heat pump moves heat from a cold place to a warm place. It does not create heat, it relocates it. Heat naturally flows from hot to cold without help, so moving it the other way needs electricity.",
    "A heat pump takes heat from somewhere cold and moves it to somewhere warm, and it uses some electricity.",
    "A heat pump moves heat to warm places and uses electricity.",
    "A heat pump makes heat using electricity.",
    "It is like a heater that makes warm air.",
]


class Parse(unittest.TestCase):
    def test_points_and_wrong(self):
        pts = analysis.parse_key_points(KP)
        self.assertEqual([p["id"] for p in pts], ["p1", "p2", "p3"])
        self.assertEqual(pts[0]["wrong"], ["creates heat", "makes heat"])
        self.assertIn("heat", pts[0]["keywords"])

    def test_blank_lines_ignored(self):
        self.assertEqual(len(analysis.parse_key_points("\n\none\n\n")), 1)

    def test_empty(self):
        self.assertEqual(analysis.parse_key_points("   \n"), [])


class Offline(unittest.TestCase):
    def setUp(self):
        self.res = analysis.analyze_offline(analysis.parse_key_points(KP), CHAIN)

    def test_lecturer_is_baseline(self):
        for p in self.res["points"]:
            self.assertEqual(p["steps"][0]["status"], "survived")

    def test_first_change_step_for_distortion(self):
        p1 = self.res["points"][0]
        self.assertEqual(p1["first_change"]["step"], 3)
        self.assertEqual(p1["first_change"]["to"], "distorted")
        self.assertEqual(p1["first_change"]["to_phrase"], "makes heat")
        self.assertIn("'moves' became 'makes heat'", p1["first_change"]["narration"])

    def test_earlier_loss_found(self):
        p3 = self.res["points"][2]
        self.assertEqual(p3["first_change"]["step"], 1)
        self.assertEqual(p3["first_change"]["to"], "lost")

    def test_summary_names_earliest(self):
        self.assertIn("student 1", self.res["summary"])

    def test_nothing_changes(self):
        same = [CHAIN[0]] * 5
        res = analysis.analyze_offline(analysis.parse_key_points(KP), same)
        self.assertTrue(all(p["first_change"] is None for p in res["points"]))
        self.assertIn("survived", res["summary"])

    def test_negation_flip(self):
        pts = analysis.parse_key_points("Friction produces heat")
        res = analysis.analyze_offline(pts, ["Friction produces heat.", "Friction does not produce heat."])
        self.assertEqual(res["points"][0]["steps"][1]["status"], "distorted")
        self.assertIn("not", res["points"][0]["first_change"]["to_phrase"])

    def test_lecturer_negation_not_flagged(self):
        pts = analysis.parse_key_points("A heat pump moves heat")
        res = analysis.analyze_offline(pts, ["It does not create heat. A heat pump moves heat.", "A heat pump moves heat."])
        self.assertIsNone(res["points"][0]["first_change"])

    def test_unicode_and_punctuation(self):
        pts = analysis.parse_key_points("Entropy never decreases")
        res = analysis.analyze_offline(pts, ["Entropy never decreases.", "\u201cEntropy\u201d never decreases!!!"])
        self.assertIsNone(res["points"][0]["first_change"])


class Gemini(unittest.TestCase):
    def test_validates_shape(self):
        pts = analysis.parse_key_points(KP)
        with self.assertRaises(ValueError):
            analysis.from_gemini(pts, CHAIN, {"points": []})
        bad = {"points": [{"id": p["id"], "statuses": ["survived", "nonsense", "survived", "survived", "survived"]} for p in pts]}
        with self.assertRaises(ValueError):
            analysis.from_gemini(pts, CHAIN, bad)

    def test_accepts_good(self):
        pts = analysis.parse_key_points(KP)
        good = {"points": [{"id": p["id"], "statuses": ["survived", "survived", "weakened", "distorted", "lost"],
                            "first_change_step": 2, "from_phrase": "moves heat", "to_phrase": "makes heat"} for p in pts],
                "summary": "ok"}
        res = analysis.from_gemini(pts, CHAIN, good)
        self.assertEqual(res["engine"], "gemini")
        self.assertEqual(res["points"][0]["first_change"]["step"], 2)
        self.assertIn("'moves heat' became 'makes heat'", res["points"][0]["first_change"]["narration"])


if __name__ == "__main__":
    unittest.main()
