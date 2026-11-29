import json
import os
import tempfile
import threading
import time
import urllib.error
import urllib.request
from unittest import mock

from tests.test_api import Base
from whisperchain import arena
from whisperchain.server import build_server
from whisperchain.store import Store


class RoomAccess(Base):
    point = "Sound travels through matter."

    def create(self, visibility="private"):
        status, room = self.call("POST", "/api/rooms", {
            "host": "Rao", "students": 2, "key_points": self.point, "visibility": visibility,
        })
        self.assertEqual(status, 201)
        code = room["code"]
        sid = self.srv.app.store.doc_get("room", code)["session"]
        return f"/api/rooms/{code}", f"/api/sessions/{sid}", sid

    def fill(self, room):
        self.assertEqual(self.call("POST", room + "/seats/0", {"name": "Rao", "transcript": self.point})[0], 200)
        self.assertEqual(self.call("POST", room + "/seats/1", {"name": "Ana", "transcript": "The room is quiet."})[0], 200)
        self.assertEqual(self.call("POST", room + "/doppelganger", {"name": "Rao", "fill_all": True})[0], 200)

    def test_private_room_uses_seats_and_reveals_only_to_members(self):
        room, session, sid = self.create()
        self.assertEqual(self.call("POST", room + "/join", {"name": "Ana"})[0], 200)
        self.assertEqual(self.call("POST", room + "/join", {"name": "Ana"}, member=False)[0], 403)
        self.assertEqual(self.call("GET", room + "/turn?name=Ana", member=False)[0], 403)
        self.assertEqual(self.call("POST", room + "/seats/0", {"name": "Rao", "transcript": self.point}, member=False)[0], 403)
        self.assertEqual(self.call("POST", room + "/doppelganger", {"name": "Rao"}, member=False)[0], 403)
        self.srv.app.store.save_audio(sid, 0, b"recording")
        for method, path, body in (
            ("GET", "", None),
            ("GET", "/report", None),
            ("GET", "/steps/0/audio", None),
            ("PUT", "/steps/0/transcript", {"text": "Another explanation."}),
            ("POST", "/consent", {"names": ["Ana"], "gemini": True}),
        ):
            self.assertEqual(self.call(method, session + path, body)[0], 403)
        self.assertEqual(self.call("GET", room + "/seats/0/audio?name=Ana", member=False)[0], 403)
        self.assertEqual(self.call("GET", room + "/seats/0/audio?name=Ana"), (200, b"recording"))
        self.fill(room)
        self.assertEqual(self.call("GET", room + "/reveal", member=False)[0], 403)
        self.assertEqual(self.call("GET", room + "/reveal")[1]["session"], sid)
        self.assertEqual(self.call("GET", session + "/steps/0/audio", member=False)[0], 403)
        self.assertEqual(self.call("GET", session + "/steps/0/audio"), (200, b"recording"))
        self.assertEqual(self.call("GET", session)[1]["editable_steps"], [0, 1])
        self.assertEqual(self.call("PUT", session + "/steps/2/transcript", {"text": "changed"})[0], 403)
        self.assertEqual(self.call("PUT", session + "/steps/1/transcript", {"text": "reviewed"})[0], 200)
        self.assertEqual(self.call("POST", "/api/boss", {"session": sid, "name": "Ana"}, member=False)[0], 403)
        self.assertEqual(self.call("POST", "/api/boss", {"session": sid, "name": "Ana"})[0], 201)
        self.assertEqual(self.call("GET", "/api/dashboard", member=False)[1]["points"], [])
        self.assertEqual(self.call("GET", "/api/dashboard")[1]["points"][0]["text"], self.point)
        self.assertEqual(self.call("POST", room + "/join", {"name": "New student"}, member=False)[0], 403)

    def test_public_results_remain_readable_with_member_only_edits(self):
        room, session, sid = self.create(visibility="public")
        self.assertEqual(self.call("POST", room + "/join", {"name": "Ana"})[0], 200)
        self.fill(room)
        self.assertEqual(self.call("GET", room + "/reveal", member=False)[1]["session"], sid)
        self.assertEqual(self.call("GET", session, member=False)[1]["editable_steps"], [])
        self.assertEqual(self.call("POST", session + "/repair", {"text": self.point}, member=False)[0], 403)
        self.assertEqual(self.call("POST", session + "/repair", {"text": self.point})[0], 200)

    def test_older_room_cannot_be_reclaimed_and_orphaned_room_fails_closed(self):
        room, session, sid = self.create()
        store = self.srv.app.store
        code = room.rsplit("/", 1)[-1]
        doc = store.get(sid)
        del doc["room_code"]
        store.save(doc)
        saved = store.doc_get("room", code)
        del saved["seats"][0]["access"]
        store.doc_put("room", code, saved)
        self.assertEqual(self.call("GET", session)[0], 403)
        self.assertEqual(self.call("POST", room + "/join", {"name": "Rao"}, member=False)[0], 403)
        doc["room_code"] = "MISSING"
        store.save(doc)
        self.assertEqual(self.call("GET", session)[0], 403)

    def post_raw(self, path, body, headers=None):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), method="POST",
                                     headers=dict({"Content-Type": "application/json", "X-Whisper-Token": self.srv.app.live_token}, **(headers or {})))
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.headers.get("Set-Cookie")

    def test_seat_cookie_is_secure_only_over_https_and_never_stored_plain(self):
        body = {"host": "Rao", "students": 2, "key_points": self.point}
        _, plain = self.post_raw("/api/rooms", body)
        _, ignored = self.post_raw("/api/rooms", body, {"X-Forwarded-Proto": "https"})
        with mock.patch.dict(os.environ, {"WHISPER_TRUST_PROXY": "1"}):
            _, secure = self.post_raw("/api/rooms", body, {"X-Forwarded-Proto": "https"})
        self.assertNotIn("Secure", plain)
        self.assertNotIn("Secure", ignored)
        self.assertIn("HttpOnly", plain)
        self.assertTrue(secure.endswith("; Secure"))
        token = plain.split("=", 1)[1].split(";", 1)[0]
        code = plain.split("=", 1)[0].split("_")[2]
        stored = json.dumps(self.srv.app.store.doc_get("room", code))
        self.assertNotIn(token, stored)
        self.assertIn(arena.seat_hash(token), stored)

    def test_joining_is_limited_per_address(self):
        room, _, _ = self.create()
        codes = [self.call("POST", room + "/join", {"name": "P%d" % i}, member=False)[0] for i in range(31)]
        self.assertEqual(codes.count(429), 1)
        self.assertEqual(codes[0], 200)

    def test_room_codes_use_only_the_alphabet(self):
        code = self.srv.app.arena.new_code()
        self.assertRegex(code, "^[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{6}$")

    def test_creating_rooms_is_limited_and_old_entries_are_dropped(self):
        body = {"host": "Rao", "students": 2, "key_points": self.point}
        codes = [self.call("POST", "/api/rooms", body, member=False)[0] for _ in range(31)]
        self.assertEqual(codes[-1], 429)
        room = "/api/rooms/%s" % self.srv.app.store.doc_list("room", None)[0]["code"]
        self.assertEqual(self.call("POST", room + "/join", {"name": "Zed"}, member=False)[0], 200)
        app = self.srv.app
        app.joins = {("create", str(i)): [time.monotonic() - 999] for i in range(5001)}
        self.assertTrue(app.attempt_allowed("create", "fresh"))
        self.assertEqual(list(app.joins), [("create", "fresh")])

    def test_proxy_address_is_used_only_when_trusted(self):
        room, _, _ = self.create()
        def join(i, forwarded):
            return self.post_raw_status(room + "/join", {"name": "Q%d" % i}, {"X-Forwarded-For": forwarded})
        for i in range(30):
            join(i, "9.9.9.9")
        self.assertEqual(join(40, "9.9.9.9"), 429)
        with mock.patch.dict(os.environ, {"WHISPER_TRUST_PROXY": "1"}):
            self.assertNotEqual(join(41, "8.8.8.8, 7.7.7.7"), 429)
            self.assertEqual(join(42, ""), 429)

    def post_raw_status(self, path, body, headers):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), method="POST",
                                     headers=dict({"Content-Type": "application/json", "X-Whisper-Token": self.srv.app.live_token}, **headers))
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_failed_delete_still_removes_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            store.save_audio("s1", 0, b"x")
            path = store.audio_path("s1", 0)
            self.assertTrue(os.path.exists(path))
            store.db = mock.Mock(execute=mock.Mock(side_effect=RuntimeError("db down")))
            with self.assertRaises(RuntimeError):
                store.delete_session("s1")
            self.assertFalse(os.path.exists(path))


class HostAllowlist(Base):
    def test_lan_server_with_allowed_hosts_refuses_other_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"WHISPER_ALLOWED_HOSTS": "class.example.org"}):
                srv = build_server("0.0.0.0", 0, tmp)
                threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
                def status(host):
                    req = urllib.request.Request("http://127.0.0.1:%d/api/health" % srv.server_address[1], headers={"Host": host})
                    try:
                        with urllib.request.urlopen(req, timeout=10) as r:
                            return r.status
                    except urllib.error.HTTPError as e:
                        return e.code
                try:
                    self.assertEqual(status("evil.example.net"), 403)
                    self.assertNotEqual(status("class.example.org"), 403)
                finally:
                    srv.shutdown()
                    srv.server_close()


class OddHosts(Base):
    def status(self, host):
        req = urllib.request.Request(self.base + "/api/health", headers={"Host": host})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_odd_host_forms(self):
        self.assertEqual(self.status("localhost:80:80"), 403)
        self.assertEqual(self.status("[::2]:80"), 403)
        self.assertNotEqual(self.status("[::1]:80"), 403)
        self.assertNotEqual(self.status("localhost:80"), 403)
