import unittest
from unittest import mock

from tests.test_arena import KP, LECT, ArenaBase
from whisperchain import arena, cloud


class RoomEdges(ArenaBase):
    def post(self, path, body):
        return self.call("POST", path, body)

    def test_requests_that_are_refused(self):
        code = self.room()
        self.assertEqual(self.post("/api/rooms/%s/join" % code, {"name": " "})[0], 400)
        self.assertEqual(self.call("GET", "/api/rooms/%s/turn?name=Nobody" % code)[0], 403)
        self.assertEqual(self.say(code, "Dr Rao", 0, " ")[0], 400)
        self.assertEqual(self.say(code, "Dr Rao", 99, "text")[0], 400)
        self.assertEqual(self.post("/api/rooms/%s/seats/x" % code, {})[0], 400)
        self.assertEqual(self.call("GET", "/api/rooms/%s/seats/x/audio?name=Dr%%20Rao" % code)[0], 400)

    def test_codes_run_out(self):
        games = self.srv.app.arena
        with mock.patch.object(games.store, "doc_get", return_value={"taken": 1}):
            with self.assertRaisesRegex(ValueError, "room code"):
                games.new_code()

    def test_ai_fills_one_seat_then_refuses_when_full(self):
        code = self.room()
        def ai():
            return self.post("/api/rooms/%s/doppelganger" % code, {"name": "Dr Rao"})
        self.assertEqual(ai()[0], 400)
        self.say(code, "Dr Rao", 0, LECT)
        self.assertEqual(ai()[1]["filled"], [1])
        self.assertEqual(ai()[1]["filled"], [2])
        self.assertTrue(ai()[1]["room"]["done"])
        self.assertEqual(ai()[0], 400)


class CloudChoices(ArenaBase):
    keys = True

    def interview(self, **extra):
        return self.call("POST", "/api/interviews", dict({"name": "Ana", "count": 2}, **extra))

    def test_consent_choices(self):
        games = self.srv.app.arena
        yes = {"cloud_consent": True, "consent_names": ["Ana"]}
        self.assertIsNone(games.cloud_flag(dict(yes, cloud_providers=[])))
        self.assertTrue(games.cloud_flag(dict(yes, cloud_providers=None))["gemini"])
        for body in (dict(yes, cloud_providers="gemini"), {"cloud_consent": True}):
            with self.assertRaises(ValueError):
                games.cloud_flag(body)

    def test_interview_model_replies(self):
        _, made = self.interview(cloud_consent=True, consent_names=["Ana"], pressure=True, difficulty="hard")
        url = "/api/interviews/%s/answer" % made["id"]
        self.assertEqual(self.call("POST", url, {"text": " "})[0], 400)
        scores = {"clarity": 9, "relevance": 5, "reasoning": 3, "accuracy": 4}
        with mock.patch.object(cloud, "llm_json", return_value=scores):
            code, out = self.call("POST", url, {"text": "Because of this and that.", "seconds": "soon"})
        self.assertEqual(code, 200)
        self.assertIn("unusable", out["feedback"]["cloud_note"])
        self.assertNotIn("over_time", out["feedback"])
        with mock.patch.object(cloud, "llm_json", return_value=dict(scores, clarity=2, notes=" ", follow_up="")):
            code, out = self.call("POST", url, {"text": "Therefore it works.", "seconds": 500})
        self.assertEqual(out["feedback"]["scores"]["clarity"], 2)
        self.assertIn("over_time", out["feedback"])
        self.assertEqual(self.call("GET", "/api/interviews/%s" % made["id"])[1]["done"], True)

    def test_unknown_activities(self):
        for path in ("/api/interviews/nope/answer", "/api/interviews/nope/exit-pressure", "/api/boss/nope/answer"):
            self.assertEqual(self.call("POST", path, {"text": "x", "player": "p"})[0], 404, path)
        for path in ("/api/interviews/nope", "/api/boss/nope", "/api/arena/consent/boss/nope"):
            self.assertEqual(self.call("GET", path)[0], 404, path)
        for body, status in (({"kind": "x"}, 400), ({"kind": "boss", "id": "nope"}, 404)):
            self.assertEqual(self.call("POST", "/api/arena/mastra-log", body)[0], status)

    def test_lists_and_lookups(self):
        self.assertIn("technical", self.call("GET", "/api/interviews/kinds")[1]["kinds"])
        self.assertTrue(self.call("GET", "/api/arena/detective")[1]["items"])
        _, made = self.interview()
        self.assertEqual(self.call("GET", "/api/interviews/%s" % made["id"])[1]["id"], made["id"])
        self.assertEqual(self.call("POST", "/api/interviews/%s/exit-pressure" % made["id"], {})[1]["pressure"], False)
        _, boss = self.call("POST", "/api/boss", {"name": "Ana"})
        self.assertEqual(self.call("GET", "/api/boss/%s" % boss["id"])[1]["hp"], boss["hp"])


