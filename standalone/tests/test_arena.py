import unittest

from tests.test_api import Base
from whisperchain import arena

KP = ("A heat pump moves heat from a cold place to a warm place | wrong: creates heat, makes heat\n"
      "It needs electricity to move heat against its natural direction\n"
      "Heat naturally flows from hot to cold without help")
LECT = ("A heat pump moves heat from a cold place to a warm place. It needs electricity to move heat against its "
        "natural direction. Heat naturally flows from hot to cold without help.")


class ArenaBase(Base):
    def setUp(self):
        super().setUp()
        arena._today_override.append("2026-11-02")

    def tearDown(self):
        arena._today_override.clear()
        super().tearDown()

    def room(self, vis="private", students=3):
        code, r = self.call("POST", "/api/rooms", {"host": "Dr Rao", "title": "Heat", "key_points": KP, "students": students, "visibility": vis})
        self.assertEqual(code, 201)
        return r["code"]

    def say(self, code, name, seat, text):
        return self.call("POST", "/api/rooms/%s/seats/%d" % (code, seat), {"name": name, "transcript": text})

    def day(self, d):
        arena._today_override.append(d)


class Rooms(ArenaBase):
    def test_full_group_chain_hears_only_previous(self):
        code = self.room()
        self.assertEqual(len(code), 6)
        self.assertEqual(self.call("POST", "/api/rooms/%s/join" % code, {"name": "Ana"})[1]["seat"], 1)
        self.assertEqual(self.call("POST", "/api/rooms/%s/join" % code, {"name": "Ben"})[1]["seat"], 2)
        self.assertEqual(self.call("POST", "/api/rooms/%s/join" % code, {"name": "ana"})[1]["seat"], 1)
        self.assertEqual(self.call("POST", "/api/rooms/%s/join" % code, {"name": "Cy"})[1]["seat"], 3)
        self.assertEqual(self.call("POST", "/api/rooms/%s/join" % code, {"name": "Di"})[0], 400)
        _, t = self.call("GET", "/api/rooms/%s/turn?name=Ana" % code)
        self.assertFalse(t["can_record"])
        self.assertIsNone(t["previous"])
        self.assertEqual(self.say(code, "Ana", 1, "x")[0], 400)
        self.assertEqual(self.say(code, "Ben", 0, LECT)[0], 403)
        self.assertEqual(self.say(code, "Dr Rao", 0, LECT)[0], 200)
        _, t = self.call("GET", "/api/rooms/%s/turn?name=Ana" % code)
        self.assertEqual(t["previous"], LECT)
        _, t2 = self.call("GET", "/api/rooms/%s/turn?name=Ben" % code)
        self.assertIsNone(t2["previous"])
        self.say(code, "Ana", 1, "A heat pump moves heat from cold to warm using electricity.")
        self.say(code, "Ben", 2, "A heat pump makes heat using electricity.")
        _, view = self.say(code, "Cy", 3, "It is a heater.")
        self.assertTrue(view["done"])
        _, v = self.call("GET", "/api/rooms/%s" % code)
        self.assertTrue(v["session"])
        _, doc = self.call("GET", "/api/sessions/%s" % v["session"])
        self.assertEqual(doc["analysis"]["points"][0]["first_change"]["step"], 2)
        _, prof = self.call("GET", "/api/arena/profile/ana")
        self.assertEqual(prof["xp"], 30)
        _, host = self.call("GET", "/api/arena/profile/dr-rao")
        self.assertEqual(host["xp"], 30)
        self.assertEqual(self.say(code, "Cy", 3, "again")[0], 400)

    def test_unfinished_room_hides_session_and_other_audio(self):
        code = self.room()
        self.call("POST", "/api/rooms/%s/join" % code, {"name": "Ana"})
        _, v = self.call("GET", "/api/rooms/%s" % code)
        self.assertIsNone(v["session"])
        self.assertEqual(self.call("GET", "/api/rooms/%s/seats/0/audio?name=Ana" % code)[0], 404)
        self.assertEqual(self.call("GET", "/api/rooms/%s/seats/2/audio?name=Ana" % code)[0], 403)

    def test_public_listing_and_unknown(self):
        pub = self.room("public")
        self.room("private")
        _, lst = self.call("GET", "/api/rooms")
        self.assertEqual([r["code"] for r in lst["rooms"]], [pub])
        self.assertEqual(self.call("GET", "/api/rooms/NOPE12")[0], 404)
        self.assertEqual(self.call("POST", "/api/rooms", {"host": "", "key_points": KP})[0], 400)
        self.assertEqual(self.call("POST", "/api/rooms", {"host": "x", "key_points": KP, "visibility": "secret"})[0], 400)

    def test_lowercase_code_works(self):
        code = self.room()
        self.assertEqual(self.call("GET", "/api/rooms/%s" % code.lower())[0], 200)


