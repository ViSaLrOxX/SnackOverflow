import argparse
import secrets
import base64
import binascii
import json
import math
import mimetypes
import os
import tempfile
import re
import threading
import wave
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from typing import Any, Callable
from functools import partial

from . import agent, analysis, arena, cloud
from . import engine as scoring
from . import dashboard, dotenv, evidence, lecture, uploadscan
from .store import MAX_STEPS, StorageUnavailable, Store


def open_store(data_dir):
    if os.environ.get("TIGER_DATABASE_URL", "").strip():
        try:
            from .store_pg import open_store as pg_open
        except ImportError:
            print("storage: TIGER_DATABASE_URL is set but psycopg is not installed, using SQLite (pip install 'psycopg[binary]')")
            return Store(data_dir)
        return pg_open(data_dir, log=print)
    return Store(data_dir)

SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "static", "sample")
STATIC = os.path.join(os.path.dirname(__file__), "static")
MAX_AUDIO = 25 * 1024 * 1024
AUDIO_TYPES = frozenset(("audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/mp3", "audio/wav",
                         "audio/wave", "audio/x-wav", "audio/aac", "audio/x-m4a", "audio/m4a", "audio/flac"))


def audio_type(value):
    """The bare media type if it is an accepted audio type, otherwise None."""
    kind = str(value or "").split(";")[0].strip().lower()
    return kind if kind in AUDIO_TYPES else None


def served_audio_type(stored):
    """Content-Type for a saved recording. Anything unexpected is served as inert bytes."""
    if not stored:
        return "audio/webm"
    return audio_type(stored) or "application/octet-stream"

SAMPLE = {
    "title": "How heat pumps work",
    "key_points": "A heat pump moves existing heat instead of creating it | wrong: creates heat, create heat, makes heat\n"
                  "It uses electricity to run the compressor\n"
                  "It can take heat from outdoor air even in cold weather | wrong: only works if the air is warm",
    "transcripts": [
        "A heat pump moves existing heat instead of creating it. It uses electricity to run a compressor, and it can take heat from outdoor air even in cold weather.",
        "A heat pump moves existing heat from outdoors to inside instead of making new heat. It uses electricity for the compressor, and it can still take heat from outdoor air even in cold weather.",
        "A heat pump creates heat inside using electricity. It runs a compressor and works in cold air.",
        "The pump only works if the air is warm, and it creates heat.",
    ],
}

DEMO = {
    "title": "Heat pumps",
    "key_points": "A heat pump moves heat from a cold place to a warm place | wrong: creates heat, makes heat, generates heat\n"
                  "It needs electricity to move heat against its natural direction | wrong: runs without electricity\n"
                  "Heat naturally flows from hot to cold without help",
    "transcripts": [
        "A heat pump moves heat from a cold place to a warm place. Heat naturally flows from hot to cold without help, so moving it the other way needs electricity. It does not create heat, it relocates it.",
        "A heat pump takes heat from somewhere cold and moves it to somewhere warm, and it uses some electricity to do that.",
        "A heat pump moves heat to warm places and uses electricity.",
        "A heat pump makes heat using electricity.",
        "It is like a heater that makes warm air.",
    ],
}


