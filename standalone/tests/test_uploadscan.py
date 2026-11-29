import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

from tests.scanfixtures import CC, NOTICES, TOPICS, b64, docx, minimal_png, paraphrase_light, pdf, pptx
from tests.test_api import Base
from whisperchain import uploadscan



class FakeWeb:
    def __init__(self, page_text):
        outer = self
        self.hits = []
        self.page_text = page_text

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                u = urlparse(self.path)
                outer.hits.append(u.path)
                if u.path == "/w/api.php":
                    body = json.dumps({"query": {"search": [{"title": "Tides"}]}}).encode()
                    ctype = "application/json"
                elif u.path == "/html/":
                    body = ('<a class="result__a" href="http://127.0.0.1:%d/page">x</a>' % outer.port).encode()
                    ctype = "text/html"
                elif u.path == "/page" or u.path.startswith("/wiki/"):
                    body = ("<html><body><p>%s</p></body></html>" % outer.page_text).encode()
                    ctype = "text/html"
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


class Units(unittest.TestCase):
    def test_marker_found_in_text(self):
        r = uploadscan.scan("a.txt", (TOPICS[0][1] + " " + NOTICES[0]).encode())
        self.assertTrue(r["flagged"])
        self.assertEqual(r["flags"][0]["type"], "copyright_marker")
        self.assertFalse(r["can_use"])
        self.assertIn("not a verdict", r["caveat"])

    def test_clean_text_not_flagged(self):
        r = uploadscan.scan("a.txt", TOPICS[1][1].encode())
        self.assertFalse(r["flagged"])

    def test_creative_commons_is_not_flagged(self):
        r = uploadscan.scan("a.txt", (TOPICS[2][1] + " " + CC).encode())
        self.assertFalse(r["flagged"])

    def test_pptx_metadata_and_text(self):
        data = pptx([TOPICS[3][1]], {"rights": "All rights reserved Cambridge Press"})
        r = uploadscan.scan("deck.pptx", data)
        self.assertTrue(r["flagged"])
        self.assertTrue(any(f["where"] == "metadata" for f in r["flags"]))

    def test_docx_text_is_read(self):
        data = docx([TOPICS[4][1]])
        self.assertIn("glacier", uploadscan.read_upload("n.docx", data)["text"])

    def test_pdf_info_copyright(self):
        data = pdf(TOPICS[5][1], "/Title (Sorting) /Copyright (2020 Wiley)")
        r = uploadscan.scan("n.pdf", data)
        self.assertTrue(r["flagged"])

    def test_png_text_chunk(self):
        png = minimal_png(text=b"Copyright\x00(c) 2020 Getty Images all rights reserved")
        r = uploadscan.scan("p.png", png)
        self.assertTrue(r["flagged"])

    def test_near_duplicate_against_library(self):
        lib = [uploadscan.fingerprint("earlier.txt", TOPICS[6][1])]
        r = uploadscan.scan("b.txt", paraphrase_light(TOPICS[6][1]).encode(), lib)
        self.assertTrue(any(f["type"] == "near_duplicate" for f in r["notices"]))
        self.assertFalse(r["flagged"])
        r = uploadscan.scan("c.txt", TOPICS[7][1].encode(), lib)
        self.assertFalse(r["flagged"])

    def test_damaged_office_file(self):
        with self.assertRaises(ValueError):
            uploadscan.scan("x.pptx", b"not a zip")

    def test_unknown_type(self):
        with self.assertRaises(ValueError):
            uploadscan.scan("x.exe", b"MZ")

    def test_nsfw_not_installed_is_said_plainly(self):
        os.environ["WHISPER_NSFW_MODEL"] = "/nonexistent/model.onnx"
        try:
            r = uploadscan.scan("p.png", minimal_png())
        finally:
            os.environ.pop("WHISPER_NSFW_MODEL")
        self.assertFalse(r["stages"][0]["nsfw_checked"])
        self.assertIn("fetch-nsfw", r["stages"][0]["nsfw_note"])
        self.assertFalse(r["flagged"])

    def test_crawl_finds_source(self):
        web = FakeWeb(TOPICS[0][1])
        os.environ["WHISPER_WIKI_API"] = "http://127.0.0.1:%d/w/api.php" % web.port
        os.environ["WHISPER_WEB_SEARCH"] = "http://127.0.0.1:%d/html/" % web.port
        logged = []
        try:
            r = uploadscan.scan("t.txt", TOPICS[0][1].encode(), (), True, lambda *a: logged.append(a))
        finally:
            os.environ.pop("WHISPER_WIKI_API")
            os.environ.pop("WHISPER_WEB_SEARCH")
            web.stop()
        self.assertTrue(r["sources"])
        self.assertGreater(r["sources"][0]["overlap"], 0.9)
        self.assertTrue(any(a[0] == "web-search" for a in logged))
        self.assertTrue(any(a[0] == "web-fetch" for a in logged))

    def test_crawl_unrelated_page_not_flagged(self):
        web = FakeWeb(TOPICS[9][1])
        os.environ["WHISPER_WIKI_API"] = "http://127.0.0.1:%d/w/api.php" % web.port
        os.environ["WHISPER_WEB_SEARCH"] = "http://127.0.0.1:%d/html/" % web.port
        try:
            r = uploadscan.scan("t.txt", TOPICS[0][1].encode(), (), True)
        finally:
            os.environ.pop("WHISPER_WIKI_API")
            os.environ.pop("WHISPER_WEB_SEARCH")
            web.stop()
        self.assertEqual(r["sources"], [])
        self.assertFalse(r["flagged"])


