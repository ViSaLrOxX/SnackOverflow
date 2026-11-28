import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from whisperchain import cloud, dotenv

ENV_NAMES = ["GEMINI_API_KEY", "GEMINI_BASE_URL", "WHISPER_OFFLINE_ONLY", "WHISPER_GEMINI_MODEL", "WHISPER_GEMINI_FALLBACK_MODEL", "WC_X"]
SECRET = "sk-test-secret-123"


class Fake:
    def __init__(self, script):
        self.script = list(script)
        self.paths = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                outer.paths.append(self.path)
                status, body = outer.script.pop(0)
                out = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


def answer(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


class Env(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.pop(k, None) for k in ENV_NAMES}

    def tearDown(self):
        for k, v in self.saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


class ParseEdges(unittest.TestCase):
    def test_windows_line_endings(self):
        self.assertEqual(dotenv.parse("A=1\r\nB=2\r\n"), {"A": "1", "B": "2"})

    def test_spaces_around_the_equals_sign(self):
        self.assertEqual(dotenv.parse("A = 1"), {"A": "1"})

    def test_export_prefix_with_extra_spaces(self):
        self.assertEqual(dotenv.parse("export   A=1"), {"A": "1"})

    def test_quoted_value_keeps_hash_and_spaces(self):
        self.assertEqual(dotenv.parse('A="x # y  z"'), {"A": "x # y  z"})

    def test_empty_quotes_give_empty_value(self):
        self.assertEqual(dotenv.parse('A=""'), {"A": ""})

    def test_last_duplicate_wins(self):
        self.assertEqual(dotenv.parse("A=1\nA=2"), {"A": "2"})

    def test_lines_without_a_name_are_skipped(self):
        self.assertEqual(dotenv.parse("=6\n   =7\nA=1"), {"A": "1"})

    def test_unterminated_quote_is_kept_as_typed(self):
        self.assertEqual(dotenv.parse("A='abc"), {"A": "'abc"})

    def test_single_quote_character_is_kept(self):
        self.assertEqual(dotenv.parse('A="'), {"A": '"'})

    def test_byte_order_mark_does_not_break_the_first_name(self):
        self.assertEqual(dotenv.parse("\ufeffA=1\nB=2"), {"A": "1", "B": "2"})

    def test_trailing_comment_is_not_part_of_an_unquoted_value(self):
        self.assertEqual(dotenv.parse("A=1 # note"), {"A": "1"})


class LoadEdges(Env):
    def write(self, text, name=".env"):
        d = tempfile.mkdtemp()
        path = os.path.join(d, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_first_file_wins_over_the_second(self):
        one = self.write("WC_X=first")
        two = self.write("WC_X=second")
        dotenv.load([one, two])
        self.assertEqual(os.environ["WC_X"], "first")

    def test_shell_value_wins_over_file(self):
        os.environ["WC_X"] = "shell"
        dotenv.load([self.write("WC_X=file")])
        self.assertEqual(os.environ["WC_X"], "shell")

    def test_empty_shell_value_is_replaced_by_file(self):
        os.environ["WC_X"] = ""
        dotenv.load([self.write("WC_X=file")])
        self.assertEqual(os.environ["WC_X"], "file")

    def test_directory_named_env_is_ignored(self):
        d = tempfile.mkdtemp()
        os.mkdir(os.path.join(d, ".env"))
        self.assertEqual(dotenv.load([os.path.join(d, ".env")]), [])

    def test_default_paths_are_project_root_then_working_directory(self):
        os.environ.pop("WHISPER_NO_DOTENV", None)
        paths = dotenv.default_paths()
        self.assertTrue(paths[0].endswith(os.sep + ".env"))
        self.assertTrue(all(p.endswith(".env") for p in paths))
        self.assertEqual(len(paths), len(set(paths)))


class LiveCheck(Env):
    def run_check(self, script, **env):
        fake = Fake(script)
        self.addCleanup(fake.stop)
        os.environ.update({"GEMINI_API_KEY": SECRET, "GEMINI_BASE_URL": fake.url, "WHISPER_GEMINI_MODEL": "m1",
                           "WHISPER_GEMINI_FALLBACK_MODEL": "m2"})
        os.environ.update(env)
        return cloud.live_check("gemini"), fake

    def test_success_reports_the_model(self):
        res, fake = self.run_check([(200, answer("ok"))])
        self.assertTrue(res["ok"])
        self.assertEqual(res["model"], "m1")
        self.assertEqual(len(fake.paths), 1)

    def test_not_found_falls_back_to_the_second_model(self):
        res, fake = self.run_check([(404, {"error": {"message": "no model"}}), (200, answer("ok"))])
        self.assertTrue(res["ok"])
        self.assertEqual(res["model"], "m2")
        self.assertEqual(len(fake.paths), 2)

    def test_other_errors_stop_without_trying_the_fallback(self):
        res, fake = self.run_check([(429, {"error": {"message": "quota"}}), (200, answer("ok"))])
        self.assertFalse(res["ok"])
        self.assertIn("429", res["detail"])
        self.assertEqual(len(fake.paths), 1)

    def test_key_is_removed_from_error_text(self):
        res, _ = self.run_check([(401, {"error": {"message": "bad key " + SECRET}})])
        self.assertNotIn(SECRET, res["detail"])
        self.assertIn("[key]", res["detail"])

    def test_malformed_answer_is_a_failure_not_a_crash(self):
        res, _ = self.run_check([(200, {"candidates": []})])
        self.assertFalse(res["ok"])
        self.assertNotIn(SECRET, res["detail"])

    def test_both_models_missing_reports_the_last_error(self):
        res, fake = self.run_check([(404, {"error": {"message": "a"}}), (404, {"error": {"message": "b"}})])
        self.assertFalse(res["ok"])
        self.assertIn("m2", res["detail"])
        self.assertEqual(len(fake.paths), 2)

    def test_offline_only_makes_no_request(self):
        res, fake = self.run_check([(200, answer("ok"))], WHISPER_OFFLINE_ONLY="1")
        self.assertFalse(res["ok"])
        self.assertEqual(fake.paths, [])

    def test_no_key_makes_no_request(self):
        fake = Fake([(200, answer("ok"))])
        self.addCleanup(fake.stop)
        os.environ["GEMINI_BASE_URL"] = fake.url
        res = cloud.live_check("gemini")
        self.assertFalse(res["ok"])
        self.assertIn("GEMINI_API_KEY", res["detail"])
        self.assertEqual(fake.paths, [])

    def test_provider_without_a_key_is_reported(self):
        os.environ.pop("GROQ_API_KEY", None)
        res = cloud.live_check("groq")
        self.assertFalse(res["ok"])

    def test_unreachable_host_reports_the_error_type_only(self):
        os.environ.update({"GEMINI_API_KEY": SECRET, "GEMINI_BASE_URL": "http://127.0.0.1:1"})
        res = cloud.live_check("gemini")
        self.assertFalse(res["ok"])
        self.assertNotIn(SECRET, res["detail"])

    def test_missing_key_message_names_each_provider(self):
        for provider, var in (("gemini", "GEMINI_API_KEY"), ("groq", "GROQ_API_KEY"), ("cohere", "COHERE_API_KEY"), ("elevenlabs", "ELEVENLABS_API_KEY")):
            self.assertIn(var, cloud.missing_key_message(provider))


if __name__ == "__main__":
    unittest.main()