class App:
    def __init__(self, data_dir):
        self.data_dir = data_dir
        self.live_token = secrets.token_urlsafe(24)
        self.store = open_store(data_dir)
        self.arena = arena.Arena(self)
        self.locks = {}
        self.locks_guard = threading.Lock()
        self.library_lock = threading.Lock()
        self.joins = {}
        self.joins_guard = threading.Lock()

    def attempt_allowed(self, kind, client, limit=30, window=60):
        now = time.monotonic()
        with self.joins_guard:
            if len(self.joins) > 5000:
                self.joins = {k: v for k, v in self.joins.items() if v and now - v[-1] < window}
            key = (kind, client)
            recent = [t for t in self.joins.get(key, []) if now - t < window]
            if len(recent) >= limit:
                self.joins[key] = recent
                return False
            self.joins[key] = recent + [now]
            return True

    def session_lock(self, sid):
        with self.locks_guard:
            return self.locks.setdefault(sid, threading.RLock())

    def new_session(self, body, room_code=None):
        title = str(body.get("title", "")).strip()[:120] or "Untitled chain"
        kp = str(body.get("key_points", ""))
        points = analysis.parse_key_points(kp)
        if not points:
            raise ValueError("add at least one key point")
        if len(points) > 5:
            raise ValueError("at most 5 key points")
        if any(len(p["text"]) > 200 for p in points):
            raise ValueError("keep each key point under 200 characters")
        try:
            students = int(body.get("students", 4))
        except (TypeError, ValueError, OverflowError):
            raise ValueError("students must be a number from 2 to 5")
        if not 2 <= students <= MAX_STEPS - 1:
            raise ValueError("students must be a number from 2 to 5")
        doc = {"title": title, "students": students, "verdicts": [], "sample": bool(body.get("_sample")),
               "instructions": str(body.get("instructions", ""))[:400], "key_points_text": kp, "points": points,
               "steps": [{"transcript": "", "has_audio": False, "mime": "", "source": ""} for _ in range(students + 1)],
               "consent": {"given": False, "names": [], "gemini": False, "openrouter": False, "mistral": False, "groq": False, "cloudflare": False, "cohere": False, "elevenlabs": False, "crawl": False, "at": None},
               "analysis": None, "disputes": [], "challenges": [], "repairs": [], "created": time.time()}
        if room_code is not None:
            doc.update(private=True, room_code=room_code)
        return self.store.create(doc)

    def library(self):
        path = os.path.join(self.data_dir, "scan_library.json")
        try:
            with open(path) as f:
                return json.load(f)
        except (OSError, ValueError):
            return []

    def remember_scan(self, name, text):
        if len(uploadscan.words(text)) < 40:
            return
        entry = uploadscan.fingerprint(name, text)
        path = os.path.join(self.data_dir, "scan_library.json")
        with self.library_lock:
            lib = [x for x in self.library() if x["name"] != name][-49:] + [entry]
            with open(path + ".part", "w") as f:
                json.dump(lib, f)
            os.replace(path + ".part", path)

    def scan_upload(self, b):
        name = str(b.get("filename", "upload"))[:120]
        try:
            data = decode_b64(b.get("data", ""))
        except (ValueError, binascii.Error):
            raise ValueError("the file data is not valid base64")
        if not data:
            raise ValueError("no file data")
        sid = str(b.get("session", "") or "")
        sdoc = None
        if sid:
            sdoc = self.store.get(sid)
            if sdoc is None:
                raise ValueError("no such session")
        allowed, reason = False, "No session with web search consent, so the source search was skipped."
        log: Callable[..., Any] = no_log
        if cloud.settings()["offline_only"]:
            reason = "Offline only mode is on, so the source search was skipped."
        elif sdoc and sdoc["consent"].get("given") and sdoc["consent"].get("crawl"):
            allowed = True
            log = partial(self.store.log_egress, sid)
        elif b.get("web_consent") is True:
            allowed = True
            log = partial(self.store.log_egress, "uploads")
        elif sid:
            reason = "No consent recorded for web search, so the source search was skipped."
        res = uploadscan.scan(name, data, self.library(), allowed, log, reason)
        doc_text = res.pop("text")
        if not res["flagged"]:
            res["text"] = doc_text[:30000]
            res["truncated"] = len(doc_text) > 30000
            if b.get("remember", True):
                self.remember_scan(name, doc_text)
        return res

    def need_consent(self, doc, service):
        c = doc["consent"]
        if not c["given"] or not c.get(service):
            raise PermissionError("no consent recorded for %s" % service)
        if cloud.settings()["offline_only"]:
            raise PermissionError("offline only mode is on")

    def llm(self, doc):
        return self.llm_from(doc["consent"])

    def llm_from(self, c, only=None):
        if not c.get("given"):
            return None
        caps = cloud.capabilities()
        order = ["gemini", "groq", "mistral", "openrouter", "cloudflare"]
        pref = cloud.settings()["llm_preference"]
        if pref in order:
            order.remove(pref)
            order.insert(0, pref)
        if isinstance(only, str):
            only = (only,)
        for p in order:
            if only and p not in only:
                continue
            if c.get(p) and caps[p]:
                return p
        return None

    def cohere_assist(self, doc, ts):
        try:
            sents = [[(i, x) for x in analysis.split_sentences(t)] for i, t in enumerate(ts) if i >= 1]
            flat = [x for group in sents for _, x in group]
            texts = [p["text"] for p in doc["points"]]
            self.store.log_egress(doc["id"], "cohere", "embed key points and transcript sentences",
                                  sum(len(t.encode()) for t in texts + flat))
            vecs = cloud.cohere_embed(texts + flat, "search_document")
        except cloud.CloudError as e:
            return None, "Cohere paraphrase check failed (%s). Offline word matching only." % e
        pv = vecs[: len(texts)]
        rest = vecs[len(texts):]
        best: dict = {}
        k = 0
        for group in sents:
            for step, _ in group:
                for pi, p in enumerate(doc["points"]):
                    key = (p["id"], step)
                    best[key] = max(best.get(key, 0.0), analysis.cosine(pv[pi], rest[k]))
                k += 1
        limit = cloud.settings()["cohere_threshold"]
        doc["assist_scores"] = {"%s:%d" % key: round(v, 3) for key, v in best.items()}
        return (lambda pid, step: best.get((pid, step), 0.0) >= limit), "Paraphrase check by Cohere embeddings."

    def transcripts(self, doc):
        return [s["transcript"] for s in doc["steps"]]

    def new_sample(self):
        doc = self.new_session({"title": SAMPLE["title"], "key_points": SAMPLE["key_points"], "students": 3, "_sample": True,
                                "instructions": "Recorded sample voices, no microphone needed."})
        for i, t in enumerate(SAMPLE["transcripts"]):
            doc["steps"][i]["transcript"] = t
            doc["steps"][i]["source"] = "sample"
            with open(os.path.join(SAMPLE_DIR, "voice%d.wav" % i), "rb") as f:
                self.store.save_audio(doc["id"], i, f.read())
            doc["steps"][i]["has_audio"] = True
            doc["steps"][i]["mime"] = "audio/wav"
            with wave.open(os.path.join(SAMPLE_DIR, "voice%d.wav" % i)) as w:
                doc["steps"][i]["duration"] = round(w.getnframes() / float(w.getframerate()), 2)
        self.store.save(doc)
        self.analyze(doc, "offline")
        return self.store.get(doc["id"])

    def new_lecture(self, b):
        title = str(b.get("title", "")).strip()[:80] or "Lecture notes"
        try:
            students = int(b.get("students", 3))
            points = int(b.get("points", 4))
        except (TypeError, ValueError, OverflowError):
            raise ValueError("students and points must be whole numbers")
        notes = b.get("notes", "")
        if not isinstance(notes, str):
            raise ValueError("notes must be text")
        notes = notes[:12000]
        if uploadscan.blocking_notice(notes):
            raise ValueError("these notes carry a copyright notice. Use your own wording or openly licensed material")
        sents = lecture.pick_sentences(notes, points)
        doc = self.new_session({"title": title, "key_points": lecture.key_point_lines(sents), "students": students,
                                "instructions": "Practice chain built from lecture notes. The student texts are generated, not recorded."})
        texts, how = lecture.build_chain(sents, students, doc["points"])
        for i, t in enumerate(texts):
            doc["steps"][i]["transcript"] = t
            doc["steps"][i]["source"] = "lecture"
        doc["lecture"] = {"generated": how}
        self.store.save(doc)
        self.analyze(doc, "offline")
        return self.store.get(doc["id"])

    def analyze(self, doc, engine):
        ts = self.transcripts(doc)
        empty = [i for i, t in enumerate(ts) if not t.strip()]
        if empty:
            raise ValueError("missing transcript for step %s" % ", ".join(str(i) for i in empty))
        result = None
        note = ""
        want_cloud = engine in ("auto", "gemini")
        if want_cloud:
            c = doc["consent"]
            provider = self.llm(doc)
            if provider:
                try:
                    prompt = analysis.build_gemini_prompt(doc["points"], ts)
                    self.store.log_egress(doc["id"], provider, "compare transcripts with key points", len(prompt.encode()))
                    raw = cloud.llm_json(provider, prompt)
                    result = analysis.from_gemini(doc["points"], ts, raw)
                    result["engine"] = provider
                except (cloud.CloudError, ValueError, KeyError, TypeError) as e:
                    note = "%s analysis failed (%s). Showing the offline comparison." % (provider.capitalize(), e)
            elif engine == "gemini":
                raise PermissionError("a model provider needs recorded consent and an API key")
            else:
                note = "Offline comparison used."
        if result is None:
            para, snote = None, ""
            c = doc["consent"]
            if engine in ("auto", "offline") and c.get("given") and c.get("cohere") and cloud.capabilities()["cohere"] and engine != "offline":
                para, snote = self.cohere_assist(doc, ts)
            result = scoring.analyze_offline(doc["points"], ts, para)
            if para:
                result["assist"] = "cohere"
            note = (note + " " + snote).strip()
        result["note"] = note
        result["at"] = time.time()
        evidence.attach(result, ts)
        doc["verdicts"] = []
        analysis.apply_verdicts(result, [])
        doc["analysis"] = result
        self.store.save(doc)
        return result


