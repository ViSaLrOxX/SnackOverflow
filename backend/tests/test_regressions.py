import asyncio
import dataclasses
import os
import sys
import types

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import main
from app.ai import llm, schemas
from app.config import settings
from app.db import GameDoc, new_id
from app.nesting import MAX_BYTES, MAX_DEPTH, RefuseDeepJson, depth
from app.routers import sessions
from app.services import insight, knowledge_dna, single_instance, voice
from app.wc import calibration_bank as bank
from app.wc import uploadscan

from .conftest import ok
from .test_audit import room, say, stored, view
from .test_games import RIGHT, WRONG, chain


def advised(monkeypatch):
    prompts = []

    async def structured(task, system, prompt, schema):
        prompts.append(prompt)
        return schema.model_validate({"advice": "From the model."}), "fake"

    monkeypatch.setattr(insight, "structured", structured)
    return prompts


def taught(client, owner, make_user, **extra):
    code = chain(client, owner, max_turns=3, **extra)
    for name in ("A", "B", "C"):
        student = make_user(f"Student {name}")
        ok(client.post(f"/api/sessions/{code}/turns", data={"user_id": student, "text": WRONG}))
    return code


def dashboard(client, lecturer):
    return ok(client.get("/api/lecturer/insights", params={"user_id": lecturer}))["live"]


def test_offline_rooms_never_reach_the_model(client, make_user, monkeypatch):
    prompts = advised(monkeypatch)
    lecturer = make_user("Lee", "educator")
    taught(client, lecturer, make_user, topic="Secret offline topic", offline=True)
    live = dashboard(client, lecturer)
    assert [t["topic"] for t in live["topics"]] == ["Secret offline topic"]
    assert live["recommendation"]["source"] == "rules" and prompts == []

    taught(client, lecturer, make_user, topic="Open topic")
    live = dashboard(client, lecturer)
    assert {t["topic"] for t in live["topics"]} == {"Secret offline topic", "Open topic"}
    assert live["recommendation"] == {**live["recommendation"], "source": "ai", "topic": "Open topic"}
    assert len(prompts) == 1 and "Open topic" in prompts[0] and "Secret" not in prompts[0]


@pytest.mark.parametrize("game", ["duel", "boss", "boss in an offline room"])
def test_offline_games_never_reach_the_model(client, make_user, db, monkeypatch, game):
    prompts = advised(monkeypatch)
    lecturer = make_user("Lee", "educator")
    code = chain(client, lecturer, offline=game == "boss in an offline room")
    players = [{"id": new_id(), "name": f"P{i}"} for i in range(3)]

    async def add(s):
        if game == "duel":
            rows = [{"id": "p", "text": "Hidden idea", "status": "distorted"}]
            s.add(GameDoc(id=new_id(), kind="duel", data={
                "topic": "Hidden game", "owner": lecturer, "done": True, "offline": True,
                "players": {p["id"]: {"name": p["name"], "rows": rows} for p in players}}))
            return
        room_id = await s.scalar(select(sessions.ChainSession.id).where(sessions.ChainSession.code == code))
        s.add(GameDoc(id=new_id(), kind="boss", data={
            "topic": "Hidden game", "session": room_id, "offline": game == "boss", "players": players,
            "points": [{"id": "p", "text": "Hidden idea"}],
            "turns": [{"player": p["name"], "player_id": p["id"], "hit": ["Hidden idea"]} for p in players]}))

    db(add)
    live = dashboard(client, lecturer)
    assert [t["topic"] for t in live["topics"]] == (["Hidden game"] if game == "duel" else ["Heat pumps"])
    assert prompts == []


