import asyncio
import http.server
import os
import runpy
import sys
import threading
import time
import urllib.request

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import purge_interview_recordings
from app.config import settings
from app.db import Challenge, ConfidenceRecord, Interview, InterviewTurn, Practice
from app.main import app, lifespan
from app.routers import users
from app.services import guided, knowledge_dna, voice, xp
from app.services.realtime import hub
from app.wc import drift, uploadscan
from app.wc.socratic_bank import QUESTIONS

from .conftest import ok
from .test_games import RIGHT, chain


def recordings(folder):
    path = settings.storage_dir / folder
    return sorted(p.name for p in path.iterdir()) if path.is_dir() else []


def speak(client, url, user, **data):
    return client.post(url, data={"user_id": user, "consent": "true", **data}, files={"audio": ("a.webm", b"sound")})


def test_interview_recording_is_not_kept(client, make_user, setting, web):
    setting(elevenlabs_api_key="e")
    web.on("speech-to-text", body={"text": RIGHT, "language_probability": 0.9})
    uid = make_user("Candidate")
    iv = ok(client.post("/api/interviews", json={"user_id": uid, "topic": "Heat"}))
    ok(speak(client, f"/api/interviews/{iv['id']}/answer", uid))
    assert recordings(f"interview-{iv['id']}") == []


@pytest.mark.parametrize("step", ["reference", "turns", "repairs"])
def test_recording_is_removed_when_the_work_fails(client, make_user, setting, web, monkeypatch, step):
    setting(elevenlabs_api_key="e")
    web.on("speech-to-text", body={"text": RIGHT, "language_probability": 0.9})
    owner = make_user("Lee", "educator")
    if step == "reference":
        made = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "T"}))
        code = made["code"]
    else:
        code = chain(client, owner)
    base = f"/api/sessions/{code}"
    if step == "repairs":
        ok(client.post(f"{base}/turns", data={"user_id": owner, "text": RIGHT}))
        ok(client.post(f"{base}/finish", json={"user_id": owner}))

    async def broken(*args, **kwargs):
        raise RuntimeError("analysis broke")

    name = "extract_key_points" if step == "reference" else "analyse_text"
    monkeypatch.setattr(knowledge_dna, name, broken)
    session_id = ok(client.get(base, params={"user_id": owner}))["id"]
    with pytest.raises(RuntimeError, match="analysis broke"):
        speak(client, f"{base}/{step}", owner)
    assert recordings(session_id) == []


def test_delete_waits_for_a_narration_being_made(client, make_user, run):
    owner = make_user("Lee", "educator")
    code = chain(client, owner)

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            async with hub.lock(f"replay:{code}"):
                task = asyncio.create_task(c.delete(f"/api/sessions/{code}", params={"user_id": owner}))
                await asyncio.sleep(0.3)
                waiting = not task.done()
            return waiting, (await task).status_code

    assert run(scenario) == (True, 200)


def test_a_right_code_does_not_wipe_wrong_guesses(client, make_user):
    teacher = make_user("Admin", "educator")
    made = ok(client.post("/api/modules", json={"user_id": teacher, "name": "Physics"}))
    guesser = make_user("Guess")
    def join(code):
        return client.post("/api/modules/join", json={"user_id": guesser, "code": code, "agree": True})
    wrong = 0
    while join("ZZZZZZZZ").status_code == 404:
        wrong += 1
        if wrong == 2:
            ok(join(made["teaching"][0]["join_code"]))
        assert wrong < 100
    assert join("ZZZZZZZZ").status_code == 429
    from app.services import throttle
    assert len(throttle.module_by_user.hits[guesser]) == throttle.module_by_user.limit
    throttle.module_by_user.hits.pop(guesser)
    throttle.module_by_ip.hits.clear()


@pytest.mark.parametrize("values", [
    {"auth0_domain": "x.auth0.com"},
    {"auth0_audience": "api"},
    {"auth0_domain": "x.auth0.com", "auth0_client_id": "id"},
    {"auth0_allowed_emails": frozenset({"a@b.c"})},
    {"auth0_lecturer_emails": frozenset({"a@b.c"})},
])
def test_partly_set_up_sign_in_stops_the_server(run, setting, values):
    assert settings.auth_problem == ""
    setting(**values)
    assert "partly set up" in settings.auth_problem

    async def start():
        async with lifespan(app):
            pass

    with pytest.raises(RuntimeError, match="partly set up"):
        run(start)


