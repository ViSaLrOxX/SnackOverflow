import json
from http.cookiejar import CookieJar
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from tests.fakes import FakeCloud
from tests.test_analysis import KP, CHAIN
from whisperchain.server import build_server

ENV_KEYS = ["GEMINI_API_KEY", "ELEVENLABS_API_KEY", "GEMINI_BASE_URL", "ELEVENLABS_BASE_URL", "ELEVENLABS_AGENT_ID", "WHISPER_OFFLINE_ONLY", "OPENROUTER_API_KEY", "OPENROUTER_BASE_URL", "WHISPER_LLM", "GROQ_API_KEY", "GROQ_BASE_URL", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_BASE_URL", "COHERE_API_KEY", "COHERE_BASE_URL"]


class Base(unittest.TestCase):
    keys = False
    gemini_mode = "ok"

    def setUp(self):
        self.saved = {k: os.environ.pop(k, None) for k in ENV_KEYS}
        self.fake = FakeCloud(self.gemini_mode)
        if self.keys:
            os.environ.update({"GEMINI_API_KEY": "gk", "ELEVENLABS_API_KEY": "ek", "ELEVENLABS_AGENT_ID": "agent1",
                               "GEMINI_BASE_URL": self.fake.url, "ELEVENLABS_BASE_URL": self.fake.url})
        self.cookies = CookieJar()
        self.http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))
        self.tmp = tempfile.TemporaryDirectory()
        self.srv = build_server("127.0.0.1", 0, self.tmp.name)
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.fake.stop()
        self.tmp.cleanup()
        for k, v in self.saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v

    def call(self, method, path, body=None, raw=None, ctype=None, member=True):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if ctype or body is not None:
            req.add_header("Content-Type", ctype or "application/json")
        if not getattr(self, "no_token", False):
            req.add_header("X-Whisper-Token", self.srv.app.live_token)
        try:
            http = self.http.open if member else urllib.request.urlopen
            with http(req, timeout=10) as r:
                b = r.read()
                if r.headers.get("Content-Type", "").startswith("application/json"):
                    return r.status, json.loads(b)
                return r.status, b
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def make(self, fill=True):
        _, d = self.call("POST", "/api/sessions", {"title": "Heat", "key_points": KP})
        if fill:
            for i, t in enumerate(CHAIN):
                self.call("PUT", "/api/sessions/%s/steps/%d/transcript" % (d["id"], i), {"text": t})
        return d["id"]

    def consent(self, sid, gem=True, el=True):
        return self.call("POST", "/api/sessions/%s/consent" % sid, {"names": ["Ana", "Ben"], "gemini": gem, "elevenlabs": el})


