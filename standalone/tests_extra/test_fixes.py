"""One test or more for each fault fixed after the review."""
import http.client
import http.server
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.request
from unittest import mock

from tests.test_api import Base
from tests.test_analysis import KP, CHAIN
from whisperchain import analysis, arena, cloud, engine, lecture, uploadscan
from whisperchain.store import StorageUnavailable, Store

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

    def remove(self, sid, key=None, host=""):
        headers = {"X-Whisper-Token": self.srv.app.live_token}
        if key is not None:
            headers["X-Host-Key"] = key
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
        self.addCleanup(c.close)
        c.request("DELETE", "/api/sessions/%s%s" % (sid, "?host=" + host if host else ""), headers=headers)
        r = c.getresponse()
        return r.status, json.loads(r.read())

    def test_room_chain_is_deleted_only_with_the_host_key(self):
        _, made = self.call("POST", "/api/rooms", {"host": "Dr Rao", "key_points": KP, "students": 2,
                                                    "visibility": "public"})
        _, other = self.call("POST", "/api/rooms", {"host": "Dr Rao", "key_points": KP, "students": 2})
        self.assertRegex(made["host_key"], r"^[A-Za-z0-9_-]{24}$")
        self.assertNotEqual(made["host_key"], other["host_key"])
        sid = self.srv.app.store.doc_get("room", made["code"])["session"]
        status, body = self.remove(sid, made["host_key"])
        self.assertEqual(status, 403)
        self.assertIn("still running", body["error"])
        self.finish(made["code"])
        for path in ("/api/rooms/" + made["code"], "/api/rooms", "/api/sessions/" + sid):
            seen = json.dumps(self.call("GET", path)[1])
            self.assertNotIn(made["host_key"], seen)
            self.assertNotIn("key_hash", seen)
        self.assertNotIn(made["host_key"], json.dumps(self.srv.app.store.doc_get("room", made["code"])))
        for key, host in ((None, ""), (None, "Dr%20Rao"), (other["host_key"], "Dr%20Rao"), (",", "")):
            status, body = self.remove(sid, key, host)
            self.assertEqual(status, 403, (key, host))
            self.assertIn("host key", body["error"])
        self.assertEqual(self.remove(sid, "wrong, %s" % made["host_key"])[0], 200)
        self.assertIsNone(self.srv.app.store.doc_get("room", made["code"]))
        self.assertIsNone(self.srv.app.store.get(sid))

    def test_room_made_by_an_earlier_version_is_deleted_by_naming_its_host(self):
        code = self.room()
        self.finish(code)
        room = self.srv.app.store.doc_get("room", code)
        del room["key_hash"]
        self.srv.app.store.doc_put("room", code, room)
        sid = room["session"]
        doc = self.srv.app.store.get(sid)
        del doc["host"]
        self.srv.app.store.save(doc)
        self.assertEqual(self.remove(sid)[0], 403)
        self.assertEqual(self.remove(sid, host="Ben")[0], 403)
        self.assertEqual(self.remove(sid, host="dr%20rao")[0], 200)

    def test_public_rooms_are_not_hidden_behind_newer_private_or_finished_ones(self):
        _, made = self.call("POST", "/api/rooms", {"host": "Dr Rao", "key_points": KP, "students": 2,
                                                    "visibility": "public"})
        room = self.srv.app.store.doc_get("room", made["code"])
        for i in range(205):
            self.srv.app.store.doc_put("room", "P%03d" % i, dict(room, code="P%03d" % i, visibility="private"))
        self.assertEqual([r["code"] for r in self.call("GET", "/api/rooms")[1]["rooms"]], [made["code"]])
        for i in range(205):
            self.srv.app.store.doc_put("room", "Q%03d" % i, dict(room, code="Q%03d" % i))
        self.assertEqual(len(self.call("GET", "/api/rooms")[1]["rooms"]), 200)

    def test_deleting_a_chain_deletes_the_battle_made_from_it(self):
        sid = self.make()
        self.srv.app.analyze(self.srv.app.store.get(sid), "offline")
        _, battle = self.call("POST", "/api/boss", {"name": "Ana", "session": sid})
        _, plain = self.call("POST", "/api/boss", {"name": "Ana"})
        self.assertEqual(self.srv.app.store.doc_get("boss", battle["id"])["session"], sid)
        self.assertEqual(self.call("DELETE", "/api/sessions/" + sid)[0], 200)
        self.assertEqual(self.call("GET", "/api/boss/" + battle["id"])[0], 404)
        self.assertEqual(self.call("GET", "/api/boss/" + plain["id"])[0], 200)

    def test_a_delete_the_store_cannot_do_is_reported(self):
        sid = self.make()
        with mock.patch.object(self.srv.app.store, "delete_session", side_effect=StorageUnavailable("not deleted")):
            self.assertEqual(self.call("DELETE", "/api/sessions/" + sid), (503, {"error": "not deleted"}))

    def test_a_comparison_is_marked_old_when_the_chain_changes(self):
        sid = self.make()
        base = "/api/sessions/" + sid

        def stale():
            return self.call("GET", base)[1]["analysis"].get("stale", False)

        def compare():
            self.assertEqual(self.call("POST", base + "/analyze", {"engine": "offline"})[0], 200)
            self.assertFalse(stale())

        compare()
        self.call("PUT", base + "/steps/1/transcript", {"text": CHAIN[1]})
        self.assertFalse(stale())
        self.call("PUT", base + "/steps/1/audio", raw=b"abc", ctype="audio/webm")
        self.assertFalse(stale())
        self.call("PUT", base + "/steps/1/audio", raw=b"abcd", ctype="audio/webm")
        self.assertTrue(stale())
        self.assertIn("may be out of date", analysis.session_brief(self.srv.app.store.get(sid)))
        compare()
        self.assertNotIn("may be out of date", analysis.session_brief(self.srv.app.store.get(sid)))
        self.call("PUT", base + "/steps/1/transcript", {"text": "Something else entirely."})
        self.assertTrue(stale())
        compare()
        with mock.patch.object(self.srv.app, "need_consent"), \
                mock.patch.object(cloud, "capabilities", return_value={"gemini": True}), \
                mock.patch.object(cloud, "gemini_transcribe", return_value="Heard anew."):
            self.assertEqual(self.call("POST", base + "/steps/1/transcribe", {})[0], 200)
            self.assertTrue(stale())
            compare()
            self.assertEqual(self.call("POST", base + "/steps/1/transcribe", {})[0], 200)
        self.assertFalse(stale())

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


