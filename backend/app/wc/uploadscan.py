import bisect
import hashlib
import html as htmlmod
import http.client
import io
import json
import os
import re
import ipaddress
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

from . import net as cloud

MAX_UPLOAD = 25 * 1024 * 1024
_library_lock = threading.Lock()
SHINGLE = 5
LOCAL_FLAG = 0.5
SOURCE_FLAG = 0.35
NSFW_FLAG = 0.7
MAX_FRAMES = 300
MAX_FRAME_SECONDS = 20.0
NSFW_REVISION = "1ceb3c7fe1e9f3f2507e6df577437f23a9149fd5"
NSFW_SHA256 = "d9afb1e057104e6cc8616d174f0f6a8b8b0389c839eea7d5efa4bdf1a77efd27"
BLOCKED_NOTICES = ("copyright notice", "all rights reserved")
MAX_IMAGES = 200
MAX_IMAGE_SECONDS = 10.0

_COPIED = r"(?:copied|reproduced|redistributed|distributed|shared)"
_FORBIDDEN = r"(?:(?:may|must|should|shall)\s+not|cannot|(?:is|are)\s+not\s+to|not\s+to)\s+be\s+" + _COPIED
NOTICE_ABOUT_DOCUMENT = (
    r"\b(?:(?:this|these)\s+(?:[\w-]+\s+){0,2}?(?:document|materials?|publication|handouts?|slides?|deck|notes|booklet|"
    r"worksheet|presentation|resource|book|paper|content|work)|(?:lecture|course|class)\s+(?:notes|slides|materials?|handouts?))"
    r"\b[^.]{0,60}?\b" + _FORBIDDEN)
NOTICE_WITHOUT_PERMISSION = (
    r"\b(?:(?:do|may|must|should|shall)\s+not|cannot|not\s+to)\s+(?:be\s+)?(?:copy|reproduce|redistribute|distribute|share|"
    + _COPIED + r")\b[^.]{0,60}?\b(?:without\s+(?:[\w-]+\s+){0,2}?(?:written|prior)\s+(?:written\s+)?(?:permission|consent)|"
    r"without\s+(?:the\s+)?permission\s+(?:of|from)\s+the\s+(?:author|publisher|copyright|owner)|"
    r"in\s+any\s+form|in\s+whole\s+or\s+(?:in\s+)?part)")
NOTICE_ON_ITS_OWN = (
    r"(?:^(?:[^\w\n]|_)*|[.!?;:|]\s+)(?:please\s+)?(?:(?:not\s+to\s+be|(?:may|must)\s+not\s+be)\s+" + _COPIED +
    r"|do\s+not\s+(?:copy|reproduce|redistribute|distribute)(?:\s+(?:or|and)\s+(?:copy|reproduce|redistribute|distribute|share))?)"
    r"\s*(?:[.!|]|$)")

LICENCE_PATTERNS = [
    ("copyright notice", re.compile(r"(?:\(c\)|\u00a9|copyright)\s*(?:\(c\)|\u00a9)?\s*(?:19|20)\d\d[^\n]{0,80}", re.I)),
    ("all rights reserved", re.compile(r"all\s+rights\s+reserved", re.I)),
    ("do not copy or distribute", re.compile("|".join((NOTICE_ABOUT_DOCUMENT, NOTICE_WITHOUT_PERMISSION, NOTICE_ON_ITS_OWN)), re.I | re.M)),
    ("publisher or exam-board material", re.compile(r"(?:reproduced|used)\s+(?:with|by)\s+permission|permission\s+to\s+reproduce", re.I)),
    ("licence terms", re.compile(r"(?:creative\s+commons|cc[\s-]by(?:[\s-](?:sa|nc|nd))*|open\s+government\s+licence|licen[cs]ed\s+under)[^\n]{0,60}", re.I)),
    ("confidential marking", re.compile(r"\b(?:confidential|proprietary)\b[^\n]{0,40}\b(?:do\s+not|not\s+for)\b", re.I)),
]
OPEN_LICENCE = re.compile(r"creative\s+commons|cc[\s-]by|open\s+government\s+licence|public\s+domain|mit\s+licen[cs]e|apache", re.I)
META_KEYS = ("rights", "copyright", "creator", "author", "publisher", "title", "license", "licence", "usageterms", "credit", "source")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")


