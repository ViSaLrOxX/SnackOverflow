import json
import os
import unittest

from tests.test_analysis import KP, CHAIN
from tests.test_api import Base
from whisperchain import agent, analysis
from whisperchain.server import main


class SourceIssue(unittest.TestCase):
    def test_lecturer_gap_is_not_blamed_on_students(self):
        pts = analysis.parse_key_points("Entropy of an isolated system never decreases over time\nHeat flows from hot to cold")
        chain = ["Heat flows from hot to cold.", "Heat flows from hot to cold.", "Heat flows from cold to hot only.", "x", "y"]
        res = analysis.analyze_offline(pts, chain)
        self.assertTrue(res["points"][0]["source_issue"])
        self.assertIsNone(res["points"][0]["first_change"])
        self.assertFalse(res["points"][1]["source_issue"])


class Verdicts(Base):
    def setUp(self):
        super().setUp()
        self.sid = self.make()
        self.call("POST", "/api/sessions/%s/analyze" % self.sid, {})

    def test_verdict_overrides_and_undoes(self):
        code, a = self.call("POST", "/api/sessions/%s/verdict" % self.sid, {"point_id": "p1", "step": 3, "status": "survived", "reason": "heard moves"})
        self.assertEqual(code, 200)
        p1 = a["points"][0]
        self.assertEqual(p1["steps"][3]["status"], "survived")
        self.assertTrue(p1["steps"][3]["overridden"])
        self.assertEqual(p1["first_change"]["step"], 4)
        code, a = self.call("POST", "/api/sessions/%s/verdict/undo" % self.sid, {"point_id": "p1", "step": 3})
        self.assertEqual(a["points"][0]["first_change"]["step"], 3)
        self.assertFalse(a["points"][0]["steps"][3]["overridden"])

    def test_verdict_validation(self):
        for body in ({"point_id": "p1", "step": 0, "status": "lost"}, {"point_id": "p1", "step": 9, "status": "lost"},
                     {"point_id": "p1", "step": 2, "status": "great"}, {"point_id": "zz", "step": 2, "status": "lost"}):
            self.assertEqual(self.call("POST", "/api/sessions/%s/verdict" % self.sid, body)[0], 400)

    def test_reanalysis_clears_verdicts(self):
        self.call("POST", "/api/sessions/%s/verdict" % self.sid, {"point_id": "p1", "step": 3, "status": "survived"})
        _, a = self.call("POST", "/api/sessions/%s/analyze" % self.sid, {})
        self.assertEqual(a["points"][0]["first_change"]["step"], 3)

    def test_voice_challenge_pending_then_confirm(self):
        code, r = self.call("POST", "/api/sessions/%s/challenge" % self.sid,
                            {"point_id": "p1", "message": "we heard moves", "source": "voice", "step": 3, "status": "survived"})
        self.assertTrue(r["pending"])
        _, doc = self.call("GET", "/api/sessions/" + self.sid)
        self.assertEqual(doc["disputes"], [])
        self.assertEqual(doc["analysis"]["points"][0]["first_change"]["step"], 3)
        code, r = self.call("POST", "/api/sessions/%s/challenges/%d/confirm" % (self.sid, r["index"]))
        self.assertEqual(r["state"], "confirmed")
        self.assertEqual(r["disputes"], ["p1"])
        self.assertEqual(r["analysis"]["points"][0]["steps"][3]["status"], "survived")
        self.assertEqual(self.call("POST", "/api/sessions/%s/challenges/0/confirm" % self.sid)[0], 400)

    def test_voice_challenge_dismiss(self):
        _, r = self.call("POST", "/api/sessions/%s/challenge" % self.sid, {"point_id": "p1", "message": "x", "source": "voice", "step": 3, "status": "lost"})
        code, r = self.call("POST", "/api/sessions/%s/challenges/%d/dismiss" % (self.sid, r["index"]))
        self.assertEqual(r["state"], "dismissed")
        _, doc = self.call("GET", "/api/sessions/" + self.sid)
        self.assertEqual(doc["disputes"], [])
        self.assertEqual(doc["verdicts"], [])

    def test_brief_has_trace_and_pending(self):
        self.call("POST", "/api/sessions/%s/challenge" % self.sid, {"point_id": "p1", "message": "x", "source": "voice", "step": 3, "status": "lost"})
        _, r = self.call("GET", "/api/sessions/%s/brief" % self.sid)
        self.assertIn("Concept: Heat", r["brief"])
        self.assertIn("First changed at step 3", r["brief"])
        self.assertIn("Student 3: A heat pump makes heat using electricity.", r["brief"])
        self.assertIn("waiting for the group", r["brief"])


class Rounds(Base):
    def test_student_count_options(self):
        code, d = self.call("POST", "/api/sessions", {"title": "x", "key_points": KP, "students": 3})
        self.assertEqual(len(d["steps"]), 4)
        code, d = self.call("POST", "/api/sessions", {"title": "x", "key_points": KP, "students": 5})
        self.assertEqual(len(d["steps"]), 6)
        for bad in (1, 6, "many"):
            self.assertEqual(self.call("POST", "/api/sessions", {"key_points": KP, "students": bad})[0], 400)
        code, d = self.call("POST", "/api/sessions", {"title": "x", "key_points": KP, "students": 3})
        self.assertEqual(self.call("PUT", "/api/sessions/%s/steps/4/transcript" % d["id"], {"text": "x"})[0], 400)
        for i in range(4):
            self.call("PUT", "/api/sessions/%s/steps/%d/transcript" % (d["id"], i), {"text": CHAIN[i]})
        code, a = self.call("POST", "/api/sessions/%s/analyze" % d["id"], {})
        self.assertEqual(code, 200)
        self.assertEqual(len(a["points"][0]["steps"]), 4)


