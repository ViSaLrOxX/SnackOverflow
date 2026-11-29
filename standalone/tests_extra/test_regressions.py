import http.client
import json
import tempfile
import unittest

from tests.test_analysis import KP
from tests.test_api import Base
from whisperchain import server, uploadscan
from whisperchain.store import Store


class Headers(Base):
    def send(self, method, path, body=b"", headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        try:
            conn.putrequest(method, path)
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


if __name__ == "__main__":
    unittest.main()