def words(text):
    return re.findall(r"[^\W_]+", text.lower())


def shingles(text, n=SHINGLE):
    w = words(text)
    if len(w) < n:
        return set()
    return {hashlib.sha1(" ".join(w[i:i + n]).encode()).hexdigest()[:12] for i in range(len(w) - n + 1)}


def containment(mine, theirs):
    if not mine:
        return 0.0
    return len(mine & theirs) / len(mine)


MAX_PART_BYTES = 8 * 1024 * 1024
MAX_TOTAL_BYTES = 40 * 1024 * 1024
MAX_ENTRIES = 3000
MAX_NODES = 300000
MAX_SECONDS = 5.0
MAX_RATIO = 200


class UploadTooHeavy(ValueError):
    pass


def check_xml_bytes(data):
    plain = data.replace(b"\0", b"").lower()
    if b"<!doctype" in plain or b"<!entity" in plain:
        raise UploadTooHeavy("this file uses XML features that are not allowed")


def xml_text(data, deadline=None):
    check_xml_bytes(data)
    out = []
    nodes = 0
    try:
        for _event, el in ET.iterparse(io.BytesIO(data), events=("end",)):
            nodes += 1
            if nodes > MAX_NODES:
                raise UploadTooHeavy("this file has too many elements to read safely")
            if deadline is not None and nodes % 2000 == 0 and time.monotonic() > deadline:
                raise UploadTooHeavy("reading this file took too long, so it was stopped")
            tag = el.tag.rsplit("}", 1)[-1]
            if tag == "t" and el.text:
                out.append(el.text)
            elif tag in ("p", "br") and out and out[-1] != "\n":
                out.append("\n")
            el.clear()
    except (ET.ParseError, LookupError):
        return ""
    return " ".join(out)


def read_part(z, name, deadline):
    info = z.getinfo(name)
    if info.file_size > MAX_PART_BYTES:
        raise UploadTooHeavy("a part of this file expands to an unreasonable size")
    if info.compress_size and info.file_size / info.compress_size > MAX_RATIO and info.file_size > 1024 * 1024:
        raise UploadTooHeavy("a part of this file is compressed in a suspicious way")
    if time.monotonic() > deadline:
        raise UploadTooHeavy("reading this file took too long, so it was stopped")
    with z.open(info) as f:
        data = f.read(MAX_PART_BYTES + 1)
    if len(data) > MAX_PART_BYTES:
        raise UploadTooHeavy("a part of this file expands to an unreasonable size")
    return data


def office_parts(data):
    text, meta = [], {}
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("this file looks damaged or is not a real slide or document file")
    infos = z.infolist()
    if len(infos) > MAX_ENTRIES:
        raise UploadTooHeavy("this file has too many parts")
    if sum(i.file_size for i in infos) > MAX_TOTAL_BYTES * 5:
        raise UploadTooHeavy("the file expands to an unreasonable size")
    names = [i.filename for i in infos]
    deadline = time.monotonic() + MAX_SECONDS
    budget = [0]
    order = [n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml|word/document\.xml|word/(?:header|footer)\d*\.xml|ppt/notesSlides/notesSlide\d+\.xml", n)]
    order.sort(key=lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n)])
    for n in order:
        raw = read_part(z, n, deadline)
        budget[0] += len(raw)
        if budget[0] > MAX_TOTAL_BYTES:
            raise UploadTooHeavy("the file expands to an unreasonable size")
        text.append(xml_text(raw, deadline))
    for n in ("docProps/core.xml", "docProps/app.xml", "docProps/custom.xml"):
        if n in names:
            raw = read_part(z, n, deadline)
            check_xml_bytes(raw)
            try:
                root = ET.fromstring(raw)
            except (ET.ParseError, LookupError):
                continue
            for el in root.iter():
                tag = el.tag.rsplit("}", 1)[-1].lower()
                if el.text and el.text.strip() and len(list(el)) == 0:
                    meta[tag] = el.text.strip()[:200]
    media = [n for n in names if n.startswith(("ppt/media/", "word/media/")) and not n.endswith("/")]
    images: list = []
    skipped, held = 0, 0
    deadline = time.monotonic() + MAX_IMAGE_SECONDS
    for n in media:
        size = z.getinfo(n).file_size
        if (not n.lower().endswith(IMAGE_EXT) or len(images) >= MAX_IMAGES or size > MAX_PART_BYTES
                or held + size > MAX_TOTAL_BYTES):
            skipped += 1
            continue
        held += size
        images.append((n.rsplit("/", 1)[-1], read_part(z, n, deadline)))
    return "\n".join(text), meta, images, skipped