class Doppelganger(ArenaBase):
    def test_ai_fills_are_labelled_and_revealed(self):
        code = self.room(students=4)
        self.call("POST", "/api/rooms/%s/join" % code, {"name": "Ana"})
        self.say(code, "Dr Rao", 0, LECT)
        self.say(code, "Ana", 1, "A heat pump moves heat from cold to warm using electricity.")
        self.assertEqual(self.call("POST", "/api/rooms/%s/doppelganger" % code, {"name": "Ana"})[0], 403)
        code2, r = self.call("POST", "/api/rooms/%s/doppelganger" % code, {"name": "Dr Rao", "fill_all": True})
        self.assertEqual(code2, 200)
        self.assertEqual(r["filled"], [2, 3, 4])
        self.assertTrue(r["room"]["done"])
        labels = [s["ai"] for s in r["room"]["seats"]]
        self.assertEqual(labels[0:2], [None, None])
        self.assertTrue(all(l == "AI participant (Doppelganger)" for l in labels[2:]))
        _, rev = self.call("GET", "/api/rooms/%s/reveal" % code)
        self.assertEqual([a["step"] for a in rev["ai_participants"]], [2, 3, 4])
        self.assertTrue(all(a["planted"] for a in rev["ai_participants"]))
        _, doc = self.call("GET", "/api/sessions/%s" % rev["session"])
        self.assertEqual(doc["steps"][2]["source"], "doppelganger")
        _, prof = self.call("GET", "/api/arena/profile/ana")
        self.assertEqual(prof["xp"], 30)

    def test_reveal_blocked_until_done_and_seat_held(self):
        code = self.room()
        self.call("POST", "/api/rooms/%s/join" % code, {"name": "Ana"})
        self.assertEqual(self.call("GET", "/api/rooms/%s/reveal" % code)[0], 400)
        self.say(code, "Dr Rao", 0, LECT)
        c, e = self.call("POST", "/api/rooms/%s/doppelganger" % code, {"name": "Dr Rao"})
        self.assertEqual(c, 400)
        self.assertIn("Ana", e["error"])

    def test_every_pattern(self):
        pts = [{"wrong": ["creates heat"]}]
        for pat in arena.PATTERNS:
            text, planted = arena.make_ai_text(LECT, pat, pts)
            self.assertTrue(text and planted)
            self.assertNotEqual(text, LECT)
        self.assertIn("creates heat", arena.make_ai_text(LECT, "incorrect_assumption", pts)[0])
        self.assertLessEqual(len(arena.make_ai_text(LECT, "oversimplification", pts)[0].split()), 9)
        with self.assertRaises(ValueError):
            arena.make_ai_text(LECT, "nope", pts)


