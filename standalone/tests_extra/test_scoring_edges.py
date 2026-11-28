import unittest

from whisperchain import analysis
from whisperchain.textutil import stems, tokens

HEAT = "A heat pump moves heat from a cold place to a warm place | wrong: creates heat, makes heat"


def judge(key_point, text, reference=""):
    point = analysis.parse_key_points(key_point)[0]
    return analysis.judge(point, text, reference)


class ParaphraseMisses(unittest.TestCase):
    def test_exact_wording_survives(self):
        result = judge(HEAT, "A heat pump moves heat from a cold place to a warm place")
        self.assertEqual(result["status"], "survived")
        self.assertEqual(result["coverage"], 1.0)

    def test_case_and_punctuation_do_not_matter(self):
        result = judge(HEAT, "HEAT PUMP MOVES HEAT FROM COLD PLACE TO WARM PLACE!!!")
        self.assertEqual(result["status"], "survived")

    def test_full_paraphrase_is_lost_by_word_matching(self):
        result = judge(HEAT, "A thermal device relocates warmth from chilly areas to hot areas")
        self.assertEqual(result["status"], "lost")
        self.assertEqual(result["coverage"], 0.0)
        self.assertIn("pump", result["missing"])

    def test_paraphrase_callback_rescues_a_lost_step(self):
        points = analysis.parse_key_points(HEAT)
        chain = ["A heat pump moves heat from a cold place to a warm place",
                 "A thermal device relocates warmth from chilly areas to hot areas"]
        plain = analysis.analyze_offline(points, chain)
        rescued = analysis.analyze_offline(points, chain, paraphrase=lambda pid, step: True)
        self.assertEqual(plain["points"][0]["steps"][1]["status"], "lost")
        self.assertEqual(rescued["points"][0]["steps"][1]["status"], "survived")
        self.assertTrue(rescued["points"][0]["steps"][1]["paraphrase"])

    def test_paraphrase_callback_never_hides_a_known_mistake(self):
        points = analysis.parse_key_points(HEAT)
        chain = ["A heat pump moves heat from a cold place to a warm place", "The pump creates heat"]
        result = analysis.analyze_offline(points, chain, paraphrase=lambda pid, step: True)
        self.assertEqual(result["points"][0]["steps"][1]["status"], "distorted")

    def test_coverage_thresholds(self):
        keywords = "alpha bravo charlie delta echo foxtrot golf hotel india juliet"
        self.assertEqual(judge(keywords, "alpha bravo charlie delta echo foxtrot golf")["status"], "survived")
        self.assertEqual(judge(keywords, "alpha bravo charlie delta echo foxtrot")["status"], "weakened")
        self.assertEqual(judge(keywords, "alpha bravo charlie delta")["status"], "weakened")
        self.assertEqual(judge(keywords, "alpha bravo charlie")["status"], "lost")

    def test_inflected_forms_match(self):
        self.assertEqual(stems("moves moved moving"), ["mov", "mov", "mov"])
        self.assertEqual(judge("The pump moves heat", "The pumps moved heated")["status"], "survived")

    def test_synonym_is_not_recognised(self):
        self.assertEqual(judge("The pump moves heat", "The pump transfers warmth")["status"], "lost")


class KeyPointLengthAndCount(unittest.TestCase):
    def test_empty_text_and_blank_lines(self):
        self.assertEqual(analysis.parse_key_points(""), [])
        self.assertEqual(analysis.parse_key_points("\n  \n\t\n"), [])

    def test_two_hundred_characters_parse(self):
        text = "w" * 200
        points = analysis.parse_key_points(text)
        self.assertEqual(len(points), 1)
        self.assertEqual(len(points[0]["text"]), 200)

    def test_five_points_get_sequential_ids(self):
        points = analysis.parse_key_points("one\ntwo\nthree\nfour\nfive")
        self.assertEqual([p["id"] for p in points], ["p1", "p2", "p3", "p4", "p5"])

    def test_ids_skip_blank_lines(self):
        points = analysis.parse_key_points("one\n\n\ntwo")
        self.assertEqual([p["id"] for p in points], ["p1", "p2"])

    def test_whitespace_is_trimmed(self):
        self.assertEqual(analysis.parse_key_points("   padded point   ")[0]["text"], "padded point")

    def test_length_is_not_checked_by_the_parser(self):
        self.assertEqual(len(analysis.parse_key_points("x" * 500)[0]["text"]), 500)