def test_complete_sign_in_settings_are_accepted(run, setting):
    assert run(users.access) == {"restricted": False}
    setting(auth0_domain="x.auth0.com", auth0_audience="api")
    assert settings.auth_problem == ""
    assert run(users.access) == {"restricted": False}
    setting(auth0_allowed_emails=frozenset({"a@b.c"}))
    assert run(users.access) == {"restricted": True}


def test_access_route(client):
    assert ok(client.get("/api/me/access")) == {"restricted": False}


def test_long_lecture_sentences_become_short_key_points(client, make_user):
    assert drift.key_point("Short one.", 20) == "Short one"
    assert drift.key_point("alpha beta, gamma delta.", 12) == "alpha beta"
    assert drift.key_point("x" * 30, 12) == "x" * 12
    owner = make_user("Lee", "educator")
    long = "The pump moves " + "thermodynamically-efficient " * 30 + "warm water."
    made = ok(client.post("/api/lecture", json={
        "user_id": owner, "notes": f"{long} A heat pump moves heat from outside to inside.", "points": 2,
        "students": 2}))
    assert all(len(k["text"]) <= knowledge_dna.KEY_POINT_LIMIT for k in made["key_points"])


def test_crafted_uploads_are_handled_quickly():
    began = time.monotonic()
    uploadscan.marker_scan("x" + "\n" * 30000 + "x", {})
    uploadscan.read_upload("a.html", b"<" * 300000)
    uploadscan.read_upload("a.html", b"<script " * 40000)
    assert time.monotonic() - began < 5


def test_notices_are_still_found():
    for text in ("\n\n  -- Do not distribute.", "__Not to be copied.", "Week 1.\nPlease do not copy."):
        assert uploadscan.marker_scan(text, {}), repr(text)


def test_html_is_stripped_as_before():
    page = (b"<p>a</p><SCRIPT type=x>hidden()</script><style>b{}</style><style>c</style>d <> e < f"
            b"<script>never closed")
    assert uploadscan.read_upload("a.html", page)["text"].split() == ["a", "d", "<>", "e", "never", "closed"]
    assert uploadscan.strip_html("<nav><script>x</nav>y<p>z", ("script", "nav")).split() == ["y", "z"]


def test_address_that_changes_after_the_check_is_refused(monkeypatch):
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
    for key in [k for k in os.environ if k.lower().endswith("_proxy")]:
        monkeypatch.delenv(key)
    host = f"127.0.0.1:{server.server_address[1]}"
    url = f"http://{host}/page"
    monkeypatch.setattr(uploadscan, "public_url_problem", lambda u: "")
    try:
        with pytest.raises(uploadscan.cloud.CloudError, match="request failed"):
            uploadscan.safe_get(url)
        assert hits == []
        with pytest.raises(uploadscan.cloud.CloudError, match="request failed"):
            uploadscan.safe_get(url.replace("http:", "https:"))
        monkeypatch.setattr(uploadscan, "trusted_hosts", lambda: {host})
        assert uploadscan.safe_get(url)[1] == b"ok"
    finally:
        server.shutdown()
        server.server_close()


def test_voice_tutor_link_waits_for_the_chain_to_finish(client, make_user, setting, web):
    setting(elevenlabs_api_key="e", elevenlabs_agent_id="agent")
    web.on("get-signed-url", body={"signed_url": "wss://x"})
    owner, student = make_user("Lee", "educator"), make_user("Stu")
    code = chain(client, owner, mode="group", visibility="public")
    ok(client.post(f"/api/sessions/{code}/turns", data={"user_id": student, "text": RIGHT}))

    def link(user):
        return client.get("/api/tutor/signed-url", params={"code": code, "user_id": user})

    early = link(student)
    assert early.status_code == 403 and "finishes" in early.json()["detail"]
    ok(link(owner))
    ok(client.post(f"/api/sessions/{code}/finish", json={"user_id": owner}))
    ok(link(student))