class Dna(ArenaBase):
    def test_dna_reverse_and_xp(self):
        sid = self.make()
        self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        _, d = self.call("GET", "/api/sessions/%s/dna" % sid)
        self.assertEqual(len(d["labels"]), len(d["rows"][0]["cells"]))
        self.assertTrue(set(d["rows"][0]["cells"]) <= {"retained", "partial", "omitted", "distorted"})
        self.assertIsNone(d["repair"])
        _, bad = self.call("POST", "/api/sessions/%s/reverse" % sid, {"text": "A heat pump makes heat.", "name": "Ana"})
        self.assertFalse(bad["improved"])
        self.assertEqual(bad["xp"], 0)
        good = "A heat pump moves heat from a cold place to a warm place. It needs electricity to move heat against its natural direction. Heat naturally flows from hot to cold without help."
        _, ok = self.call("POST", "/api/sessions/%s/reverse" % sid, {"text": good, "name": "Ana"})
        self.assertTrue(ok["improved"])
        self.assertEqual(ok["recovered"], ok["total"])
        self.assertEqual(ok["xp"], 50)
        _, prof = self.call("GET", "/api/arena/profile/ana")
        self.assertEqual(prof["xp"], 50)
        self.assertEqual(self.call("POST", "/api/sessions/%s/reverse" % sid, {"text": ""})[0], 400)
        self.call("POST", "/api/sessions/%s/repair" % sid, {"text": good})
        _, d2 = self.call("GET", "/api/sessions/%s/dna" % sid)
        self.assertEqual(d2["repair"]["recovered"], d2["repair"]["total"])
        self.assertEqual(d2["rows"][0]["repair"], "retained")

    def test_dna_needs_analysis(self):
        sid = self.make(fill=False)
        self.assertEqual(self.call("GET", "/api/sessions/%s/dna" % sid)[0], 400)


class RoomRepairs(ArenaBase):
    def test_only_people_with_a_seat_can_rebuild_a_room_chain(self):
        code = self.room()
        self.call("POST", "/api/rooms/%s/join" % code, {"name": "Ana"})
        self.say(code, "Dr Rao", 0, LECT)
        self.say(code, "Ana", 1, "A heat pump makes heat.")
        self.call("POST", "/api/rooms/%s/doppelganger" % code, {"name": "Dr Rao", "fill_all": True})
        _, rev = self.call("GET", "/api/rooms/%s/reveal" % code)
        url = "/api/sessions/%s/reverse" % rev["session"]
        good = "A heat pump moves heat from a cold place to a warm place. It needs electricity to move heat against its natural direction. Heat naturally flows from hot to cold without help."
        status, error = self.call("POST", url, {"text": good, "name": "Eve"})
        self.assertEqual(status, 403)
        self.assertIn("no seat", error["error"])
        _, eve = self.call("GET", "/api/arena/profile/eve")
        self.assertEqual(eve["xp"], 0)
        self.assertEqual(self.call("POST", url, {"text": good})[0], 403)
        status, ana = self.call("POST", url, {"text": good, "name": "ana"})
        self.assertEqual((status, ana["xp"]), (200, 50))

    def test_a_private_chain_without_a_room_still_scores(self):
        sid = self.make()
        self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        doc = self.srv.app.store.get(sid)
        doc["private"] = True
        self.srv.app.store.save(doc)
        status, _ = self.call("POST", "/api/sessions/%s/reverse" % sid, {"text": LECT, "name": "Ana"})
        self.assertEqual(status, 200)


class Multilingual(ArenaBase):
    def test_translation_and_flags(self):
        sid = self.make(fill=False)
        texts = [LECT,
                 "Una bomba de calor mueve el calor del lugar frio al lugar caliente y usa electricidad.",
                 "La pompe crée de la chaleur avec l'électricité pour le compresseur zorglub quux blorp flib snarf.",
                 "Die Wärmepumpe erzeugt Wärme und nutzt Strom.",
                 "Hello there friend."]
        for i, t in enumerate(texts):
            self.call("PUT", "/api/sessions/%s/steps/%d/transcript" % (sid, i), {"text": t})
        c, r = self.call("POST", "/api/sessions/%s/multilingual" % sid, {"langs": ["en", "es", "fr", "de", "en"]})
        self.assertEqual(c, 200)
        by = {f["step"]: f for f in r["flags"]}
        self.assertEqual(by[1]["status"], "ok")
        self.assertIn("heat", by[1]["translation"])
        self.assertEqual(by[2]["status"], "needs review")
        self.assertIn("zorglub", by[2]["unknown"])
        self.assertEqual(by[3]["lang"], "de")
        p1 = r["analysis"]["points"][0]
        self.assertEqual(len(p1["steps"]), 5)
        self.assertEqual(self.call("POST", "/api/sessions/%s/multilingual" % sid, {"langs": ["en"]})[0], 400)
        self.assertEqual(self.call("POST", "/api/sessions/%s/multilingual" % sid, {"langs": ["en", "xx", "en", "en", "en"]})[0], 400)

    def test_ai_findings_at_flagged_step_are_marked_uncertain(self):
        sid = self.make(fill=False)
        texts = [LECT, "zorg quux blorp", "heat moves", "heat moves", "heat moves"]
        for i, t in enumerate(texts):
            self.call("PUT", "/api/sessions/%s/steps/%d/transcript" % (sid, i), {"text": t})
        _, r = self.call("POST", "/api/sessions/%s/multilingual" % sid, {"langs": ["en", "es", "en", "en", "en"]})
        fc = [p["first_change"] for p in r["analysis"]["points"] if p["first_change"]]
        self.assertTrue(any(f.get("uncertain") for f in fc))