class KnownMistakeParsing(unittest.TestCase):
    def parse(self, line):
        return analysis.parse_key_points(line)[0]

    def test_wrong_prefix_and_list(self):
        self.assertEqual(self.parse("Idea | wrong: one, two, three")["wrong"], ["one", "two", "three"])

    def test_prefix_is_case_insensitive(self):
        self.assertEqual(self.parse("Idea | WRONG: shouting")["wrong"], ["shouting"])

    def test_prefix_is_optional(self):
        self.assertEqual(self.parse("Idea | bare mistake")["wrong"], ["bare mistake"])

    def test_empty_entries_are_dropped(self):
        self.assertEqual(self.parse("Idea | wrong: a, , b,")["wrong"], ["a", "b"])

    def test_empty_wrong_list(self):
        self.assertEqual(self.parse("Idea | wrong:")["wrong"], [])
        self.assertEqual(self.parse("Idea |")["wrong"], [])

    def test_second_pipe_stays_inside_the_mistake(self):
        self.assertEqual(self.parse("Idea | wrong: a | b")["wrong"], ["a | b"])

    def test_mistake_text_does_not_leak_into_keywords(self):
        keywords = self.parse("Idea about pumps | wrong: banana")["keywords"]
        self.assertNotIn("banana", keywords)

    def test_known_mistake_is_found(self):
        result = judge(HEAT, "The pump creates heat from a cold place to a warm place")
        self.assertEqual(result["status"], "distorted")
        self.assertEqual(result["wrong_found"], ["creates heat"])

    def test_second_listed_mistake_is_found(self):
        result = judge(HEAT, "The pump makes heat")
        self.assertEqual(result["wrong_found"], ["makes heat"])

    def test_mistake_in_other_inflection_is_found(self):
        self.assertTrue(analysis.wrong_present("it is creating heat", "creates heat"))

    def test_negated_mistake_is_not_a_hit(self):
        self.assertFalse(analysis.wrong_present("it never makes heat", "makes heat"))

    def test_mistake_with_only_stopwords_never_matches(self):
        self.assertFalse(analysis.wrong_present("the and of", "the"))

    def test_mistake_must_appear_in_order(self):
        self.assertFalse(analysis.wrong_present("heat creates", "creates heat"))


class KnownLimits(unittest.TestCase):
    def test_keyword_free_point_survives_when_something_was_said(self):
        self.assertEqual(judge("the a an", "anything at all")["status"], "survived")

    def test_plain_ascii_still_tokenises(self):
        self.assertEqual(tokens("cafe"), ["cafe"])

    def test_empty_student_text_is_lost(self):
        self.assertEqual(judge(HEAT, "")["status"], "lost")


class FixedDefects(unittest.TestCase):
    def test_correct_negation_of_the_mistake_is_not_distorted(self):
        result = judge(HEAT, "The pump does not create heat, it moves heat from the cold place to the warm place",
                       HEAT.split("|")[0])
        self.assertEqual(result["status"], "survived")

    def test_negation_with_an_adverb_still_cancels_the_mistake(self):
        self.assertFalse(analysis.wrong_present("it does not really makes heat", "makes heat"))

    def test_accented_words_stay_whole(self):
        self.assertEqual(tokens("café"), ["café"])

    def test_keyword_free_point_does_not_survive_empty_text(self):
        self.assertNotEqual(judge("the a an", "")["status"], "survived")


class ChainEdges(unittest.TestCase):
    def test_lecturer_that_missed_the_point_blames_no_student(self):
        points = analysis.parse_key_points("Entropy never decreases in an isolated system")
        result = analysis.analyze_offline(points, ["Lunch was good", "Lunch was good", "Lunch"])
        self.assertTrue(result["points"][0]["source_issue"])
        self.assertIsNone(result["points"][0]["first_change"])

    def test_all_survive_summary(self):
        points = analysis.parse_key_points("The pump moves heat")
        result = analysis.analyze_offline(points, ["The pump moves heat"] * 3)
        self.assertEqual(result["summary"], "Every key point survived the chain.")

    def test_first_change_is_the_earliest_step(self):
        points = analysis.parse_key_points("The pump moves heat")
        chain = ["The pump moves heat", "The pump moves heat", "The pump", "Nothing here"]
        result = analysis.analyze_offline(points, chain)
        self.assertEqual(result["points"][0]["first_change"]["step"], 2)

    def test_a_recovery_after_the_first_change_keeps_the_first_change(self):
        points = analysis.parse_key_points("The pump moves heat")
        chain = ["The pump moves heat", "A box", "The pump moves heat"]
        result = analysis.analyze_offline(points, chain)
        self.assertEqual(result["points"][0]["first_change"]["step"], 1)
        self.assertEqual(result["points"][0]["steps"][2]["status"], "survived")

    def test_lecturer_step_is_always_survived(self):
        points = analysis.parse_key_points("The pump moves heat | wrong: creates heat")
        result = analysis.analyze_offline(points, ["The pump creates heat", "x"])
        self.assertEqual(result["points"][0]["steps"][0]["status"], "survived")

    def test_negation_the_lecturer_used_is_not_blamed_on_students(self):
        points = analysis.parse_key_points("The pump moves heat")
        chain = ["The pump does not create heat, it moves heat", "The pump does not create heat, it moves heat"]
        result = analysis.analyze_offline(points, chain)
        self.assertEqual(result["points"][0]["steps"][1]["status"], "survived")

    def test_step_counts_in_summary(self):
        points = analysis.parse_key_points("The pump moves heat\nAir is cold")
        result = analysis.analyze_offline(points, ["The pump moves heat. Air is cold", "The pump moves heat", "Hello"])
        self.assertEqual([s["survived"] for s in result["steps"]], [2, 1, 0])


if __name__ == "__main__":
    unittest.main()
