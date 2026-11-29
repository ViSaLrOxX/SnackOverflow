import http.client
import json
import os
import tempfile
import unittest
from unittest import mock

from tests.test_analysis import KP
from tests.test_api import Base
from whisperchain import analysis, arena, cloud, server, uploadscan
from whisperchain.store import Store


class Headers(Base):
    def send(self, method, path, body=b"", headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        try:
            conn.putrequest(method, path)
            if self.cookies:
                conn.putheader("Cookie", "; ".join(f"{cookie.name}={cookie.value}" for cookie in self.cookies))
            for name, value in (headers or {}).items():
                conn.putheader(name, value)
            conn.endheaders()
            if body:
                conn.send(body)
            reply = conn.getresponse()
            return reply.status, dict(reply.getheaders()), reply.read()
        finally:
            conn.close()

    def upload(self, sid, kind, data=b"<script>alert(1)</script>", **extra):
        headers = {"Content-Length": str(len(data)), **extra}
        if kind is not None:
            headers["Content-Type"] = kind
        return self.send("PUT", "/api/sessions/%s/steps/1/audio" % sid, data, headers)

    def fetch(self, sid):
        return self.send("GET", "/api/sessions/%s/steps/1/audio" % sid)

    def test_only_audio_types_are_stored(self):
        sid = self.make(fill=False)
        for kind in ("text/html", "image/svg+xml", "application/javascript", "video/webm", "audio/html"):
            self.assertEqual(self.upload(sid, kind)[0], 415, kind)
        self.assertEqual(self.fetch(sid)[0], 404)
        for kind, want in (("audio/webm;codecs=opus", "audio/webm"), ("audio/ogg; codecs=opus", "audio/ogg"),
                           ("Audio/MP4", "audio/mp4"), (None, "audio/webm")):
            self.assertEqual(self.upload(sid, kind, b"sound")[0], 200, kind)
            status, headers, body = self.fetch(sid)
            self.assertEqual((status, headers["Content-Type"], body), (200, want, b"sound"))

    def test_every_response_forbids_sniffing(self):
        for path in ("/", "/api/config", "/api/nothing"):
            self.assertEqual(self.send("GET", path)[1]["X-Content-Type-Options"], "nosniff", path)

    def test_a_type_saved_by_an_older_version_is_served_as_plain_bytes(self):
        sid = self.make(fill=False)
        self.upload(sid, "audio/webm")
        store = self.srv.app.store
        doc = store.get(sid)
        doc["steps"][1]["mime"] = "text/html"
        store.save(doc)
        self.assertEqual(self.fetch(sid)[1]["Content-Type"], "application/octet-stream")
        _, room = self.call("POST", "/api/rooms", {"host": "Rao", "title": "H", "key_points": KP, "students": 2})
        seat_doc = store.get(store.doc_get("room", room["code"])["session"])
        seat_doc["steps"][0]["mime"] = "text/html"
        store.save(seat_doc)
        store.save_audio(seat_doc["id"], 0, b"x")
        self.call("POST", "/api/rooms/%s/join" % room["code"], {"name": "Ana"})
        status, headers, _ = self.send("GET", "/api/rooms/%s/seats/0/audio?name=Ana" % room["code"])
        self.assertEqual((status, headers["Content-Type"]), (200, "application/octet-stream"))
        self.assertEqual(server.served_audio_type(""), "audio/webm")

    def test_an_invalid_length_is_refused_at_once(self):
        for length in ("-1", "-100", "ten", "1.5", "+4"):
            status, _, body = self.send("POST", "/api/sessions", headers={
                "Content-Length": length, "Content-Type": "application/json"})
            self.assertEqual((status, json.loads(body)), (400, {"error": "invalid Content-Length"}), length)
        self.assertEqual(self.send("GET", "/api/config")[0], 200)

    def test_a_duration_that_is_not_a_number_is_ignored(self):
        sid = self.make(fill=False)
        for value in ("nan", "inf", "-inf", "1e999"):
            self.assertEqual(self.upload(sid, "audio/webm", b"abcd", **{"X-Duration": value})[0], 200)
            raw = self.send("GET", "/api/sessions/%s" % sid)[2].decode()
            self.assertEqual(json.loads(raw, parse_constant=self.fail)["steps"][1]["duration"], 0, value)


class SavedNumbers(unittest.TestCase):
    def test_numbers_browsers_cannot_read_are_cleared_when_loaded(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            doc = store.create({"steps": [{"duration": float("nan")}, {"duration": float("inf")}]})
            for loaded in (store.get(doc["id"]), store.list()[0]):
                self.assertEqual([s["duration"] for s in loaded["steps"]], [0, 0])
            store.db.close()


class RoomCodes(Base):
    def test_a_room_finished_with_a_lower_case_code_is_saved_once(self):
        _, room = self.call("POST", "/api/rooms", {"host": "Rao", "title": "H", "key_points": KP, "students": 2})
        code = room["code"]
        low = code.lower()
        self.assertNotEqual(low, code)
        names = ["Rao", "Ana", "Bo"]
        for name in names[1:]:
            self.call("POST", "/api/rooms/%s/join" % low, {"name": name})
        for seat, name in enumerate(names):
            status, view = self.call("POST", "/api/rooms/%s/seats/%d" % (low, seat),
                                     {"name": name, "transcript": "A heat pump moves heat."})
            self.assertEqual(status, 200)
        self.assertTrue(view["done"])
        self.assertTrue(self.call("GET", "/api/rooms/" + code)[1]["done"])
        self.assertIsNone(self.srv.app.store.doc_get("room", low))
        self.assertEqual([r["code"] for r in self.srv.app.store.doc_list("room")], [code])


class Notices(unittest.TestCase):
    def kinds(self, text):
        return [f["kind"] for f in uploadscan.marker_scan(text, {})]

    def test_notices_are_still_found(self):
        for text in ("Do not copy or distribute without written permission.", "Not to be redistributed.",
                     "This slide deck may not be reproduced.", "Lecture notes must not be shared outside the class.",
                     "It must not be distributed without prior written consent.", "Handout 3\nDo not distribute\n",
                     "The text may not be reproduced in any form."):
            self.assertIn("do not copy or distribute", self.kinds(text), text)

    def test_subject_matter_passes(self):
        for text in ("A heat pump must not be distributed with refrigerant already charged in the pipes.",
                     "The load must not be distributed unevenly across the beam.",
                     "Patient records must not be shared without consent.",
                     "Heat is distributed by convection. Do not copy the numbers from the graph.",
                     "Do not distribute the load on one side only."):
            self.assertEqual(self.kinds(text), [], text)


class PrivateRooms(Base):
    def room(self, visibility):
        _, room = self.call("POST", "/api/rooms", {"host": "Rao", "title": visibility, "key_points": KP,
                                                    "students": 2, "visibility": visibility})
        for name in ("Ana", "Bo"):
            self.call("POST", "/api/rooms/%s/join" % room["code"], {"name": name})
        for seat, name in enumerate(("Rao", "Ana", "Bo")):
            self.call("POST", "/api/rooms/%s/seats/%d" % (room["code"], seat),
                      {"name": name, "transcript": "A heat pump moves heat."})
        return room["code"]

    def test_the_dashboard_does_not_list_room_chains(self):
        own = self.make()
        self.assertEqual(self.call("POST", "/api/sessions/%s/analyze" % own, {"engine": "offline"})[0], 200)
        code = self.room("private")
        hidden = self.srv.app.store.doc_get("room", code)["session"]
        self.assertEqual(self.call("POST", "/api/sessions/%s/analyze" % hidden, {"engine": "offline"})[0], 403)
        self.assertTrue(self.srv.app.store.get(hidden)["analysis"])
        _, board = self.call("GET", "/api/dashboard")
        self.assertNotIn(hidden, json.dumps(board))
        self.assertIn(own, [t["id"] for t in board["titles"]])

    def test_boards_and_profiles_do_not_publish_private_room_codes(self):
        private, public = self.room("private"), self.room("public")
        for name in ("Rao", "Ana"):
            self.call("POST", "/api/arena/profile", {"name": name, "opt_in": True})
        _, board = self.call("GET", "/api/arena/leaderboard")
        self.assertEqual(sorted(g["room"] for g in board["groups"]), sorted([public, "Private room"]))
        for method, path, body in (("GET", "/api/arena/leaderboard", None), ("GET", "/api/arena/profile/Ana", None),
                                   ("POST", "/api/arena/profile", {"name": "Ana"})):
            reply = self.call(method, path, body)[1]
            self.assertNotIn(private, json.dumps(reply), path)
        recent = self.call("GET", "/api/arena/profile/Ana")[1]["recent"]
        self.assertEqual({k for e in recent for k in e}, {"activity", "xp", "day"})


class WrongTypes(Base):
    BAD = (None, "12", [], {}, 1.5, True, -1, 10 ** 13)

    def test_a_byte_count_must_be_a_whole_number(self):
        sid = self.make()
        self.consent(sid)
        for value in self.BAD:
            status, reply = self.call("POST", "/api/sessions/%s/egress" % sid,
                                      {"service": "mastra-gemini", "bytes": value})
            self.assertEqual((status, reply), (400, {"error": "bytes must be a whole number of 0 or more"}), value)
        for value in self.BAD:
            with self.assertRaises(ValueError):
                arena.byte_count(value)
        self.assertEqual(self.call("POST", "/api/sessions/%s/egress" % sid,
                                   {"service": "mastra-gemini", "bytes": 7})[0], 200)

    def test_numbers_and_lists_of_the_wrong_type_are_refused(self):
        for value in (None, [], {}, "many"):
            status, reply = self.call("POST", "/api/interviews", {"name": "Ana", "count": value})
            self.assertEqual((status, reply), (400, {"error": "count must be a whole number"}), value)
        for value in (True, 7, "Ana", {"a": 1}):
            status, reply = self.call("POST", "/api/boss", {"players": value})
            self.assertEqual((status, reply), (400, {"error": "players must be a list of names"}), value)
        self.assertEqual(self.call("POST", "/api/boss", {"players": [], "name": "Ana"})[0], 201)

    def test_endless_numbers_are_not_an_error(self):
        status, reply = self.call("POST", "/api/interviews", raw=b'{"name": "Ana", "count": Infinity}',
                                  ctype="application/json")
        self.assertEqual(status, 400, reply)
        _, made = self.call("POST", "/api/interviews", {"name": "Ana", "pressure": True})
        for number in (b"Infinity", b"NaN", b"1" + b"0" * 400):
            status, reply = self.call("POST", "/api/interviews/%s/answer" % made["id"], ctype="application/json",
                                      raw=b'{"text": "A heat pump moves heat.", "seconds": ' + number + b"}")
            self.assertEqual(status, 200, reply)
            self.assertNotIn("over_time", reply["feedback"])
        for path, field in (("/api/sessions", "students"), ("/api/lecture", "students"), ("/api/lecture", "points")):
            body = ('{"title": "H", "key_points": "Heat moves", "notes": "x", "%s": Infinity}' % field).encode()
            self.assertEqual(self.call("POST", path, raw=body, ctype="application/json")[0], 400, field)

    def test_a_deeply_nested_request_is_refused(self):
        status, reply = self.call("POST", "/api/sessions", raw=b"[" * 100000, ctype="application/json")
        self.assertEqual((status, reply), (400, {"error": "invalid json"}))

    def test_a_reply_of_the_wrong_shape_is_a_value_error(self):
        points = analysis.parse_key_points(KP)
        texts = ["A heat pump moves heat."] * 3
        for raw in ("[]", "3", {"points": 4}, {"points": ["p1"]}, {"points": [{"id": ["p1"]}]},
                    {"points": [{"id": "p1", "statuses": 3}]},
                    {"points": [{"id": p["id"], "statuses": [[1]] * 3} for p in points]}):
            with self.assertRaises(ValueError, msg=raw):
                analysis.from_gemini(points, texts, raw)

    def test_text_fields_of_the_wrong_type_count_as_empty(self):
        points = analysis.parse_key_points(KP)
        texts = ["A heat pump moves heat."] * 3
        rows = [{"id": p["id"], "statuses": ["survived", "lost", "lost"], "first_change_step": 1, "from_phrase": 4,
                 "to_phrase": 5, "explanation": [], "test_question": {}, "expected_answer": 1.5, "quote": 9}
                for p in points]
        result = analysis.from_gemini(points, texts, {"points": rows, "summary": 12})
        self.assertIsInstance(result["summary"], str)
        change = result["points"][0]["first_change"]
        self.assertEqual((change["dropped"], change["to_phrase"], change["explanation"]), ([], "", ""))

    def test_provider_replies_of_the_wrong_type_are_cloud_errors(self):
        reply = {"candidates": [{"content": {"parts": [{"text": 5}]}}]}
        with mock.patch.object(cloud, "http", return_value=(200, {}, json.dumps(reply).encode())):
            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}):
                with self.assertRaises(cloud.CloudError):
                    cloud.gemini_generate("hello")
        for vectors in (5, [1, 2], [["a"], ["b"]], [None, None]):
            body = json.dumps({"embeddings": {"float": vectors}}).encode()
            with mock.patch.object(cloud, "http", return_value=(200, {}, body)):
                with mock.patch.dict(os.environ, {"COHERE_API_KEY": "k"}):
                    with self.assertRaises(cloud.CloudError, msg=vectors):
                        cloud.cohere_embed(["a", "b"], "search_document")


if __name__ == "__main__":
    unittest.main()