class Duels(ArenaBase):
    def test_duel_feedback_and_improvement_xp(self):
        _, d = self.call("POST", "/api/duels", {"title": "Heat", "key_points": KP})
        did = d["id"]
        good = LECT
        weak = "A heat pump makes heat using electricity."
        self.assertEqual(self.call("POST", "/api/duels/%s/submit" % did, {"player": "Ana", "text": weak})[1]["waiting"], True)
        self.assertEqual(self.call("POST", "/api/duels/%s/submit" % did, {"player": "Ana", "text": weak})[0], 400)
        self.call("POST", "/api/duels/%s/submit" % did, {"player": "Ben", "text": good})
        self.assertEqual(self.call("POST", "/api/duels/%s/submit" % did, {"player": "Cy", "text": good})[0], 400)
        _, a = self.call("GET", "/api/duels/%s?player=Ana" % did)
        self.assertTrue(a["done"])
        self.assertNotIn(good, str(a))
        self.assertLess(a["you"]["score"], 0.5)
        self.assertTrue(a["feedback"]["worth_asking_your_opponent_about"])
        _, b = self.call("GET", "/api/duels/%s?player=Ben" % did)
        self.assertEqual(b["you"]["score"], 1.0)
        self.assertEqual(self.call("GET", "/api/arena/profile/ben")[1]["xp"], 0)
        _, d2 = self.call("POST", "/api/duels", {"title": "Heat", "key_points": KP})
        self.call("POST", "/api/duels/%s/submit" % d2["id"], {"player": "Ana", "text": good})
        self.call("POST", "/api/duels/%s/submit" % d2["id"], {"player": "Ben", "text": good})
        self.assertEqual(self.call("GET", "/api/arena/profile/ana")[1]["xp"], 40)
        self.assertEqual(self.call("GET", "/api/arena/profile/ben")[1]["xp"], 0)

    def test_duel_unknown_and_validation(self):
        self.assertEqual(self.call("GET", "/api/duels/zzz")[0], 404)
        self.assertEqual(self.call("POST", "/api/duels", {"title": "x", "key_points": ""})[0], 400)


