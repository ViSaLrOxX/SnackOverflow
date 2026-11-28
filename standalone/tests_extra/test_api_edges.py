import datetime
import re
import unittest

from tests.test_api import Base
from whisperchain import arena

POINT = "A heat pump moves heat from a cold place to a warm place | wrong: creates heat"
GOOD = "A heat pump moves heat from a cold place to a warm place."
BAD = "A heat pump creates heat."


class Edge(Base):
    def setUp(self):
        super().setUp()
        arena._today_override.append("2026-11-02")

    def tearDown(self):
        arena._today_override.clear()
        super().tearDown()

    def session(self, key_points, students=2):
        return self.call("POST", "/api/sessions", {"title": "Edge", "key_points": key_points, "students": students})

    def fill(self, sid, texts):
        for i, text in enumerate(texts):
            self.call("PUT", "/api/sessions/%s/steps/%d/transcript" % (sid, i), {"text": text})


class KeyPointLimits(Edge):
    def test_empty_key_points_are_refused(self):
        for text in ("", "   ", "\n\n"):
            code, body = self.session(text)
            self.assertEqual(code, 400)
            self.assertIn("key point", body["error"])

    def test_one_point_is_accepted(self):
        self.assertEqual(self.session("Just one")[0], 201)

    def test_five_points_are_accepted(self):
        self.assertEqual(self.session("a1\nb2\nc3\nd4\ne5")[0], 201)

    def test_six_points_are_refused(self):
        code, body = self.session("a1\nb2\nc3\nd4\ne5\nf6")
        self.assertEqual(code, 400)
        self.assertIn("5", body["error"])

    def test_blank_lines_do_not_count_toward_the_limit(self):
        self.assertEqual(self.session("a1\n\nb2\n\nc3\n\nd4\n\ne5\n\n")[0], 201)

    def test_two_hundred_characters_are_accepted(self):
        self.assertEqual(self.session("w" * 200)[0], 201)

    def test_two_hundred_and_one_characters_are_refused(self):
        code, body = self.session("w" * 201)
        self.assertEqual(code, 400)
        self.assertIn("200", body["error"])

    def test_the_limit_applies_to_the_text_before_the_pipe(self):
        self.assertEqual(self.session("w" * 200 + " | wrong: " + "m" * 300)[0], 201)

    def test_one_long_point_among_short_ones_is_refused(self):
        self.assertEqual(self.session("short\n" + "w" * 201)[0], 400)

    def test_student_count_bounds(self):
        for students, expected in ((1, 400), (2, 201), (5, 201), (6, 400), ("x", 400)):
            code, _ = self.session("point one", students)
            self.assertEqual(code, expected, students)

    def test_title_is_trimmed_and_defaulted(self):
        _, doc = self.call("POST", "/api/sessions", {"title": "   ", "key_points": "point one"})
        self.assertEqual(doc["title"], "Untitled chain")
        _, doc = self.call("POST", "/api/sessions", {"title": "t" * 500, "key_points": "point one"})
        self.assertEqual(len(doc["title"]), 120)


class AnalysisThroughApi(Edge):
    def analyze(self, key_points, texts):
        texts = list(texts) + [texts[-1]] * (3 - len(texts))
        _, doc = self.session(key_points, len(texts) - 1)
        self.fill(doc["id"], texts)
        code, result = self.call("POST", "/api/sessions/%s/analyze" % doc["id"], {"engine": "offline"})
        self.assertEqual(code, 200)
        return result

    def test_five_points_are_all_reported(self):
        result = self.analyze("alpha one\nbravo two\ncharlie three\ndelta four\necho five",
                              ["alpha one bravo two charlie three delta four echo five", "alpha one bravo two"])
        self.assertEqual(len(result["points"]), 5)
        statuses = [p["steps"][1]["status"] for p in result["points"]]
        self.assertEqual(statuses, ["survived", "survived", "lost", "lost", "lost"])

    def test_empty_student_transcript_blocks_the_analysis(self):
        _, doc = self.session(POINT, 2)
        self.fill(doc["id"], [GOOD, GOOD, "  "])
        code, body = self.call("POST", "/api/sessions/%s/analyze" % doc["id"], {"engine": "offline"})
        self.assertEqual(code, 400)
        self.assertIn("missing transcript for step 2", body["error"])

    def test_unknown_engine_is_refused(self):
        _, doc = self.session(POINT, 2)
        self.fill(doc["id"], [GOOD, GOOD, GOOD])
        self.assertEqual(self.call("POST", "/api/sessions/%s/analyze" % doc["id"], {"engine": "magic"})[0], 400)

    def test_known_mistake_is_distorted_and_located(self):
        result = self.analyze(POINT, [GOOD, BAD])
        first = result["points"][0]["first_change"]
        self.assertEqual(first["step"], 1)
        self.assertEqual(first["to"], "distorted")
        self.assertEqual(first["to_phrase"], "creates heat")
        self.assertEqual(first["quote"], "A heat pump creates heat.")

    def test_mistake_is_not_flagged_in_the_lecturer_step(self):
        result = self.analyze(POINT, [BAD, GOOD])
        self.assertEqual(result["points"][0]["steps"][0]["wrong_found"], [])

    def test_unknown_session_is_404(self):
        code, _ = self.call("POST", "/api/sessions/%s/analyze" % "nosuchid", {"engine": "offline"})
        self.assertEqual(code, 404)