def pdf_images(data):
    present = len(re.findall(rb"/Subtype\s*/Image", data))
    try:
        from pypdf import PdfReader
    except ImportError:
        return [], present
    try:
        pages = PdfReader(io.BytesIO(data)).pages
        count = len(pages)
    except Exception:
        return [], max(1, present)
    images: list = []
    skipped, held = 0, 0
    deadline = time.monotonic() + MAX_IMAGE_SECONDS
    for number in range(count):
        if time.monotonic() > deadline:
            skipped += count - number
            break
        try:
            keys = list(pages[number].images.keys())
        except Exception:
            skipped += 1
            continue
        for key in keys:
            if len(images) >= MAX_IMAGES or held >= MAX_TOTAL_BYTES or time.monotonic() > deadline:
                skipped += 1
                continue
            try:
                found = pages[number].images[key]
                raw = found.data
            except Exception:
                skipped += 1
                continue
            held += len(raw)
            images.append(("page %d %s" % (number + 1, found.name), raw))
    if present and not images and not skipped:
        skipped = present
    return images, skipped


def pdf_parts(data):
    meta = {}
    for key in ("Title", "Author", "Creator", "Producer", "Copyright", "Rights", "Subject"):
        m = re.search(rb"/" + key.encode() + rb"\s*\(([^)]{1,200})\)", data)
        if m:
            meta[key.lower()] = m.group(1).decode("latin-1", "replace")
    text = ""
    try:
        import subprocess
        p = subprocess.run(["pdftotext", "-q", "-", "-"], input=data, capture_output=True, timeout=30)
        if p.returncode == 0:
            text = p.stdout.decode("utf-8", "replace")
    except Exception:
        pass
    if not text:
        try:
            from pypdf import PdfReader
        except ImportError:
            if b"/Page" not in data and b"%%EOF" not in data:
                raise ValueError("this PDF is damaged or could not be read") from None
            return text, meta
        try:
            text = "\n".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(data)).pages)
        except Exception:
            if not meta:
                raise ValueError("this PDF is damaged or could not be read") from None
    return text, meta


def image_meta(data):
    meta = {}
    try:
        from PIL import Image
    except ImportError:
        for m in re.finditer(rb"(?:Copyright|Artist|Credit|Rights)[\x00 ]{0,3}([ -~]{4,120})", data[:200000]):
            meta["embedded"] = m.group(1).decode("latin-1")[:120]
            break
        return meta
    try:
        im = Image.open(io.BytesIO(data))
        for k, v in (im.info or {}).items():
            if isinstance(v, (str, bytes)) and str(k).lower() in META_KEYS + ("comment", "description", "xml:com.adobe.xmp"):
                s = v.decode("latin-1", "replace") if isinstance(v, bytes) else v
                meta[str(k).lower()] = s[:300]
        try:
            ex = im.getexif()
            for tag, name in ((0x8298, "copyright"), (0x013B, "artist"), (0x010E, "description")):
                if ex.get(tag):
                    meta[name] = str(ex.get(tag))[:200]
        except Exception:
            pass
    except Exception:
        pass
    return meta


def strip_html(text, blocks):
    """Removes the named elements with their contents, then every other tag. Both passes take time in
    proportion to the text, however many tags are left open."""
    names = "|".join(blocks)
    closers: dict[str, list[tuple[int, int]]] = {}
    for m in re.finditer(r"(?i)</(%s)>" % names, text):
        closers.setdefault(m.group(1).lower(), []).append((m.start(), m.end()))
    kept, done = [], 0
    for m in re.finditer(r"(?i)<(%s)" % names, text):
        if m.start() < done:
            continue
        ends = closers.get(m.group(1).lower(), [])
        k = bisect.bisect_left(ends, (m.end(),))
        if k < len(ends):
            kept += [text[done:m.start()], " "]
            done = ends[k][1]
    kept.append(text[done:])
    pieces = "".join(kept).split(">")
    for i in range(len(pieces) - 1):
        start = pieces[i].find("<")
        pieces[i] = pieces[i][:start] + " " if 0 <= start < len(pieces[i]) - 1 else pieces[i] + ">"
    return "".join(pieces)