class Api(Base):
    def make(self):
        st, d = self.call("POST", "/api/sessions", {"title": "S", "key_points": "a b\nc d", "students": 2})
        return d["id"]

    def post(self, name, data, sid=""):
        return self.call("POST", "/api/scan", {"filename": name, "data": b64(data), "session": sid})

    def test_clean_upload_returns_text_and_is_remembered(self):
        st, d = self.post("n.txt", TOPICS[1][1].encode())
        self.assertEqual(st, 200)
        self.assertFalse(d["flagged"])
        self.assertIn("vaccine", d["text"])
        self.assertFalse(d["truncated"])
        st, d = self.post("n.txt", TOPICS[1][1].encode())
        self.assertEqual((d["status"], d["notices"]), ("passed", []))
        st, d = self.post("copy.txt", paraphrase_light(TOPICS[1][1]).encode())
        self.assertFalse(d["flagged"])
        self.assertEqual(d["notices"][0]["type"], "near_duplicate")
        st, d = self.post("long.txt", b"tide " * 7000)
        self.assertEqual((len(d["text"]), d["truncated"]), (30000, True))

    def test_lecture_notes_with_a_copyright_notice_are_refused(self):
        notes = (TOPICS[0][1] + " ") * 2
        st, d = self.call("POST", "/api/lecture", {"notes": notes + NOTICES[0]})
        self.assertEqual(st, 400)
        self.assertIn("copyright notice", d["error"])

    def test_flagged_upload_does_not_return_text(self):
        st, d = self.post("n.txt", (TOPICS[0][1] + NOTICES[2]).encode())
        self.assertTrue(d["flagged"])
        self.assertNotIn("text", d)
        self.assertIn("cannot handle", d["message"])

    def test_no_consent_skips_crawl_and_logs_nothing(self):
        sid = self.make()
        st, d = self.post("n.txt", TOPICS[2][1].encode(), sid)
        self.assertIn("No consent", d["stages"][1]["note"])
        st, e = self.call("GET", "/api/sessions/%s/egress" % sid)
        self.assertEqual(e["egress"], [])

    def test_consent_runs_crawl_and_logs_egress(self):
        web = FakeWeb(TOPICS[0][1])
        os.environ["WHISPER_WIKI_API"] = "http://127.0.0.1:%d/w/api.php" % web.port
        os.environ["WHISPER_WEB_SEARCH"] = "http://127.0.0.1:%d/html/" % web.port
        try:
            sid = self.make()
            self.call("POST", "/api/sessions/%s/consent" % sid, {"names": ["Ana"], "crawl": True})
            st, d = self.post("n.txt", TOPICS[0][1].encode(), sid)
            self.assertTrue(d["flagged"])
            self.assertTrue(d["sources"])
            st, e = self.call("GET", "/api/sessions/%s/egress" % sid)
            self.assertTrue(any(x["service"] == "web-fetch" for x in e["egress"]))
        finally:
            os.environ.pop("WHISPER_WIKI_API")
            os.environ.pop("WHISPER_WEB_SEARCH")
            web.stop()

    def test_offline_only_blocks_crawl_even_with_consent(self):
        sid = self.make()
        self.call("POST", "/api/sessions/%s/consent" % sid, {"names": ["Ana"], "crawl": True})
        os.environ["WHISPER_OFFLINE_ONLY"] = "1"
        try:
            st, d = self.post("n.txt", TOPICS[0][1].encode(), sid)
        finally:
            os.environ.pop("WHISPER_OFFLINE_ONLY")
        self.assertEqual(d["sources"], [])
        self.assertIn("Offline only", d["stages"][1]["note"])
        st, e = self.call("GET", "/api/sessions/%s/egress" % sid)
        self.assertEqual(e["egress"], [])

    def test_per_scan_consent_logs_to_the_uploads_log(self):
        web = FakeWeb(TOPICS[0][1])
        os.environ["WHISPER_WIKI_API"] = "http://127.0.0.1:%d/w/api.php" % web.port
        os.environ["WHISPER_WEB_SEARCH"] = "http://127.0.0.1:%d/html/" % web.port
        try:
            st, d = self.call("POST", "/api/scan", {"filename": "n.txt", "data": b64(TOPICS[0][1].encode()), "web_consent": True})
            self.assertTrue(d["sources"])
            st, e = self.call("GET", "/api/scan/egress")
            self.assertTrue(e["egress"])
            st, d = self.call("POST", "/api/scan", {"filename": "n.txt", "data": b64(TOPICS[0][1].encode()), "web_consent": "yes"})
            self.assertEqual(d["sources"], [])
        finally:
            os.environ.pop("WHISPER_WIKI_API")
            os.environ.pop("WHISPER_WEB_SEARCH")
            web.stop()

    def test_bad_requests(self):
        st, d = self.call("POST", "/api/scan", {"filename": "a.txt", "data": ""})
        self.assertEqual(st, 400)
        st, d = self.post("a.exe", b"MZ")
        self.assertEqual(st, 400)


