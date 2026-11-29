import http.client
import json
import os
import urllib.error
import urllib.request

from tests.test_api import Base
from tests.test_arena import KP, LECT
from whisperchain import arena, cloud


class Review(Base):
    keys = True

    def raw(self, method, path, body=None, headers=None):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers=dict({"Content-Type": "application/json"}, **(headers or {})))
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def room(self):
        code, r = self.call("POST", "/api/rooms", {"host": "Dr Rao", "title": "Heat", "key_points": KP, "students": 3, "visibility": "private"})
        self.assertEqual(code, 201)
        self.host_key = r["host_key"]
        return r["code"]

    def test_session_list_hides_room_chains(self):
        self.room()
        self.call("POST", "/api/sessions", {"title": "Mine", "key_points": "a b c\nd e f", "students": 2})
        _, lst = self.call("GET", "/api/sessions")
        self.assertEqual([s["title"] for s in lst["sessions"]], ["Mine"])

    def test_room_chain_cannot_be_deleted_through_sessions(self):
        code = self.room()
        sid = self.srv.app.arena.room(code)["session"]
        st, d = self.call("DELETE", "/api/sessions/%s" % sid)
        self.assertEqual(st, 403)
        self.assertEqual(self.srv.app.store.get(sid)["id"], sid)

    def test_a_running_room_chain_is_closed_to_the_sessions_routes(self):
        code = self.room()
        sid = self.srv.app.arena.room(code)["session"]
        self.assertEqual(self.call("GET", "/api/sessions/%s" % sid)[0], 403)
        self.assertEqual(self.call("PUT", "/api/sessions/%s/steps/1/transcript" % sid, {"text": "slipped in"})[0], 403)
        self.assertEqual(self.srv.app.store.get(sid)["steps"][1]["transcript"], "")
        self.assertEqual(self.call("DELETE", "/api/sessions/%s" % sid)[0], 403)

    def test_a_running_room_chain_stays_closed_past_two_hundred_rooms(self):
        code = self.room()
        sid = self.srv.app.arena.room(code)["session"]
        for _ in range(201):
            self.room()
        self.assertEqual(self.call("GET", "/api/sessions/%s" % sid)[0], 403)

    def test_the_host_name_cannot_delete_a_running_room_chain(self):
        code = self.room()
        sid = self.srv.app.arena.room(code)["session"]
        self.assertEqual(self.call("DELETE", "/api/sessions/%s?host=Dr%%20Rao" % sid)[0], 403)
        self.assertEqual(self.srv.app.store.get(sid)["id"], sid)

    def test_a_finished_room_chain_is_closed_to_the_sessions_routes_when_wrong_host(self):
        code = self.room()
        self.call("POST", "/api/rooms/%s/seats/0" % code, {"name": "Dr Rao", "transcript": "Heat moves from cold to warm using electricity."})
        self.call("POST", "/api/rooms/%s/doppelganger" % code, {"name": "Dr Rao", "fill_all": True})
        sid = self.srv.app.arena.room(code)["session"]
        self.assertEqual(self.call("DELETE", "/api/sessions/%s?host=Someone" % sid)[0], 403)
        self.assertEqual(self.call("DELETE", "/api/sessions/%s?host=Dr%%20Rao" % sid)[0], 403)
        self.assertEqual(self.raw("DELETE", "/api/sessions/%s" % sid,
                                  headers={"X-Whisper-Token": self.srv.app.live_token, "X-Host-Key": self.host_key}), 200)

    def test_a_finished_room_chain_can_be_read_but_not_rewritten(self):
        code = self.room()
        self.call("POST", "/api/rooms/%s/seats/0" % code, {"name": "Dr Rao", "transcript": "Heat moves from cold to warm using electricity."})
        self.call("POST", "/api/rooms/%s/doppelganger" % code, {"name": "Dr Rao", "fill_all": True})
        sid = self.srv.app.arena.room(code)["session"]
        self.assertTrue(self.srv.app.arena.room(code)["done"])
        self.assertEqual(self.call("GET", "/api/sessions/%s" % sid)[0], 200)
        for i in (0, 1):
            st, _ = self.call("PUT", "/api/sessions/%s/steps/%d/transcript" % (sid, i), {"text": "changed afterwards"})
            self.assertEqual(st, 403)
        self.assertNotEqual(self.srv.app.store.get(sid)["steps"][1]["transcript"], "changed afterwards")
        self.assertEqual(self.call("DELETE", "/api/sessions/%s" % sid)[0], 403)
        self.assertEqual(self.call("POST", "/api/sessions/%s/consent" % sid, {"names": ["x"], "gemini": True})[0], 403)
        self.assertEqual(self.call("POST", "/api/sessions/%s/analyze" % sid, {})[0], 403)
        self.assertFalse(self.srv.app.store.get(sid)["consent"]["given"])

    def test_cross_site_post_is_refused(self):
        self.assertEqual(self.raw("POST", "/api/sessions", {"title": "x", "key_points": "a b c", "students": 2}, {"Origin": "http://evil.example"}), 403)
        self.assertEqual(self.raw("POST", "/api/sessions", {"title": "x", "key_points": "a b c", "students": 2}, {"Origin": "null"}), 403)

    def test_same_origin_post_is_allowed(self):
        origin = self.base
        self.assertEqual(self.raw("POST", "/api/sessions", {"title": "x", "key_points": "a b c", "students": 2}, {"Origin": origin}), 201)

    def test_foreign_host_name_is_refused_on_a_loopback_server(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
        conn.request("GET", "/api/config", headers={"Host": "rebind.example"})
        self.assertEqual(conn.getresponse().status, 403)
        conn.close()

    def test_oversized_body_does_not_garble_the_next_request(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
        try:
            conn.request("PUT", "/api/sessions/none/steps/0/audio", body=b"x" * (26 * 1024 * 1024), headers={"Content-Type": "audio/webm"})
            r = conn.getresponse()
            r.read()
            self.assertIn(r.status, (404, 413))
        except (BrokenPipeError, ConnectionResetError):
            pass
        conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
        conn.request("GET", "/api/config")
        self.assertEqual(conn.getresponse().status, 200)
        conn.close()

    def test_names_as_a_string_are_refused(self):
        _, d = self.call("POST", "/api/sessions", {"title": "x", "key_points": "a b c\nd e f", "students": 2})
        st, e = self.call("POST", "/api/sessions/%s/consent" % d["id"], {"names": "Ana", "gemini": True})
        self.assertEqual(st, 400)
        st, e = self.call("POST", "/api/sessions/%s/consent" % d["id"], {"names": [1, 2], "gemini": True})
        self.assertEqual(st, 400)

    def test_arena_with_no_provider_ticked_makes_no_cloud_call(self):
        st, r = self.call("POST", "/api/rooms", {"host": "Dr Rao", "title": "Heat", "key_points": KP, "students": 2, "visibility": "private",
                                                 "cloud_consent": True, "consent_names": ["Dr Rao"], "cloud_providers": []})
        self.assertEqual(st, 201)
        before = len(self.fake.calls)
        self.call("POST", "/api/rooms/%s/seats/0" % r["code"], {"name": "Dr Rao", "transcript": LECT})
        self.call("POST", "/api/rooms/%s/doppelganger" % r["code"], {"name": "Dr Rao", "fill_all": True})
        self.assertEqual(len(self.fake.calls), before)

    def test_arena_missing_provider_list_defaults_to_gemini(self):
        flag = self.srv.app.arena.cloud_flag({"cloud_consent": True, "consent_names": ["A"]})
        self.assertTrue(flag["gemini"])
        self.assertFalse(flag["groq"])

    def test_arena_provider_list_must_be_a_list(self):
        with self.assertRaises(ValueError):
            self.srv.app.arena.cloud_flag({"cloud_consent": True, "consent_names": ["A"], "cloud_providers": "gemini"})

    def test_repeat_reverse_submissions_earn_xp_once(self):
        st, d = self.call("POST", "/api/sessions", {"title": "Heat", "key_points": KP, "students": 2})
        sid = d["id"]
        for i in range(3):
            self.call("PUT", "/api/sessions/%s/steps/%d/transcript" % (sid, i), {"transcript": LECT})
        self.call("POST", "/api/sessions/%s/analyze" % sid, {})
        total = 0
        for _ in range(4):
            _, r = self.call("POST", "/api/sessions/%s/reverse" % sid, {"text": LECT, "name": "Ana"})
            total += r.get("xp", 0)
        self.assertLessEqual(total, 50)

    def test_error_messages_never_carry_the_key(self):
        os.environ["GEMINI_API_KEY"] = "super-secret-gemini-key"
        os.environ["GEMINI_BASE_URL"] = "http://127.0.0.1:1"
        try:
            with self.assertRaises(cloud.CloudError) as cm:
                cloud.gemini_text("x")
        finally:
            os.environ["GEMINI_API_KEY"] = "gk"
            os.environ["GEMINI_BASE_URL"] = self.fake.url
        self.assertNotIn("super-secret-gemini-key", str(cm.exception))

    def test_names_helper(self):
        self.assertEqual(arena.clean_names([" Ana ", ""]), ["Ana"])
        self.assertEqual(arena.clean_names(None), [])
        with self.assertRaises(ValueError):
            arena.clean_names("Ana")


class Gaps(Base):
    keys = True

    def chain(self):
        sid = self.make()
        self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "offline"})
        return sid

    def test_verdict_cannot_target_the_lecturer(self):
        sid = self.chain()
        _, doc = self.call("GET", "/api/sessions/%s" % sid)
        pid = doc["analysis"]["points"][0]["id"]
        for step in (0, True, -1, 9, "1"):
            st, d = self.call("POST", "/api/sessions/%s/verdict" % sid, {"point_id": pid, "step": step, "status": "lost"})
            self.assertEqual(st, 400, step)
        _, after = self.call("GET", "/api/sessions/%s" % sid)
        self.assertEqual(after["verdicts"], [])

    def test_confirmed_challenge_aimed_at_the_lecturer_changes_nothing(self):
        sid = self.chain()
        doc = self.srv.app.store.get(sid)
        pid = doc["analysis"]["points"][0]["id"]
        doc["challenges"].append({"point_id": pid, "message": "m", "reply": "r", "engine": "offline", "state": "pending", "status": "lost", "step": 0})
        self.srv.app.store.save(doc)
        st, d = self.call("POST", "/api/sessions/%s/challenges/0/confirm" % sid, {})
        self.assertEqual(st, 200)
        self.assertEqual(self.srv.app.store.get(sid)["verdicts"], [])

    def test_paths_outside_the_static_folder_are_refused(self):
        import http.client
        for path in ("/../whisperchain/server.py", "/%2e%2e/whisperchain/server.py", "/..%2fwhisperchain%2fserver.py", "/static/../server.py"):
            conn = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
            conn.request("GET", path)
            r = conn.getresponse()
            body = r.read()
            conn.close()
            self.assertNotIn(b"def make_handler", body, path)

    def test_cloud_analysis_is_written_to_the_data_log(self):
        sid = self.chain()
        self.call("POST", "/api/sessions/%s/consent" % sid, {"names": ["Ana"], "gemini": True})
        self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "gemini"})
        _, e = self.call("GET", "/api/sessions/%s/egress" % sid)
        self.assertTrue(any(x["service"] == "gemini" for x in e["egress"]))

    def test_consent_for_one_service_does_not_allow_another(self):
        sid = self.chain()
        self.call("POST", "/api/sessions/%s/consent" % sid, {"names": ["Ana"], "groq": True})
        before = len(self.fake.calls)
        self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "gemini"})
        gemini_calls = [c for c in self.fake.calls[before:] if "generateContent" in str(c)]
        self.assertEqual(gemini_calls, [])
        _, e = self.call("GET", "/api/sessions/%s/egress" % sid)
        self.assertFalse(any(x["service"] == "gemini" for x in e["egress"]))
