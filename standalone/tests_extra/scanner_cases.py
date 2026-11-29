import contextlib
import hashlib
import io
import os
import socket
import sys
import tempfile
import types
import unittest
import urllib.error
import urllib.request
import zipfile
from unittest import mock

try:
    from PIL import Image
except ImportError:
    Image = None
try:
    import numpy
except ImportError:
    numpy = None
try:
    import pypdf
except ImportError:
    pypdf = None

LONG = ("Photosynthesis converts light energy into chemical energy stored inside glucose molecules every day. "
        "Chlorophyll pigments inside chloroplasts absorb mostly red and blue wavelengths from incoming sunlight. "
        "Carbon dioxide enters through stomata while water travels upwards from the roots through narrow vessels. "
        "Oxygen leaves the leaf as a waste product of splitting water molecules during the light reactions.")


def archive(parts, compression=zipfile.ZIP_DEFLATED):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as z:
        for name, data in parts.items():
            z.writestr(name, data)
    return buffer.getvalue()


class ScannerCases:
    scan = None

    def setUp(self):
        self.s = self.scan
        self.s._session.clear()

    def patched(self, **values):
        return mock.patch.multiple(self.s, **values)

    def resolves_to(self, address):
        return mock.patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", (address, 443))])

    def test_shingles_and_markers(self):
        s = self.s
        self.assertEqual(s.shingles("too short"), set())
        self.assertEqual(s.containment(set(), {1}), 0.0)
        found = s.marker_scan("Copyright 2024 Pearson. All rights reserved.",
                              {"rights": "Held", "author": "© Someone", "title": "Plain"})
        self.assertEqual(len(found), 4)
        self.assertFalse(s.open_licence(found))
        self.assertTrue(s.open_licence(s.marker_scan("Licensed under Creative Commons CC-BY", {})))
        self.assertFalse(s.open_licence([]))

    def test_blocking_notice(self):
        notice = self.s.blocking_notice
        self.assertIn("All rights reserved", notice("All rights reserved."))
        self.assertIn("2024", notice("Copyright 2024 Pearson"))
        self.assertEqual(notice("Licensed under Creative Commons CC-BY"), "")
        self.assertEqual(notice("A lecture on heat pumps and compressors."), "")

    def test_local_matches(self):
        library = [self.s.fingerprint("old", LONG), {"name": "empty"}]
        self.assertEqual(self.s.local_matches(LONG, library)[0], {"name": "old", "score": 1.0})
        self.assertEqual(self.s.local_matches("short", library), [])

    def test_unsafe_xml(self):
        for data in (b"<!DOCTYPE x>", b" " * 9000 + b"<!ENTITY x>", "<!DOCTYPE x>".encode("utf-16")):
            with self.assertRaises(self.s.UploadTooHeavy):
                self.s.check_xml_bytes(data)
        self.assertEqual(self.s.xml_text(b"<a><p><t>one</t></p><br/><p><t>two</t></p><br/></a>"), "one \n two \n")
        self.assertEqual(self.s.xml_text(b"<a><broken"), "")
        self.assertEqual(self.s.xml_text(b'<?xml version="1.0" encoding="nope"?><a/>'), "")
        with self.patched(MAX_NODES=1), self.assertRaises(self.s.UploadTooHeavy):
            self.s.xml_text(b"<a><b/><c/></a>")
        with self.assertRaises(self.s.UploadTooHeavy):
            self.s.xml_text(b"<a>" + b"<b/>" * 2100 + b"</a>", deadline=0)

    def test_archive_limits(self):
        s = self.s
        data = archive({"word/document.xml": "<a><t>hi</t></a>", "big": b"0" * (2 * 1024 * 1024)})
        z = zipfile.ZipFile(io.BytesIO(data))
        far = 10 ** 12
        with self.assertRaisesRegex(s.UploadTooHeavy, "suspicious"):
            s.read_part(z, "big", far)
        with self.patched(MAX_PART_BYTES=3), self.assertRaisesRegex(s.UploadTooHeavy, "unreasonable"):
            s.read_part(z, "word/document.xml", far)
        with self.assertRaisesRegex(s.UploadTooHeavy, "too long"):
            s.read_part(z, "word/document.xml", -1)
        liar = types.SimpleNamespace(
            getinfo=lambda name: types.SimpleNamespace(file_size=1, compress_size=1),
            open=lambda info: io.BytesIO(b"12345"))
        with self.patched(MAX_PART_BYTES=3), self.assertRaisesRegex(s.UploadTooHeavy, "unreasonable"):
            s.read_part(liar, "x", far)
        with self.patched(MAX_ENTRIES=1), self.assertRaisesRegex(s.UploadTooHeavy, "too many parts"):
            s.office_parts(data)
        with self.patched(MAX_TOTAL_BYTES=10), self.assertRaisesRegex(s.UploadTooHeavy, "unreasonable"):
            s.office_parts(data)
        small = archive({"word/document.xml": "<a><t>" + "x" * 40 + "</t></a>"})
        with self.patched(MAX_TOTAL_BYTES=20), self.assertRaisesRegex(s.UploadTooHeavy, "unreasonable"):
            s.office_parts(small)
        with self.assertRaisesRegex(ValueError, "damaged"):
            s.office_parts(b"not a zip")

    def test_office_documents(self):
        data = archive({
            "ppt/slides/slide10.xml": "<a><t>ten</t></a>", "ppt/slides/slide2.xml": "<a><t>two</t></a>",
            "docProps/core.xml": "<c><creator>Ann</creator><empty/></c>", "docProps/app.xml": "<broken",
            "ppt/media/a.png": b"img", "ppt/media/b.emf": b"vec"})
        doc = self.s.read_upload("talk.pptx", data)
        self.assertEqual(doc["text"], "two\nten")
        self.assertEqual(doc["meta"], {"creator": "Ann"})
        self.assertEqual(doc["images"], [("a.png", b"img")])
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.s.read_upload("x.docx", b"not a zip")
        with self.patched(office_parts=mock.Mock(side_effect=KeyError("x"))):
            with self.assertRaisesRegex(ValueError, "password"):
                self.s.read_upload("x.docx", b"")

    def test_other_file_types(self):
        s = self.s
        with self.patched(MAX_UPLOAD=1), self.assertRaises(OverflowError):
            s.read_upload("a.txt", b"12")
        page = s.read_upload("a.html", b"<style>x{}</style><p>Fish &amp; chips</p>")
        self.assertEqual(page["text"].strip(), "Fish & chips")
        self.assertEqual(s.read_upload(None, b"plain")["kind"], "text")
        self.assertEqual(s.read_upload("a.png", b"x")["kind"], "image")
        with self.assertRaisesRegex(ValueError, "not supported"):
            s.read_upload("a.exe", b"x")
        done = mock.Mock(returncode=0, stdout=b"from tool")
        with mock.patch("subprocess.run", return_value=done):
            doc = s.read_upload("a.bin", b"%PDF-1.4 /Title (Notes) /Author (Ann)")
        self.assertEqual((doc["kind"], doc["text"], doc["meta"]["title"]), ("pdf", "from tool", "Notes"))

    def test_pdf_without_tools(self):
        broken = mock.patch("subprocess.run", side_effect=OSError)
        with broken, mock.patch.dict(sys.modules, {"pypdf": None}):
            with self.assertRaisesRegex(ValueError, "damaged"):
                self.s.pdf_parts(b"junk")
            self.assertEqual(self.s.pdf_parts(b"/Page")[0], "")

    def test_pdf_library(self):
        page = types.SimpleNamespace(extract_text=lambda: "words")
        empty = types.SimpleNamespace(extract_text=lambda: None)
        fake = types.SimpleNamespace(PdfReader=lambda stream: types.SimpleNamespace(pages=[page, empty]))
        failed = mock.patch("subprocess.run", return_value=mock.Mock(returncode=1))
        with failed, mock.patch.dict(sys.modules, {"pypdf": fake}):
            self.assertEqual(self.s.pdf_parts(b"x")[0], "words\n")
        fake = types.SimpleNamespace(PdfReader=mock.Mock(side_effect=KeyError))
        with failed, mock.patch.dict(sys.modules, {"pypdf": fake}):
            with self.assertRaisesRegex(ValueError, "damaged"):
                self.s.pdf_parts(b"x")
            self.assertEqual(self.s.pdf_parts(b"/Title (Notes)"), ("", {"title": "Notes"}))

    def test_image_metadata_without_pillow(self):
        with mock.patch.dict(sys.modules, {"PIL": None}):
            self.assertEqual(self.s.image_meta(b"Copyright\x00Acme Ltd"), {"embedded": "Acme Ltd"})
            self.assertEqual(self.s.image_meta(b"nothing"), {})

    def fake_pil(self, info, exif=None, error=False):
        def getexif():
            if error:
                raise KeyError
            return exif or {}

        def opened(stream):
            if info is None:
                raise OSError
            return types.SimpleNamespace(info=info, getexif=getexif)

        return mock.patch.dict(sys.modules, {"PIL": types.SimpleNamespace(
            Image=types.SimpleNamespace(open=opened))})

    def test_image_metadata(self):
        with self.fake_pil({"Comment": b"hello", "dpi": (1, 1), "Author": "Ann"}, {0x8298: "Acme"}):
            self.assertEqual(self.s.image_meta(b"x"), {"comment": "hello", "author": "Ann", "copyright": "Acme"})
        with self.fake_pil({}, error=True):
            self.assertEqual(self.s.image_meta(b"x"), {})
        with self.fake_pil(None):
            self.assertEqual(self.s.image_meta(b"x"), {})

    def test_nsfw_availability(self):
        with mock.patch.dict(os.environ, {"WHISPER_NSFW_MODEL": "/nowhere/model"}):
            self.assertEqual(self.s.nsfw_model_path(), "/nowhere/model")
            self.assertIn("not installed", self.s.nsfw_available()[1])
            self.assertEqual(self.s.nsfw_score(b"x")[0], None)
        with mock.patch.dict(os.environ, {"WHISPER_NSFW_MODEL": ""}):
            self.assertTrue(self.s.nsfw_model_path().endswith(os.path.join("models", "nsfw_int8.onnx")))
        with mock.patch.dict(os.environ, {"WHISPER_NSFW_MODEL": __file__}):
            with mock.patch.dict(sys.modules, {"onnxruntime": None}):
                self.assertIn("needs onnxruntime", self.s.nsfw_available()[1])

    @unittest.skipUnless(numpy and Image, "needs numpy and Pillow")
    def test_nsfw_score(self):
        picture = io.BytesIO()
        Image.new("RGB", (8, 8), "white").save(picture, "PNG")
        made = []

        class Session:
            def __init__(self, path, providers):
                made.append(path)

            def get_inputs(self):
                return [types.SimpleNamespace(name="pixels")]

            def run(self, outputs, feeds):
                assert feeds["pixels"].shape == (1, 3, 224, 224)
                return [numpy.array([[0.0, 0.0]])]

        with mock.patch.dict(os.environ, {"WHISPER_NSFW_MODEL": __file__}):
            with mock.patch.dict(sys.modules, {"onnxruntime": types.SimpleNamespace(InferenceSession=Session)}):
                self.assertEqual(self.s.nsfw_score(picture.getvalue()), (0.5, ""))
                self.assertEqual(self.s.nsfw_score(b"junk"), (None, "image could not be decoded"))
        self.assertEqual(len(made), 1)

    def test_model_download(self):
        with tempfile.TemporaryDirectory() as folder:
            target = os.path.join(folder, "m", "model.onnx")
            with mock.patch.object(self.s.cloud, "http", return_value=(200, {}, b"small")):
                with self.assertRaises(RuntimeError):
                    self.s.fetch_nsfw_model(target)
            body = b"0" * (10 * 1024 * 1024)
            asked = []

            def http(url, timeout):
                asked.append(url)
                return 200, {}, body

            with mock.patch.object(self.s.cloud, "http", http):
                with self.assertRaisesRegex(RuntimeError, "checksum"):
                    self.s.fetch_nsfw_model(target)
                self.assertFalse(os.path.exists(target))
                with self.patched(NSFW_SHA256=hashlib.sha256(body).hexdigest()):
                    with mock.patch.dict(os.environ, {"WHISPER_NSFW_MODEL": target}):
                        saved, digest = self.s.fetch_nsfw_model()
            self.assertEqual((saved, os.path.getsize(target), len(digest)), (target, len(body), 64))
            self.assertIn("/resolve/%s/" % self.s.NSFW_REVISION, asked[0])
            self.assertNotIn("/main/", asked[0])

    @contextlib.contextmanager
    def red_is_flagged(self):
        """A stand-in model that scores a red picture as unsafe and any other colour as safe."""
        class Session:
            def __init__(self, path, providers):
                pass

            def get_inputs(self):
                return [types.SimpleNamespace(name="pixels")]

            def run(self, outputs, feeds):
                red, green = (feeds["pixels"][0, i].mean() for i in (0, 1))
                return [numpy.array([[0.0, 9.0 if red > green else -9.0]])]

        with mock.patch.dict(os.environ, {"WHISPER_NSFW_MODEL": __file__}):
            with mock.patch.dict(sys.modules, {"onnxruntime": types.SimpleNamespace(InferenceSession=Session)}):
                yield

    def animation(self, *colours):
        out = io.BytesIO()
        frames = [Image.new("RGB", (8, 8), c) for c in colours]
        frames[0].save(out, "GIF", save_all=True, append_images=frames[1:])
        return out.getvalue()

    @unittest.skipUnless(numpy and Image, "needs numpy and Pillow")
    def test_every_animation_frame_is_checked(self):
        s = self.s
        later = self.animation("white", "blue", "red")
        clean = self.animation("white", "blue", "black")
        with self.red_is_flagged():
            self.assertGreater(s.nsfw_score(later)[0], s.NSFW_FLAG)
            score, why = s.nsfw_score(clean)
            self.assertLess(score, s.NSFW_FLAG)
            self.assertEqual(why, "")
            self.assertEqual(s.scan("a.gif", later)["status"], "flagged")
            self.assertEqual(s.scan("a.gif", clean)["status"], "passed")

    @unittest.skipUnless(numpy and Image, "needs numpy and Pillow")
    def test_animations_that_cannot_be_fully_checked(self):
        s = self.s
        clean = self.animation("white", "blue", "black")
        with self.red_is_flagged():
            for budget in ({"frames": 1, "until": float("inf")}, {"frames": 9, "until": 0}):
                self.assertEqual(s.nsfw_score(clean, budget),
                                 (None, "this animation is too long to check every frame"))
            with self.patched(MAX_FRAMES=0):
                self.assertEqual(s.scan("a.gif", clean)["status"], "unchecked")

            class Frames:
                def __init__(self, seek_error=None, convert_error=None):
                    self.seek_error, self.convert_error, self.at = seek_error, convert_error, 0

                def convert(self, mode):
                    if self.at and self.convert_error:
                        raise self.convert_error
                    return Image.new("RGB", (8, 8), "white")

                def tell(self):
                    return self.at

                def seek(self, frame):
                    if self.seek_error:
                        raise self.seek_error
                    self.at = frame

            for broken in (Frames(seek_error=OSError()), Frames(convert_error=OSError())):
                with mock.patch.object(Image, "open", return_value=broken):
                    self.assertEqual(s.nsfw_score(b"x"), (None, "an animation frame could not be decoded"))

    def test_search(self):
        pages = "".join('<a class="result__a" href="%s">x</a>' % u for u in (
            "//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.test%2F1", "//b.test/2", "ftp://c.test", "https://b.test/2",
            "https://d.test", "https://e.test", "https://f.test", "https://g.test"))

        def http(url, timeout):
            if "w/api.php" in url:
                return 200, {}, b'{"query": {"search": [{"title": "A page"}]}}'
            return 200, {}, pages.encode()

        logged = []
        with mock.patch.object(self.s.cloud, "http", http):
            urls = self.s.search_urls("q", lambda *a: logged.append(a))
        self.assertEqual(urls[:3], ["https://en.wikipedia.org/wiki/A_page", "https://a.test/1", "https://b.test/2"])
        self.assertEqual(len(logged), 2)
        with mock.patch.object(self.s.cloud, "http", side_effect=self.s.cloud.CloudError("down")):
            self.assertEqual(self.s.search_urls("q", lambda *a: None), [])
        one = (200, {}, b'<a class="result__a" href="https://only.test">x</a>')
        with mock.patch.object(self.s.cloud, "http", return_value=one):
            self.assertEqual(self.s.search_urls("q", lambda *a: None), ["https://only.test"])
        self.assertEqual(len(self.s.sentences_for_search(LONG, 2)), 2)
        self.assertEqual(self.s.sentences_for_search("short."), [])

    def test_address_checks(self):
        check = self.s.public_url_problem
        self.assertEqual(check("http://[broken"), "not a valid address")
        self.assertEqual(check("ftp://a.test"), "not an http or https address")
        self.assertEqual(check("https://u:p@a.test"), "address contains a login")
        self.assertEqual(check("https:///path"), "no host")
        self.assertEqual(check("https://en.wikipedia.org/wiki/X"), "")
        self.assertEqual(check("https://a.test:port"), "bad port")
        self.assertEqual(check("https://a.test:8080"), "unusual port")
        with mock.patch("socket.getaddrinfo", side_effect=socket.gaierror):
            self.assertEqual(check("https://a.test"), "host does not resolve")
        with self.resolves_to("10.0.0.1"):
            self.assertEqual(check("http://a.test"), "points at a private or local address")
        with self.resolves_to("93.184.216.34"):
            self.assertEqual(check("https://a.test"), "")

    def test_redirects(self):
        handler = self.s.CheckedRedirect()
        request = urllib.request.Request("https://a.test/start")
        with self.resolves_to("127.0.0.1"), self.assertRaises(urllib.error.URLError):
            handler.redirect_request(request, None, 302, "Found", {}, "/next")
        with self.resolves_to("93.184.216.34"):
            followed = handler.redirect_request(request, None, 302, "Found", {}, "https://a.test/next")
        self.assertEqual(followed.full_url, "https://a.test/next")

    def test_fetching_pages(self):
        s = self.s
        with self.assertRaisesRegex(s.cloud.CloudError, "address refused"):
            s.safe_get("ftp://a.test")
        with self.assertRaisesRegex(s.cloud.CloudError, "address refused"):
            s.page_text("ftp://a.test", lambda *a: None)

        class Reply(io.BytesIO):
            headers = {"Content-Type": "text/html"}

        def opener(result):
            return mock.patch("urllib.request.build_opener", return_value=types.SimpleNamespace(
                open=mock.Mock(side_effect=result)))

        with self.resolves_to("93.184.216.34"):
            with opener([Reply(b"<nav>menu</nav><p>body &amp; soul</p>")]):
                self.assertEqual(s.page_text("https://a.test", lambda *a: None).strip(), "body & soul")
            with opener(s.cloud.CloudError("blocked")), self.assertRaisesRegex(s.cloud.CloudError, "blocked"):
                s.safe_get("https://a.test")
            with opener(TimeoutError), self.assertRaisesRegex(s.cloud.CloudError, "TimeoutError"):
                s.safe_get("https://a.test")
            with self.patched(safe_get=lambda url: ({"content-type": "image/png"}, b"x")):
                self.assertEqual(s.page_text("https://a.test", lambda *a: None), "")

    def test_crawl(self):
        s = self.s
        self.assertEqual(s.crawl("short text", None)[0], [])
        urls = ["https://a.test/%d" % i for i in range(10)]

        def page(url, log):
            if url.endswith("/1"):
                raise s.cloud.CloudError("x")
            return LONG if url.endswith("/0") else "unrelated"

        with self.patched(search_urls=lambda q, log: urls, page_text=page):
            found, note = s.crawl(LONG, None)
        self.assertEqual(found, [{"url": urls[0], "overlap": 1.0}])
        self.assertIn("read 8 page(s)", note)

    def test_scan(self):
        s = self.s
        clean = s.scan("a.txt", b"A few words of my own.")
        self.assertFalse(clean["flagged"])
        self.assertIn("Nothing flagged", clean["message"])
        self.assertEqual(clean["stages"][1]["note"], "Too little text for a web search.")
        self.assertEqual(s.scan("a.txt", LONG.encode())["stages"][1]["note"], "Web search skipped.")
        marked = s.scan("a.txt", b"All rights reserved.")
        self.assertIn("No web search", marked["message"])
        open_text = s.scan("a.txt", b"Licensed under Creative Commons CC-BY")
        self.assertFalse(open_text["flagged"])
        library = [s.fingerprint("old", LONG)]
        source = [{"url": "https://a.test", "overlap": 0.9}]
        with self.patched(crawl=lambda text, log: (source, "done")):
            result = s.scan("a.txt", LONG.encode(), library, True)
        self.assertEqual({f["type"] for f in result["flags"]}, {"source_found"})
        self.assertEqual((result["status"], result["notices"][0]["type"]), ("flagged", "near_duplicate"))
        self.assertIn("Closest source found: https://a.test", result["message"])
        self.assertFalse(result["can_use"])
        with self.patched(nsfw_available=lambda: (True, ""), nsfw_score=lambda data, budget=None: (0.99, "")):
            image = s.scan("a.png", b"x")
        self.assertEqual(image["flags"][0]["type"], "nsfw")
        self.assertIn("not safe for work", image["message"])
        with self.patched(nsfw_available=lambda: (False, "no model")):
            image = s.scan("a.png", b"x")
        self.assertEqual((image["stages"][0]["nsfw_checked"], image["stages"][0]["nsfw_note"]),
                         (False, "1 image(s) could not be checked. no model"))
        self.assertEqual((image["status"], image["can_use"], image["flagged"]), ("unchecked", False, False))
        self.assertIn("has not passed", image["message"])
        again = s.scan("a.txt", LONG.encode(), [s.fingerprint("a.txt", LONG)])
        self.assertEqual((again["status"], again["notices"]), ("passed", []))

    def test_images_that_cannot_all_be_checked(self):
        s = self.s
        parts = {"word/document.xml": "<d/>", "word/media/": "", "word/media/a.png": "a",
                 "word/media/b.png": "junk", "word/media/c.emf": "c"}
        def scores(data, budget=None):
            return (None, "image could not be decoded") if data == b"junk" else (0.0, "")

        with self.patched(nsfw_available=lambda: (True, ""), nsfw_score=scores):
            result = s.scan("a.docx", archive(parts))
        self.assertEqual((result["status"], result["unchecked_images"], result["can_use"]), ("partial", 2, False))
        self.assertFalse(result["stages"][0]["nsfw_checked"])
        many = {"word/media/i%d.png" % i: "x" for i in range(5)}
        with self.patched(MAX_IMAGES=3):
            self.assertEqual(s.read_upload("a.docx", archive(many))["skipped"], 2)
        with self.patched(MAX_TOTAL_BYTES=2):
            self.assertEqual(len(s.office_parts(archive(many))[2]), 2)
        with self.patched(MAX_PART_BYTES=0):
            self.assertEqual(s.office_parts(archive(many))[3], 5)
        with self.patched(nsfw_available=lambda: (True, ""), nsfw_score=lambda data, budget=None: (0.0, "")):
            clean = s.scan("a.docx", archive(many))
        self.assertEqual((clean["status"], clean["stages"][0]["nsfw_checked"]), ("passed", True))

    def fake_pdf(self, pages=None, error=None):
        return mock.patch.dict(sys.modules, {"pypdf": types.SimpleNamespace(
            PdfReader=mock.Mock(return_value=types.SimpleNamespace(pages=pages), side_effect=error))})

    def test_pdf_images(self):
        s = self.s

        class Images:
            def __init__(self, found, broken=False):
                self.found, self.broken = found, broken

            def keys(self):
                if self.broken:
                    raise KeyError
                return list(self.found)

            def __getitem__(self, key):
                if self.found[key] is None:
                    raise ValueError
                return types.SimpleNamespace(name=key, data=self.found[key])

        def page(*args, **kwargs):
            return types.SimpleNamespace(images=Images(*args, **kwargs))

        marker = b"/Subtype /Image"
        with self.fake_pdf([page({"a.png": b"aa", "b.png": None}), page({}, broken=True), page({"c.png": b"c"})]):
            images, skipped = s.pdf_images(marker)
            self.assertEqual(([name for name, _ in images], skipped), (["page 1 a.png", "page 3 c.png"], 2))
            with self.patched(MAX_IMAGES=1):
                self.assertEqual(s.pdf_images(marker)[1], 3)
            with self.patched(MAX_IMAGE_SECONDS=-1):
                self.assertEqual(s.pdf_images(marker), ([], 3))
            ticks = iter([0, 0, 100, 100, 100, 100, 100, 100])
            with mock.patch.object(s.time, "monotonic", lambda: next(ticks)):
                self.assertEqual(s.pdf_images(marker)[1], 4)
        with self.fake_pdf([page({})]):
            self.assertEqual(s.pdf_images(marker * 2), ([], 2))
            self.assertEqual(s.pdf_images(b"no pictures"), ([], 0))
        with self.fake_pdf(error=KeyError):
            self.assertEqual(s.pdf_images(b"x"), ([], 1))
        with mock.patch.dict(sys.modules, {"pypdf": None}):
            self.assertEqual(s.pdf_images(marker * 3), ([], 3))
            self.assertEqual(s.pdf_images(b"no pictures"), ([], 0))

    @unittest.skipUnless(pypdf and Image, "needs pypdf and Pillow")
    def test_real_pdf_image(self):
        buffer = io.BytesIO()
        Image.new("RGB", (8, 8), "white").save(buffer, "PDF")
        read = self.s.read_upload("a.pdf", buffer.getvalue())
        self.assertEqual((len(read["images"]), read["skipped"]), (1, 0))
