import io
import os
import sqlite3
import tempfile
import zipfile

tmp = tempfile.mkdtemp(prefix="whisper-merge-")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tmp}/merge.db"
os.environ["STORAGE_DIR"] = f"{tmp}/storage"
for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY", "YOUTUBE_API_KEY",
            "GROQ_API_KEY", "MISTRAL_API_KEY", "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN", "COHERE_API_KEY",
            "WHISPER_OFFLINE_ONLY"):
    os.environ[key] = ""

old = sqlite3.connect(f"{tmp}/merge.db")
old.executescript("""
create table users(id varchar(16) primary key, name varchar(80), role varchar(16),
                   leaderboard_opt_in boolean, created_at datetime);
create table key_points(id varchar(16) primary key, session_id varchar(16), idx integer, text text, approved boolean);
""")
old.commit()
old.close()

from fastapi.testclient import TestClient

from app.main import app
from app.services import heuristics
from app.wc import drift


def ok(r):
    assert r.status_code < 300, f"{r.request.method} {r.request.url} -> {r.status_code}: {r.text}"
    return r.json()


def code(r, expected):
    assert r.status_code == expected, f"{r.request.method} {r.request.url} -> {r.status_code}: {r.text}"


judge = heuristics.judge_key_point
assert judge("A heat pump moves heat", "A heat pump creates heat.", ["creates heat"])[0] == "distorted"
assert judge("A heat pump moves heat", "It does not create heat, it moves heat.", ["create heat"])[0] == "retained"
assert judge("It needs electricity to run", "It does not need electricity to run.")[0] == "distorted"

OX = "Oxygen is released as a by-product"
assert judge(OX, "Plants use sunlight and water to make sugar, and they give off oxygen.")[0] == "retained"
assert judge(OX, "Plants use sunlight and water to make sugar and release oxygen.")[0] == "retained"
assert judge(OX, "Plants give off oxygen as a by-product.")[0] == "retained"
assert judge(OX, "Plants make oxygen as a by-product.")[0] == "distorted"
assert judge(OX, "Plants make sugar. Oxygen is created.")[0] == "distorted"
assert judge("Roots absorb water", "Leaves release oxygen, and roots take up water")[0] != "distorted"
assert judge("Sugar production increases in light", "Respiration decreases at night, and sugar production increases in light.")[0] != "distorted"
assert judge("Sugar production increases in light", "Sugar production decreases in light.")[0] == "distorted"
status, quote, _ = judge("Uses external work", "Hello there. It uses external work.")
assert status == "retained" and quote == "It uses external work.", quote
try:
    drift.pick_sentences("too short")
    raise AssertionError("short notes must be rejected")
except ValueError:
    pass
print("scoring rules: ok")

