import asyncio
import http.server
import os
import threading
import time

import httpx
import pytest

from app.config import settings
from app.main import app, lifespan
from app.routers import sessions, users
from app.services import knowledge_dna
from app.services.realtime import hub
from app.wc import drift, uploadscan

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
    join = lambda code: client.post("/api/modules/join", json={"user_id": guesser, "code": code, "agree": True})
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