class Multilingual(Edge):
    def run_langs(self, texts, langs):
        texts = list(texts) + [GOOD] * (3 - len(texts))
        langs = list(langs) + ["en"] * (3 - len(langs)) if isinstance(langs, list) else langs
        _, doc = self.session(POINT, len(texts) - 1)
        self.fill(doc["id"], texts)
        return self.call("POST", "/api/sessions/%s/multilingual" % doc["id"], {"langs": langs})

    def test_language_list_must_match_step_count(self):
        _, doc = self.session(POINT, 2)
        code, body = self.call("POST", "/api/sessions/%s/multilingual" % doc["id"], {"langs": ["en", "en"]})
        self.assertEqual(code, 400)
        self.assertIn("3", body["error"])

    def test_unknown_language_is_refused(self):
        self.assertEqual(self.run_langs([GOOD, GOOD], ["en", "it"])[0], 400)

    def test_languages_must_be_a_list(self):
        self.assertEqual(self.run_langs([GOOD, GOOD], "en")[0], 400)

    def test_english_steps_are_never_flagged(self):
        code, result = self.run_langs([GOOD, GOOD], ["en", "en"])
        self.assertEqual(code, 200)
        self.assertEqual(result["flags"], [])

    def test_empty_foreign_transcript_is_flagged_with_ratio_one(self):
        code, result = self.run_langs([GOOD, ""], ["en", "es"])
        self.assertEqual(code, 200)
        flag = result["flags"][0]
        self.assertEqual(flag["unknown_ratio"], 1.0)
        self.assertEqual(flag["status"], "needs review")

    def test_fully_known_spanish_is_ok(self):
        code, result = self.run_langs([GOOD, "Una bomba mueve calor"], ["en", "es"])
        flag = result["flags"][0]
        self.assertEqual(flag["status"], "ok")
        self.assertEqual(flag["translation"], "pump moves heat")

    def test_unknown_word_ratio_above_a_third_is_flagged(self):
        _, result = self.run_langs([GOOD, "bomba calor zzz yyy"], ["en", "es"])
        flag = result["flags"][0]
        self.assertEqual(flag["status"], "needs review")
        self.assertEqual(flag["unknown"], ["zzz", "yyy"])

    def test_findings_at_a_flagged_step_are_marked_uncertain(self):
        _, result = self.run_langs([GOOD, "zzz yyy xxx"], ["en", "es"])
        first = result["analysis"]["points"][0]["first_change"]
        self.assertTrue(first["uncertain"])

    def test_mixed_languages_in_one_chain(self):
        texts = [GOOD, "Una bomba mueve calor", "La pompe déplace chaleur", "Die Wärmepumpe bewegt Wärme"]
        code, result = self.run_langs(texts, ["en", "es", "fr", "de"])
        self.assertEqual(code, 200)
        self.assertEqual([f["lang"] for f in result["flags"]], ["es", "fr", "de"])
        self.assertEqual(len(result["texts"]), 4)

    def test_offline_glossary_is_used_without_consent(self):
        _, result = self.run_langs([GOOD, "Una bomba mueve calor"], ["en", "es"])
        self.assertEqual(result["flags"][0]["method"], "offline glossary")

    def test_translate_offline_helper_counts_words(self):
        text, unknown, total = arena.translate_offline("El calor zzz", "es")
        self.assertEqual((text, unknown, total), ("heat", ["zzz"], 3))
        self.assertEqual(arena.translate_offline("", "de"), ("", [], 0))

    def test_translate_offline_rejects_other_languages(self):
        with self.assertRaises(ValueError):
            arena.translate_offline("ciao", "it")


