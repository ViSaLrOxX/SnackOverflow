import os
import tempfile

tmp = tempfile.mkdtemp(prefix="whisper-smoke-")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tmp}/smoke.db"
os.environ["STORAGE_DIR"] = f"{tmp}/storage"
for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY", "YOUTUBE_API_KEY",
            "GROQ_API_KEY", "MISTRAL_API_KEY", "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN", "COHERE_API_KEY"):
    os.environ[key] = ""

from fastapi.testclient import TestClient

from app.main import app


def ok(r):
    assert r.status_code < 300, f"{r.request.method} {r.request.url} -> {r.status_code}: {r.text}"
    return r.json()


with TestClient(app) as c:
    print("health:", ok(c.get("/api/health")))
    def user(name, role="student"):
        return ok(c.post("/api/users", json={"name": name, "role": role}))["id"]
    lecturer = user("Dr Lee", "educator")
    s1, s2, s3, s4 = (user(n) for n in ("Amy", "Ben", "Cal", "Dee"))

    code = ok(c.post("/api/sessions", json={"owner_id": lecturer, "topic": "Heat pumps", "max_turns": 4,
                                            "visibility": "public"}))["code"]
    ref = ok(c.post(f"/api/sessions/{code}/reference", data={
        "user_id": lecturer,
        "text": "A heat pump transfers heat from a colder region to a warmer region using external work."}))
    print("suggested key points:", [k["text"] for k in ref["key_points"]], "by", ref["extracted_by"])
    ok(c.put(f"/api/sessions/{code}/key-points", json={"user_id": lecturer, "key_points": [
        "Transfers heat", "From a colder region to a warmer region", "Using external work"]}))

    chain = [(s1, "Uses energy to move heat from cold to warm."),
             (s2, "Uses energy to produce heat in a warmer place."),
             (s3, "Generates heat using electricity."),
             (s4, "Converts electricity directly into heat.")]
    for i, (uid, text) in enumerate(chain):
        h = ok(c.get(f"/api/sessions/{code}/handoff", params={"user_id": uid}))
        assert h["turn_index"] == i
        turn = ok(c.post(f"/api/sessions/{code}/turns", data={"turn_index": h["turn_index"], "user_id": uid, "text": text}))
        assert ("changes" in turn) == (i == len(chain) - 1), "comparisons stay hidden until the chain finishes"
        compared = ok(c.get(f"/api/sessions/{code}", params={"user_id": lecturer}))["turns"][i]["changes"]
        print(f"turn {i + 1} {turn['speaker']}:", [ch["status"] for ch in compared])
        if i == 0:
            r = c.post(f"/api/sessions/{code}/turns", data={"turn_index": 1, "user_id": uid, "text": "again"})
            assert r.status_code == 409, "same student twice in a row should be blocked"
            hidden = ok(c.get(f"/api/sessions/{code}", params={"user_id": s3}))["turns"][0]
            assert "transcript" not in hidden, "earlier turns must stay hidden while the chain runs"

    view = ok(c.get(f"/api/sessions/{code}", params={"user_id": s2}))
    assert view["status"] == "repair", view["status"]
    dna = ok(c.get(f"/api/sessions/{code}/dna", params={"user_id": s2}))
    for row in dna["key_points"]:
        fc = row["first_change"]
        print(f"DNA {row['text']!r}:", [cell["status"][:4] for cell in row["cells"]],
              "first change:", fc and f"turn {fc['turn_index'] + 1} ({fc['speaker']}, {fc['status']})")
    transfer = dna["key_points"][0]["first_change"]
    assert transfer["turn_index"] == 1 and transfer["status"] == "distorted", transfer
    replay = ok(c.post(f"/api/sessions/{code}/replay", json={"user_id": s2}))
    print("replay:", replay["items"][0]["text"])

    pack = ok(c.post(f"/api/sessions/{code}/turns/{transfer['turn_id']}/tutor", json={"user_id": s2}))
    print("tutor:", pack["notes"]["headline"], "| voice agent:", pack["voice_agent_available"])

    bad = ok(c.post(f"/api/sessions/{code}/repairs", data={"user_id": s1, "text": "It makes heat."}))
    assert not bad["success"]
    good = ok(c.post(f"/api/sessions/{code}/repairs", data={
        "user_id": s2, "text": "A heat pump moves heat from a colder region to a warmer one using external work."}))
    print("repair:", good["score"], good["success"], good["session_status"],
          sorted({(e["kind"], e["points"]) for e in good["xp_awarded"]}))
    assert good["success"] and good["session_status"] == "complete"

    profile = ok(c.get(f"/api/users/{s2}"))
    print("Ben:", profile["xp"], "XP, streak", profile["streak_days"], "| gaps:",
          [g["key_point"] for g in profile["gaps"]])
    case = ok(c.post("/api/challenges/detective", json={"user_id": s2}))
    print("detective:", case["statement"])
    verdict = ok(c.post(f"/api/challenges/{case['id']}/answer", json={
        "user_id": s2, "answer": "It says creates, but a heat pump transfers heat; it doesn't create it."}))
    print("verdict:", verdict["found_error"], verdict["explained_correctly"], verdict["xp_awarded"])

    iv = ok(c.post("/api/interviews", json={"user_id": s2, "mode": "technical"}))
    print("interview Q:", iv["turns"][0]["question"])
    fb = ok(c.post(f"/api/interviews/{iv['id']}/answer", data={
        "user_id": s2, "text": "A heat pump transfers heat from a colder region to a warmer region by using external work, "
                               "so it moves existing heat rather than generating it."}))
    print("feedback scores:", {k: fb["feedback"][k] for k in ("clarity", "relevance", "reasoning", "technical_accuracy")})
    done = ok(c.post(f"/api/interviews/{iv['id']}/end", json={"user_id": s2}))
    print("interview summary:", done["summary"]["average_score"], done["xp_awarded"])

    assert ok(c.get("/api/leaderboard")) == []
    ok(c.patch(f"/api/users/{s2}", json={"leaderboard_opt_in": True}))
    print("leaderboard:", ok(c.get("/api/leaderboard")), ok(c.get("/api/leaderboard", params={"scope": "group"})))

    solo = ok(c.post("/api/sessions", json={"owner_id": s1, "topic": "Respiration", "mode": "individual",
                                            "max_turns": 2}))["code"]
    ok(c.post(f"/api/sessions/{solo}/reference", data={"user_id": s1, "text": "Respiration releases energy stored in glucose."}))
    ok(c.put(f"/api/sessions/{solo}/key-points", json={"user_id": s1, "key_points": ["Releases energy stored in glucose"]}))
    ai = ok(c.post(f"/api/sessions/{solo}/ai-turns", json={"user_id": s1, "style": "wrong_assumption"}))
    print("AI participant:", ai["transcript"], "| planted:", ai["planted_change"], "|", ai["changes"][0]["status"])

    wav = {"audio": ("a.wav", b"RIFF0000WAVE", "audio/wav")}
    r = c.post(f"/api/sessions/{solo}/turns", data={"turn_index": 1, "user_id": s2, "text": "Me too"})
    assert r.status_code == 403, "only the owner takes turns in a solo room"
    assert c.post(f"/api/sessions/{solo}/turns", data={"turn_index": 1, "user_id": s1}, files=wav).status_code == 400
    r = c.post(f"/api/sessions/{solo}/turns", data={"turn_index": 1, "user_id": s1, "consent": "true"}, files=wav)
    assert r.status_code == 503, r.text
    assert ok(c.delete(f"/api/sessions/{solo}", params={"user_id": s1}))["deleted"] == solo
    assert c.get(f"/api/sessions/{solo}").status_code == 404

print("OK")