class Offline(Base):
    def test_static_and_config(self):
        code, body = self.call("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn(b"Whisper Chain", body)
        code, cfg = self.call("GET", "/api/config")
        self.assertFalse(cfg["gemini"])
        self.assertFalse(cfg["elevenlabs"])

    def test_path_traversal_blocked(self):
        code, _ = self.call("GET", "/..%2f..%2fserver.py")
        self.assertEqual(code, 404)

    def test_create_validation(self):
        code, d = self.call("POST", "/api/sessions", {"title": "x", "key_points": "  "})
        self.assertEqual(code, 400)
        code, d = self.call("POST", "/api/sessions", {"key_points": "\n".join("p%d" % i for i in range(20))})
        self.assertEqual(code, 400)
        req = urllib.request.Request(self.base + "/api/sessions", data=b"{bad", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req)
        self.assertEqual(cm.exception.code, 400)

    def test_analyze_needs_all_transcripts(self):
        sid = self.make(fill=False)
        code, d = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        self.assertEqual(code, 400)
        self.assertIn("missing transcript", d["error"])

    def test_offline_analysis_end_to_end(self):
        sid = self.make()
        code, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "auto"})
        self.assertEqual(code, 200)
        self.assertEqual(a["engine"], "offline")
        self.assertEqual(a["points"][0]["first_change"]["step"], 3)
        _, doc = self.call("GET", "/api/sessions/" + sid)
        self.assertEqual(doc["analysis"]["engine"], "offline")
        _, eg = self.call("GET", "/api/sessions/%s/egress" % sid)
        self.assertEqual(eg["egress"], [])
        self.assertEqual(self.fake.calls, [])

    def test_gemini_engine_refused_without_consent(self):
        sid = self.make()
        code, d = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "gemini"})
        self.assertEqual(code, 403)

    def test_audio_roundtrip_and_limits(self):
        sid = self.make(fill=False)
        blob = b"\x1aE\xdf\xa3" + os.urandom(2000)
        code, r = self.call("PUT", "/api/sessions/%s/steps/2/audio" % sid, raw=blob, ctype="audio/webm;codecs=opus")
        self.assertEqual(code, 200)
        code, got = self.call("GET", "/api/sessions/%s/steps/2/audio" % sid)
        self.assertEqual(got, blob)
        code, _ = self.call("GET", "/api/sessions/%s/steps/3/audio" % sid)
        self.assertEqual(code, 404)
        code, _ = self.call("PUT", "/api/sessions/%s/steps/9/audio" % sid, raw=b"x", ctype="audio/webm")
        self.assertEqual(code, 400)
        code, _ = self.call("PUT", "/api/sessions/%s/steps/1/audio" % sid, raw=b"", ctype="audio/webm")
        self.assertEqual(code, 400)

    def test_consent_requires_names(self):
        sid = self.make()
        code, d = self.call("POST", "/api/sessions/%s/consent" % sid, {"names": [], "gemini": True})
        self.assertEqual(code, 400)
        code, d = self.call("POST", "/api/sessions/%s/consent" % sid, {"names": [], "gemini": False, "elevenlabs": False})
        self.assertEqual(code, 200)
        self.assertFalse(d["given"])

    def test_narrate_falls_back_without_keys(self):
        sid = self.make()
        self.consent(sid)
        code, d = self.call("POST", "/api/sessions/%s/narrate" % sid, {"text": "Hello"})
        self.assertEqual(code, 200)
        self.assertTrue(d["fallback"])
        self.assertIn("ELEVENLABS_API_KEY", d["reason"])

    def test_challenge_offline_records_dispute(self):
        sid = self.make()
        self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        code, d = self.call("POST", "/api/sessions/%s/challenge" % sid, {"point_id": "p1", "message": "I heard moves"})
        self.assertEqual(code, 200)
        self.assertEqual(d["engine"], "offline")
        self.assertEqual(d["disputes"], ["p1"])
        code, d = self.call("POST", "/api/sessions/%s/challenge" % sid, {"point_id": "zz", "message": "x"})
        self.assertEqual(code, 400)
        code, d = self.call("POST", "/api/sessions/%s/resolve" % sid, {"point_id": "p1"})
        self.assertEqual(d["disputes"], [])

    def test_challenge_needs_analysis(self):
        sid = self.make()
        code, _ = self.call("POST", "/api/sessions/%s/challenge" % sid, {"point_id": "p1", "message": "x"})
        self.assertEqual(code, 400)

    def test_repair(self):
        sid = self.make()
        code, r = self.call("POST", "/api/sessions/%s/repair" % sid,
                            {"text": "A heat pump moves heat from a cold place to a warm place, using electricity against the natural flow. Heat naturally flows hot to cold without help."})
        self.assertEqual(code, 200)
        self.assertEqual(r["recovered"], r["total"])
        code, r = self.call("POST", "/api/sessions/%s/repair" % sid, {"text": "It makes heat."})
        self.assertLess(r["recovered"], r["total"])

    def test_report_and_delete(self):
        sid = self.make()
        self.call("PUT", "/api/sessions/%s/steps/0/audio" % sid, raw=b"abc", ctype="audio/webm")
        code, rep = self.call("GET", "/api/sessions/%s/report" % sid)
        self.assertEqual(len(rep["transcripts"]), 5)
        code, _ = self.call("DELETE", "/api/sessions/" + sid)
        self.assertEqual(code, 200)
        code, _ = self.call("GET", "/api/sessions/" + sid)
        self.assertEqual(code, 404)
        self.assertEqual(os.listdir(os.path.join(self.tmp.name, "audio")), [])

    def test_unknown_routes(self):
        self.assertEqual(self.call("GET", "/api/nope")[0], 404)
        self.assertEqual(self.call("GET", "/api/sessions/zzz")[0], 404)

    def test_oversize_json_rejected(self):
        sid = self.make()
        try:
            code, _ = self.call("PUT", "/api/sessions/%s/steps/0/transcript" % sid, raw=b"{" + b" " * 2000000 + b"}", ctype="application/json")
        except OSError:
            return
        self.assertEqual(code, 413)


