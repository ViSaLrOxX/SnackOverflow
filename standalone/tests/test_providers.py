import os
import unittest

from tests.test_api import Base
from tests.test_arena import ArenaBase


class Providers(Base):
    def setUp(self):
        super().setUp()
        os.environ.update({"GROQ_API_KEY": "gq", "GROQ_BASE_URL": self.fake.url + "/openai",
                           "CLOUDFLARE_API_TOKEN": "cf", "CLOUDFLARE_ACCOUNT_ID": "acct", "CLOUDFLARE_BASE_URL": self.fake.url,
                           "COHERE_API_KEY": "co", "COHERE_BASE_URL": self.fake.url,
                           "ELEVENLABS_API_KEY": "ek", "ELEVENLABS_BASE_URL": self.fake.url,
                           "GEMINI_API_KEY": "gk", "GEMINI_BASE_URL": self.fake.url})

    def consent(self, sid, **flags):
        body = {"names": ["Ana"]}
        body.update(flags)
        return self.call("POST", "/api/sessions/%s/consent" % sid, body)

    def hits(self, needle):
        return [c for c in self.fake.calls if needle in c[0]]

    def test_capabilities(self):
        _, caps = self.call("GET", "/api/config")
        for k in ("groq", "cloudflare", "cohere", "elevenlabs"):
            self.assertTrue(caps[k], k)

    def test_groq_compares(self):
        os.environ["WHISPER_LLM"] = "groq"
        sid = self.make()
        self.consent(sid, groq=True)
        code, r = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "auto"})
        self.assertEqual(code, 200)
        self.assertEqual(r["engine"], "groq")
        self.assertEqual(len(self.hits("/openai/v1/chat/completions")), 1)
        _, eg = self.call("GET", "/api/sessions/%s/egress" % sid)
        self.assertEqual(eg["egress"][-1]["service"], "groq")

    def test_cloudflare_compares(self):
        os.environ["WHISPER_LLM"] = "cloudflare"
        sid = self.make()
        self.consent(sid, cloudflare=True)
        _, r = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "auto"})
        self.assertEqual(r["engine"], "cloudflare")
        self.assertEqual(len(self.hits("/accounts/acct/ai/v1/chat/completions")), 1)

    def test_no_consent_no_call(self):
        sid = self.make()
        _, r = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "auto"})
        self.assertEqual(r["engine"], "offline")
        self.assertEqual(self.fake.calls, [])

    def test_offline_only_blocks_everything(self):
        os.environ["WHISPER_OFFLINE_ONLY"] = "1"
        sid = self.make()
        self.consent(sid, groq=True, cohere=True, elevenlabs=True)
        _, r = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "auto"})
        self.assertEqual(r["engine"], "offline")
        self.assertEqual(self.fake.calls, [])

    def test_groq_failure_falls_back(self):
        self.fake.gemini_mode = "fail"
        os.environ["WHISPER_LLM"] = "groq"
        sid = self.make()
        self.consent(sid, groq=True)
        _, r = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "auto"})
        self.assertEqual(r["engine"], "offline")
        self.assertIn("Groq", r["note"])

    def test_scribe_transcription_needs_consent(self):
        sid = self.make(fill=False)
        self.call("PUT", "/api/sessions/%s/steps/1/audio" % sid, raw=b"abcdef", ctype="audio/webm")
        code, _ = self.call("POST", "/api/sessions/%s/steps/1/transcribe" % sid, {"provider": "elevenlabs"})
        self.assertEqual(code, 403)
        self.assertEqual(self.hits("speech-to-text"), [])
        self.consent(sid, elevenlabs=True)
        code, d = self.call("POST", "/api/sessions/%s/steps/1/transcribe" % sid, {"provider": "elevenlabs"})
        self.assertEqual(code, 200)
        self.assertIn("scribe says", d["text"])
        _, doc = self.call("GET", "/api/sessions/" + sid)
        self.assertEqual(doc["steps"][1]["source"], "elevenlabs")

    def test_cohere_paraphrase_assist(self):
        _, d = self.call("POST", "/api/sessions", {"title": "Heat", "key_points": "A heat pump moves heat", "students": 2})
        sid = d["id"]
        for i, t in enumerate(["A heat pump moves heat.", "The machine shifts warmth around.", "The machine shifts warmth around."]):
            self.call("PUT", "/api/sessions/%s/steps/%d/transcript" % (sid, i), {"text": t})
        _, plain = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "offline"})
        self.assertEqual(plain["points"][0]["steps"][1]["status"], "lost")
        _, r = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "auto"})
        self.assertEqual(r["points"][0]["steps"][1]["status"], "lost")
        self.assertEqual(self.hits("/v2/embed"), [])
        self.consent(sid, cohere=True)
        _, r = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "auto"})
        self.assertEqual(r["engine"], "offline")
        self.assertEqual(r.get("assist"), "cohere")
        self.assertEqual(r["points"][0]["steps"][1]["status"], "survived")
        self.assertTrue(r["points"][0]["steps"][1]["paraphrase"])
        self.assertEqual(len(self.hits("/v2/embed")), 1)
        _, eg = self.call("GET", "/api/sessions/%s/egress" % sid)
        self.assertEqual(eg["egress"][-1]["service"], "cohere")

    def test_cohere_failure_keeps_offline(self):
        os.environ["COHERE_BASE_URL"] = self.fake.url + "/nope"
        sid = self.make()
        self.consent(sid, cohere=True)
        _, r = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "auto"})
        self.assertEqual(r["engine"], "offline")
        self.assertIn("Cohere", r["note"])


class ArenaProviders(ArenaBase):
    def setUp(self):
        super().setUp()
        os.environ.update({"GROQ_API_KEY": "gq", "GROQ_BASE_URL": self.fake.url + "/openai"})

    def test_groq_for_interview(self):
        os.environ["WHISPER_LLM"] = "groq"
        _, i = self.call("POST", "/api/interviews", {"name": "Ana", "kind": "technical", "count": 1,
                                                       "cloud_consent": True, "consent_names": ["Ana"], "cloud_providers": ["groq"]})
        _, r = self.call("POST", "/api/interviews/%s/answer" % i["id"], {"text": "A queue is first in first out."})
        self.assertEqual(r["feedback"]["engine"], "groq")

    def test_unticked_provider_not_used(self):
        os.environ["GEMINI_API_KEY"] = "gk"
        os.environ["GEMINI_BASE_URL"] = self.fake.url
        _, i = self.call("POST", "/api/interviews", {"name": "Ana", "kind": "technical", "count": 1,
                                                       "cloud_consent": True, "consent_names": ["Ana"], "cloud_providers": ["gemini"]})
        _, r = self.call("POST", "/api/interviews/%s/answer" % i["id"], {"text": "A queue is first in first out."})
        self.assertEqual(r["feedback"]["engine"], "gemini")
        self.assertEqual([c for c in self.fake.calls if "chat/completions" in c[0]], [])


if __name__ == "__main__":
    unittest.main()