def test_long_answers_are_read_in_stretches():
    pad = "pad " * 100
    assert guided.says([r"used up"], pad + "the current is used up " + pad)
    assert not guided.says([r"used up"], pad + "the current is not used up " + pad)
    # the match starts the second stretch, so the denial in front of it is read from the first one
    words = ["pad"] * 28 + ["not", "ever", "used", "up"] + ["pad"] * 60
    assert not guided.says([r"used up"], " ".join(words))
    assert guided.says([r"^yes"], "yes " + pad)
    assert not guided.says([r"^yes"], pad + "yes")
    assert all(len(window) <= guided.WINDOW * (guided.LONGEST_WORD + 1)
               for window in guided._windows("x" * 5000 + " " + pad))


def test_a_long_unbroken_answer_is_marked_quickly():
    answers = ["current " + "a " * 1990, "consumes " * 440, "x" * 4000, "heat " * 800]
    began = time.monotonic()
    for entry in QUESTIONS:
        for point in entry["points"]:
            for answer in answers:
                for patterns in (point.get("wrong_re"), point.get("accept")):
                    if patterns:
                        guided.says(patterns, answer)
    assert time.monotonic() - began < 20


def stored_files():
    return {p.relative_to(settings.storage_dir) for p in settings.storage_dir.rglob("*") if p.is_file()}


@pytest.mark.parametrize("fails", ["saving", "marking"])
def test_sample_recordings_are_removed_when_the_sample_fails(client, make_user, monkeypatch, fails):
    owner = make_user("Lee", "educator")
    before = stored_files()

    async def broken(*args, **kwargs):
        raise RuntimeError("it broke")

    if fails == "saving":
        monkeypatch.setattr(AsyncSession, "commit", broken)
    else:
        monkeypatch.setattr(knowledge_dna, "analyse_text", broken)
    with pytest.raises(RuntimeError, match="it broke"):
        client.post("/api/sample", json={"user_id": owner})
    left = stored_files() - before
    # a failed first turn keeps the lecture recording, which the saved room still points at
    assert len(left) == (0 if fails == "saving" else 1)


def test_narration_audio_is_removed_when_the_replay_fails(client, make_user, monkeypatch):
    owner = make_user("Lee", "educator")
    code = chain(client, owner)
    base = f"/api/sessions/{code}"
    ok(client.post(f"{base}/turns", data={"user_id": owner, "text": "Bananas are yellow."}))
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    before = stored_files()
    spoken = []

    async def speak_once(line):
        if spoken:
            raise RuntimeError("voice broke")
        spoken.append(line)
        return b"mp3"

    monkeypatch.setattr(voice, "synthesize", speak_once)
    with pytest.raises(RuntimeError, match="voice broke"):
        client.post(f"{base}/replay", json={"user_id": owner})
    assert spoken and stored_files() == before