class Hardening(Base):
    def post(self, body):
        return self.call("POST", "/api/scan", body)

    def test_unknown_session_is_a_400_not_a_500(self):
        st, d = self.post({"filename": "n.txt", "data": b64(b"some words here"), "session": "nope"})
        self.assertEqual(st, 400)
        self.assertIn("session", d["error"])

    def test_malformed_base64_is_refused(self):
        for bad in ("!!!not base64!!!", "aGVsbG8=$$"):
            st, d = self.post({"filename": "n.txt", "data": bad})
            self.assertEqual(st, 400, bad)

    def test_tiny_tag_bomb_is_stopped_fast(self):
        import time
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml", '<w:document xmlns:w="w"><w:body>' + "<w:r/>" * 20000000 + "</w:body></w:document>")
        self.assertLess(len(buf.getvalue()), 400000)
        t = time.time()
        st, d = self.post({"filename": "bomb.docx", "data": b64(buf.getvalue())})
        self.assertEqual(st, 400)
        self.assertLess(time.time() - t, 3)

    def test_many_small_nodes_hit_the_node_limit(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml", '<w:document xmlns:w="w"><w:body>' + "<w:r/>" * 400000 + "</w:body></w:document>")
        st, d = self.post({"filename": "many.docx", "data": b64(buf.getvalue())})
        self.assertEqual(st, 400)

    def test_entity_declarations_are_refused(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("word/document.xml", '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaa">]><w:document xmlns:w="w"><w:t>&a;</w:t></w:document>')
        st, d = self.post({"filename": "e.docx", "data": b64(buf.getvalue())})
        self.assertEqual(st, 400)

    def test_a_normal_docx_still_reads(self):
        st, d = self.post({"filename": "ok.docx", "data": b64(docx(["Tides come from the moon pulling on the sea."]))})
        self.assertEqual(st, 200)
        self.assertIn("Tides", d.get("text", ""))


class HardeningMore(Base):
    def post(self, body):
        return self.call("POST", "/api/scan", body)

    def test_base64_normal_forms_are_accepted(self):
        import base64
        raw = b"Tides come from the pull of the moon on the oceans."
        good = base64.b64encode(raw).decode()
        forms = [good, good.rstrip("="), "\n".join(good[i:i + 8] for i in range(0, len(good), 8)),
                 "data:text/plain;base64," + good, good.replace("+", "-")]
        for f in forms[:4]:
            st, d = self.post({"filename": "n.txt", "data": f})
            self.assertEqual(st, 200, f[:40])
            self.assertIn("Tides", d.get("text", ""))

    def test_base64_junk_is_still_refused(self):
        for bad in ("data:text/plain,hello", "abc$def", "a", "====", "AAAA!AAAA"):
            st, d = self.post({"filename": "n.txt", "data": bad})
            self.assertEqual(st, 400, bad)

    def test_pptx_bomb_is_refused(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("ppt/slides/slide1.xml", '<p:sld xmlns:p="p"><p:cSld>' + "<p:sp/>" * 20000000 + "</p:cSld></p:sld>")
        st, d = self.post({"filename": "bomb.pptx", "data": b64(buf.getvalue())})
        self.assertEqual(st, 400)

    def test_pptx_with_a_thousand_small_slides_is_refused_by_entry_count(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for i in range(3500):
                z.writestr("ppt/slides/slide%d.xml" % (i + 1), "<p:sld xmlns:p='p'/>")
        st, d = self.post({"filename": "many.pptx", "data": b64(buf.getvalue())})
        self.assertEqual(st, 400)

    def test_pptx_real_slide_still_reads(self):
        st, d = self.post({"filename": "ok.pptx", "data": b64(pptx(["Tides come from the pull of the moon on the oceans."]))})
        self.assertEqual(st, 200)
        self.assertIn("Tides", d.get("text", ""))


class SafeFetch(unittest.TestCase):
    def test_private_and_local_addresses_are_refused(self):
        for u in ("http://127.0.0.1:8470/api/sessions", "http://localhost/", "http://169.254.169.254/latest/meta-data/",
                  "http://10.0.0.5/", "http://192.168.1.1/", "http://[::1]/", "file:///etc/passwd", "ftp://example.com/x",
                  "http://user:pw@example.com/", "http://example.com:8080/"):
            self.assertTrue(uploadscan.public_url_problem(u), u)

    def test_page_text_refuses_a_private_address_without_connecting(self):
        from whisperchain import cloud
        with self.assertRaises(cloud.CloudError):
            uploadscan.page_text("http://127.0.0.1:1/x", lambda *a: None)

    def test_redirect_to_a_private_address_is_refused(self):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from whisperchain import cloud

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.1:1/secret")
                self.end_headers()
        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        old = os.environ.get("WHISPER_WIKI_API")
        os.environ["WHISPER_WIKI_API"] = "http://127.0.0.1:%d/w/api.php" % srv.server_address[1]
        try:
            with self.assertRaises(cloud.CloudError):
                uploadscan.safe_get("http://127.0.0.1:%d/page" % srv.server_address[1])
        finally:
            srv.shutdown()
            srv.server_close()
            if old is None:
                os.environ.pop("WHISPER_WIKI_API", None)
            else:
                os.environ["WHISPER_WIKI_API"] = old