def test_quiz_answers_count_only_while_shared(client, make_user):
    lecturer = make_user("Lee", "educator")
    code = chain(client, lecturer, max_turns=3)
    students = [make_user(f"Q{i}") for i in range(3)]
    for uid in students:
        ok(client.post(f"/api/sessions/{code}/turns", data={"user_id": uid, "text": RIGHT}))
    question = bank.QUESTIONS[0]
    wrong = (question["answer"] + 1) % len(question["choices"])
    def answer(uid):
        return ok(client.post("/api/calibration/answer", json={
            "user_id": uid, "question_id": question["id"], "choice": wrong, "confidence": 90}))
    def quizzed():
        return [t for t in dashboard(client, lecturer)["topics"] if t["topic"] == question["topic"]]

    for uid in students:
        answer(uid)
    assert quizzed() == [], "being in a chain shares nothing"

    module = ok(client.post("/api/modules", json={"user_id": lecturer, "name": "Physics"}))["teaching"][0]
    for uid in students:
        ok(client.post("/api/modules/join", json={"user_id": uid, "code": module["join_code"], "agree": True}))
    assert quizzed() == [], "earlier answers stay private"
    for uid in students:
        answer(uid)
    assert quizzed()[0]["students"] == 3

    ok(client.delete(f"/api/modules/{module['id']}/membership", params={"user_id": students[0]}))
    assert quizzed() == []
    ok(client.post("/api/modules/join", json={"user_id": students[0], "code": module["join_code"], "agree": True}))
    assert quizzed() == [], "rejoining does not bring removed answers back"
    answer(students[0])
    assert quizzed()[0]["students"] == 3
    ok(client.delete(f"/api/modules/{module['id']}", params={"user_id": lecturer}))
    assert quizzed() == []


def test_boss_turns_are_matched_by_player_id(client, make_user, db):
    lecturer = make_user("Lee", "educator")
    code = chain(client, lecturer)
    twins = [make_user("Sam"), make_user("Sam"), make_user("Kit")]
    for uid in twins[:2]:
        ok(client.post(f"/api/sessions/{code}/turns", data={"user_id": uid, "text": WRONG}))
    boss = ok(client.post("/api/boss", json={"user_id": twins[0], "session_code": code}))
    url = f"/api/boss/{boss['id']}"
    for uid in twins[1:]:
        ok(client.post(f"{url}/join", json={"user_id": uid}))
    for uid in twins:
        reply = ok(client.post(f"{url}/answer", json={"user_id": uid, "text": "No idea"}))
    assert all("player_id" not in turn for turn in reply["turns"])
    assert all("player_id" not in turn for turn in ok(client.get(url))["turns"])
    assert [t["player_id"] for t in db(lambda s: s.get(GameDoc, boss["id"])).data["turns"]] == twins
    def credited(keep_ids):
        async def rewrite(s):
            doc = await s.get(GameDoc, boss["id"])
            turns = [{**t, "hit": ["Idea"]} for t in doc.data["turns"]]
            if not keep_ids:
                turns = [{k: v for k, v in t.items() if k != "player_id"} for t in turns]
            doc.data = {**doc.data, "turns": turns}

        db(rewrite)
        events = db(lambda s: insight._collect(s, lecturer, []))[0]
        return sorted(row[0] for row in events.rows if row[2] == "idea")

    assert credited(keep_ids=True) == sorted(twins)
    assert credited(keep_ids=False) == [twins[2]], "old turns by the two players called Sam cannot be told apart"


def test_long_study_text_is_refused_and_leaves_no_recording(client, make_user, monkeypatch):
    owner, code, base = room(client, make_user)
    speaker = make_user("Ann")
    session = view(client, base, owner)
    before = stored(session["id"])
    long = "a" * 30001
    assert say(client, base, speaker, long).status_code == 413

    async def transcribe(data, name):
        return long, 0.9

    monkeypatch.setattr(voice, "transcribe", transcribe)
    reply = client.post(f"{base}/turns", data={"user_id": speaker, "consent": "true"},
                        files={"audio": ("a.webm", b"sound")})
    assert reply.status_code == 413 and "30,000" in reply.json()["detail"]
    assert stored(session["id"]) == before
    ok(say(client, base, speaker, "a" * 30000))