def test_deleting_a_room_deletes_practice_built_on_its_ideas(client, make_user, db):
    owner = make_user("Lee", "educator")
    code = chain(client, owner)
    base = f"/api/sessions/{code}"
    ok(client.post(f"{base}/turns", data={"user_id": owner, "text": "Bananas are yellow."}))
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    room = ok(client.get(base, params={"user_id": owner}))["id"]
    idea = "A heat pump moves heat"

    async def rooms(s):
        return [await xp.gap_room(s, owner, text) for text in (f" {idea} ", "Something else", "", None)]

    assert db(rooms) == [room, None, None, None]

    interview = ok(client.post("/api/interviews", json={"user_id": owner, "topic": "Heat", "target_gap": idea}))["id"]
    ok(client.post(f"/api/interviews/{interview}/answer",
                   data={"user_id": owner, "text": idea, "confidence": "60"}))
    case = ok(client.post("/api/challenges/detective", json={"user_id": owner, "topic": "Heat", "fact": idea}))["id"]
    ok(client.post(f"/api/challenges/{case}/answer", json={"user_id": owner, "answer": idea, "confidence": 70}))
    made = []
    for mode in ("check", "tutor"):
        made.append(ok(client.post("/api/practice", json={
            "user_id": owner, "mode": mode, "topic": "Heat", "fact": idea}))["id"])
        ok(client.put(f"/api/practice/{made[-1]}/confidence", json={"user_id": owner, "confidence": 80}))
    ok(client.post(f"/api/practice/{made[0]}/answer", json={"user_id": owner, "text": idea}))
    ok(client.post(f"/api/practice/{made[1]}/reply", json={"user_id": owner, "text": idea}))
    record = db(lambda s: s.scalar(select(ConfidenceRecord.id).where(ConfidenceRecord.source == "check",
                                                                     ConfidenceRecord.user_id == owner)))
    again = ok(client.post("/api/practice", json={"user_id": owner, "mode": "check", "record_id": record}))["id"]
    old = settings.storage_dir / f"interview-{interview}"
    old.mkdir(parents=True, exist_ok=True)
    (old / "answer.webm").write_bytes(b"old")
    unrelated = ok(client.post("/api/challenges/detective", json={
        "user_id": owner, "topic": "Other", "fact": "Water boils when heated."}))["id"]

    async def linked(s):
        return [await s.scalar(select(func.count()).select_from(model).where(model.source_session == room))
                for model in (Interview, Challenge, Practice, ConfidenceRecord)]

    assert db(linked) == [1, 1, 3, 4]
    ok(client.delete(base, params={"user_id": owner}))
    assert db(linked) == [0, 0, 0, 0]
    assert db(lambda s: s.get(Interview, interview)) is None and not old.exists()
    assert db(lambda s: s.get(Practice, again)) is None
    assert db(lambda s: s.scalar(select(func.count()).select_from(InterviewTurn).where(
        InterviewTurn.interview_id == interview))) == 0
    assert db(lambda s: s.get(Challenge, unrelated)) is not None


def test_link_checks_only_use_the_proxy_for_search_hosts(monkeypatch):
    proxy = uploadscan.TrustedOnlyProxy({"http": "http://proxy.invalid:3128"})
    monkeypatch.setattr(uploadscan, "trusted_hosts", lambda: {"search.example"})
    other = urllib.request.Request("http://elsewhere.example/page")
    assert proxy.proxy_open(other, "http://proxy.invalid:3128", "http") is None
    assert other.host == "elsewhere.example" and not other.has_proxy()
    search = urllib.request.Request("http://Search.Example/page")
    assert proxy.proxy_open(search, "http://proxy.invalid:3128", "http") is None
    assert search.host == "proxy.invalid:3128"


def test_old_interview_recordings_can_be_listed_and_removed(setting, tmp_path, capsys, monkeypatch):
    setting(storage_dir=tmp_path)
    assert purge_interview_recordings.main([]) == 0
    assert "No interview recordings" in capsys.readouterr().out
    for folder, names in (("interview-a", ["1.webm", "2.webm"]), ("interview-b", ["3.webm"]), ("ROOM", ["4.webm"])):
        (tmp_path / folder).mkdir()
        for name in names:
            (tmp_path / folder / name).write_bytes(b"x")
    (tmp_path / "interview-link").symlink_to(tmp_path / "ROOM")
    (tmp_path / "interview-file").write_bytes(b"x")
    assert purge_interview_recordings.main([]) == 0
    out = capsys.readouterr().out
    assert "3 file(s) in 2 folder(s). Nothing was deleted" in out and (tmp_path / "interview-a").exists()
    assert purge_interview_recordings.main(["--delete"]) == 0
    assert "Deleted 3 file(s) in 2 folder(s)" in capsys.readouterr().out
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ROOM", "interview-file", "interview-link"]
    assert (tmp_path / "ROOM" / "4.webm").exists()
    monkeypatch.setattr(sys, "argv", ["purge"])
    sys.modules.pop("app.purge_interview_recordings")
    with pytest.raises(SystemExit) as stop:
        runpy.run_module("app.purge_interview_recordings", run_name="__main__")
    assert stop.value.code == 0