with TestClient(app) as c:
    def user(n):
        return ok(c.post("/api/users", json={"name": n}))["id"]
    guide, amy, ben, out = (user(n) for n in ("Guide", "Amy", "Ben", "Outsider"))

    sample = ok(c.post("/api/sample", json={"user_id": guide}))
    assert sample["status"] == "repair" and len(sample["turns"]) == 3 and sample["offline"]
    assert c.get(sample["turns"][0]["audio_url"]).status_code == 200
    dna = ok(c.get(f"/api/sessions/{sample['code']}/dna", params={"user_id": guide}))
    first = dna["key_points"][0]["first_change"]
    assert first["status"] == "distorted" and first["turn_index"] == 1 and first["verified"], first
    assert ok(c.get(f"/api/users/{guide}"))["xp"] == 0, "synthetic voices earn no XP"
    print("sample chain: ok")

    sc = sample["code"]
    cell = {"user_id": guide, "turn_id": first["turn_id"], "key_point_id": dna["key_points"][0]["key_point_id"]}
    code(c.put(f"/api/sessions/{sc}/verdicts", json={**cell, "status": "retained"}), 422)
    code(c.put(f"/api/sessions/{sc}/verdicts", json={**cell, "user_id": out, "status": "retained", "reason": "x"}), 403)
    changed = ok(c.put(f"/api/sessions/{sc}/verdicts", json={**cell, "status": "retained", "reason": "We heard moves"}))
    got = changed["key_points"][0]["cells"][1]
    assert got["status"] == "retained" and got["overridden"] and got["auto_status"] == "distorted", got
    restored = ok(c.put(f"/api/sessions/{sc}/verdicts", json={**cell, "status": None}))
    assert restored["key_points"][0]["cells"][1]["status"] == "distorted"
    answer = ok(c.post(f"/api/sessions/{sc}/ask", json={
        "user_id": guide, "key_point_id": cell["key_point_id"], "question": "Where did it change?"}))
    assert answer["answered_by"] == "offline rules" and "first change" in answer["reply"]
    report = ok(c.get(f"/api/sessions/{sc}/report", params={"user_id": guide}))
    assert report["data_log"] == [] and report["knowledge_dna"]["key_points"]
    code(c.get(f"/api/sessions/{sc}/report", params={"user_id": out}), 403)
    code(c.get(f"/api/sessions/{sc}/data-log", params={"user_id": out}), 403)
    print("verdicts, guide answer, report: ok")

    agent = {"X-Whisper-Client": "agent"}
    code(c.get(f"/api/sessions/{sc}", params={"user_id": guide}, headers=agent), 403)
    code(c.get(f"/api/sessions/{sc}/dna", params={"user_id": guide}, headers=agent), 403)
    assert ok(c.get(f"/api/users/{guide}", headers=agent))["gaps"] == []
    assert ok(c.get("/api/dashboard", params={"user_id": guide}, headers=agent))["sessions"] == 0
    assert ok(c.get(f"/api/users/{guide}"))["gaps"] is not None
    print("offline rooms hidden from agents: ok")

    s = ok(c.post("/api/sessions", json={"owner_id": guide, "topic": "Heat", "max_turns": 2}))["code"]
    ok(c.post(f"/api/sessions/{s}/reference", data={"user_id": guide, "text": "A heat pump moves existing heat."}))
    ok(c.put(f"/api/sessions/{s}/key-points", json={
        "user_id": guide, "key_points": ["A heat pump moves existing heat | wrong: creates heat"]}))
    assert ok(c.get(f"/api/sessions/{s}", params={"user_id": amy}))["key_points"] == []
    assert ok(c.get(f"/api/sessions/{s}"))["key_points"] == []
    code(c.post("/api/boss", json={"user_id": amy, "session_code": s}), 403)
    fr = ok(c.post(f"/api/sessions/{s}/turns", data={
        "user_id": amy, "turn_index": 0, "lang": "fr", "text": "Une pompe deplace la chaleur existante"}))
    assert fr["translation"] and "Needs review" in fr["transcription_concerns"] and "heat" in fr["translation"]
    assert ok(c.get(f"/api/sessions/{s}", params={"user_id": amy}))["key_points"] == []
    seen = ok(c.get(f"/api/sessions/{s}", params={"user_id": guide}))["key_points"][0]
    assert seen["wrong"] == ["creates heat"] and "|" not in seen["text"]
    ok(c.post(f"/api/sessions/{s}/turns", data={"turn_index": 1, "user_id": ben, "text": "A heat pump creates heat."}))
    d = ok(c.get(f"/api/sessions/{s}/dna", params={"user_id": amy}))
    assert d["key_points"][0]["cells"][1]["status"] == "distorted"
    repair = ok(c.post(f"/api/sessions/{s}/repairs", data={
        "user_id": amy, "kind": "reverse_whisper", "text": "A heat pump moves existing heat."}))
    assert repair["recovered"] == 1 and repair["final_recording_kept"] == 0
    print("wrong claims, multilingual, reverse whisper: ok")

    notes = ("A heat pump moves existing heat from outdoors to indoors. The compressor uses electricity to move that heat. "
             "Heat naturally flows from hot places to cold places. A heat pump can deliver more heat than the electricity used.")
    lec = ok(c.post("/api/lecture", json={"user_id": guide, "title": "Notes", "notes": notes, "students": 3}))
    assert lec["status"] == "repair" and len(lec["turns"]) == 3 and all(t["is_ai"] for t in lec["turns"])
    code(c.post("/api/lecture", json={"user_id": guide, "notes": "one short line of text here"}), 422)
    board = ok(c.get("/api/dashboard", params={"user_id": guide}))
    assert board["sessions"] == 3 and board["points"] and board["hardest_turn"]
    assert ok(c.get("/api/dashboard", params={"user_id": out}))["sessions"] == 0
    print("lecture to chain, class dashboard: ok")

    today = ok(c.get("/api/daily"))
    answers = {"d1": "Current is conserved around a series circuit and resistors dissipate energy as heat.",
               "d2": "A heat pump moves existing heat. The heat delivered can exceed the electrical work put in. "
                     "The coefficient of performance can be above one.",
               "d3": "In a vacuum all objects fall with the same acceleration. Air resistance causes the difference "
                     "seen in air."}
    first_go = ok(c.post("/api/daily/answer", json={"user_id": ben, "text": answers[today["id"]]}))
    assert first_go["correct"] and first_go["xp_awarded"][0]["points"] == 20, first_go
    assert ok(c.post("/api/daily/answer", json={"user_id": ben, "text": answers[today["id"]]}))["xp_awarded"] == []
    assert {"id": "daily", "label": "Daily challenge"} in ok(c.get(f"/api/users/{ben}"))["badges"]
    wrong_go = ok(c.post("/api/daily/answer", json={"user_id": out, "text": "Nothing to add."}))
    assert not wrong_go["correct"]
    labels = [r["point"] for r in wrong_go["rows"]]
    assert all(label.startswith("Idea ") for label in labels) and len(set(labels)) == len(labels), labels
    assert all("haven't covered" not in label for label in labels)
    nogap = c.post("/api/challenges/detective", json={"user_id": guide})
    assert nogap.status_code == 400 and "guide" in nogap.json()["detail"] and "turn" in nogap.json()["detail"], nogap.text
    print("daily challenge, badges: ok")
    weird = ok(c.post("/api/users", json={"name": "<b>Eve</b>\u202e\u200b"}))
    assert weird["name"] == "bEve/b", weird
    code(c.post("/api/users", json={"name": "\u202e\u200b<>"}), 422)

    boss = ok(c.post("/api/boss", json={"user_id": amy}))
    code(c.post(f"/api/boss/{boss['id']}/answer", json={"user_id": ben, "text": "hello"}), 403)
    ok(c.post(f"/api/boss/{boss['id']}/join", json={"user_id": ben}))
    hit = ok(c.post(f"/api/boss/{boss['id']}/answer", json={"user_id": amy, "text":
        "The coefficient of performance is the heat delivered divided by the work input."}))
    assert 0 < hit["hp"] < 100, hit
    win = ok(c.post(f"/api/boss/{boss['id']}/answer", json={"user_id": ben, "text":
        "A heat pump moves heat instead of converting work directly into heat. The heat delivered equals the work "
        "input plus the heat taken from the cold source."}))
    assert win["won"] and {a["kind"] for a in win["xp_awarded"]} >= {"group_challenge"}, win
    wraith = ok(c.post("/api/boss", json={"user_id": amy, "session_code": s}))
    assert wraith["boss"] == "The Drift Wraith" and "existing" not in wraith["question"]
    quiet = ok(c.post("/api/boss", json={"user_id": amy, "offline": True}))
    code(c.get(f"/api/boss/{quiet['id']}", headers={"X-Whisper-Client": "agent"}), 403)
    print("boss battles: ok")

    def duel(a_text, b_text):
        d = ok(c.post("/api/duels", json={"user_id": amy, "topic": "Pumps",
                                          "key_points": ["A heat pump moves existing heat", "It uses electricity"]}))["id"]
        w = ok(c.post(f"/api/duels/{d}/submit", json={"user_id": amy, "text": a_text}))
        assert not w["done"] and w["you"]["rows"] == []
        assert "you" not in ok(c.get(f"/api/duels/{d}", params={"user_id": out}))
        done = ok(c.post(f"/api/duels/{d}/submit", json={"user_id": ben, "text": b_text}))
        code(c.post(f"/api/duels/{d}/submit", json={"user_id": out, "text": "x"}), 409)
        return ok(c.get(f"/api/duels/{d}", params={"user_id": amy})), done
    v, _ = duel("It uses electricity.", "A heat pump moves existing heat. It uses electricity.")
    assert v["feedback"]["ask_your_opponent_about"] == ["A heat pump moves existing heat"], v
    v, _ = duel("A heat pump moves existing heat. It uses electricity.", "It uses electricity.")
    assert v["you"]["improved"], v
    print("duels: ok")

    iv = ok(c.post("/api/interviews", json={"user_id": out, "mode": "technical"}))
    assert iv["turns"][0]["question"].startswith("Explain how a heat pump")
    fb = ok(c.post(f"/api/interviews/{iv['id']}/answer", data={"user_id": out, "text": "um like it moves heat"}))
    assert fb["feedback"]["clarity"] < 5 and any("filler" in x for x in fb["feedback"]["improvements"])
    assert fb["next_question"] != iv["turns"][0]["question"]
    print("interview rules: ok")

    def scan(name, body, who=guide):
        return ok(c.post("/api/scan", data={"user_id": who}, files={"file": (name, body)}))
    clean_text = ("Tides are caused mainly by the gravity of the moon pulling on the oceans of the earth. " * 2 +
                  "The sun adds a smaller pull, so spring tides happen when both line up and neap tides when they "
                  "sit at right angles to each other.")
    clean = scan("notes.txt", clean_text.encode())
    assert not clean["flagged"] and clean["text"].startswith("Tides")
    marked = scan("book.txt", b"Copyright 2024 Example Press. All rights reserved. Chapter one.")
    assert marked["flagged"] and "text" not in marked
    again = scan("copy.txt", clean_text.encode())
    assert not again["flagged"] and again["notices"][0]["type"] == "near_duplicate", again
    assert not scan("copy.txt", clean_text.encode(), amy)["flagged"], "libraries are per user"
    assert c.get("/api/media/../scan_libraries/%s.json" % guide).status_code == 404
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w") as z:
        z.writestr("word/document.xml", '<!DOCTYPE x [<!ENTITY a "b">]><document>&a;</document>')
    code(c.post("/api/scan", data={"user_id": guide}, files={"file": ("bomb.docx", blob.getvalue())}), 400)
    print("upload scan: ok")

    health = ok(c.get("/api/health"))
    assert health["offline_only"] is False and health["paraphrase_check"] is False
    assert c.delete(f"/api/sessions/{sc}", params={"user_id": guide}).status_code == 200

print("OK")