def read_upload(filename, data):
    name = (filename or "upload").lower()
    if len(data) > MAX_UPLOAD:
        raise OverflowError("file too large")
    if name.endswith((".pptx", ".docx")):
        try:
            text, meta, images, skipped = office_parts(data)
        except ValueError:
            raise
        except Exception:
            raise ValueError("this file is damaged or password protected, so it could not be read")
        return {"kind": "office", "text": text, "meta": meta, "images": images, "skipped": skipped}
    if name.endswith(".pdf") or data[:5] == b"%PDF-":
        text, meta = pdf_parts(data)
        images, skipped = pdf_images(data)
        return {"kind": "pdf", "text": text, "meta": meta, "images": images, "skipped": skipped}
    if name.endswith(IMAGE_EXT):
        return {"kind": "image", "text": "", "meta": image_meta(data), "images": [(os.path.basename(name), data)]}
    if name.endswith((".txt", ".md", ".html", ".htm", ".rtf", ".csv", ".srt", ".vtt")) or not os.path.splitext(name)[1]:
        text = data.decode("utf-8", "replace")
        if name.endswith((".html", ".htm")):
            text = htmlmod.unescape(strip_html(text, ("script", "style")))
        return {"kind": "text", "text": text, "meta": {}, "images": []}
    raise ValueError("this file type is not supported; use pptx, docx, pdf, txt, md, html or an image")


def marker_scan(text, meta):
    found = []
    for label, pat in LICENCE_PATTERNS:
        m = pat.search(text)
        if m:
            found.append({"where": "text", "kind": label, "excerpt": re.sub(r"\s+", " ", m.group(0)).strip()[:140]})
    for k, v in meta.items():
        if any(w in k for w in ("rights", "copyright", "licen")):
            found.append({"where": "metadata", "kind": "metadata field " + k, "excerpt": v[:140]})
        elif OPEN_LICENCE.search(v) or re.search(r"all\s+rights\s+reserved|\u00a9|\(c\)", v, re.I):
            found.append({"where": "metadata", "kind": "metadata field " + k, "excerpt": v[:140]})
    return found


def open_licence(found):
    return bool(found) and all(OPEN_LICENCE.search(f["excerpt"]) or f["kind"] == "licence terms" for f in found)


def blocking_notice(text):
    found = marker_scan(text, {})
    if open_licence(found):
        return ""
    return next((f["excerpt"] for f in found if f["kind"] in BLOCKED_NOTICES), "")


def local_matches(text, library):
    mine = shingles(text)
    out = []
    for item in library:
        theirs = set(item.get("shingles", []))
        c = containment(mine, theirs)
        back = containment(theirs, mine)
        score = max(c, back) if min(len(mine), len(theirs)) >= 8 else 0.0
        if score >= LOCAL_FLAG:
            out.append({"name": item["name"], "score": round(score, 2)})
    out.sort(key=lambda m: -m["score"])
    return out[:5]


def nsfw_model_path():
    p = os.environ.get("WHISPER_NSFW_MODEL", "")
    if p:
        return p
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(os.path.dirname(here)), "models", "nsfw_int8.onnx")


_session: dict = {}


def nsfw_available():
    path = nsfw_model_path()
    if not os.path.exists(path):
        return False, "The NSFW model file is not installed. Run: python -m app.wc.fetch_nsfw"
    try:
        import numpy  # noqa: F401
        import onnxruntime  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError:
        return False, "The NSFW check needs onnxruntime, numpy and Pillow. Run: python3 -m pip install onnxruntime numpy pillow"
    return True, ""


def frame_budget():
    """How many further animation frames, and how long, one upload may spend on them."""
    return {"frames": MAX_FRAMES, "until": time.monotonic() + MAX_FRAME_SECONDS}