class Interview(ArenaBase):
    def run_one(self, **kw):
        body = {"name": "Ana", "kind": "technical", "count": 2}
        body.update(kw)
        c, i = self.call("POST", "/api/interviews", body)
        self.assertEqual(c, 201)
        return i

    def test_full_interview_and_xp(self):
        i = self.run_one()
        self.assertNotIn("time_limit_seconds", i)
        good = ("A heat pump moves heat from a cold place to a warm place, because the compressor does electrical work. "
                "Therefore the heat delivered is more than the electricity used.")
        _, r = self.call("POST", "/api/interviews/%s/answer" % i["id"], {"text": good})
        self.assertGreaterEqual(r["feedback"]["scores"]["accuracy"], 3)
        self.assertGreaterEqual(r["feedback"]["scores"]["reasoning"], 2)
        self.assertEqual(r["interview"]["answered"], 1)
        _, r2 = self.call("POST", "/api/interviews/%s/answer" % i["id"], {"text": "Um, like, basically a queue."})
        self.assertTrue(r2["interview"]["done"])
        self.assertLess(r2["feedback"]["scores"]["accuracy"], r["feedback"]["scores"]["accuracy"])
        self.assertTrue(r2["feedback"]["follow_up"])
        s = r2["interview"]["summary"]
        self.assertTrue(s["exercises"])
        self.assertIn("not a prediction", s["note"])
        self.assertEqual(self.call("GET", "/api/arena/profile/ana")[1]["xp"], 50)
        self.assertEqual(self.call("POST", "/api/interviews/%s/answer" % i["id"], {"text": "more"})[0], 400)

    def test_pressure_mode_and_exit(self):
        i = self.run_one(pressure=True, difficulty="hard")
        self.assertEqual(i["time_limit_seconds"], 40)
        self.assertIn("interruption", i)
        _, r = self.call("POST", "/api/interviews/%s/answer" % i["id"], {"text": "A stack is last in first out.", "seconds": 75})
        self.assertIn("nothing is deducted", r["feedback"]["over_time"])
        _, ex = self.call("POST", "/api/interviews/%s/exit-pressure" % i["id"])
        self.assertFalse(ex["pressure"])
        self.assertNotIn("time_limit_seconds", ex)

    def test_every_kind_and_validation(self):
        for kind in arena.BANK:
            i = self.run_one(kind=kind, count=1)
            self.assertTrue(i["question"])
        self.assertEqual(self.call("POST", "/api/interviews", {"name": "A", "kind": "zzz"})[0], 400)
        self.assertEqual(self.call("POST", "/api/interviews", {"name": "A", "difficulty": "zzz"})[0], 400)
        self.assertEqual(self.call("POST", "/api/interviews", {"name": ""})[0], 400)
        self.assertEqual(self.call("GET", "/api/interviews/nope")[0], 404)

    def test_scoring_is_deterministic_and_bounded(self):
        q = arena.BANK["technical"][0]
        a = arena.interview_feedback(q, "x", "technical")
        b = arena.interview_feedback(q, "x", "technical")
        self.assertEqual(a, b)
        self.assertTrue(all(1 <= v <= 5 for v in a["scores"].values()))


class Boss(ArenaBase):
    ANSWER = ("A heat pump moves heat instead of converting work directly into heat. The heat delivered equals the work input "
              "plus the heat taken from the cold source. Coefficient of performance is the heat delivered divided by the work input.")

    def test_solo_battle(self):
        _, b = self.call("POST", "/api/boss", {"name": "Ana"})
        self.assertEqual(b["boss"], "Entropy Dragon")
        self.assertEqual(b["hp"], 100)
        _, t1 = self.call("POST", "/api/boss/%s/answer" % b["id"], {"player": "Ana", "text": "A heat pump creates heat from electricity."})
        self.assertEqual(t1["hp"], 100)
        self.assertTrue(t1["turns"][0]["wrong"])
        _, t2 = self.call("POST", "/api/boss/%s/answer" % b["id"], {"player": "Ana", "text": "A heat pump moves heat instead of converting work directly into heat."})
        self.assertLess(t2["hp"], 100)
        self.assertFalse(t2["won"])
        _, t3 = self.call("POST", "/api/boss/%s/answer" % b["id"], {"player": "Ana", "text": self.ANSWER})
        self.assertEqual(t3["hp"], 0)
        self.assertTrue(t3["won"])
        self.assertEqual(self.call("GET", "/api/arena/profile/ana")[1]["xp"], 60)
        self.assertEqual(self.call("POST", "/api/boss/%s/answer" % b["id"], {"player": "Ana", "text": "again"})[0], 400)

    def attack(self, battle, player, text):
        return self.call("POST", "/api/boss/%s/answer" % battle["id"], {"player": player, "text": text})

    def xp(self, name):
        return self.call("GET", "/api/arena/profile/" + name)[1]["xp"]

    def test_coop_pays_group_challenge_to_those_who_landed_a_hit(self):
        _, b = self.call("POST", "/api/boss", {"players": ["Ana", "Ben", "Cy"]})
        self.assertTrue(b["coop"])
        self.assertEqual(self.attack(b, "Di", "x")[0], 403)
        _, first = self.attack(b, "Ana", "A heat pump moves heat instead of converting work directly into heat.")
        self.attack(b, "Cy", "I have no idea.")
        _, last = self.attack(b, "Ben", self.ANSWER)
        self.assertEqual((self.xp("ana"), self.xp("ben"), self.xp("cy")), (100, 100, 0))
        self.assertEqual(sum(t["damage"] for t in last["turns"]), 100)
        self.assertEqual(first["hp"], 67)

    def test_listing_one_person_twice_is_still_a_solo_battle(self):
        _, b = self.call("POST", "/api/boss", {"players": ["Ana", "ana ", "ANA"]})
        self.assertEqual((b["coop"], b["players"]), (False, ["Ana"]))
        self.attack(b, "Ana", self.ANSWER)
        self.assertEqual(self.xp("ana"), 60)

    def test_a_team_where_only_one_person_fought_gets_the_solo_reward(self):
        _, b = self.call("POST", "/api/boss", {"players": ["Ana", "Ben"]})
        self.attack(b, "Ben", self.ANSWER)
        self.assertEqual((self.xp("ana"), self.xp("ben")), (0, 60))

    def test_player_names_must_contain_a_letter_or_digit(self):
        self.assertEqual(self.call("POST", "/api/boss", {"players": ["Ana", "!!"]})[0], 400)
        self.assertEqual(self.call("POST", "/api/rooms", {"host": "??", "key_points": KP})[0], 400)
        code = self.room()
        self.assertEqual(self.call("POST", "/api/rooms/%s/join" % code, {"name": "..."})[0], 400)

    def test_gap_boss_from_session(self):
        sid = self.make()
        self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        c, b = self.call("POST", "/api/boss", {"name": "Ana", "session": sid})
        self.assertEqual(c, 201)
        self.assertEqual(b["boss"], "The Drift Wraith")
        sid2 = self.make(fill=False)
        self.assertEqual(self.call("POST", "/api/boss", {"name": "Ana", "session": sid2})[0], 400)
        self.assertEqual(self.call("POST", "/api/boss", {"name": ""})[0], 400)


