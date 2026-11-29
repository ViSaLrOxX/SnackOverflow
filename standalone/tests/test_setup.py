import os
import tempfile
import unittest

from tests.test_api import Base
from whisperchain import dotenv


class DotEnv(unittest.TestCase):
    def test_parse_handles_quotes_comments_and_export(self):
        out = dotenv.parse('# note\nA=1\nexport B="two words"\nC=\'x\'\n\nbroken line\nD=a=b\n')
        self.assertEqual(out, {"A": "1", "B": "two words", "C": "x", "D": "a=b"})

    def test_load_fills_missing_values_but_never_overrides(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, ".env")
        with open(path, "w") as f:
            f.write("WC_TEST_NEW=fresh\nWC_TEST_SET=from-file\nWC_TEST_EMPTY=\n")
        os.environ["WC_TEST_SET"] = "from-shell"
        os.environ.pop("WC_TEST_NEW", None)
        try:
            self.assertEqual(dotenv.load([path, os.path.join(d, "missing")]), [path])
            self.assertEqual(os.environ["WC_TEST_NEW"], "fresh")
            self.assertEqual(os.environ["WC_TEST_SET"], "from-shell")
            self.assertNotIn("WC_TEST_EMPTY", os.environ)
        finally:
            for k in ("WC_TEST_NEW", "WC_TEST_SET", "WC_TEST_EMPTY"):
                os.environ.pop(k, None)

    def test_example_file_lists_the_keys_and_holds_no_values(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, ".env.example")) as f:
            out = dotenv.parse(f.read())
        with open(os.path.join(root, ".gitignore")) as f:
            ignored = f.read().split()
        self.assertIn("GEMINI_API_KEY", out)
        self.assertTrue(all(v == "" for v in out.values()))
        self.assertIn(".env", ignored)


class LiveCheckNoKey(Base):
    def test_missing_key_says_where_to_put_it(self):
        st, d = self.call("POST", "/api/live-check", {"provider": "gemini"})
        self.assertEqual(st, 200)
        self.assertFalse(d["ok"])
        self.assertIn("GEMINI_API_KEY", d["detail"])
        self.assertIn(".env", d["detail"])

    def test_offline_only_makes_no_call(self):
        os.environ["WHISPER_OFFLINE_ONLY"] = "1"
        os.environ["GEMINI_API_KEY"] = "k"
        try:
            st, d = self.call("POST", "/api/live-check", {})
            self.assertFalse(d["ok"])
            self.assertIn("Offline only", d["detail"])
        finally:
            os.environ.pop("WHISPER_OFFLINE_ONLY", None)
            os.environ.pop("GEMINI_API_KEY", None)


class LiveCheckWithKey(Base):
    keys = True

    def test_ok_with_a_working_key(self):
        st, d = self.call("POST", "/api/live-check", {})
        self.assertTrue(d["ok"], d)
        self.assertEqual(d["provider"], "gemini")

    def test_unknown_provider(self):
        st, d = self.call("POST", "/api/live-check", {"provider": "nope"})
        self.assertFalse(d["ok"])


class LiveCheckBadKey(Base):
    keys = True
    gemini_mode = "fail"

    def test_failure_reports_status_and_hides_the_key(self):
        st, d = self.call("POST", "/api/live-check", {})
        self.assertFalse(d["ok"])
        self.assertIn("HTTP", d["detail"])
        self.assertNotIn("gk", d["detail"].replace("Gemini", "").replace("gemini", ""))


if __name__ == "__main__":
    unittest.main()


class LiveCheckGate(Base):
    def test_refused_without_the_page_token(self):
        self.no_token = True
        st, d = self.call("POST", "/api/live-check", {})
        self.assertEqual(st, 403)

    def test_refused_with_a_wrong_token(self):
        import urllib.request
        import urllib.error
        req = urllib.request.Request(self.base + "/api/live-check", data=b"{}", method="POST", headers={"X-Whisper-Token": "nope", "Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req)
        self.assertEqual(cm.exception.code, 403)

    def test_home_page_carries_a_token_that_works(self):
        import re
        st, page = self.call("GET", "/")
        m = re.search(rb'name="live-token" content="([^"]+)"', page)
        self.assertTrue(m and m.group(1) != b"__LIVE_TOKEN__")
        self.assertEqual(m.group(1).decode(), self.srv.app.live_token)
