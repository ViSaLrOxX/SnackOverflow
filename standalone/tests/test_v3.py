import os
import unittest

from tests.test_analysis import KP, CHAIN
from tests.test_api import Base
from whisperchain import analysis
from whisperchain.server import SAMPLE_DIR


class Locate(unittest.TestCase):
    def test_sentence_and_fraction(self):
        text = "First sentence here. A pump creates heat inside. Last bit."
        q, at = analysis.locate(text, "creates heat")
        self.assertEqual(q, "A pump creates heat inside.")
        self.assertAlmostEqual(at, text.find("creates heat") / len(text), places=2)

    def test_negated_phrase_and_missing(self):
        q, at = analysis.locate("It does not produce heat.", "not produce")
        self.assertIn("produce", q)
        self.assertEqual(analysis.locate("abc", "zzz"), (None, None))
        self.assertEqual(analysis.locate("abc", ""), (None, None))

    def test_first_change_carries_quote(self):
        res = analysis.analyze_offline(analysis.parse_key_points(KP), CHAIN)
        fc = res["points"][0]["first_change"]
        self.assertEqual(fc["quote"], "A heat pump makes heat using electricity.")
        self.assertGreaterEqual(fc["at"], 0)
        self.assertIsNone(res["points"][2]["first_change"]["quote"])


class SampleChain(Base):
    def test_sample_is_ready_to_open(self):
        code, d = self.call("POST", "/api/sample")
        self.assertEqual(code, 201)
        self.assertTrue(d["sample"])
        self.assertEqual(len(d["steps"]), 4)
        self.assertTrue(all(s["has_audio"] and s["duration"] > 3 for s in d["steps"]))
        a = d["analysis"]
        self.assertEqual(a["engine"], "offline")
        fc = a["points"][0]["first_change"]
        self.assertEqual(fc["step"], 2)
        self.assertEqual(fc["to_phrase"], "creates heat")
        code, audio = self.call("GET", "/api/sessions/%s/steps/1/audio" % d["id"])
        self.assertEqual(audio[:4], b"RIFF")
        self.assertEqual(self.fake.calls, [])
        _, eg = self.call("GET", "/api/sessions/%s/egress" % d["id"])
        self.assertEqual(eg["egress"], [])

    def test_sample_files_exist_and_match_text(self):
        for i in range(4):
            self.assertTrue(os.path.getsize(os.path.join(SAMPLE_DIR, "voice%d.wav" % i)) > 50000)
        self.assertTrue(os.path.getsize(os.path.join(SAMPLE_DIR, "debrief.wav")) > 100000)
        code, body = self.call("GET", "/sample/debrief.wav")
        self.assertEqual(code, 200)
        self.assertEqual(body[:4], b"RIFF")

    def test_sample_debrief_text_matches_baked_audio(self):
        _, d = self.call("POST", "/api/sample")
        lines = [d["analysis"]["summary"]] + [p["first_change"]["narration"] for p in d["analysis"]["points"] if p["first_change"]]
        self.assertEqual(lines[0], "Meaning first changed at student 2. 3 of 3 key points changed somewhere along the chain.")
        self.assertEqual(len(lines), 4)

    def test_sample_sessions_are_independent(self):
        _, a = self.call("POST", "/api/sample")
        _, b = self.call("POST", "/api/sample")
        self.assertNotEqual(a["id"], b["id"])
        self.call("DELETE", "/api/sessions/" + a["id"])
        self.assertEqual(self.call("GET", "/api/sessions/" + b["id"])[0], 200)


class KeyPointRules(Base):
    def test_limits(self):
        five = "\n".join("point number %d" % i for i in range(5))
        self.assertEqual(self.call("POST", "/api/sessions", {"title": "x", "key_points": five})[0], 201)
        six = five + "\nsix"
        self.assertEqual(self.call("POST", "/api/sessions", {"title": "x", "key_points": six})[0], 400)
        long = "x" * 201
        code, d = self.call("POST", "/api/sessions", {"title": "x", "key_points": long})
        self.assertEqual(code, 400)
        self.assertIn("200", d["error"])
        self.assertEqual(self.call("POST", "/api/sessions", {"title": "x", "key_points": "y" * 200})[0], 201)

    def test_instructions_stored_and_trimmed(self):
        _, d = self.call("POST", "/api/sessions", {"title": "x", "key_points": KP, "instructions": "z" * 1000})
        self.assertEqual(len(d["instructions"]), 400)