class Detective(ArenaBase):
    def test_daily_challenge_once_per_day(self):
        _, d = self.call("GET", "/api/arena/daily")
        item = [i for i in arena.DETECTIVE if i["id"] == d["id"]][0]
        right = {"d1": "Current is conserved around a series circuit and resistors dissipate energy as heat.",
                 "d2": "A heat pump moves existing heat. The heat delivered can exceed the electrical work put in, so coefficient of performance can be above one.",
                 "d3": "In a vacuum all objects fall with the same acceleration. Air resistance causes the difference seen in air."}[item["id"]]
        _, wrong = self.call("POST", "/api/arena/detective/%s/answer" % item["id"], {"name": "Ana", "text": "I do not know."})
        self.assertFalse(wrong["correct"])
        _, ok = self.call("POST", "/api/arena/detective/%s/answer" % item["id"], {"name": "Ana", "text": right})
        self.assertTrue(ok["correct"])
        self.assertEqual(ok["xp"], 20)
        _, again = self.call("POST", "/api/arena/detective/%s/answer" % item["id"], {"name": "Ana", "text": right})
        self.assertEqual(again["xp"], 0)
        self.assertEqual(self.call("POST", "/api/arena/detective/zz/answer", {"text": "x"})[0], 404)


class Names(ArenaBase):
    def test_names_in_any_language_are_kept_apart(self):
        a = arena.Arena(self.srv.app)
        for name in ("Zo\u00eb", "Zo", "\u674e\u96f7", "\u0935\u093f\u0936\u093e\u0932"):
            self.assertEqual(a.award(name, "mock_interview", "first"), 50, name)
        self.assertEqual(arena.slug("Ana  de_Souza!"), "ana-de-souza")
        self.assertEqual(arena.slug("Zoe\u0308"), arena.slug("Zo\u00eb"))

    def test_a_profile_saved_under_the_old_key_is_still_found(self):
        a = arena.Arena(self.srv.app)
        old = dict(a.profile("Jo"), key="jos", name="Jos\u00e9", xp=70)
        self.srv.app.store.doc_put("profile", "jos", old)
        self.assertEqual(a.profile("jos\u00e9")["xp"], 70)
        self.assertEqual(a.profile("Jos\u00e8")["xp"], 0)

    def test_a_duel_on_a_punctuation_or_non_latin_topic_finishes(self):
        for title in ("???", "\u70ed\u6cf5"):
            _, d = self.call("POST", "/api/duels", {"title": title, "key_points": KP})
            for name in ("Ana", "Ben"):
                self.assertEqual(self.call("POST", "/api/duels/%s/submit" % d["id"], {"player": name, "text": LECT})[0], 200)
            self.assertTrue(self.call("GET", "/api/duels/%s" % d["id"])[1]["done"])