class Online(Base):
    keys = True

    def test_capabilities(self):
        _, cfg = self.call("GET", "/api/config")
        self.assertTrue(cfg["gemini"] and cfg["elevenlabs"] and cfg["elevenlabs_agent"])
        self.assertNotIn("gk", json.dumps(cfg))

    def test_no_cloud_without_consent(self):
        sid = self.make()
        code, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "auto"})
        self.assertEqual(a["engine"], "offline")
        code, d = self.call("POST", "/api/sessions/%s/narrate" % sid, {"text": "Hi"})
        self.assertTrue(d["fallback"])
        code, d = self.call("POST", "/api/sessions/%s/agent" % sid)
        self.assertEqual(code, 403)
        self.call("PUT", "/api/sessions/%s/steps/0/audio" % sid, raw=b"abc", ctype="audio/webm")
        code, d = self.call("POST", "/api/sessions/%s/steps/0/transcribe" % sid)
        self.assertEqual(code, 403)
        self.assertEqual(self.fake.calls, [])

    def test_consent_scopes_are_separate(self):
        sid = self.make()
        self.consent(sid, gem=True, el=False)
        code, d = self.call("POST", "/api/sessions/%s/narrate" % sid, {"text": "Hi"})
        self.assertTrue(d["fallback"])
        self.assertFalse(any("text-to-speech" in p for p, _ in self.fake.calls))
        code, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        self.assertEqual(a["engine"], "gemini")

    def test_gemini_analysis_and_egress_log(self):
        sid = self.make()
        self.consent(sid)
        code, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        self.assertEqual(a["engine"], "gemini")
        self.assertEqual(a["points"][0]["first_change"]["step"], 2)
        sent = [b for p, b in self.fake.calls if ":generateContent" in p][0].decode()
        self.assertIn("makes heat using electricity", sent)
        _, eg = self.call("GET", "/api/sessions/%s/egress" % sid)
        self.assertEqual(eg["egress"][0]["service"], "gemini")

    def test_transcribe_sends_audio(self):
        sid = self.make(fill=False)
        self.consent(sid)
        self.call("PUT", "/api/sessions/%s/steps/1/audio" % sid, raw=b"abcdef", ctype="audio/webm")
        code, d = self.call("POST", "/api/sessions/%s/steps/1/transcribe" % sid)
        self.assertEqual(code, 200)
        self.assertEqual(d["text"], "a heat pump moves heat")
        _, doc = self.call("GET", "/api/sessions/" + sid)
        self.assertEqual(doc["steps"][1]["source"], "gemini")

    def test_elevenlabs_narration_and_agent(self):
        sid = self.make()
        self.consent(sid)
        code, audio = self.call("POST", "/api/sessions/%s/narrate" % sid, {"text": "Here, 'moves' became 'makes'."})
        self.assertEqual(code, 200)
        self.assertEqual(audio, b"ID3fakeaudio")
        sent = json.loads([b for p, b in self.fake.calls if "/v1/text-to-speech/" in p][-1])
        self.assertEqual(sent["voice_settings"], {"stability": 0.4, "similarity_boost": 0.75, "style": 0.3,
                                                  "use_speaker_boost": True, "speed": 1.0})
        code, d = self.call("POST", "/api/sessions/%s/agent" % sid)
        self.assertEqual(d["signed_url"], "wss://fake.example/convai?token=abc")
        _, eg = self.call("GET", "/api/sessions/%s/egress" % sid)
        self.assertEqual([e["service"] for e in eg["egress"]], ["elevenlabs", "elevenlabs"])

    def test_challenge_uses_gemini(self):
        sid = self.make()
        self.consent(sid)
        self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        code, d = self.call("POST", "/api/sessions/%s/challenge" % sid, {"point_id": "p1", "message": "I heard moves"})
        self.assertEqual(d["engine"], "gemini")
        self.assertIn("merit", d["reply"])


class GeminiFails(Base):
    keys = True
    gemini_mode = "fail"

    def test_falls_back_to_offline(self):
        sid = self.make()
        self.consent(sid)
        code, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        self.assertEqual(code, 200)
        self.assertEqual(a["engine"], "offline")
        self.assertIn("Gemini analysis failed", a["note"])

    def test_strict_engine_still_falls_back_with_note(self):
        sid = self.make()
        self.consent(sid)
        code, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "gemini"})
        self.assertEqual(a["engine"], "offline")


class GeminiGarbage(Base):
    keys = True
    gemini_mode = "garbage"

    def test_bad_json_falls_back(self):
        sid = self.make()
        self.consent(sid)
        code, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        self.assertEqual(a["engine"], "offline")


class OfflineOnly(Base):
    keys = True

    def test_flag_blocks_everything(self):
        os.environ["WHISPER_OFFLINE_ONLY"] = "1"
        sid = self.make()
        self.consent(sid)
        code, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        self.assertEqual(a["engine"], "offline")
        code, d = self.call("POST", "/api/sessions/%s/narrate" % sid, {"text": "Hi"})
        self.assertTrue(d["fallback"])
        self.assertEqual(self.fake.calls, [])


class Concurrency(Base):
    def test_parallel_sessions(self):
        errs = []

        def work():
            try:
                sid = self.make()
                code, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
                assert code == 200 and a["points"][0]["first_change"]["step"] == 3
            except Exception as e:
                errs.append(e)

        ts = [threading.Thread(target=work) for _ in range(30)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errs, [])


if __name__ == "__main__":
    unittest.main()


class ParallelWrites(Base):
    def test_parallel_transcript_puts_all_kept(self):
        _, d = self.call("POST", "/api/sessions", {"title": "x", "key_points": KP})
        ts = [threading.Thread(target=self.call, args=("PUT", "/api/sessions/%s/steps/%d/transcript" % (d["id"], i), {"text": "t%d" % i})) for i in range(5)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        _, doc = self.call("GET", "/api/sessions/" + d["id"])
        self.assertEqual([s["transcript"] for s in doc["steps"]], ["t0", "t1", "t2", "t3", "t4"])