def nsfw_score(data, budget=None):
    ok, why = nsfw_available()
    if not ok:
        return None, why
    import numpy as np
    import onnxruntime as ort
    from PIL import Image
    path = nsfw_model_path()
    if path not in _session:
        _session[path] = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    sess = _session[path]
    budget = budget or frame_budget()
    try:
        im = Image.open(io.BytesIO(data))
        frame = im.convert("RGB")
    except Exception:
        return None, "image could not be decoded"
    top = 0.0
    while True:
        arr = (np.asarray(frame.resize((224, 224), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0 - 0.5) / 0.5
        arr = arr.transpose(2, 0, 1)[None, ...]
        out = sess.run(None, {sess.get_inputs()[0].name: arr})[0][0]
        e = np.exp(out - out.max())
        p = e / e.sum()
        top = max(top, float(p[1]))
        if top >= NSFW_FLAG:
            return top, ""
        try:
            im.seek(im.tell() + 1)
        except EOFError:
            return top, ""
        except Exception:
            return None, "an animation frame could not be decoded"
        if budget["frames"] <= 0 or time.monotonic() > budget["until"]:
            return None, "this animation is too long to check every frame"
        budget["frames"] -= 1
        try:
            frame = im.convert("RGB")
        except Exception:
            return None, "an animation frame could not be decoded"


def fetch_nsfw_model(dest=None):
    dest = dest or nsfw_model_path()
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    url = "https://huggingface.co/onnx-community/nsfw_image_detection-ONNX/resolve/%s/onnx/model_quantized.onnx" % NSFW_REVISION
    status, _, body = cloud.http(url, timeout=300)
    if status != 200 or len(body) < 10 * 1024 * 1024:
        raise RuntimeError("download failed")
    digest = hashlib.sha256(body).hexdigest()
    if digest != NSFW_SHA256:
        raise RuntimeError("the downloaded file does not match the expected checksum, so it was not saved")
    with open(dest, "wb") as f:
        f.write(body)
    return dest, digest


def sentences_for_search(text, limit=3):
    sents = [re.sub(r"\s+", " ", s).strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text)]
    sents = [s for s in sents if 8 <= len(s.split()) <= 30]
    freq: dict[str, int] = {}
    for w in words(text):
        freq[w] = freq.get(w, 0) + 1
    def rarity(s):
        ws = set(words(s))
        return sum(1.0 / freq[w] for w in ws if len(w) > 4) / (len(ws) ** 0.5 or 1)
    sents.sort(key=lambda s: -rarity(s))
    chosen: list[str] = []
    for s in sents:
        if len(chosen) >= limit:
            break
        chosen.append(s)
    return chosen


def crawl_endpoints():
    wiki = os.environ.get("WHISPER_WIKI_API", "https://en.wikipedia.org/w/api.php")
    ddg = os.environ.get("WHISPER_WEB_SEARCH", "https://html.duckduckgo.com/html/")
    return wiki, ddg


def search_urls(query, log):
    wiki, ddg = crawl_endpoints()
    urls = []
    q = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": query, "srlimit": 3, "format": "json"})
    try:
        log("web-search", "search Wikipedia for a quoted sentence from the upload", len(query.encode()))
        _, _, body = cloud.http(wiki + "?" + q, timeout=15)
        for hit in json.loads(body).get("query", {}).get("search", []):
            urls.append(wiki.rsplit("/w/", 1)[0] + "/wiki/" + urllib.parse.quote(hit["title"].replace(" ", "_")))
    except Exception:
        pass
    try:
        log("web-search", "search the web for a quoted sentence from the upload", len(query.encode()))
        _, _, body = cloud.http(ddg + "?" + urllib.parse.urlencode({"q": '"' + query + '"'}), timeout=15)
        for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"', body.decode("utf-8", "replace")):
            u = htmlmod.unescape(m.group(1))
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
            if "uddg" in qs:
                u = qs["uddg"][0]
            if u.startswith("//"):
                u = "https:" + u
            urls.append(u)
            if len(urls) >= 6:
                break
    except Exception:
        pass
    seen, out = set(), []
    for u in urls:
        if u.startswith(("http://", "https://")) and u not in seen:
            seen.add(u)
            out.append(u)
    return out[:6]


MAX_PAGE_BYTES = 2500000
MAX_REDIRECTS = 3


def trusted_hosts():
    wiki, ddg = crawl_endpoints()
    return {urllib.parse.urlparse(u).netloc.lower() for u in (wiki, ddg)}


def public_url_problem(url):
    try:
        u = urllib.parse.urlparse(url)
    except ValueError:
        return "not a valid address"
    if u.scheme not in ("http", "https"):
        return "not an http or https address"
    if u.username or u.password:
        return "address contains a login"
    host = u.hostname or ""
    if not host:
        return "no host"
    if u.netloc.lower() in trusted_hosts():
        return ""
    try:
        port = u.port
    except ValueError:
        return "bad port"
    if port not in (None, 80, 443):
        return "unusual port"
    try:
        infos = socket.getaddrinfo(host, port or (443 if u.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError:
        return "host does not resolve"
    for info in infos:
        ip = ipaddress.ip_address(str(info[4][0]).split("%")[0])
        if not ip.is_global:
            return "points at a private or local address"
    return ""


class CheckedRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = MAX_REDIRECTS

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        why = public_url_problem(urllib.parse.urljoin(req.full_url, newurl))
        if why:
            raise urllib.error.URLError("redirect refused: " + why)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def checked_connection(base, req):
    """A connection that checks the address it actually reached, so that a name which answers differently
    the second time it is looked up cannot lead to a private one. Nothing is sent before the check."""
    netloc = urllib.parse.urlparse(req.full_url).netloc.lower()
    exempt = netloc in trusted_hosts()

    class Checked(base):  # type: ignore[valid-type, misc]
        def connect(self):
            super().connect()
            if not exempt and not ipaddress.ip_address(self.sock.getpeername()[0].split("%")[0]).is_global:
                self.close()
                raise OSError("connected to a private or local address")

    return Checked


class TrustedOnlyProxy(urllib.request.ProxyHandler):
    """Uses the configured proxy for the trusted search hosts only. A proxy looks names up itself, so the
    address behind any other link could not be checked; those are fetched directly."""

    def proxy_open(self, req, proxy, type):
        if urllib.parse.urlparse(req.full_url).netloc.lower() not in trusted_hosts():
            return None
        return super().proxy_open(req, proxy, type)


class CheckedHTTP(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(checked_connection(http.client.HTTPConnection, req), req)


class CheckedHTTPS(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(checked_connection(http.client.HTTPSConnection, req), req, context=self._context)  # type: ignore[attr-defined]


def safe_get(url, timeout=15):
    why = public_url_problem(url)
    if why:
        raise cloud.CloudError("address refused: " + why)
    opener = urllib.request.build_opener(TrustedOnlyProxy, CheckedRedirect, CheckedHTTP, CheckedHTTPS)
    req = urllib.request.Request(url, headers={"User-Agent": "WhisperChain/4.5"})
    try:
        with opener.open(req, timeout=timeout) as r:
            return dict(r.headers), r.read(MAX_PAGE_BYTES)
    except cloud.CloudError:
        raise
    except Exception as e:
        raise cloud.CloudError("request failed: %s" % type(e).__name__)


def page_text(url, log):
    why = public_url_problem(url)
    if why:
        raise cloud.CloudError("address refused: " + why)
    log("web-fetch", "read " + urllib.parse.urlparse(url).netloc + " to compare with the upload", 0)
    headers, body = safe_get(url)
    ctype = {k.lower(): v for k, v in headers.items()}.get("content-type", "text/html").lower()
    if "html" not in ctype and "text" not in ctype:
        return ""
    t = body.decode("utf-8", "replace")
    return htmlmod.unescape(strip_html(t, ("script", "style", "nav", "header", "footer")))


def crawl(text, log, max_queries=3):
    mine = shingles(text)
    if len(mine) < 8:
        return [], "The text is too short to search for a source."
    best = {}
    queries = sentences_for_search(text, max_queries)
    checked = 0
    for q in queries:
        for u in search_urls(q, log):
            if u in best or checked >= 8:
                continue
            checked += 1
            try:
                theirs = shingles(page_text(u, log))
            except Exception:
                continue
            score = containment(mine, theirs)
            best[u] = round(score, 2)
    found = [{"url": u, "overlap": s} for u, s in sorted(best.items(), key=lambda t: -t[1]) if s >= SOURCE_FLAG]
    note = "Searched with %d sentence(s) and read %d page(s)." % (len(queries), checked)
    return found[:5], note


def scan(filename, data, library=(), crawl_allowed=False, log=None, crawl_blocked_reason=""):
    log = log or (lambda *a: None)
    doc = read_upload(filename, data)
    text = doc["text"]
    stages = []
    flags = []

    found = marker_scan(text, doc["meta"])
    open_only = open_licence(found)
    for f in found:
        if not open_only:
            flags.append({"type": "copyright_marker", "detail": f["kind"] + ": " + f["excerpt"], "where": f["where"]})
    stages.append({"stage": "local scan", "done": True, "markers": found, "metadata": doc["meta"],
                   "words": len(words(text))})

    near = local_matches(text, [item for item in library if item["name"] != filename]) if text else []
    notices = [{"type": "near_duplicate", "detail": "%d%% of the wording overlaps with the earlier upload %s" % (round(m["score"] * 100), m["name"])} for m in near]
    stages[0]["near_duplicates"] = near

    images = []
    ok, why = nsfw_available() if doc["images"] else (True, "")
    budget = frame_budget()
    for name, img in doc["images"]:
        score, err = nsfw_score(img, budget) if ok else (None, why)
        item = {"name": name, "nsfw_score": None if score is None else round(score, 3), "note": err}
        images.append(item)
        if score is not None and score >= NSFW_FLAG:
            flags.append({"type": "nsfw", "detail": "%s scored %d%% on the NSFW classifier" % (name, round(score * 100)), "where": "image"})
    checked = sum(i["nsfw_score"] is not None for i in images)
    unchecked = len(images) - checked + doc.get("skipped", 0)
    stages[0]["images"] = images
    stages[0]["nsfw_checked"] = bool(checked) and not unchecked
    note = "" if ok else why
    if unchecked:
        note = ("%d image(s) could not be checked. %s" % (unchecked, note)).strip()
    stages[0]["nsfw_note"] = note

    sources = []
    crawl_note = ""
    if len(words(text)) < 40:
        crawl_note = "Too little text for a web search."
    elif not crawl_allowed:
        crawl_note = crawl_blocked_reason or "Web search skipped."
    else:
        sources, crawl_note = crawl(text, log)
        for s in sources:
            flags.append({"type": "source_found", "detail": "%d%% of the wording appears at %s" % (round(s["overlap"] * 100), s["url"]), "where": "web"})
    stages.append({"stage": "web search", "done": crawl_allowed and len(words(text)) >= 40, "sources": sources, "note": crawl_note})

    final = "nothing flagged"
    if flags:
        final = "flagged for review"
    stages.append({"stage": "final scan", "done": True, "flags": len(flags), "result": final})

    status = "passed"
    if flags:
        status = "flagged"
    elif unchecked:
        status = "partial" if checked else "unchecked"
    return {"filename": filename, "kind": doc["kind"], "bytes": len(data), "flagged": bool(flags), "flags": flags,
            "stages": stages, "sources": sources, "can_use": status == "passed", "status": status,
            "unchecked_images": unchecked, "notices": notices, "text": text,
            "message": message(flags, sources, crawl_allowed, unchecked),
            "caveat": "This is copyright-risk screening, not a verdict. It misses copied material with no notice or known match, and cannot tell fair use, a licence you hold, or your own work."}


def message(flags, sources, crawled, unchecked=0):
    if not flags and unchecked:
        return "No problem found in the text, but not every image was checked, so this upload has not passed."
    if not flags:
        return "Nothing flagged. That does not prove the material is free to use."
    kinds = {f["type"] for f in flags}
    parts = []
    if kinds & {"copyright_marker", "source_found"}:
        parts.append("This upload may be copyrighted material and Whisper Chain cannot handle it.")
    if "nsfw" in kinds:
        parts.append("An image in this upload was flagged as not safe for work.")
    if sources:
        parts.append("Closest source found: " + sources[0]["url"])
    elif not crawled and "copyright_marker" in kinds:
        parts.append("No web search was run, so no source was looked up.")
    return " ".join(parts)


def fingerprint(name, text):
    return {"name": name, "shingles": sorted(shingles(text))}


def load_library(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def remember(path, name, text):
    if len(words(text)) < 40:
        return
    entry = fingerprint(name, text)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with _library_lock:
        library = [x for x in load_library(path) if x["name"] != name][-49:] + [entry]
        part = f"{path}.part"
        with open(part, "w", encoding="utf-8") as f:
            json.dump(library, f)
        os.replace(part, path)