class AgentSetup(Base):
    keys = True

    def tool_calls(self):
        return [p for p, _ in self.fake.calls if "/v1/convai/tools" in p]

    def setUp(self):
        super().setUp()
        os.environ.pop("ELEVENLABS_AGENT_ID", None)

    def test_creates_once_and_reuses(self):
        a = agent.ensure_agent(self.tmp.name)
        self.assertEqual(a, "agent_new")
        self.assertEqual(len(self.tool_calls()), 5)
        with open(os.path.join(self.tmp.name, "agent.json")) as f:
            self.assertEqual(json.load(f)["agent_id"], "agent_new")
        self.assertEqual(agent.ensure_agent(self.tmp.name), "agent_new")
        self.assertEqual(len(self.tool_calls()), 5)
        agent.ensure_agent(self.tmp.name, recreate=True)
        self.assertEqual(len(self.tool_calls()), 10)

    def test_rebuilt_when_key_changes(self):
        agent.ensure_agent(self.tmp.name)
        os.environ["ELEVENLABS_API_KEY"] = "other"
        agent.ensure_agent(self.tmp.name)
        self.assertEqual(len(self.tool_calls()), 10)

    def test_agent_payload_is_private_and_has_tools(self):
        body = [b for p, b in self.fake.calls if "agents/create" in p]
        agent.ensure_agent(self.tmp.name)
        body = json.loads([b for p, b in self.fake.calls if "agents/create" in p][0])
        self.assertTrue(body["platform_settings"]["auth"]["enable_auth"])
        self.assertFalse(body["platform_settings"]["privacy"]["record_voice"])
        self.assertEqual(len(body["conversation_config"]["agent"]["prompt"]["tool_ids"]), 5)
        self.assertIn("{{session_brief}}", body["conversation_config"]["agent"]["prompt"]["prompt"])
        tool_bodies = [json.loads(b)["tool_config"]["name"] for p, b in self.fake.calls if "/v1/convai/tools" in p]
        self.assertEqual(tool_bodies, ["get_chain_report", "play_recording", "show_change", "propose_challenge", "submit_repair"])

    def test_cli_setup_agent(self):
        self.assertEqual(main(["setup-agent", "--data", self.tmp.name]), 0)
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "agent.json")))

    def test_cli_fails_without_key(self):
        from unittest import mock
        os.environ.pop("ELEVENLABS_API_KEY")
        with mock.patch("whisperchain.dotenv.default_paths", return_value=[]):
            self.assertEqual(main(["setup-agent", "--data", self.tmp.name]), 1)

    def test_agent_route_creates_agent_and_sends_brief(self):
        sid = self.make()
        code, _ = self.call("POST", "/api/sessions/%s/agent" % sid)
        self.assertEqual(code, 403)
        self.consent(sid)
        self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        code, r = self.call("POST", "/api/sessions/%s/agent" % sid)
        self.assertEqual(code, 200)
        self.assertTrue(r["signed_url"].startswith("wss://"))
        self.assertIn("Transcripts:", r["brief"])
        _, eg = self.call("GET", "/api/sessions/%s/egress" % sid)
        self.assertTrue(any("live voice" in e["purpose"] and e["bytes"] > 100 for e in eg["egress"]))

    def test_agent_route_blocked_offline_only(self):
        os.environ["WHISPER_OFFLINE_ONLY"] = "1"
        sid = self.make()
        self.consent(sid)
        self.assertEqual(self.call("POST", "/api/sessions/%s/agent" % sid)[0], 403)
        self.assertEqual([p for p, _ in self.fake.calls if "convai" in p], [])

    def test_test_question_flows_through(self):
        sid = self.make()
        self.consent(sid)
        _, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        self.assertEqual(a["points"][0]["first_change"]["test_question"], "Does a heat pump make heat or move it?")
        _, r = self.call("GET", "/api/sessions/%s/brief" % sid)
        self.assertIn("Expected answer", r["brief"])


class ModelFallback(Base):
    keys = True

    def test_falls_back_on_404(self):
        os.environ["WHISPER_GEMINI_MODEL"] = "missing-model"
        os.environ["WHISPER_GEMINI_FALLBACK_MODEL"] = "good-model"
        try:
            sid = self.make()
            self.consent(sid)
            _, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
            self.assertEqual(a["engine"], "gemini")
            paths = [p for p, _ in self.fake.calls if ":generateContent" in p]
            self.assertTrue("missing-model" in paths[0] and "good-model" in paths[1])
        finally:
            os.environ.pop("WHISPER_GEMINI_MODEL")
            os.environ.pop("WHISPER_GEMINI_FALLBACK_MODEL")

    def test_no_fallback_configured_falls_back_offline(self):
        os.environ["WHISPER_GEMINI_MODEL"] = "missing-model"
        os.environ["WHISPER_GEMINI_FALLBACK_MODEL"] = ""
        try:
            sid = self.make()
            self.consent(sid)
            _, a = self.call("POST", "/api/sessions/%s/analyze" % sid, {})
            self.assertEqual(a["engine"], "offline")
        finally:
            os.environ.pop("WHISPER_GEMINI_MODEL")
            os.environ.pop("WHISPER_GEMINI_FALLBACK_MODEL")


if __name__ == "__main__":
    unittest.main()