class BossEdges(ArenaBase):
    def test_new_battle_rules(self):
        self.assertEqual(self.call("POST", "/api/boss", {})[0], 400)
        self.assertEqual(self.call("POST", "/api/boss", {"players": ["p%d" % i for i in range(7)]})[0], 400)
        self.assertEqual(self.call("POST", "/api/boss", {"name": "Ana", "session": "nope"})[0], 400)
        _, session = self.call("POST", "/api/sessions", {"title": "Heat", "key_points": KP})
        for i in range(len(session["steps"])):
            self.call("PUT", "/api/sessions/%s/steps/%d/transcript" % (session["id"], i), {"text": LECT})
        self.call("POST", "/api/sessions/%s/analyze" % session["id"], {"engine": "offline"})
        code, body = self.call("POST", "/api/boss", {"name": "Ana", "session": session["id"]})
        self.assertEqual(code, 400)
        self.assertIn("no lost or distorted", body["error"])

    def test_empty_answer(self):
        _, boss = self.call("POST", "/api/boss", {"name": "Ana"})
        url = "/api/boss/%s/answer" % boss["id"]
        self.assertEqual(self.call("POST", url, {"player": "Ana", "text": " "})[0], 400)

    def test_reward_is_only_given_once(self):
        games = self.srv.app.arena
        _, boss = self.call("POST", "/api/boss", {"name": "Ana"})
        doc = games.store.doc_get("boss", boss["id"])
        doc["rewarded"] = True
        games.store.doc_put("boss", boss["id"], doc)
        answer = " ".join(p["text"] + "." for p in doc["points"])
        _, out = self.call("POST", "/api/boss/%s/answer" % boss["id"], {"player": "Ana", "text": answer})
        self.assertTrue(out["won"])
        self.assertEqual(self.call("GET", "/api/arena/profile/ana")[1]["xp"], 0)


class Routes(ArenaBase):
    def test_unknown_routes_are_not_found(self):
        for path in ("/api/duels/a/b/c", "/api/interviews/a/b/c", "/api/boss/a/b/c", "/api/rooms/a/b/c/d/e",
                     "/api/arena/nothing"):
            self.assertEqual(self.call("GET", path)[0], 404, path)

    def test_profile_without_changing_the_ranking_choice(self):
        code, profile = self.call("POST", "/api/arena/profile", {"name": "Ana"})
        self.assertEqual((code, profile["opt_in"]), (200, False))

    def test_easy_pressure_has_a_time_limit_but_no_interruption(self):
        _, easy = self.call("POST", "/api/interviews", {"name": "Ana", "pressure": True, "difficulty": "easy"})
        self.assertEqual(easy["time_limit_seconds"], 90)
        self.assertNotIn("interruption", easy)


class Translation(ArenaBase):
    keys = True

    def test_blank_model_translation_uses_the_glossary(self):
        sid = self.make(fill=False)
        steps = len(self.call("GET", "/api/sessions/%s" % sid)[1]["steps"])
        self.consent(sid)
        app = self.srv.app
        doc = app.store.get(sid)
        for step in doc["steps"]:
            step.update(transcript="la bomba mueve calor", source="browser")
        with mock.patch.object(cloud, "llm_json", return_value={"translation": "  "}):
            out = app.arena.multilingual(doc, {"langs": ["es"] * steps})
        reasons = out["flags"][0]["reasons"]
        self.assertTrue(any("translation failed" in r for r in reasons))
        self.assertTrue(any("speech recognition" in r for r in reasons))


    def test_confident_model_translation(self):
        sid = self.make(fill=False)
        steps = len(self.call("GET", "/api/sessions/%s" % sid)[1]["steps"])
        self.consent(sid)
        doc = self.srv.app.store.get(sid)
        for step in doc["steps"]:
            step.update(transcript="la bomba mueve calor", source="typed")
        with mock.patch.object(cloud, "llm_json", return_value={"translation": "the pump moves heat"}):
            out = self.srv.app.arena.multilingual(doc, {"langs": ["es"] * steps})
        self.assertEqual(out["flags"][0]["reasons"], ["machine translation, review before relying on it"])


class Scoring(unittest.TestCase):
    QUESTION = {"q": "Explain heat", "kw": ["heat"], "follow": "Why?"}

    def scores(self, text):
        return arena.interview_feedback(self.QUESTION, text, "technical")["scores"]

    def test_clarity_depends_on_sentence_length(self):
        long = " ".join(["heat"] * 40) + "."
        self.assertEqual(self.scores(long)["clarity"], 3)
        self.assertEqual(self.scores("Heat. Moves. Fast. Now.")["clarity"], 3)
        normal = "Heat moves from warm places to colder places over time. " * 2
        self.assertEqual(self.scores(normal)["clarity"], 5)


if __name__ == "__main__":
    unittest.main()
