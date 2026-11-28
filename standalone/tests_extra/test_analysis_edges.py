import unittest

from whisperchain import analysis

POINT = {"id": "p1", "text": "A heat pump moves heat", "keywords": analysis.stems("heat pump moves heat"),
         "wrong": ["creates heat"]}
CHAIN = ["A heat pump moves heat.", "A heat pump moves heat.", "A heat pump creates heat."]


def model(statuses, **extra):
    return {"points": [dict({"id": "p1", "statuses": statuses}, **extra)]}


def result(statuses=("survived", "survived", "distorted"), **extra):
    return analysis.from_gemini([POINT], CHAIN, model(list(statuses), **extra))["points"][0]


class ModelAnswers(unittest.TestCase):
    def test_incomplete_answers_are_refused(self):
        for raw in ({"points": []}, model(["survived"])):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                analysis.from_gemini([POINT], CHAIN, raw)
        with self.assertRaisesRegex(ValueError, "bad status"):
            result(("survived", "survived", "odd"))

    def test_quotes_come_from_the_transcript(self):
        first = result(first_change_step=2, quote="creates heat", from_phrase="moves", to_phrase="creates")["first_change"]
        self.assertEqual(first["quote"], "creates heat")
        self.assertIn("became", first["narration"])
        first = result(first_change_step=2, quote="never said", to_phrase="creates")["first_change"]
        self.assertEqual(first["quote"], "A heat pump creates heat.")
        first = result(first_change_step=2)["first_change"]
        self.assertIsNone(first["quote"])
        self.assertEqual(first["narration"], analysis.narration_line(2, first))

    def test_missing_step_falls_back_to_word_matching(self):
        changed = result(first_change_step=9)
        self.assertEqual(changed["first_change"], analysis.analyze_offline([POINT], CHAIN)["points"][0]["first_change"])
        self.assertIsNone(result(("survived",) * 3)["first_change"])


class Replies(unittest.TestCase):
    def point(self, **extra):
        st = {"status": "lost", "missing": [], "wrong_found": []}
        base = {"id": "p1", "text": "t", "steps": [dict(st, status="survived"), st],
                "first_change": {"step": 1, "to": "lost"}}
        base.update(extra)
        return {"engine": "offline", "points": [base]}

    def test_challenge_replies(self):
        self.assertIn("no analysis", analysis.offline_challenge_reply(None, "p1", "x"))
        self.assertIn("survived", analysis.offline_challenge_reply(self.point(first_change=None), "p1", "x"))
        plain = analysis.offline_challenge_reply(self.point(), "p1", "x")
        self.assertNotIn("Key words", plain)
        full = self.point()
        full["points"][0]["steps"][1].update(missing=["heat"], wrong_found=["makes heat"])
        full = analysis.offline_challenge_reply(full, "p1", "x")
        self.assertIn("Key words not heard: heat.", full)
        self.assertIn("makes heat", full)

    def test_question_answers(self):
        self.assertIn("Run the comparison", analysis.offline_answer(None, "p1", "q"))
        self.assertIn("lecturer's own recording", analysis.offline_answer(self.point(source_issue=True), "p1", "q"))
        self.assertIn("survived the whole chain", analysis.offline_answer(self.point(first_change=None), "p1", "q"))
        self.assertNotIn("Key words", analysis.offline_answer(self.point(), "p1", "q"))
        full = self.point()
        full["points"][0]["first_change"]["quote"] = "words"
        full["points"][0]["steps"][1].update(missing=["heat"], wrong_found=["makes heat"])
        full = analysis.offline_answer(full, "p1", "q")
        for part in ("The words were: words", "Key words not heard: heat.", "known mistake 'makes heat'"):
            self.assertIn(part, full)


class Verdicts(unittest.TestCase):
    def test_nothing_to_apply(self):
        self.assertIsNone(analysis.apply_verdicts(None, []))
        self.assertEqual(analysis.apply_verdicts({"points": []}, [])["steps"], [])

    def test_group_verdict_moves_the_first_change(self):
        done = analysis.analyze_offline([POINT], CHAIN)
        auto = done["points"][0]["first_change"]
        self.assertEqual(auto["step"], 2)
        analysis.apply_verdicts(done, [{"point_id": "p1", "step": 1, "status": "weakened"},
                                       {"point_id": "other", "step": 1, "status": "lost"}])
        moved = done["points"][0]["first_change"]
        self.assertEqual((moved["step"], moved["to"], moved["dropped"]), (1, "weakened", []))
        analysis.apply_verdicts(done, [{"point_id": "p1", "step": 2, "status": auto["to"]}])
        self.assertEqual(done["points"][0]["first_change"]["to_phrase"], auto["to_phrase"])
        analysis.apply_verdicts(done, [{"point_id": "p1", "step": 2, "status": "lost"}])
        changed = done["points"][0]["first_change"]
        self.assertEqual((changed["step"], changed["to"], changed["test_question"]), (2, "lost", ""))
        analysis.apply_verdicts(done, [{"point_id": "p1", "step": 2, "status": "survived"}])
        self.assertIsNone(done["points"][0]["first_change"])
        analysis.apply_verdicts(done, [])
        self.assertEqual(done["points"][0]["first_change"], auto)

    def test_source_issue_never_blames_a_student(self):
        done = analysis.analyze_offline([POINT], CHAIN)
        done["points"][0]["source_issue"] = True
        self.assertIsNone(analysis.apply_verdicts(done, [])["points"][0]["first_change"])


class Brief(unittest.TestCase):
    def test_every_kind_of_point_is_described(self):
        self.assertEqual(analysis.session_brief({}), "No trace yet.")
        step = {"status": "survived", "overridden": True}
        doc = {"title": "Pumps", "steps": [{"transcript": "a"}, {"transcript": ""}],
               "challenges": [{"state": "pending"}, {"state": "done"}],
               "analysis": {"engine": "offline", "points": [
                   {"id": "p1", "text": "one", "source_issue": True, "first_change": None, "steps": [step]},
                   {"id": "p2", "text": "two", "first_change": None, "steps": [step]},
                   {"id": "p3", "text": "three", "steps": [step], "first_change": {"step": 1, "to": "lost"}},
                   {"id": "p4", "text": "four", "steps": [step], "first_change": {
                       "step": 1, "to": "distorted", "introduced": ["makes"], "dropped": ["moves"], "to_phrase": "",
                       "test_question": "q?"}}]}}
        text = analysis.session_brief(doc)
        for part in ("did not get this across", "Survived the whole chain.", "First changed at step 1 (lost).",
                     "Moved from 'moves' to 'makes'.", "Test question: q?", "group verdict", "(none)",
                     "1 challenge(s) are waiting"):
            self.assertIn(part, text)
        doc["challenges"] = []
        self.assertNotIn("challenge", analysis.session_brief(doc))


if __name__ == "__main__":
    unittest.main()