def test_a_partly_failed_narration_is_retried(client, make_user, monkeypatch, setting):
    setting(elevenlabs_api_key="key", elevenlabs_voice_id="voice")
    owner, code, base = room(client, make_user)
    ok(say(client, base, make_user("Ann"), "Something else entirely."))
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    session = view(client, base, owner)
    spoken, working = [], {"left": 1}

    async def synthesize(text):
        spoken.append(text)
        if working["left"] <= 0:
            return None
        working["left"] -= 1
        return b"mp3"

    monkeypatch.setattr(voice, "synthesize", synthesize)
    def play():
        return ok(client.post(f"{base}/replay", json={"user_id": owner}))
    first = play()
    assert len(first["items"]) == 2 and [bool(i["audio_url"]) for i in first["items"]] == [True, False]
    working["left"] = 5
    second = play()
    assert len(spoken) == 3, "only the missing recording is made again"
    assert second["items"][0] == first["items"][0] and second["items"][1]["audio_url"]
    assert play() == second and len(spoken) == 3
    assert len(stored(session["id"])) == 2


def test_a_narration_without_the_writer_is_retried(client, make_user, monkeypatch, setting):
    owner, code, base = room(client, make_user)
    ok(say(client, base, make_user("Ann"), "Something else entirely."))
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    monkeypatch.setattr(sessions, "model_available", lambda task: True)
    answers = [None]

    async def structured(task, system, prompt, schema):
        return answers[0], None

    monkeypatch.setattr(sessions.knowledge_dna, "structured", structured)
    def play():
        return ok(client.post(f"{base}/replay", json={"user_id": owner}))
    built_in = play()
    answers[0] = schemas.ReplayLine(narration="Written.", question="Why?")
    written = play()
    assert written["items"] != built_in["items"] and written["items"][0]["text"] == "Written. Why?"
    answers[0] = None
    assert play() == written


def test_a_model_is_available_only_with_a_key_and_consent(setting, consent):
    setting(gemini_api_key="", openai_api_key="", anthropic_api_key="", groq_api_key="", mistral_api_key="",
            openrouter_api_key="", cloudflare_api_token="")
    assert not llm.model_available("analysis")
    setting(groq_api_key="key")
    assert llm.model_available("analysis")
    setting(require_cloud_consent=True)
    assert not llm.model_available("analysis")


NOTICES = [
    "Do not copy or distribute without written permission.",
    "Reproduced with permission. Not to be redistributed.",
    "This slide deck may not be reproduced.",
    "This publication, in its entirety,\nmay not be\nreproduced.",
    "Lecture notes must not be shared outside the class.",
    "These materials cannot be redistributed.",
    "It must not be distributed without prior written consent.",
    "Handout 3\nDo not distribute\n",
    "CONFIDENTIAL | Not to be reproduced",
    "The text may not be reproduced in any form.",
    "May not be copied.",
    "Contents must not be reproduced in whole or in part.",
]
SUBJECT_MATTER = [
    "A heat pump must not be distributed with refrigerant already charged in the pipes.",
    "The load must not be distributed unevenly across the beam.",
    "Patient records must not be shared without consent.",
    "Passwords should never be shared, and keys must not be copied to a public server.",
    "Heat is distributed by convection. Do not copy the numbers from the graph.",
    "The energy cannot be distributed evenly because of friction.",
    "Do not distribute the load on one side only.",
]


@pytest.mark.parametrize("text", NOTICES)
def test_copy_notices_are_still_found(text):
    assert any(f["kind"] == "do not copy or distribute" for f in uploadscan.marker_scan(text, {}))


@pytest.mark.parametrize("text", SUBJECT_MATTER)
def test_subject_matter_is_not_a_copy_notice(text):
    assert uploadscan.marker_scan(text, {}) == []


def hold(folder):
    import fcntl

    fd = os.open(folder / single_instance.LOCK_NAME, os.O_RDWR | os.O_CREAT)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return fd


@pytest.mark.skipif(sys.platform == "win32", reason="takes the lock with fcntl")
def test_only_one_server_may_use_a_data_folder(tmp_path):
    with single_instance.single_instance(tmp_path):
        with single_instance.single_instance(tmp_path):
            pass
        with pytest.raises(BlockingIOError):
            hold(tmp_path)
    other = hold(tmp_path)
    try:
        with pytest.raises(single_instance.AlreadyRunning, match="--workers 1"):
            with single_instance.single_instance(tmp_path):
                raise AssertionError("two servers at once")
    finally:
        os.close(other)
    with single_instance.single_instance(tmp_path):
        pass


