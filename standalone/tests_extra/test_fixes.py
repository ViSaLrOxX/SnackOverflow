"""One test or more for each fault fixed after the review."""
import http.client
import http.server
import json
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from tests.test_api import Base
from tests.test_analysis import KP, CHAIN
from whisperchain import analysis, engine, lecture, uploadscan
from whisperchain.store import Store

PUMP = "A heat pump moves heat from a cold place to a warm place"


class Names(Base):
    def room(self, host="Dr Rao"):
        code, r = self.call("POST", "/api/rooms", {"host": host, "title": "热泵", "key_points": KP, "students": 2})
        self.assertEqual(code, 201)
        return r["code"]

    def test_interview_and_boss_finish_for_names_in_any_script(self):
        for name in ("李雷", "Ольга", "विशाल", "!!!"):
            _, iv = self.call("POST", "/api/interviews", {"name": name, "count": 2})
            for _ in range(2):
                code, r = self.call("POST", "/api/interviews/%s/answer" % iv["id"], {"text": "I would test it."})
                self.assertEqual(code, 200, r)
            self.assertTrue(r["interview"]["done"])
            self.assertGreater(self.srv.app.arena.profile(name)["xp"], 0)

    def test_accented_names_have_their_own_profiles(self):
        arena = self.srv.app.arena
        self.assertNotEqual(arena.profile("Zoë")["key"], arena.profile("Zoé")["key"])
        with self.assertRaises(ValueError):
            arena.profile("  ")

    def test_profile_saved_under_the_old_key_is_kept(self):
        arena = self.srv.app.arena
        old = dict(arena.profile("zo"), name="Zoë", xp=40)
        self.srv.app.store.doc_put("profile", "zo", old)
        self.assertEqual(arena.profile("Zoë")["xp"], 40)
        self.assertEqual(arena.profile("Zoé")["xp"], 0)

    def test_profile_address_is_decoded(self):
        self.call("POST", "/api/arena/profile", {"name": "Dr Rao", "opt_in": True})
        _, p = self.call("GET", "/api/arena/profile/Dr%20Rao")
        self.assertTrue(p["opt_in"])

    def test_leaderboard_is_not_cut_off_at_two_hundred_profiles(self):
        self.call("POST", "/api/arena/profile", {"name": "Early", "opt_in": True})
        for i in range(201):
            self.srv.app.store.doc_put("profile", "p%d" % i, dict(self.srv.app.arena.profile("p%d" % i)))
        _, board = self.call("GET", "/api/arena/leaderboard")
        self.assertEqual([r["name"] for r in board["individual"]], ["Early"])

    def finish(self, code):
        self.call("POST", "/api/rooms/%s/seats/0" % code, {"name": "Dr Rao", "transcript": "Heat moves from cold to warm using electricity."})
        self.call("POST", "/api/rooms/%s/doppelganger" % code, {"name": "Dr Rao", "fill_all": True})
        self.assertTrue(self.srv.app.store.doc_get("room", code)["done"])

    def test_room_chain_is_deleted_by_its_host_only(self):
        code = self.room()
        self.finish(code)
        sid = self.srv.app.store.doc_get("room", code)["session"]
        path = "/api/sessions/" + sid
        self.assertEqual(self.call("DELETE", path)[0], 403)
        self.assertEqual(self.call("DELETE", path + "?host=Ben")[0], 403)
        self.assertEqual(self.call("DELETE", path + "?host=dr%20rao")[0], 200)
        self.assertIsNone(self.srv.app.store.doc_get("room", code))
        self.assertIsNone(self.srv.app.store.get(sid))

    def test_room_made_by_an_earlier_version_can_be_deleted(self):
        code = self.room()
        self.finish(code)
        sid = self.srv.app.store.doc_get("room", code)["session"]
        doc = self.srv.app.store.get(sid)
        del doc["host"]
        self.srv.app.store.save(doc)
        self.assertEqual(self.call("DELETE", "/api/sessions/%s?host=Dr%%20Rao" % sid)[0], 200)

    def test_boss_question_does_not_give_away_the_answer(self):
        _, d = self.call("POST", "/api/sessions", {"title": "Heat", "key_points": KP, "students": 2})
        doc = self.srv.app.store.get(d["id"])
        for i, t in enumerate([CHAIN[0], "It is warm.", "It is a heater."]):
            doc["steps"][i]["transcript"] = t
        self.srv.app.store.save(doc)
        self.srv.app.analyze(doc, "offline")
        _, boss = self.call("POST", "/api/boss", {"name": "Ana", "session": d["id"]})
        for p in doc["points"]:
            self.assertNotIn(p["text"], boss["question"])
        _, r = self.call("POST", "/api/boss/%s/answer" % boss["id"], {"player": "Ana", "text": boss["question"]})
        self.assertFalse(self.call("GET", "/api/boss/" + boss["id"])[1]["won"])