def no_log(service, purpose, n):
    """For a search that may not send anything, so there is nothing to record."""


def outdate(doc):
    """Marks a comparison made before a transcript or recording changed. It is kept, with its group
    verdicts, until someone compares again."""
    if doc.get("analysis"):
        doc["analysis"]["stale"] = True


def decode_b64(raw):
    raw = str(raw)
    if raw[:5].lower() == "data:":
        head, sep, raw = raw.partition(",")
        if not sep or ";base64" not in head.lower():
            raise ValueError("the file data is not valid base64")
    raw = re.sub(r"\s+", "", raw)
    if not re.fullmatch(r"[A-Za-z0-9+/]*={0,2}", raw):
        raise ValueError("the file data is not valid base64")
    raw = raw.rstrip("=")
    if len(raw) % 4 == 1:
        raise ValueError("the file data is not valid base64")
    return base64.b64decode(raw + "=" * (-len(raw) % 4))


def make_handler(app, loopback_bound=True):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "WhisperChain"

        def log_message(self, *a):
            pass

        body_read = False

        def drop_unread_body(self):
            """A body nobody read would be taken as the start of the next request, so it is read
            and thrown away, or the connection is closed when that is not possible."""
            if self.body_read:
                return
            self.body_read = True
            raw = (self.headers.get("Content-Length") or "0").strip()
            if self.headers.get("Transfer-Encoding") or not re.fullmatch(r"[0-9]+", raw) or int(raw) > 1024 * 1024:
                self.close_connection = True
            elif int(raw):
                self.rfile.read(int(raw))

        def send(self, code, body, ctype="application/json", extra=None):
            if not isinstance(body, (bytes, bytearray)):
                body = json.dumps(body).encode()
            self.drop_unread_body()
            self.send_response(code)
            if self.close_connection:
                self.send_header("Connection", "close")
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def err(self, code, msg):
            self.send(code, {"error": msg})

        def read_body(self, limit=1024 * 1024):
            raw = (self.headers.get("Content-Length") or "0").strip()
            if not re.fullmatch(r"[0-9]+", raw):
                self.close_connection = True
                self.body_read = True
                raise ValueError("invalid Content-Length")
            n = int(raw)
            if n > limit:
                self.close_connection = True
                self.body_read = True
                raise OverflowError("body too large")
            self.body_read = True
            return self.rfile.read(n) if n else b""

        def json_body_big(self):
            return self.json_body(uploadscan.MAX_UPLOAD * 4 // 3 + 4096)

        def json_body(self, limit=1024 * 1024):
            raw = self.read_body(limit)
            if not raw:
                return {}
            try:
                data = json.loads(raw)
            except (ValueError, RecursionError):
                raise ValueError("invalid json")
            if not isinstance(data, dict):
                raise ValueError("expected an object")
            return data

        def route(self, method):
            path = urlparse(self.path).path
            if method == "GET" and not path.startswith("/api/"):
                return self.static(path)
            m = re.fullmatch(r"/api/(.*)", path)
            parts = [p for p in m.group(1).split("/") if p] if m else []
            if method == "GET" and parts == ["config"]:
                return self.send(200, cloud.capabilities())
            if parts == ["live-check"] and method == "POST":
                if self.client_address[0] not in ("127.0.0.1", "::1") or not secrets.compare_digest(self.headers.get("X-Whisper-Token", ""), app.live_token):
                    return self.err(403, "the key check only works from the page this server shows on the same computer")
                return self.send(200, cloud.live_check(str(self.json_body().get("provider", "gemini"))))
            if parts == ["scan", "egress"] and method == "GET":
                return self.send(200, {"egress": app.store.egress("uploads")})
            if parts == ["scan"] and method == "POST":
                return self.send(200, app.scan_upload(self.json_body_big()))
            if parts == ["lecture"] and method == "POST":
                return self.send(201, app.new_lecture(self.json_body()))
            if parts == ["dashboard"] and method == "GET":
                keys = self.room_keys()
                docs = []
                for doc in app.store.list():
                    room = app.arena.room_for_session(doc)
                    if not doc.get("private") or (room is not None and room["done"]
                                                  and (room["visibility"] == "public" or arena.room_seats(room, keys))):
                        docs.append(doc)
                return self.send(200, dashboard.build(docs))
            if method == "GET" and parts == ["engine"]:
                return self.send(200, scoring.stats())
            if method == "GET" and parts == ["demo"]:
                return self.send(200, DEMO)
            if parts == ["sample"] and method == "POST":
                return self.send(201, app.new_sample())
            if parts == ["sessions"]:
                if method == "POST":
                    return self.send(201, app.new_session(self.json_body()))
                if method == "GET":
                    return self.send(200, {"sessions": [{"id": d["id"], "title": d["title"]} for d in app.store.list() if not d.get("private")]})
            if parts and parts[0] in ("arena", "rooms", "duels", "interviews", "boss"):
                if method == "POST" and parts[0] == "rooms" and (len(parts) == 1 or (len(parts) == 3 and parts[2] == "join")) and not app.attempt_allowed(
                        "create" if len(parts) == 1 else "join", self.client_ip()):
                    return self.err(429, "too many attempts to create or join rooms, wait a minute")
                query = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
                body = self.json_body() if method == "POST" else {}
                headers = {}
                def issue_room_key(room, index, token):
                    cookie = f"{arena.room_cookie(room, index)}={token}; Path=/api/; HttpOnly; SameSite=Strict; Max-Age=2592000"
                    headers["Set-Cookie"] = cookie + ("; Secure" if self.secure_request() else "")

                try:
                    res = arena.route(app.arena, method, parts, body, query, self.room_keys(), issue_room_key)
                except LookupError as e:
                    return self.err(404, str(e).strip("'\""))
                if res is None:
                    return self.err(404, "not found")
                code, obj = res
                if isinstance(obj, tuple) and obj[0] == "audio":
                    data = app.store.load_audio(obj[1], obj[2])
                    if data is None:
                        return self.err(404, "no recording for that seat")
                    mime = app.store.get(obj[1])["steps"][obj[2]].get("mime")
                    return self.send(200, data, served_audio_type(mime))
                return self.send(code, obj, extra=headers)
            if len(parts) >= 2 and parts[0] == "sessions":
                if app.store.get(parts[1]) is None:
                    return self.err(404, "no such session")
                with app.session_lock(parts[1]):
                    doc = app.store.get(parts[1])
                    if not doc:
                        return self.err(404, "no such session")
                    return self.session_route(method, doc, parts[2:])
            return self.err(404, "not found")

        def room_keys(self):
            return dict(re.findall(r"(?:^|;\s*)(wc_room_[A-Z0-9]+_[0-9]+)=([A-Za-z0-9_-]+)(?=;|$)",
                                   self.headers.get("Cookie", "")))

        def step_index(self, doc, s):
            top = len(doc["steps"]) - 1
            if not s.isdigit() or int(s) > top:
                raise ValueError("step must be 0 to %d" % top)
            return int(s)

        def session_route(self, method, doc, rest):
            sid = doc["id"]
            room = app.arena.room_for_session(doc)
            seats = set()
            if doc.get("private") and room is None:
                raise PermissionError("this room is unavailable")
            if room is not None:
                if not room["done"]:
                    raise PermissionError("use the room to take turns. Results open when the chain is complete")
                seats = arena.room_seats(room, self.room_keys())
                if not seats and (room["visibility"] == "private" or method != "GET"):
                    raise PermissionError("join this room to access its results")
                if method != "GET" and rest in (["consent"], ["analyze"]):
                    raise PermissionError("a room chain's consent and analysis are fixed once its room has started")
                if method != "GET" and len(rest) == 3 and rest[0] == "steps":
                    arena.require_room_seat(room, self.step_index(doc, rest[1]), self.room_keys())
            if not rest:
                if method == "GET":
                    return self.send(200, {**doc, "editable_steps": sorted(seats)} if room is not None else doc)
                if method == "DELETE":
                    if room is not None:
                        arena.require_room_seat(room, 0, self.room_keys())
                    app.store.delete_session(sid)
                    return self.send(200, {"deleted": True})
            if rest == ["consent"] and method == "POST":
                b = self.json_body()
                names = arena.clean_names(b.get("names"))
                flags = {k: bool(b.get(k)) for k in ("gemini", "groq", "cloudflare", "openrouter", "mistral", "cohere", "elevenlabs", "crawl")}
                if any(flags.values()) and not names:
                    raise ValueError("record the participants who consent")
                doc["consent"] = dict(flags, given=any(flags.values()), names=names, at=time.time())
                app.store.save(doc)
                return self.send(200, doc["consent"])
            if len(rest) == 3 and rest[0] == "steps" and rest[2] == "audio" and method == "PUT":
                i = self.step_index(doc, rest[1])
                data = self.read_body(MAX_AUDIO)
                if not data:
                    raise ValueError("empty recording")
                mime = audio_type(self.headers.get("Content-Type") or "audio/webm")
                if mime is None:
                    return self.err(415, "only audio recordings are accepted")
                had_audio = doc["steps"][i]["has_audio"]
                app.store.save_audio(sid, i, data)
                doc["steps"][i]["has_audio"] = True
                try:
                    dur = float(self.headers.get("X-Duration") or 0)
                except ValueError:
                    dur = 0
                if not math.isfinite(dur):
                    dur = 0
                doc["steps"][i]["duration"] = round(min(max(dur, 0), 600), 2)
                doc["steps"][i]["mime"] = mime
                if had_audio:
                    outdate(doc)
                app.store.save(doc)
                return self.send(200, {"step": i, "bytes": len(data)})
            if len(rest) == 3 and rest[0] == "steps" and rest[2] == "audio" and method == "GET":
                i = self.step_index(doc, rest[1])
                data = app.store.load_audio(sid, i)
                if data is None:
                    return self.err(404, "no recording")
                return self.send(200, data, served_audio_type(doc["steps"][i]["mime"]))
            if len(rest) == 3 and rest[0] == "steps" and rest[2] == "transcript" and method == "PUT":
                i = self.step_index(doc, rest[1])
                text = str(self.json_body().get("text", "")).strip()[:4000]
                if text != doc["steps"][i]["transcript"]:
                    outdate(doc)
                doc["steps"][i]["transcript"] = text
                doc["steps"][i]["source"] = "typed"
                app.store.save(doc)
                return self.send(200, {"step": i})
            if len(rest) == 3 and rest[0] == "steps" and rest[2] == "transcribe" and method == "POST":
                i = self.step_index(doc, rest[1])
                tb = self.json_body()
                who = str(tb.get("provider", "gemini"))
                if who not in ("gemini", "elevenlabs"):
                    raise ValueError("provider must be gemini or elevenlabs")
                app.need_consent(doc, who)
                if not cloud.capabilities()[who]:
                    return self.err(503, "%s is not configured" % who)
                audio = app.store.load_audio(sid, i)
                if audio is None:
                    raise ValueError("no recording for this step")
                app.store.log_egress(sid, who, "transcribe step %d" % i, len(audio))
                try:
                    if who == "gemini":
                        text = cloud.gemini_transcribe(audio, doc["steps"][i]["mime"])
                    else:
                        text = cloud.eleven_scribe(audio, doc["steps"][i]["mime"])
                except cloud.CloudError as e:
                    return self.err(502, str(e))
                if text[:4000] != doc["steps"][i]["transcript"]:
                    outdate(doc)
                doc["steps"][i]["transcript"] = text[:4000]
                doc["steps"][i]["source"] = who
                app.store.save(doc)
                return self.send(200, {"step": i, "text": text})
            if rest == ["analyze"] and method == "POST":
                engine = str(self.json_body().get("engine", "auto"))
                if engine not in ("auto", "offline", "gemini"):
                    raise ValueError("engine must be auto, offline or gemini")
                return self.send(200, app.analyze(doc, engine))
            if rest == ["narrate"] and method == "POST":
                text = str(self.json_body().get("text", "")).strip()[:1500]
                if not text:
                    raise ValueError("nothing to say")
                c = doc["consent"]
                if c["given"] and c.get("elevenlabs") and cloud.capabilities()["elevenlabs"]:
                    app.store.log_egress(sid, "elevenlabs", "voice debrief", len(text.encode()))
                    try:
                        audio = cloud.eleven_tts(text)
                        return self.send(200, audio, "audio/mpeg", {"X-Voice": "elevenlabs"})
                    except cloud.CloudError as e:
                        return self.send(200, {"fallback": True, "text": text, "reason": str(e)})
                reason = "no consent for ElevenLabs" if not (c["given"] and c.get("elevenlabs")) else "ELEVENLABS_API_KEY is not set"
                return self.send(200, {"fallback": True, "text": text, "reason": reason})
            if rest == ["challenge"] and method == "POST":
                b = self.json_body()
                pid = str(b.get("point_id", ""))
                msg = str(b.get("message", "")).strip()[:600]
                if not msg:
                    raise ValueError("say what you disagree with")
                if not doc["analysis"]:
                    raise ValueError("run the analysis first")
                if pid not in [p["id"] for p in doc["analysis"]["points"]]:
                    raise ValueError("unknown key point")
                if b.get("source") == "voice":
                    ch = {"point_id": pid, "message": msg, "reply": "", "engine": "voice", "state": "pending", "at": time.time(),
                          "step": b.get("step"), "status": b.get("status")}
                    doc["challenges"].append(ch)
                    app.store.save(doc)
                    return self.send(200, {"pending": True, "index": len(doc["challenges"]) - 1})
                reply, engine = None, "offline"
                c = doc["consent"]
                provider = app.llm(doc)
                if provider:
                    pt = next(p for p in doc["analysis"]["points"] if p["id"] == pid)
                    prompt = ("A group is challenging an automated reading of how a spoken idea changed along a chain of students.\n"
                              "Key point: %s\nTranscripts:\n%s\nAutomated finding: %s\nChallenge from the group: %s\n"
                              "Reply in at most three sentences. Say whether the challenge has merit and what to listen for. Never rank or blame students."
                              % (pt["text"], "\n".join("Step %d: %s" % (i, t) for i, t in enumerate(app.transcripts(doc))),
                                 json.dumps(pt["first_change"]), msg))
                    app.store.log_egress(sid, provider, "answer a challenge", len(prompt.encode()))
                    try:
                        reply, engine = cloud.llm_text(provider, prompt), provider
                    except cloud.CloudError:
                        reply = None
                if reply is None:
                    reply = analysis.offline_challenge_reply(doc["analysis"], pid, msg)
                doc["challenges"].append({"point_id": pid, "message": msg, "reply": reply, "engine": engine, "state": "open", "at": time.time()})
                if pid not in doc["disputes"]:
                    doc["disputes"].append(pid)
                app.store.save(doc)
                return self.send(200, {"reply": reply, "engine": engine, "disputes": doc["disputes"]})
            if len(rest) == 3 and rest[0] == "challenges" and method == "POST" and rest[2] in ("confirm", "dismiss"):
                if not rest[1].isdigit() or int(rest[1]) >= len(doc["challenges"]):
                    raise ValueError("no such challenge")
                ch = doc["challenges"][int(rest[1])]
                if ch.get("state") != "pending":
                    raise ValueError("challenge is not pending")
                if rest[2] == "dismiss":
                    ch["state"] = "dismissed"
                else:
                    ch["state"] = "confirmed"
                    if ch["point_id"] not in doc["disputes"]:
                        doc["disputes"].append(ch["point_id"])
                    st, step = ch.get("status"), ch.get("step")
                    if isinstance(st, str) and st in analysis.RANK and isinstance(step, int) and 0 < step < len(doc["steps"]):
                        doc["verdicts"] = [v for v in doc["verdicts"] if not (v["point_id"] == ch["point_id"] and v["step"] == step)]
                        doc["verdicts"].append({"point_id": ch["point_id"], "step": step, "status": st, "reason": ch["message"]})
                        analysis.apply_verdicts(doc["analysis"], doc["verdicts"])
                app.store.save(doc)
                return self.send(200, {"state": ch["state"], "disputes": doc["disputes"], "analysis": doc["analysis"]})
            if rest == ["verdict"] and method == "POST":
                b = self.json_body()
                pid, status = str(b.get("point_id", "")), str(b.get("status", ""))
                step = b.get("step")
                if not doc["analysis"] or pid not in [p["id"] for p in doc["analysis"]["points"]]:
                    raise ValueError("unknown key point")
                if status not in analysis.RANK or not isinstance(step, int) or isinstance(step, bool) or not 0 < step < len(doc["steps"]):
                    raise ValueError("choose a student and a status")
                doc["verdicts"] = [v for v in doc["verdicts"] if not (v["point_id"] == pid and v["step"] == step)]
                doc["verdicts"].append({"point_id": pid, "step": step, "status": status, "reason": str(b.get("reason", ""))[:300]})
                analysis.apply_verdicts(doc["analysis"], doc["verdicts"])
                app.store.save(doc)
                return self.send(200, doc["analysis"])
            if rest == ["verdict", "undo"] and method == "POST":
                b = self.json_body()
                pid, step = str(b.get("point_id", "")), b.get("step")
                doc["verdicts"] = [v for v in doc["verdicts"] if not (v["point_id"] == pid and (step is None or v["step"] == step))]
                if doc["analysis"]:
                    analysis.apply_verdicts(doc["analysis"], doc["verdicts"])
                app.store.save(doc)
                return self.send(200, doc["analysis"])
            if rest == ["brief"] and method == "GET":
                return self.send(200, {"brief": analysis.session_brief(doc)})
            if rest == ["ask"] and method == "POST":
                b = self.json_body()
                q = str(b.get("question", "")).strip()[:500]
                pid = str(b.get("point_id", ""))
                if not q:
                    raise ValueError("ask something")
                if not doc["analysis"]:
                    raise ValueError("run the comparison first")
                reply, engine = None, "offline"
                c = doc["consent"]
                pt = next((p for p in doc["analysis"]["points"] if p["id"] == pid), None)
                provider = app.llm(doc)
                if pt and provider:
                    prompt = ("You are a voice guide for a classroom activity where a spoken idea was passed along a chain of people.\n"
                              "Key point: %s\nTranscripts:\n%s\nAutomated finding: %s\nQuestion from the group: %s\n"
                              "Answer in at most three sentences using only this evidence. Never rank or blame people."
                              % (pt["text"], "\n".join("Step %d: %s" % (i, t) for i, t in enumerate(app.transcripts(doc))),
                                 json.dumps(pt["first_change"]), q))
                    app.store.log_egress(sid, provider, "answer a question", len(prompt.encode()))
                    try:
                        reply, engine = cloud.llm_text(provider, prompt), provider
                    except cloud.CloudError:
                        reply = None
                if reply is None:
                    reply = analysis.offline_answer(doc["analysis"], pid, q)
                return self.send(200, {"reply": reply, "engine": engine})
            if rest == ["resolve"] and method == "POST":
                pid = str(self.json_body().get("point_id", ""))
                if pid in doc["disputes"]:
                    doc["disputes"].remove(pid)
                    app.store.save(doc)
                return self.send(200, {"disputes": doc["disputes"]})
            if rest == ["dna"] and method == "GET":
                return self.send(200, app.arena.dna(doc))
            if rest == ["reverse"] and method == "POST":
                body = self.json_body()
                if room is not None:
                    arena.require_room_seat(room, app.arena.seat_of(room, body.get("name")), self.room_keys())
                return self.send(200, app.arena.reverse(doc, body))
            if rest == ["multilingual"] and method == "POST":
                return self.send(200, app.arena.multilingual(doc, self.json_body()))
            if rest == ["repair"] and method == "POST":
                text = str(self.json_body().get("text", "")).strip()[:4000]
                if not text:
                    raise ValueError("write the repaired explanation")
                res = scoring.analyze_offline(doc["points"], [app.transcripts(doc)[0], text])
                rep: dict[str, Any] = {"text": text, "statuses": [{"id": p["id"], "status": p["steps"][1]["status"],
                                                    "missing": p["steps"][1]["missing"]} for p in res["points"]], "at": time.time()}
                rep["recovered"] = sum(1 for s in rep["statuses"] if s["status"] == "survived")
                rep["total"] = len(rep["statuses"])
                doc["repairs"].append(rep)
                app.store.save(doc)
                return self.send(200, rep)
            if rest == ["egress"] and method == "POST":
                b = self.json_body()
                service = str(b.get("service", ""))
                if service not in ("mastra-gemini",):
                    raise ValueError("unknown service")
                app.need_consent(doc, "gemini")
                app.store.log_egress(sid, service, str(b.get("purpose", ""))[:120], arena.byte_count(b.get("bytes", 0)))
                return self.send(200, {"logged": True})
            if rest == ["egress"] and method == "GET":
                return self.send(200, {"egress": app.store.egress(sid)})
            if rest == ["agent"] and method == "POST":
                app.need_consent(doc, "elevenlabs")
                brief = analysis.session_brief(doc)
                try:
                    agent_id = agent.ensure_agent(app.data_dir)
                    url = cloud.eleven_signed_url(agent_id)
                except cloud.CloudError as e:
                    return self.err(503, str(e))
                app.store.log_egress(sid, "elevenlabs", "live voice session: trace and transcripts, then microphone audio", len(brief.encode()))
                return self.send(200, {"signed_url": url, "brief": brief})
            if rest == ["report"] and method == "GET":
                rep = {k: doc[k] for k in ("title", "points", "consent", "analysis", "disputes", "challenges", "repairs")}
                rep["transcripts"] = app.transcripts(doc)
                rep["egress"] = app.store.egress(sid)
                return self.send(200, rep)
            return self.err(404, "not found")

        def static(self, path):
            if path in ("/", ""):
                path = "/index.html"
            full = os.path.normpath(os.path.join(STATIC, path.lstrip("/")))
            if not full.startswith(STATIC + os.sep) or not os.path.isfile(full):
                return self.err(404, "not found")
            with open(full, "rb") as f:
                data = f.read()
            if path == "/index.html":
                data = data.replace(b"__LIVE_TOKEN__", app.live_token.encode())
            ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
            self.send(200, data, ctype + ("; charset=utf-8" if ctype.startswith("text/") or ctype.endswith("javascript") else ""))

        def client_ip(self):
            if os.environ.get("WHISPER_TRUST_PROXY") == "1":
                forwarded = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
                if forwarded:
                    return forwarded
            return self.client_address[0]

        def secure_request(self):
            trusted = os.environ.get("WHISPER_TRUST_PROXY") == "1"
            forwarded = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower() if trusted else ""
            origin = (self.headers.get("Origin") or "").lower()
            return forwarded == "https" or origin.startswith("https://")

        def same_origin(self):
            host = (self.headers.get("Host") or "").lower()
            name = host.rsplit(":", 1)[0].strip("[]") if not host.startswith("[") else host.split("]")[0].strip("[")
            allowed = [h.strip().lower() for h in os.environ.get("WHISPER_ALLOWED_HOSTS", "").split(",") if h.strip()]
            if loopback_bound and name not in ("localhost", "127.0.0.1", "::1"):
                return False
            if not loopback_bound and allowed and name not in allowed:
                return False
            origin = self.headers.get("Origin")
            if origin and origin != "null":
                if urlparse(origin).netloc.lower() != host:
                    return False
            elif origin == "null":
                return False
            return True

        def handle_any(self, method):
            self.body_read = False
            try:
                if not self.same_origin():
                    return self.err(403, "this request did not come from this page")
                self.route(method)
            except PermissionError as e:
                self.close_connection = True
                self.send(403, {"error": str(e)}, extra={"Connection": "close"})
            except OverflowError as e:
                self.err(413, str(e))
            except StorageUnavailable as e:
                self.err(503, str(e))
            except ValueError as e:
                self.err(400, str(e))
            except Exception:
                self.err(500, "internal error")

        def do_GET(self):
            self.handle_any("GET")

        def do_POST(self):
            self.handle_any("POST")

        def do_PUT(self):
            self.handle_any("PUT")

        def do_DELETE(self):
            self.handle_any("DELETE")

    return H


class Server(ThreadingHTTPServer):
    app: Any
    request_queue_size = 128
    daemon_threads = True


def build_server(host, port, data_dir):
    app = App(data_dir)
    srv = Server((host, port), make_handler(app, host in ("127.0.0.1", "localhost", "::1")))
    srv.app = app
    return srv


def main(argv):
    ap = argparse.ArgumentParser(prog="whisperchain")
    ap.add_argument("command", nargs="?", default="serve", choices=["serve", "setup-agent", "check", "fetch-nsfw", "check-storage"])
    ap.add_argument("--recreate", action="store_true")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8470)
    ap.add_argument("--data", default=os.environ.get("WHISPER_DATA", "data"))
    ap.add_argument("provider", nargs="?", default="gemini")
    a = ap.parse_args(argv)
    loaded = dotenv.load(dotenv.default_paths())
    if a.command == "check":
        res = cloud.live_check(a.provider)
        print(("ok: " if res["ok"] else "failed: ") + res["detail"])
        return 0 if res["ok"] else 1
    if a.command == "check-storage":
        url = os.environ.get("TIGER_DATABASE_URL", "").strip()
        if not url:
            print("failed: TIGER_DATABASE_URL is not set")
            return 1
        try:
            from .store_pg import PgStore
        except ImportError:
            print("failed: psycopg is not installed, run: pip install 'psycopg[binary]'")
            return 1
        try:
            st = PgStore(tempfile.mkdtemp(), url)
            doc = st.create({"title": "storage check", "steps": [{"transcript": "a"}, {"transcript": "b"}]})
            st.log_egress(doc["id"], "check", "storage check", 1)
            good = st.get(doc["id"])["title"] == "storage check" and len(st.egress(doc["id"])) == 1
            st.delete_session(doc["id"])
        except Exception as e:
            print("failed: could not use the Tiger database (%s)" % type(e).__name__)
            return 1
        print("ok: wrote and read a session, steps and egress row%s" % (", hypertables on" if st.hypertables else ", plain tables"))
        return 0 if good else 1
    if a.command == "fetch-nsfw":
        try:
            dest, digest = uploadscan.fetch_nsfw_model()
        except Exception as e:
            print("Could not download the NSFW model: %s" % e)
            return 1
        print("Saved %s (sha256 %s)" % (dest, digest))
        ok, why = uploadscan.nsfw_available()
        print("Ready." if ok else why)
        return 0 if ok else 1
    if a.command == "setup-agent":
        try:
            agent_id = agent.ensure_agent(a.data, a.recreate)
            cloud.eleven_signed_url(agent_id)
        except cloud.CloudError as e:
            print("Could not set up the facilitator: %s" % e)
            return 1
        print("Facilitator ready: %s" % agent_id)
        print("A private conversation link was issued.")
        return 0
    srv = build_server(a.host, a.port, a.data)
    caps = cloud.capabilities()
    print("Whisper Chain on http://%s:%d  gemini=%s elevenlabs=%s offline_only=%s" % (
        a.host, a.port, caps["gemini"], caps["elevenlabs"], caps["offline_only"]))
    if loaded:
        print("Loaded settings from %s" % ", ".join(loaded))
    for name in ("gemini", "groq", "mistral", "openrouter", "cohere", "elevenlabs"):
        if not cloud.settings()[{"gemini": "gemini_key", "groq": "groq_key", "mistral": "mistral_key", "openrouter": "openrouter_key", "cohere": "cohere_key", "elevenlabs": "el_key"}[name]]:
            print(cloud.missing_key_message(name))
    print("To test the Gemini key with one tiny call: python3 -m whisperchain check")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