class ManyRecords(ArenaBase):
    def test_leaderboards_and_seat_checks_reach_past_two_hundred_records(self):
        code = self.room()
        for name, seat, text in (("Dr Rao", 0, LECT), ("Ana", 1, LECT), ("Ben", 2, LECT), ("Cy", 3, LECT)):
            if seat:
                self.call("POST", "/api/rooms/%s/join" % code, {"name": name})
            self.say(code, name, seat, text)
        sid = self.call("GET", "/api/rooms/" + code)[1]["session"]
        a = self.srv.app.arena
        a.award("Early", "group_challenge", "e", code)
        self.call("POST", "/api/arena/profile", {"name": "Early", "opt_in": True})
        for n in range(205):
            self.srv.app.store.doc_put("profile", "p%d" % n, a.profile("p%d" % n))
            self.srv.app.store.doc_put("room", "R%d" % n, {"code": "R%d" % n, "session": "none"})
        _, board = self.call("GET", "/api/arena/leaderboard")
        self.assertEqual([r["name"] for r in board["individual"]], ["Early"])
        self.assertEqual(len(board["groups"]), 1)
        status, _ = self.call("POST", "/api/sessions/%s/reverse" % sid, {"name": "Stranger", "text": LECT})
        self.assertEqual(status, 403)


class XpStreaksBoard(ArenaBase):
    def test_table_matches_readme(self):
        _, t = self.call("GET", "/api/arena/xp-table")
        for k, v in {"daily_challenge": 20, "chain_participation": 30, "knowledge_repair": 50, "mock_interview": 50,
                     "improvement": 40, "group_challenge": 100, "seven_day_streak": 150}.items():
            self.assertEqual(t["xp"][k], v)

    def test_streak_and_seven_day_bonus(self):
        a = arena.Arena(self.srv.app)
        base = __import__("datetime").date(2026, 11, 1)
        total = 0
        for n in range(7):
            arena._today_override.append((base + __import__("datetime").timedelta(days=n)).isoformat())
            total += a.award("Streaky", "chain_participation", "r%d" % n)
        p = a.profile("Streaky")
        self.assertEqual(p["streak"], 7)
        self.assertEqual(p["xp"], 7 * 30 + 150)
        self.assertIn("streak_7", p["badges"])
        self.assertIn("first_chain", p["badges"])
        arena._today_override.append("2026-11-10")
        a.award("Streaky", "chain_participation", "later")
        self.assertEqual(a.profile("Streaky")["streak"], 1)
        self.assertEqual(a.profile("Streaky")["best_streak"], 7)

    def test_dedupe_and_daily_cap(self):
        a = arena.Arena(self.srv.app)
        self.assertEqual(a.award("Pat", "chain_participation", "same"), 30)
        self.assertEqual(a.award("Pat", "chain_participation", "same"), 0)
        got = [a.award("Pat", "chain_participation", "n%d" % i) for i in range(10)]
        self.assertEqual(sum(1 for g in got if g), arena.DEFAULT_CAP - 1)

    def test_leaderboard_is_opt_in_and_ranked(self):
        a = arena.Arena(self.srv.app)
        a.award("Ana", "group_challenge", "x", "ROOM1")
        a.award("Ben", "mock_interview", "y", "ROOM1")
        a.award("Cy", "mock_interview", "z")
        self.call("POST", "/api/arena/profile", {"name": "Ana", "opt_in": True})
        self.call("POST", "/api/arena/profile", {"name": "Ben", "opt_in": True})
        _, lb = self.call("GET", "/api/arena/leaderboard")
        self.assertEqual([r["name"] for r in lb["individual"]], ["Ana", "Ben"])
        self.assertEqual(lb["individual"][0]["rank"], 1)
        self.assertEqual(lb["groups"][0]["room"], "Private room")
        self.assertEqual(lb["groups"][0]["xp_per_member"], 75.0)

    def test_profile_validation(self):
        self.assertEqual(self.call("POST", "/api/arena/profile", {"name": " "})[0], 400)
        self.assertEqual(self.call("GET", "/api/arena/nothing")[0], 404)


if __name__ == "__main__":
    unittest.main()