class DuelCodes(Edge):
    def new_duel(self, key_points=POINT):
        code, body = self.call("POST", "/api/duels", {"title": "Heat", "key_points": key_points})
        self.assertEqual(code, 201)
        return body["id"]

    def submit(self, did, player, text):
        return self.call("POST", "/api/duels/%s/submit" % did, {"player": player, "text": text})

    def test_duel_id_shape(self):
        self.assertRegex(self.new_duel(), r"^[0-9a-f]{8}$")

    def test_duel_ids_are_unique(self):
        self.assertEqual(len({self.new_duel() for _ in range(12)}), 12)

    def test_unknown_duel_is_404_for_view_and_submit(self):
        self.assertEqual(self.call("GET", "/api/duels/deadbeef")[0], 404)
        self.assertEqual(self.submit("deadbeef", "Ana", GOOD)[0], 404)

    def test_duel_needs_valid_key_points(self):
        self.assertEqual(self.call("POST", "/api/duels", {"title": "x", "key_points": ""})[0], 400)
        self.assertEqual(self.call("POST", "/api/duels", {"title": "x", "key_points": "a1\nb2\nc3\nd4\ne5\nf6"})[0], 400)

    def test_blank_player_or_text_is_refused(self):
        did = self.new_duel()
        self.assertEqual(self.submit(did, "", GOOD)[0], 400)
        self.assertEqual(self.submit(did, "Ana", "   ")[0], 400)

    def test_same_player_name_cannot_submit_twice_even_with_other_casing(self):
        did = self.new_duel()
        self.assertEqual(self.submit(did, "Ana", GOOD)[0], 200)
        self.assertEqual(self.submit(did, "ANA", GOOD)[0], 400)
        self.assertEqual(self.submit(did, " ana! ", GOOD)[0], 400)

    def test_third_player_is_refused(self):
        did = self.new_duel()
        self.submit(did, "Ana", GOOD)
        self.submit(did, "Ben", GOOD)
        self.assertEqual(self.submit(did, "Cy", GOOD)[0], 400)

    def test_view_before_second_player_has_no_feedback(self):
        did = self.new_duel()
        self.submit(did, "Ana", GOOD)
        _, view = self.call("GET", "/api/duels/%s?player=Ana" % did)
        self.assertFalse(view["done"])
        self.assertNotIn("feedback", view)

    def test_view_with_unknown_player_hides_scores(self):
        did = self.new_duel()
        self.submit(did, "Ana", GOOD)
        self.submit(did, "Ben", BAD)
        _, view = self.call("GET", "/api/duels/%s?player=Zed" % did)
        self.assertNotIn("you", view)
        _, anonymous = self.call("GET", "/api/duels/%s" % did)
        self.assertNotIn("you", anonymous)

    def test_scores_are_one_half_or_zero_per_point(self):
        did = self.new_duel("The pump moves heat\nAir is cold\nWater is wet")
        self.submit(did, "Ana", "The pump moves heat")
        self.submit(did, "Ben", "nothing")
        _, ana = self.call("GET", "/api/duels/%s?player=Ana" % did)
        _, ben = self.call("GET", "/api/duels/%s?player=Ben" % did)
        self.assertEqual(ana["you"]["score"], 0.33)
        self.assertEqual(ben["you"]["score"], 0.0)

    def test_opponent_strength_is_suggested_as_a_question(self):
        did = self.new_duel("The pump moves heat\nAir is cold")
        self.submit(did, "Ana", "The pump moves heat")
        self.submit(did, "Ben", "Air is cold")
        _, ana = self.call("GET", "/api/duels/%s?player=Ana" % did)
        self.assertEqual(ana["feedback"]["worth_asking_your_opponent_about"], ["Air is cold"])

    def test_long_text_is_cut_to_four_thousand_characters(self):
        did = self.new_duel("The pump moves heat")
        self.submit(did, "Ana", "pump moves heat " + "z " * 3000)
        self.submit(did, "Ben", "x")
        _, view = self.call("GET", "/api/duels/%s?player=Ana" % did)
        self.assertEqual(view["you"]["score"], 1.0)

    def test_room_code_shape(self):
        code, room = self.call("POST", "/api/rooms", {"host": "Dr Rao", "title": "Heat", "key_points": POINT, "students": 2})
        self.assertEqual(code, 201)
        self.assertRegex(room["code"], r"^[A-HJKMNP-Z2-9]{6}$")

    def test_room_code_lookup_ignores_case(self):
        _, room = self.call("POST", "/api/rooms", {"host": "Dr Rao", "title": "Heat", "key_points": POINT, "students": 2})
        self.assertEqual(self.call("GET", "/api/rooms/%s" % room["code"].lower())[0], 200)

    def test_unknown_room_code_is_404(self):
        self.assertEqual(self.call("GET", "/api/rooms/ZZZZZZ")[0], 404)
        self.assertEqual(self.call("POST", "/api/rooms/ZZZZZZ/join", {"name": "Ana"})[0], 404)

    def test_room_needs_host_and_valid_visibility(self):
        base = {"title": "Heat", "key_points": POINT, "students": 2}
        self.assertEqual(self.call("POST", "/api/rooms", dict(base, host=""))[0], 400)
        self.assertEqual(self.call("POST", "/api/rooms", dict(base, host="Dr Rao", visibility="secret"))[0], 400)

    def test_joining_a_full_room_is_refused(self):
        _, room = self.call("POST", "/api/rooms", {"host": "Dr Rao", "title": "Heat", "key_points": POINT, "students": 2})
        code = room["code"]
        self.assertEqual(self.call("POST", "/api/rooms/%s/join" % code, {"name": "Ana"})[1]["seat"], 1)
        self.assertEqual(self.call("POST", "/api/rooms/%s/join" % code, {"name": "Ben"})[1]["seat"], 2)
        self.assertEqual(self.call("POST", "/api/rooms/%s/join" % code, {"name": "Cy"})[0], 400)

    def test_host_cannot_take_a_student_seat(self):
        _, room = self.call("POST", "/api/rooms", {"host": "Dr Rao", "title": "Heat", "key_points": POINT, "students": 2})
        _, joined = self.call("POST", "/api/rooms/%s/join" % room["code"], {"name": "dr rao"})
        self.assertEqual(joined["seat"], 0)

    def test_private_rooms_are_not_listed(self):
        self.call("POST", "/api/rooms", {"host": "A", "title": "Heat", "key_points": POINT, "students": 2, "visibility": "private"})
        _, listing = self.call("GET", "/api/rooms")
        self.assertEqual(listing["rooms"], [])

    def test_public_rooms_are_listed(self):
        _, room = self.call("POST", "/api/rooms", {"host": "A", "title": "Heat", "key_points": POINT, "students": 2, "visibility": "public"})
        _, listing = self.call("GET", "/api/rooms")
        self.assertEqual([r["code"] for r in listing["rooms"]], [room["code"]])

    def test_non_numeric_seat_is_refused(self):
        _, room = self.call("POST", "/api/rooms", {"host": "A", "title": "Heat", "key_points": POINT, "students": 2})
        self.assertEqual(self.call("POST", "/api/rooms/%s/seats/x" % room["code"], {"name": "A", "transcript": GOOD})[0], 400)