class Requests(Base):
    def test_wrong_value_types_are_refused_politely(self):
        sid = self.make()
        self.assertEqual(self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "offline"})[0], 200)
        pid = self.srv.app.store.get(sid)["points"][0]["id"]
        self.call("POST", "/api/sessions/%s/challenge" % sid,
                  {"point_id": pid, "message": "no", "source": "voice", "step": 1, "status": []})
        self.assertEqual(self.call("POST", "/api/sessions/%s/challenges/0/confirm" % sid, {})[0], 200)
        steps = len(self.srv.app.store.get(sid)["steps"])
        self.assertEqual(self.call("POST", "/api/sessions/%s/multilingual" % sid,
                                   {"langs": [["x"]] + ["en"] * (steps - 1)})[0], 400)

    def connection(self):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
        self.addCleanup(c.close)
        return c

    def ask(self, c, method, path, body=None, headers=None):
        c.request(method, path, body, headers or {})
        r = c.getresponse()
        r.read()
        return r

    def test_connection_survives_an_early_refusal(self):
        for path, headers in (("/api/sessions", {"Origin": "http://evil.example"}),
                              ("/api/sessions/nope/consent", {})):
            c = self.connection()
            self.assertIn(self.ask(c, "POST", path, b'{"a": 1}', headers).status, (403, 404))
            self.assertEqual(self.ask(c, "GET", "/api/config").status, 200)

    def test_connection_is_closed_when_the_body_cannot_be_skipped(self):
        for headers in ({"Content-Length": str(2 * 1024 * 1024)}, {"Content-Length": "x"},
                        {"Transfer-Encoding": "chunked"}):
            c = self.connection()
            c.putrequest("POST", "/api/nothing")
            for k, v in headers.items():
                c.putheader(k, v)
            c.endheaders()
            r = c.getresponse()
            self.assertEqual((r.status, r.getheader("Connection")), (404, "close"))
            r.read()

    def test_scan_library_keeps_every_upload_made_at_once(self):
        text = " ".join("word%d" % i for i in range(60))
        threads = [threading.Thread(target=self.srv.app.remember_scan, args=("f%d" % i, text)) for i in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(self.srv.app.library()), 20)

    def test_lecture_notes_with_long_sentences(self):
        a = ("Thermodynamically speaking, refrigeration equipment continuously transfers environmental energy from "
             "considerably colder surroundings into noticeably warmer residential accommodation using electrically "
             "powered compression machinery throughout wintertime.")
        b = ("Consequently, manufacturers carefully engineer pressurised refrigerant circulation systems, incorporating "
             "specialised evaporators, condensers and expansion components, guaranteeing satisfactory performance "
             "characteristics under unfavourable meteorological conditions.")
        code, doc = self.call("POST", "/api/lecture", {"notes": a + " " + b, "students": 2})
        self.assertEqual(code, 201, doc)
        self.assertTrue(all(len(p["text"]) <= 200 for p in doc["points"]))
        self.assertEqual(len(lecture.shorten("x" * 300)), 200)


