import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from whisperchain import analysis, engine
from tests.test_analysis import KP, CHAIN


class Fake(BaseHTTPRequestHandler):
    seen = []

    def do_POST(self):
        json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Fake.seen.append(self.path)
        out = {"engine": "remote-marker"} if self.path == "/engine/analyze" else {"status": "survived", "matched": [], "wrong_found": [], "negated": [], "marker": True}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


class EngineTests(unittest.TestCase):
    def setUp(self):
        engine._down_until = 0.0
        Fake.seen = []

    def test_local_when_no_url(self):
        import os
        os.environ.pop("WHISPER_ENGINE_URL", None)
        pts = analysis.parse_key_points(KP)
        out = engine.analyze_offline(pts, CHAIN)
        self.assertEqual(out, analysis.analyze_offline(pts, CHAIN))

    def test_delegates_when_url_set(self):
        import os
        srv = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        os.environ["WHISPER_ENGINE_URL"] = "http://127.0.0.1:%d" % srv.server_address[1]
        try:
            pts = analysis.parse_key_points(KP)
            self.assertEqual(engine.analyze_offline(pts, CHAIN)["engine"], "remote-marker")
            self.assertTrue(engine.judge(pts[0], CHAIN[0]).get("marker"))
            self.assertIn("/engine/judge", Fake.seen)
            def para(pid, s):
                return False
            local = engine.analyze_offline(pts, CHAIN, para)
            self.assertEqual(local, analysis.analyze_offline(pts, CHAIN, para))
            self.assertEqual(Fake.seen.count("/engine/analyze"), 1)
        finally:
            srv.shutdown()
            srv.server_close()
            os.environ.pop("WHISPER_ENGINE_URL", None)

    def test_falls_back_when_engine_is_down(self):
        import os
        os.environ["WHISPER_ENGINE_URL"] = "http://127.0.0.1:1"
        try:
            pts = analysis.parse_key_points(KP)
            self.assertEqual(engine.analyze_offline(pts, CHAIN), analysis.analyze_offline(pts, CHAIN))
        finally:
            os.environ.pop("WHISPER_ENGINE_URL", None)


if __name__ == "__main__":
    unittest.main()
