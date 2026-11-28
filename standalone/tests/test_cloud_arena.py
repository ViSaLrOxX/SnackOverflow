import os
import unittest

from tests.test_arena import ArenaBase, KP, LECT


class Cloudy(ArenaBase):
    def setUp(self):
        super().setUp()
        os.environ.update({"GEMINI_API_KEY": "gk", "GEMINI_BASE_URL": self.fake.url,
                           "OPENROUTER_API_KEY": "or-test", "OPENROUTER_BASE_URL": self.fake.url})

    def sent(self):
        return [c for c in self.fake.calls if ":generateContent" in c[0]]

    def tearDown(self):
        self.assertEqual([c for c in self.fake.calls if "chat/completions" in c[0]], [])
        super().tearDown()

    def interview(self, **kw):
        body = {"name": "Ana", "kind": "technical", "count": 1}
        body.update(kw)
        return self.call("POST", "/api/interviews", body)


class Interview(Cloudy):
    def test_no_consent_no_call(self):
        _, i = self.interview()
        _, r = self.call("POST", "/api/interviews/%s/answer" % i["id"], {"text": "A queue is first in first out."})
        self.assertEqual(r["feedback"]["engine"], "offline")
        self.assertEqual(self.sent(), [])

    def test_consent_needs_names(self):
        self.assertEqual(self.interview(cloud_consent=True)[0], 400)

    def test_model_scores_and_log(self):
        _, i = self.interview(cloud_consent=True, consent_names=["Ana"])
        _, r = self.call("POST", "/api/interviews/%s/answer" % i["id"], {"text": "A queue is first in first out."})
        f = r["feedback"]
        self.assertEqual(f["engine"], "gemini")
        self.assertEqual(f["scores"], {"clarity": 4, "relevance": 5, "reasoning": 3, "accuracy": 4})
        self.assertEqual(f["follow_up"], "Model follow-up?")
        self.assertEqual(f["notes"][0], "Model note.")
        self.assertEqual(len(self.sent()), 1)
        _, eg = self.call("GET", "/api/arena/egress/%s" % i["id"])
        self.assertEqual(eg["egress"][0]["service"], "gemini")

    def test_failure_falls_back(self):
        self.fake.gemini_mode = "fail"
        _, i = self.interview(cloud_consent=True, consent_names=["Ana"])
        _, r = self.call("POST", "/api/interviews/%s/answer" % i["id"], {"text": "A queue is first in first out."})
        self.assertEqual(r["feedback"]["engine"], "offline")
        self.assertIn("offline rules", r["feedback"]["cloud_note"])

    def test_offline_only_blocks(self):
        os.environ["WHISPER_OFFLINE_ONLY"] = "1"
        _, i = self.interview(cloud_consent=True, consent_names=["Ana"])
        _, r = self.call("POST", "/api/interviews/%s/answer" % i["id"], {"text": "x y z"})
        self.assertEqual(r["feedback"]["engine"], "offline")
        self.assertEqual(self.sent(), [])


class Duel(Cloudy):
    def test_coaching_per_player(self):
        _, d = self.call("POST", "/api/duels", {"title": "Heat", "key_points": KP, "cloud_consent": True, "consent_names": ["Ana", "Ben"]})
        self.call("POST", "/api/duels/%s/submit" % d["id"], {"player": "Ana", "text": LECT})
        self.call("POST", "/api/duels/%s/submit" % d["id"], {"player": "Ben", "text": "It makes heat."})
        _, a = self.call("GET", "/api/duels/%s?player=Ana" % d["id"])
        self.assertEqual(a["feedback"]["coach"], {"text": "Model coaching.", "engine": "gemini"})
        self.assertEqual(len(self.sent()), 2)
        prompts = [c[1].decode() for c in self.sent()]
        self.assertEqual(sum("It makes heat." in p for p in prompts), 1)
        self.assertFalse(any("It makes heat." in p and "Their explanation: " + LECT in p for p in prompts))

    def test_duel_without_consent(self):
        _, d = self.call("POST", "/api/duels", {"title": "Heat", "key_points": KP})
        self.call("POST", "/api/duels/%s/submit" % d["id"], {"player": "Ana", "text": LECT})
        self.call("POST", "/api/duels/%s/submit" % d["id"], {"player": "Ben", "text": LECT})
        _, a = self.call("GET", "/api/duels/%s?player=Ana" % d["id"])
        self.assertEqual(a["feedback"]["coach"]["engine"], "offline")
        self.assertEqual(self.sent(), [])


class Boss(Cloudy):
    def test_follow_up_from_model_and_fallback(self):
        _, b = self.call("POST", "/api/boss", {"name": "Ana", "cloud_consent": True, "consent_names": ["Ana"]})
        _, t = self.call("POST", "/api/boss/%s/answer" % b["id"], {"player": "Ana", "text": "A heat pump moves heat instead of converting work directly into heat."})
        last = t["turns"][-1]
        self.assertEqual(last["follow_up"], "Model boss follow-up?")
        self.assertEqual(last["engine"], "gemini")
        self.fake.gemini_mode = "fail"
        _, t2 = self.call("POST", "/api/boss/%s/answer" % b["id"], {"player": "Ana", "text": "Something unrelated."})
        self.assertIsNone(t2["turns"][-1]["follow_up"])
        self.assertTrue(t2["turns"][-1]["hint"])

    def test_boss_offline_has_hint_only(self):
        _, b = self.call("POST", "/api/boss", {"name": "Ana"})
        _, t = self.call("POST", "/api/boss/%s/answer" % b["id"], {"player": "Ana", "text": "No idea."})
        self.assertIsNone(t["turns"][-1]["follow_up"])
        self.assertEqual(self.sent(), [])


class Translate(Cloudy):
    def test_model_translation_needs_consent_and_is_flagged(self):
        sid = self.make(fill=False)
        texts = [LECT, "Una bomba de calor mueve el calor.", "x", "x", "x"]
        for i, t in enumerate(texts):
            self.call("PUT", "/api/sessions/%s/steps/%d/transcript" % (sid, i), {"text": t})
        langs = ["en", "es", "en", "en", "en"]
        _, a = self.call("POST", "/api/sessions/%s/multilingual" % sid, {"langs": langs})
        self.assertEqual(a["flags"][0]["method"], "offline glossary")
        self.assertEqual(self.sent(), [])
        self.call("POST", "/api/sessions/%s/consent" % sid, {"names": ["Ana"], "gemini": True})
        _, b = self.call("POST", "/api/sessions/%s/multilingual" % sid, {"langs": langs})
        f = b["flags"][0]
        self.assertTrue(f["method"].startswith("model translation"))
        self.assertEqual(f["status"], "needs review")
        self.assertIn("one word unclear", f["reasons"])
        self.assertEqual(len(self.sent()), 1)

    def test_translation_failure_falls_back_to_glossary(self):
        self.fake.gemini_mode = "fail"
        sid = self.make(fill=False)
        for i, t in enumerate([LECT, "Una bomba de calor mueve el calor.", "x", "x", "x"]):
            self.call("PUT", "/api/sessions/%s/steps/%d/transcript" % (sid, i), {"text": t})
        self.call("POST", "/api/sessions/%s/consent" % sid, {"names": ["Ana"], "gemini": True})
        _, r = self.call("POST", "/api/sessions/%s/multilingual" % sid, {"langs": ["en", "es", "en", "en", "en"]})
        self.assertEqual(r["flags"][0]["method"], "offline glossary")
        self.assertIn("glossary was used", " ".join(r["flags"][0]["reasons"]))


if __name__ == "__main__":
    unittest.main()