class Denials(unittest.TestCase):
    def status(self, said):
        point = analysis.parse_key_points("A heat pump creates new heat | wrong: creates heat")[0]
        return analysis.judge(point, said)["status"]

    def test_a_denial_reaches_to_the_end_of_its_clause(self):
        for said in ("None of this means a heat pump creates new heat.",
                     "This does not mean that a heat pump creates new heat.",
                     "It is not true that a heat pump creates heat.",
                     "It's false to say that a heat pump creates new heat.",
                     "Nobody should believe that a heat pump creates new heat.",
                     "That isn't the case that a heat pump creates new heat"):
            self.assertNotEqual(self.status(said), "survived", said)
            self.assertEqual(analysis.judge(analysis.parse_key_points("x y | wrong: creates heat")[0],
                                            said)["wrong_found"], [], said)

    def test_a_denial_stops_there_and_agreement_is_not_one(self):
        for said in ("It is true that a heat pump creates new heat.",
                     "It's not true that pumps stop, but a heat pump creates new heat.",
                     "This does not mean it is loud. A heat pump creates new heat.",
                     "None of this means much, a heat pump creates new heat."):
            self.assertEqual(self.status(said), "survived", said)
        self.assertEqual(analysis.denied_positions("this does not mean noise but pumps hum"), {4})


class Profiles(unittest.TestCase):
    def profile(self, events=(), **extra):
        events = [{"activity": a, "ref": r, "xp": x, "day": d} for a, r, x, d in events]
        out = {"name": "Ana", "key": "ana", "events": events, "xp": sum(e["xp"] for e in events), "badges": [],
               "scores": {}, "streak": 0, "best_streak": 0, "last_day": None, "opt_in": False}
        out.update(extra)
        return out

    def test_each_activity_counts_once_and_streaks_carry_on(self):
        kept = self.profile([("quiz", "1", 10, "2026-01-01")], badges=["a"], scores={"s": 1}, streak=3,
                            best_streak=5, last_day="2026-01-01", opt_in=True, opt_in_chosen=True)
        newer = self.profile([("quiz", "1", 10, "2026-01-01"), ("quiz", "2", 5, "2026-01-02"),
                              ("duel", "3", 7, "2026-01-02")], badges=["a", "b"], scores={"t": 2}, streak=1,
                             best_streak=1, last_day="2026-01-02")
        out = arena.merge_profile(kept, newer)
        self.assertEqual((out["xp"], len(out["events"]), out["badges"], out["scores"]),
                         (22, 3, ["a", "b"], {"s": 1, "t": 2}))
        self.assertEqual((out["streak"], out["best_streak"], out["last_day"], out["opt_in"]),
                         (4, 5, "2026-01-02", True))

    def test_a_gap_restarts_the_streak_and_a_chosen_opt_out_is_kept(self):
        kept = self.profile(opt_in=True, opt_in_chosen=True)
        newer = self.profile([("quiz", "2", 5, "2026-01-09")], opt_in=False, opt_in_chosen=True)
        out = arena.merge_profile(kept, newer)
        self.assertEqual((out["streak"], out["best_streak"], out["opt_in"]), (1, 1, False))
        later = arena.merge_profile(dict(out, streak=4, last_day="2026-01-09"),
                                    self.profile([("quiz", "9", 1, "2026-01-02"), ("quiz", "10", 1, "2026-01-20")]))
        self.assertEqual((later["streak"], later["last_day"]), (1, "2026-01-20"))


class Proxy(unittest.TestCase):
    def test_link_checks_only_use_the_proxy_for_search_hosts(self):
        proxy = uploadscan.TrustedOnlyProxy({"http": "http://proxy.invalid:3128"})
        with mock.patch.object(uploadscan, "trusted_hosts", return_value={"search.example"}):
            other = urllib.request.Request("http://elsewhere.example/page")
            self.assertIsNone(proxy.proxy_open(other, "http://proxy.invalid:3128", "http"))
            self.assertEqual((other.host, other.has_proxy()), ("elsewhere.example", False))
            search = urllib.request.Request("http://Search.Example/page")
            self.assertIsNone(proxy.proxy_open(search, "http://proxy.invalid:3128", "http"))
            self.assertEqual(search.host, "proxy.invalid:3128")