@pytest.mark.skipif(sys.platform == "win32", reason="takes the lock with fcntl")
def test_a_second_server_does_not_start(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "settings", dataclasses.replace(settings, storage_dir=tmp_path / "data"))
    (tmp_path / "data").mkdir()
    other = hold(tmp_path / "data")
    try:
        with pytest.raises(single_instance.AlreadyRunning):
            with TestClient(main.app):
                raise AssertionError("two servers at once")
    finally:
        os.close(other)


def test_windows_takes_the_same_lock(tmp_path, monkeypatch):
    calls = []
    fake = types.SimpleNamespace(LK_NBLCK=2, locking=lambda fd, mode, size: calls.append((mode, size)))
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    monkeypatch.setattr(single_instance.sys, "platform", "win32")
    with single_instance.single_instance(tmp_path):
        pass
    assert calls == [(2, 1)]


def test_detective_texts_are_limited(client, make_user):
    uid = make_user("Dee")
    long_fact = {"user_id": uid, "fact": "Resistors dissipate energy " * 100}
    assert client.post("/api/challenges/detective", json=long_fact).status_code == 422
    case = ok(client.post("/api/challenges/detective", json={"user_id": uid, "fact": "Resistors dissipate energy"}))
    url = f"/api/challenges/{case['id']}/answer"
    assert client.post(url, json={"user_id": uid, "answer": "x" * 4001}).status_code == 422
    ok(client.post(url, json={"user_id": uid, "answer": "x" * 4000}))


def test_key_points_are_limited(client, make_user):
    owner = make_user("Lee", "educator")
    long_point = "Heat moves " * 100
    duel = {"user_id": owner, "topic": "Heat", "key_points": [long_point]}
    assert client.post("/api/duels", json=duel).status_code == 422
    code = chain(client, owner)
    body = {"user_id": owner, "key_points": [long_point]}
    assert client.put(f"/api/sessions/{code}/key-points", json=body).status_code == 422


def test_suggested_key_points_fit_the_limit(run, monkeypatch):
    async def long_reply(*args):
        return schemas.ExtractedKeyPoints(key_points=["x" * 900]), "fake"

    monkeypatch.setattr(knowledge_dna, "structured", long_reply)
    assert run(knowledge_dna.extract_key_points, "Topic", "text")[0] == ["x" * knowledge_dna.KEY_POINT_LIMIT]


@pytest.mark.parametrize("raw", [b'{"a":' * 2000 + b"1" + b"}" * 2000, b"[" * 2000 + b"]" * 2000])
def test_deeply_nested_requests_are_refused(client, raw):
    reply = client.post("/api/lecture", content=raw, headers={"content-type": "application/json"})
    assert (reply.status_code, reply.json()) == (422, {"detail": "the request body is nested too deeply"})


