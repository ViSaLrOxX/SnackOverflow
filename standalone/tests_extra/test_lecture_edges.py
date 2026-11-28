import unittest

from tests.test_api import Base
from tests.test_features import NOTES
from whisperchain import analysis, evidence, lecture


class LectureRequests(Base):
    def post(self, **body):
        return self.call("POST", "/api/lecture", body)

    def test_student_count_bounds(self):
        for students, expected in ((1, 400), (2, 201), (5, 201), (6, 400), ("x", 400)):
            self.assertEqual(self.post(notes=NOTES, students=students)[0], expected, students)

    def test_point_count_is_clamped_to_available_sentences(self):
        _, doc = self.post(notes=NOTES, points=99)
        self.assertEqual(len(doc["points"]), 5)
        _, doc = self.post(notes=NOTES, points=0)
        self.assertEqual(len(doc["points"]), 2)
        _, doc = self.post(notes=NOTES, points=-3)
        self.assertEqual(len(doc["points"]), 2)

    def test_non_text_notes_are_refused(self):
        self.assertEqual(self.post(notes=None)[0], 400)
        self.assertEqual(self.post(notes=123)[0], 400)

    def test_fragments_are_not_sentences(self):
        self.assertEqual(self.post(notes="A. B. C.")[0], 400)
        self.assertEqual(self.post(notes="x " * 3000)[0], 400)

    def test_generated_steps_are_marked_as_generated(self):
        _, doc = self.post(notes=NOTES, students=3)
        self.assertEqual([s["source"] for s in doc["steps"]], ["lecture"] * 4)
        self.assertIn("generated", doc["instructions"])

    def test_title_defaults_and_is_trimmed(self):
        self.assertEqual(self.post(notes=NOTES, title="  ")[1]["title"], "Lecture notes")
        self.assertEqual(len(self.post(notes=NOTES, title="t" * 300)[1]["title"]), 80)

    def test_each_request_adds_one_session_to_the_dashboard(self):
        self.post(notes=NOTES)
        self.post(notes=NOTES, students=4)
        self.assertEqual(self.call("GET", "/api/dashboard")[1]["sessions"], 2)

    def test_non_english_notes_are_accepted(self):
        notes = "Die Waermepumpe bewegt Waerme von kalt nach warm. Die Pumpe nutzt Strom fuer den Verdichter heute."
        self.assertEqual(self.post(notes=notes)[0], 201)

    def test_null_student_count_is_a_400_not_a_500(self):
        self.assertEqual(self.post(notes=NOTES, students=None)[0], 400)

    def test_bad_point_count_has_a_readable_message(self):
        code, body = self.post(notes=NOTES, points="x")
        self.assertEqual(code, 400)
        self.assertNotIn("int()", body["error"])

    def test_repeated_sentences_do_not_become_duplicate_key_points(self):
        notes = "The pump moves heat from cold to warm places. The pump moves heat from cold to warm places."
        texts = [p["text"] for p in self.post(notes=notes)[1]["points"]]
        self.assertEqual(len(texts), len(set(texts)))


class PickSentences(unittest.TestCase):
    def test_picks_keep_the_original_order(self):
        picked = lecture.pick_sentences(NOTES, 3)
        self.assertEqual(picked, sorted(picked, key=NOTES.index))

    def test_one_sentence_is_not_enough(self):
        with self.assertRaises(ValueError):
            lecture.pick_sentences("The pump moves heat from a cold place to a warm one.")

    def test_very_long_and_very_short_sentences_are_skipped(self):
        long_one = " ".join(["word"] * 41) + "."
        notes = "Too short. " + long_one + " The pump moves heat from cold to warm places. Heat flows from hot to cold by itself."
        picked = lecture.pick_sentences(notes, 4)
        self.assertEqual(len(picked), 2)
        self.assertNotIn(long_one, picked)

    def test_key_point_lines_drop_final_punctuation(self):
        self.assertEqual(lecture.key_point_lines(["One idea here.", "Two ideas there?"]), "One idea here\nTwo ideas there")

    def test_chain_has_one_text_per_student_plus_lecturer(self):
        sents = lecture.pick_sentences(NOTES, 3)
        points = analysis.parse_key_points(lecture.key_point_lines(sents))
        texts, notes = lecture.build_chain(sents, 5, points)
        self.assertEqual(len(texts), 6)
        self.assertEqual(len(notes), 5)
        self.assertEqual(notes[0]["pattern"], lecture.PATTERN_ORDER[0])


class EvidenceEdges(unittest.TestCase):
    def test_verified_ignores_case_and_spacing(self):
        self.assertTrue(evidence.verified("HEAT   moves", "so heat moves on"))

    def test_verified_rejects_empty_and_invented_quotes(self):
        self.assertFalse(evidence.verified("", "anything"))
        self.assertFalse(evidence.verified(None, "anything"))
        self.assertFalse(evidence.verified("never said", "something else"))

    def test_survived_steps_get_no_evidence_row(self):
        points = analysis.parse_key_points("The pump moves heat")
        chain = ["The pump moves heat", "The pump moves heat", "Nothing"]
        result = evidence.attach(analysis.analyze_offline(points, chain), chain)
        self.assertEqual([row["step"] for row in result["points"][0]["evidence"]], [2])

    def test_known_mistake_quote_comes_from_the_transcript(self):
        points = analysis.parse_key_points("The pump moves heat | wrong: creates heat")
        chain = ["The pump moves heat", "It really CREATES heat here"]
        result = evidence.attach(analysis.analyze_offline(points, chain), chain)
        row = result["points"][0]["evidence"][0]
        self.assertTrue(row["verified"])
        self.assertEqual(row["wrong_found"], ["creates heat"])

    def test_unverified_quotes_are_counted(self):
        points = analysis.parse_key_points("The pump moves heat")
        chain = ["The pump moves heat", "Nothing"]
        result = analysis.analyze_offline(points, chain)
        result["points"][0]["first_change"]["quote"] = "invented words"
        result["points"][0]["steps"][1]["wrong_found"] = []
        evidence.attach(result, chain)
        self.assertFalse(result["points"][0]["first_change"]["verified"])

    def test_closest_sentence_needs_some_overlap(self):
        self.assertIsNone(evidence.closest_sentence("Nothing relevant here.", "pump heat"))
        self.assertEqual(evidence.closest_sentence("Other. The pump runs.", "pump heat"), "The pump runs.")


if __name__ == "__main__":
    unittest.main()