class DailyChallenge(Edge):
    def daily(self, day):
        arena._today_override.append(day)
        return self.call("GET", "/api/arena/daily")[1]

    def test_same_day_gives_the_same_item(self):
        self.assertEqual(self.daily("2026-11-02")["id"], self.daily("2026-11-02")["id"])

    def test_items_rotate_through_the_bank_day_by_day(self):
        ids = [self.daily("2026-11-%02d" % d)["id"] for d in range(1, 7)]
        self.assertEqual(ids[:3], ids[3:])
        self.assertEqual(len(set(ids)), 3)

    def test_rotation_follows_the_ordinal(self):
        for d in range(1, 8):
            day = "2026-11-%02d" % d
            expected = arena.DETECTIVE[datetime.date.fromisoformat(day).toordinal() % len(arena.DETECTIVE)]["id"]
            self.assertEqual(self.daily(day)["id"], expected)

    def test_month_and_year_boundaries(self):
        for day in ("2026-12-31", "2027-01-01", "2028-02-29", "2028-03-01"):
            item = self.daily(day)
            self.assertEqual(item["day"], day)
            self.assertIn(item["id"], [i["id"] for i in arena.DETECTIVE])

    def test_daily_does_not_leak_the_answer(self):
        item = self.daily("2026-11-02")
        self.assertEqual(sorted(item), ["day", "id", "statement", "task"])

    def answer(self, did, text, name=""):
        return self.call("POST", "/api/arena/detective/%s/answer" % did, {"text": text, "name": name})

    def test_blank_answer_is_refused(self):
        did = self.daily("2026-11-02")["id"]
        self.assertEqual(self.answer(did, "   ")[0], 400)

    def test_unknown_challenge_is_404(self):
        self.assertEqual(self.answer("d99", "anything")[0], 404)

    def test_correct_answer_earns_xp_once_per_day(self):
        did = self.daily("2026-11-02")["id"]
        item = next(i for i in arena.DETECTIVE if i["id"] == did)
        correct = " ".join(p.split("|")[0] for p in item["points"].splitlines())
        _, first = self.answer(did, correct, "Ana")
        _, second = self.answer(did, correct, "Ana")
        self.assertTrue(first["correct"])
        self.assertEqual(first["xp"], 20)
        self.assertEqual(second["xp"], 0)

    def test_xp_is_awarded_again_the_next_day(self):
        did = self.daily("2026-11-02")["id"]
        item = next(i for i in arena.DETECTIVE if i["id"] == did)
        correct = " ".join(p.split("|")[0] for p in item["points"].splitlines())
        self.answer(did, correct, "Ana")
        next_id = self.daily("2026-11-03")["id"]
        next_item = next(i for i in arena.DETECTIVE if i["id"] == next_id)
        correct = " ".join(p.split("|")[0] for p in next_item["points"].splitlines())
        self.assertEqual(self.answer(next_id, correct, "Ana")[1]["xp"], 20)

    def test_no_xp_without_a_name(self):
        did = self.daily("2026-11-02")["id"]
        item = next(i for i in arena.DETECTIVE if i["id"] == did)
        correct = " ".join(p.split("|")[0] for p in item["points"].splitlines())
        self.assertEqual(self.answer(did, correct)[1]["xp"], 0)

    def test_no_xp_for_an_item_that_is_not_todays(self):
        today_id = self.daily("2026-11-02")["id"]
        other = next(i for i in arena.DETECTIVE if i["id"] != today_id)
        correct = " ".join(p.split("|")[0] for p in other["points"].splitlines())
        _, result = self.answer(other["id"], correct, "Ana")
        self.assertTrue(result["correct"])
        self.assertEqual(result["xp"], 0)

    def test_repeating_the_planted_error_is_not_correct(self):
        did = self.daily("2026-11-02")["id"]
        item = next(i for i in arena.DETECTIVE if i["id"] == did)
        _, result = self.answer(did, item["statement"], "Ana")
        self.assertFalse(result["correct"])
        self.assertEqual(result["xp"], 0)
        self.assertTrue(result["answer"].startswith("Not yet"))

    def test_incorrect_answer_does_not_reveal_the_statement_answer(self):
        did = self.daily("2026-11-02")["id"]
        _, result = self.answer(did, "I do not know")
        self.assertNotIn("Planted error", result["answer"])

    def test_streak_grows_over_consecutive_days_and_resets_after_a_gap(self):
        for day in ("2026-11-02", "2026-11-03", "2026-11-04"):
            did = self.daily(day)["id"]
            item = next(i for i in arena.DETECTIVE if i["id"] == did)
            correct = " ".join(p.split("|")[0] for p in item["points"].splitlines())
            self.answer(did, correct, "Ana")
        self.assertEqual(self.call("GET", "/api/arena/profile/Ana")[1]["streak"], 3)
        did = self.daily("2026-11-07")["id"]
        item = next(i for i in arena.DETECTIVE if i["id"] == did)
        correct = " ".join(p.split("|")[0] for p in item["points"].splitlines())
        self.answer(did, correct, "Ana")
        profile = self.call("GET", "/api/arena/profile/Ana")[1]
        self.assertEqual(profile["streak"], 1)
        self.assertEqual(profile["best_streak"], 3)

    def test_seven_day_streak_bonus(self):
        total = 0
        for d in range(1, 8):
            did = self.daily("2026-11-%02d" % d)["id"]
            item = next(i for i in arena.DETECTIVE if i["id"] == did)
            correct = " ".join(p.split("|")[0] for p in item["points"].splitlines())
            total += self.answer(did, correct, "Ana")[1]["xp"]
        self.assertEqual(total, 140)
        self.assertEqual(self.call("GET", "/api/arena/profile/Ana")[1]["xp"], 290)


if __name__ == "__main__":
    unittest.main()