class Duration(Base):
    def test_duration_header_stored_and_clamped(self):
        import urllib.request
        sid = self.make(fill=False)
        for hdr, want in (("12.5", 12.5), ("9999", 600), ("abc", 0), ("-4", 0)):
            req = urllib.request.Request(self.base + "/api/sessions/%s/steps/1/audio" % sid, data=b"abcd", method="PUT")
            req.add_header("Content-Type", "audio/webm")
            req.add_header("X-Duration", hdr)
            urllib.request.urlopen(req).read()
            _, doc = self.call("GET", "/api/sessions/" + sid)
            self.assertEqual(doc["steps"][1]["duration"], want)


class Ask(Base):
    def setUp(self):
        super().setUp()
        self.sid = self.make()
        self.call("POST", "/api/sessions/%s/analyze" % self.sid, {})

    def test_offline_answer_uses_evidence(self):
        code, r = self.call("POST", "/api/sessions/%s/ask" % self.sid, {"question": "What supports this?", "point_id": "p1"})
        self.assertEqual(code, 200)
        self.assertEqual(r["engine"], "offline")
        self.assertIn("Student 3", r["reply"])
        self.assertIn("makes heat using electricity", r["reply"])
        _, doc = self.call("GET", "/api/sessions/" + self.sid)
        self.assertEqual(doc["disputes"], [])

    def test_validation(self):
        self.assertEqual(self.call("POST", "/api/sessions/%s/ask" % self.sid, {"question": " "})[0], 400)
        sid = self.make()
        self.assertEqual(self.call("POST", "/api/sessions/%s/ask" % sid, {"question": "hi"})[0], 400)

    def test_unknown_point_gets_guidance(self):
        _, r = self.call("POST", "/api/sessions/%s/ask" % self.sid, {"question": "hi", "point_id": "zz"})
        self.assertIn("pick a finding", r["reply"])


class AskOnline(Base):
    keys = True

    def test_gemini_answers_only_with_consent(self):
        sid = self.make()
        self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        _, r = self.call("POST", "/api/sessions/%s/ask" % sid, {"question": "why?", "point_id": "p1"})
        self.assertEqual(r["engine"], "offline")
        self.assertEqual(self.fake.calls, [])
        self.consent(sid)
        _, r = self.call("POST", "/api/sessions/%s/ask" % sid, {"question": "why?", "point_id": "p1"})
        self.assertEqual(r["engine"], "gemini")
        _, eg = self.call("GET", "/api/sessions/%s/egress" % sid)
        self.assertIn("answer a question", [e["purpose"] for e in eg["egress"]])

    def test_gemini_quote_gives_scrub_position(self):
        sid = self.make()
        self.consent(sid)
        _, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        fc = a["points"][0]["first_change"]
        self.assertEqual(fc["step"], 2)
        self.assertIn("quote", fc)


class OpenRouter(Base):
    def setUp(self):
        super().setUp()
        os.environ.update({"OPENROUTER_API_KEY": "or-test", "OPENROUTER_BASE_URL": self.fake.url})

    def consent_or(self, sid):
        return self.call("POST", "/api/sessions/%s/consent" % sid, {"names": ["Ana"], "openrouter": True})

    def test_refused_without_consent(self):
        sid = self.make()
        self.assertEqual(self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "gemini"})[0], 403)
        self.assertEqual([c for c in self.fake.calls if "chat/completions" in c[0]], [])

    def test_analysis_and_logging(self):
        sid = self.make()
        self.consent_or(sid)
        code, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        self.assertEqual(code, 200)
        self.assertEqual(a["engine"], "openrouter")
        self.assertEqual(a["points"][0]["first_change"]["step"], 2)
        _, eg = self.call("GET", "/api/sessions/%s/egress" % sid)
        self.assertEqual(eg["egress"][0]["service"], "openrouter")
        sent = [c for c in self.fake.calls if "chat/completions" in c[0]]
        self.assertEqual(len(sent), 1)

    def test_answer_goes_through_provider(self):
        sid = self.make()
        self.consent_or(sid)
        self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        _, r = self.call("POST", "/api/sessions/%s/ask" % sid, {"question": "why?", "point_id": "p1"})
        self.assertEqual(r["engine"], "openrouter")
        self.assertEqual(r["reply"], "Routed answer.")

    def test_offline_only_blocks(self):
        sid = self.make()
        self.consent_or(sid)
        os.environ["WHISPER_OFFLINE_ONLY"] = "1"
        _, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        self.assertEqual(a["engine"], "offline")
        self.assertEqual([c for c in self.fake.calls if "chat/completions" in c[0]], [])

    def test_failure_falls_back_offline(self):
        self.fake.gemini_mode = "fail"
        sid = self.make()
        self.consent_or(sid)
        _, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        self.assertEqual(a["engine"], "offline")
        self.assertIn("Openrouter analysis failed", a["note"])


if __name__ == "__main__":
    unittest.main()