class Marking(unittest.TestCase):
    def test_neither_nor_and_none_deny(self):
        for point, said in (("A heat pump creates new heat", "A heat pump neither creates new heat nor destroys it."),
                            ("The pump needs electricity", "The pump needs neither electricity nor fuel.")):
            self.assertNotEqual(engine.judge(analysis.parse_key_points(point)[0], said)["status"], "survived", said)

    def test_narration_names_the_lecturer(self):
        change = {"to": "distorted", "dropped": ["cold"], "introduced": [], "to_phrase": "creates heat"}
        self.assertIn("between the lecturer and student 1", analysis.narration_line(1, change))
        self.assertIn("between student 1 and student 2", analysis.narration_line(2, change))


class Storage(unittest.TestCase):
    def test_a_save_that_moves_to_sqlite_keeps_the_chain(self):
        try:
            import psycopg
            from whisperchain import store_pg
        except ImportError:
            self.skipTest("psycopg is not installed")

        class Lost(store_pg.PgStore):
            def __init__(self):
                pass

            def save(self, doc):
                raise psycopg.OperationalError("lost")

            def connect(self):
                raise psycopg.OperationalError("down")

        with tempfile.TemporaryDirectory() as tmp:
            store = store_pg.ResilientStore(Lost(), tmp)
            store.save({"id": "abc", "title": "kept"})
            self.assertEqual(store.get("abc")["title"], "kept")
            store.save({"id": "abc", "title": "changed"})
            self.assertEqual(store.get("abc")["title"], "changed")
            store.impl.db.close()

    def test_doc_list_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            for i in range(3):
                store.doc_put("k", str(i), {"i": i})
            self.assertEqual(len(store.doc_list("k", 2)), 2)
            self.assertEqual(len(store.doc_list("k", None)), 3)
            store.db.close()


class Scanning(unittest.TestCase):
    def test_crafted_text_is_handled_quickly(self):
        began = time.monotonic()
        uploadscan.marker_scan("x" + "\n" * 30000 + "x", {})
        uploadscan.read_upload("a.html", b"<" * 300000)
        uploadscan.read_upload("a.html", b"<script " * 40000)
        self.assertLess(time.monotonic() - began, 5)

    def test_notices_are_still_found(self):
        for text in ("\n\n  -- Do not distribute.", "__Not to be copied.", "Week 1.\nPlease do not copy."):
            self.assertTrue(uploadscan.marker_scan(text, {}), repr(text))

    def test_html_is_stripped_as_before(self):
        page = (b"<p>a</p><SCRIPT type=x>hidden()</script><style>b{}</style><style>c</style>d <> e < f"
                b"<script>never closed")
        text = uploadscan.read_upload("a.html", page)["text"]
        self.assertEqual(text.split(), ["a", "d", "<>", "e", "never", "closed"])
        self.assertEqual(uploadscan.strip_html("<nav><script>x</nav>y<p>z", ("script", "nav")).split(), ["y", "z"])

    def test_address_that_changes_after_the_check_is_refused(self):
        hits = []

        class Page(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = "http://127.0.0.1:%d/page" % server.server_address[1]
        clean = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
        with mock.patch.dict(os.environ, clean, clear=True):
            with mock.patch.object(uploadscan, "public_url_problem", return_value=""):
                with self.assertRaisesRegex(uploadscan.cloud.CloudError, "request failed"):
                    uploadscan.safe_get(url)
                self.assertEqual(hits, [])
                with mock.patch.object(uploadscan, "trusted_hosts",
                                       return_value={"127.0.0.1:%d" % server.server_address[1]}):
                    self.assertEqual(uploadscan.safe_get(url)[1], b"ok")
                with self.assertRaisesRegex(uploadscan.cloud.CloudError, "request failed"):
                    uploadscan.safe_get(url.replace("http:", "https:"))