def asgi(scope, *chunks):
    sent, seen = [], []

    async def inner(scope, receive, send):
        seen.append([await receive(), await receive()])
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    queue = list(chunks)

    async def receive():
        return queue.pop(0) if queue else {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    asyncio.run(RefuseDeepJson(inner)(scope, receive, send))
    return sent, seen


def request(chunk, more=False):
    return {"type": "http.request", "body": chunk, "more_body": more}


JSON = [(b"content-type", b"application/json")]


def test_nesting_depth_counts_brackets_outside_strings():
    assert depth(b"") == 0 and depth(b'{"a": [1, {"b": 2}]}') == 3
    assert depth(b'{"a": "[[[[ \\" ]]]]"}') == 1
    assert depth(b"[" * MAX_DEPTH + b"]" * MAX_DEPTH) == MAX_DEPTH


def test_the_guard_replays_a_body_that_arrives_in_pieces():
    sent, seen = asgi({"type": "http", "headers": JSON}, request(b'{"a":', True), request(b"1}"))
    assert sent[0]["status"] == 204
    assert [m["body"] for m in seen[0]] == [b'{"a":', b"1}"]


def test_the_guard_refuses_deep_json_without_reading_further():
    sent, _ = asgi({"type": "http", "headers": JSON}, request(b"[" * 100 + b"]" * 100))
    assert sent[0]["status"] == 422 and b"nested too deeply" in sent[1]["body"]


def test_the_guard_refuses_a_json_body_over_the_size_limit_while_it_arrives():
    sent, _ = asgi({"type": "http", "headers": JSON}, request(b" " * MAX_BYTES, True), request(b"x", True))
    assert sent[0]["status"] == 413 and b"too large" in sent[1]["body"]


def test_the_guard_ignores_other_traffic():
    deep = request(b"[" * 100 + b"]" * 100)
    assert asgi({"type": "http", "headers": [(b"content-type", b"text/plain")]}, deep)[0][0]["status"] == 204
    assert asgi({"type": "http", "headers": []}, deep)[0][0]["status"] == 204
    assert asgi({"type": "websocket", "headers": JSON}, deep)[0][0]["status"] == 204
    assert asgi({"type": "http", "headers": JSON}, {"type": "http.disconnect"})[0][0]["status"] == 204


def test_an_interview_gap_is_limited(client, make_user):
    body = {"user_id": make_user("Ivy"), "mode": "viva", "topic": "Heat", "target_gap": "x" * 1001}
    reply = client.post("/api/interviews", json=body)
    assert reply.status_code == 422 and reply.json()["detail"][0]["loc"] == ["body", "target_gap"]


def test_a_stale_handoff_cannot_fill_the_next_slot(client, make_user):
    owner, code, base = room(client, make_user, max_turns=3)
    ann, bo = make_user("Ann"), make_user("Bo")
    assert ok(client.get(f"{base}/handoff", params={"user_id": ann}))["turn_index"] == 0
    assert ok(client.get(f"{base}/handoff", params={"user_id": bo}))["turn_index"] == 0
    first = client.post(f"{base}/turns", data={"user_id": ann, "text": RIGHT, "turn_index": "0"})
    assert first.status_code == 200
    stale = client.post(f"{base}/turns", data={"user_id": bo, "text": RIGHT, "turn_index": "0"})
    assert stale.status_code == 409 and "already took that turn" in stale.json()["detail"]
    assert len(view(client, base, owner)["turns"]) == 1
    fresh = client.post(f"{base}/turns", data={"user_id": bo, "text": RIGHT, "turn_index": "1"})
    assert fresh.status_code == 200


def test_an_offline_scan_never_offers_the_web_search(client, make_user, monkeypatch):
    uid = make_user("Scan")
    seen = []

    def scan(name, data, library, allowed, log, reason):
        seen.append((allowed, reason))
        return {"flagged": False, "text": "ok"}

    monkeypatch.setattr(uploadscan, "scan", scan)

    def send(**form):
        return client.post("/api/scan", data={"user_id": uid, "web_consent": "true", **form},
                           files={"file": ("a.txt", b"some words here")})

    ok(send())
    ok(send(offline="true"))
    assert seen[0][0] is True
    assert seen[1] == (False, "This is an offline room, so the source search was skipped.")


def test_interview_recordings_are_not_kept(client, make_user):
    uid = make_user("Ivy")
    iv = ok(client.post("/api/interviews", json={"user_id": uid, "mode": "behavioural", "topic": "Teams"}))
    assert iv["offline"] is False
    reply = client.post(f"/api/interviews/{iv['id']}/answer",
                        data={"user_id": uid, "text": "I led a small team.", "consent": "true"},
                        files={"audio": ("a.webm", b"sound")})
    assert reply.status_code == 200
    assert stored(f"interview-{iv['id']}") == []


def test_interview_recordings_are_purged_after_any_failure_and_on_end(client, make_user, monkeypatch):
    uid = make_user("Ivy")
    iv = ok(client.post("/api/interviews", json={"user_id": uid, "mode": "behavioural", "topic": "Teams"}))
    folder = f"interview-{iv['id']}"

    async def boom(data, filename):
        raise RuntimeError("decoder exploded")

    monkeypatch.setattr(voice, "transcribe", boom)
    with pytest.raises(RuntimeError):
        client.post(f"/api/interviews/{iv['id']}/answer",
                    data={"user_id": uid, "text": "I led a small team.", "consent": "true"},
                    files={"audio": ("a.webm", b"sound")})
    assert stored(folder) == []

    from app.services import storage

    storage.save_audio(folder, b"left behind", "x.webm")
    assert stored(folder)
    ok(client.post(f"/api/interviews/{iv['id']}/end", json={"user_id": uid}))
    assert stored(folder) == []
