
import pytest

from app.ai import schemas
from app.db import Challenge
from app.routers import extras, games
from app.services import detective, interview, knowledge_dna, participants, tutor
from app.wc import drift, interview_rules, judge, textutil, translate
from app.wc.content import BANK

from .conftest import ok

HEAT = ["A heat pump moves heat | wrong: creates heat", "It uses electricity"]
RIGHT = "A heat pump moves heat. It uses electricity."
WRONG = "A heat pump creates heat."


def ai(monkeypatch, *modules, replies=None):
    replies = replies or {}
    seen = []

    async def structured(task, system, prompt, schema):
        seen.append(schema)
        value = replies.get(schema)
        if value is None:
            return None, None
        return schema.model_validate(value), "fake"

    for module in modules:
        monkeypatch.setattr(module, "structured", structured)
    return seen


def chain(client, owner, **extra):
    code = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "Heat pumps", "max_turns": 2,
                                                 **extra}))["code"]
    ok(client.post(f"/api/sessions/{code}/reference", data={"user_id": owner, "text": RIGHT}))
    ok(client.put(f"/api/sessions/{code}/key-points", json={"user_id": owner, "key_points": HEAT}))
    return code


def test_daily_challenge(client, make_user):
    case, _ = games.todays_case()
    daily = ok(client.get("/api/daily"))
    assert daily["id"] == case["id"]
    uid = make_user("Daily")
    wrong = ok(client.post("/api/daily/answer", json={"user_id": uid, "text": "No idea", "confidence": 90}))
    assert not wrong["correct"] and wrong["calibration"]["revise"] and wrong["xp_awarded"] == []
    assert all(row["point"].startswith("Idea ") for row in wrong["rows"])
    right = " ".join(p["text"] + "." for p in games._points(case["points"].split("\n")))
    done = ok(client.post("/api/daily/answer", json={"user_id": uid, "text": right}))
    assert done["correct"] and done["xp_awarded"][0]["kind"] == "daily_challenge"
    assert games._hidden_label(1, "distorted").endswith("alters the meaning")
    assert games._hidden_label(2, "omitted") == "Idea 2: not covered yet"


def test_boss_fight_with_two_players(client, make_user, monkeypatch):
    ai(monkeypatch, games, replies={schemas.GuideReply: {"reply": "What about the rest?"}})
    a, b = make_user("Ana"), make_user("Bo")
    boss = ok(client.post("/api/boss", json={"user_id": a}))
    assert boss["boss"] == "Entropy Dragon" and boss["joined"] and not boss["coop"]
    url = f"/api/boss/{boss['id']}"
    assert not ok(client.get(url))["joined"]
    assert client.post(f"{url}/answer", json={"user_id": b, "text": "x"}).status_code == 403
    assert ok(client.post(f"{url}/join", json={"user_id": b}))["coop"]
    ok(client.post(f"{url}/join", json={"user_id": b}))
    first = ok(client.post(f"{url}/answer", json={"user_id": a, "text": "Coefficient of performance is the heat "
                                                  "delivered divided by the work input", "confidence": 50}))
    assert 0 < first["hp"] < 100 and first["turns"][0]["follow_up"] == "What about the rest?"
    for extra in range(4):
        ok(client.post(f"{url}/join", json={"user_id": make_user(f"P{extra}")}))
    assert client.post(f"{url}/join", json={"user_id": make_user("Late")}).status_code == 409
    everything = " ".join(p["text"] + "." for p in games._points(games.BOSS_ENTROPY["points"].split("\n")))
    last = ok(client.post(f"{url}/answer", json={"user_id": b, "text": everything}))
    assert last["won"] and last["hp"] == 0 and {x["kind"] for x in last["xp_awarded"]} == {"group_challenge"}
    assert client.post(f"{url}/answer", json={"user_id": b, "text": "x"}).status_code == 409
    assert client.post(f"{url}/join", json={"user_id": make_user("Later")}).status_code == 409
    assert client.get("/api/duels/" + boss["id"]).status_code == 404


def test_solo_boss_and_chain_boss(client, make_user):
    owner, student, outsider = make_user("Lee", "educator"), make_user("Stu"), make_user("Out")
    solo = ok(client.post("/api/boss", json={"user_id": student}))
    everything = " ".join(p["text"] + "." for p in games._points(games.BOSS_ENTROPY["points"].split("\n")))
    won = ok(client.post(f"/api/boss/{solo['id']}/answer", json={"user_id": student, "text": everything}))
    assert won["xp_awarded"][0]["kind"] == "boss_defeated"
    code = chain(client, owner)
    ok(client.post(f"/api/sessions/{code}/turns", data={"turn_index": 0, "user_id": student, "text": WRONG}))
    assert client.post("/api/boss", json={"user_id": student, "session_code": code}).status_code == 403
    ok(client.post(f"/api/sessions/{code}/turns", data={"turn_index": 1, "user_id": make_user("Two"), "text": WRONG}))
    assert client.post("/api/boss", json={"user_id": outsider, "session_code": code}).status_code == 403
    done = chain(client, owner)
    for index, name in enumerate(("One", "Two")):
        ok(client.post(f"/api/sessions/{done}/turns", data={"turn_index": index, "user_id": make_user(name), "text": RIGHT}))
    assert client.post("/api/boss", json={"user_id": owner, "session_code": done}).status_code == 409
    wraith = ok(client.post("/api/boss", json={"user_id": student, "session_code": code}))
    assert wraith["boss"] == "The Drift Wraith" and wraith["remaining"] == 2
    miss = ok(client.post(f"/api/boss/{wraith['id']}/answer", json={"user_id": student, "text": WRONG}))
    assert miss["turns"][0]["wrong"] >= 1 and miss["turns"][0]["hint"].startswith("Still standing")


def test_offline_games_are_hidden_from_agents(client, make_user):
    uid = make_user("Offline")
    duel = ok(client.post("/api/duels", json={"user_id": uid, "topic": "T", "key_points": ["a b"], "offline": True}))
    head = {"x-whisper-client": "agent"}
    assert client.get(f"/api/duels/{duel['id']}", headers=head).status_code == 403
    assert ok(client.get(f"/api/duels/{duel['id']}"))["topic"] == "T"


def test_duel(client, make_user, monkeypatch):
    ai(monkeypatch, games, replies={schemas.GuideReply: {"reply": "Nice work"}})
    a, b, c = make_user("Ana"), make_user("Bo"), make_user("Cy")
    body = {"user_id": a, "topic": " Heat pumps ", "key_points": HEAT}
    assert client.post("/api/duels", json={**body, "key_points": ["   "]}).status_code == 422
    results = []
    for first_text in (WRONG, RIGHT):
        duel = ok(client.post("/api/duels", json=body))
        url = f"/api/duels/{duel['id']}"
        assert "you" not in ok(client.get(url, params={"user_id": c}))
        mine = ok(client.post(f"{url}/submit", json={"user_id": a, "text": first_text, "confidence": 80}))
        assert mine["you"]["rows"] == [] and not mine["done"]
        assert client.post(f"{url}/submit", json={"user_id": a, "text": "x"}).status_code == 409
        results.append(ok(client.post(f"{url}/submit", json={"user_id": b, "text": RIGHT})))
        assert client.post(f"{url}/submit", json={"user_id": c, "text": "x"}).status_code == 409
        seen = ok(client.get(url, params={"user_id": a}))
        assert seen["feedback"]["coach"] == "Nice work" and seen["done"]
        if first_text == WRONG:
            assert seen["feedback"]["ask_your_opponent_about"] and seen["feedback"]["to_work_on"]
    assert ok(client.get(url, params={"user_id": a}))["you"]["improved"]
    assert any(x["kind"] == "improvement" for x in ok(client.get(f"/api/users/{a}"))["recent_xp"])


def test_improvement_award_goes_to_the_submitter(client, make_user):
    a, b = make_user("Ana"), make_user("Bo")
    body = {"user_id": a, "topic": "Stacks", "key_points": ["A stack is last in first out"]}
    for text in ("no", "A stack is last in first out"):
        duel = ok(client.post("/api/duels", json=body))
        ok(client.post(f"/api/duels/{duel['id']}/submit", json={"user_id": a, "text": "A stack is last in first out"}))
        reply = ok(client.post(f"/api/duels/{duel['id']}/submit", json={"user_id": b, "text": text}))
    assert reply["xp_awarded"] == [{"user_id": b, "kind": "improvement", "points": 40}]


def test_detective_cases(client, make_user, db):
    uid, other = make_user("Det"), make_user("Else")
    assert client.post("/api/challenges/detective", json={"user_id": uid}).status_code == 400
    made = ok(client.post("/api/challenges/detective", json={"user_id": uid, "fact": "Resistors dissipate energy"}))
    assert made["topic"] == "General"
    url = f"/api/challenges/{made['id']}/answer"
    assert client.post(url, json={"user_id": other, "answer": "x"}).status_code == 404
    case = db(lambda s: s.get(Challenge, made["id"]))
    swaps = ok(client.post(url, json={"user_id": uid, "answer": "That is wrong. Resistors dissipate energy",
                                      "confidence": 20}))
    assert swaps["found_error"] and swaps["correct_fact"] == case.source_fact
    assert client.post(url, json={"user_id": uid, "answer": "x"}).status_code == 409
    owner = make_user("Lee", "educator")
    code = chain(client, owner, offline=True)
    ok(client.post(f"/api/sessions/{code}/turns", data={"turn_index": 0, "user_id": uid, "text": WRONG}))
    assert client.post("/api/challenges/detective", json={"user_id": uid}).status_code == 400
    ok(client.post(f"/api/sessions/{code}/finish", json={"user_id": owner}))
    gap = ok(client.post("/api/challenges/detective", json={"user_id": uid}))
    assert gap["topic"] == "Heat pumps"
    head = {"x-whisper-client": "agent"}
    assert client.post(f"/api/challenges/{gap['id']}/answer", json={"user_id": uid, "answer": "x"},
                       headers=head).status_code == 403
    failed = ok(client.post(f"/api/challenges/{gap['id']}/answer", json={"user_id": uid, "answer": "hmm"}))
    assert not failed["explained_correctly"] and failed["xp_awarded"] == []


def test_detective_rules_and_ai(run, monkeypatch):
    fact = "Plants release oxygen"
    planted, explanation = run(detective.new_case, "Biology", fact)
    assert planted != fact and fact in explanation
    verdict = run(detective.judge, "Biology", "alpha beta gamma", "alpha beta delta", "hint", "delta is wrong")
    assert verdict["found_error"]
    ai(monkeypatch, detective, replies={
        schemas.DetectiveCase: {"planted_statement": "p", "error_explanation": "e"},
        schemas.DetectiveVerdict: {"found_error": True, "explained_correctly": True, "feedback": "f"}})
    assert run(detective.new_case, "Biology", fact) == ("p", "e")
    assert run(detective.judge, "t", fact, "p", "e", "a")["marked_by"] == "fake"


def test_ai_participants(run, monkeypatch):
    text = "A heat pump moves heat, and it uses electricity. It works in cold weather."
    for style in participants.STYLES:
        assert run(participants.ai_turn, "Heat", text, style)[0]
    assert "It works because it creates heat" in run(participants.ai_turn, "Heat", text, "wrong_assumption",
                                                     ["creates heat"])[0]
    assert participants._plant("it creates heat", ["creates heat"])[0] != "it creates heat. It works because"
    ai(monkeypatch, participants, replies={schemas.DoppelgangerTurn: {"text": "t", "planted_change": "c"}})
    assert run(participants.ai_turn, "Heat", text, "omit") == ("t", "c")


def test_lecture_drift_rules():
    with pytest.raises(ValueError):
        drift.pick_sentences("Too short. Too short.", 3)
    notes = ("The heat pump moves heat outside. The heat pump moves heat outside! It is what it is and so on. "
             "A compressor raises the pressure of the refrigerant vapour.")
    assert len(drift.pick_sentences(notes, 2)) == 2
    two = "Heat moves from cold to warm places. The compressor does the work."
    assert "Left out the last idea" in drift.drift(two, "omit")[1]
    assert drift.drift("Heat moves slowly, and then it stops.", "omit")[0] == "Heat moves slowly."
    assert "thermal energy" in drift.drift("Heat moves, air.", "jargon")[0]
    for pattern in drift.PATTERNS:
        assert drift.drift("", pattern)[0] is not None
    with pytest.raises(ValueError):
        drift.drift("x", "nope")


def test_offline_translation(run, monkeypatch):
    assert translate.translate_offline("Una bomba de calor mueve blorp", "es") == ("pump heat moves blorp", ["blorp"], 6)
    with pytest.raises(ValueError):
        translate.translate_offline("x", "it")
    text, why = run(knowledge_dna.translate, "bomba blorp", "es")
    assert text == "pump blorp" and "blorp" in why
    assert run(knowledge_dna.translate, "bomba", "es")[1].endswith("glossary.")
    ai(monkeypatch, knowledge_dna, replies={
        schemas.Translation: {"translation": "A pump", "uncertain": True, "reason": "slang"}})
    assert "slang" in run(knowledge_dna.translate, "bomba", "es")[1]


def test_text_rules():
    assert judge.parse_key_point("a | wrong: b, c") == ("a", ["b", "c"])
    assert not judge.wrong_present("anything", "the")
    assert judge.verified(None, "x") is None and judge.verified("The  Cat", "the cat sat")
    assert judge.cosine([0], [1]) == 0.0 and judge.cosine([1, 0], [1, 0]) == 1.0
    assert textutil.surface_map("moves moving") == {textutil.stem("moves"): "moves"}
    assert interview_rules.clarity("")["words"] == 0
    long = " ".join(["word"] * 40)
    assert interview_rules.score("q", ["a"], "f", long)["clarity"] < 5
    assert interview_rules.score("q", ["a"], "f", "um um uh like")["clarity"] < 4


def test_interview_flow(client, make_user):
    uid, other = make_user("Int"), make_user("Else")
    iv = ok(client.post("/api/interviews", json={"user_id": uid}))
    assert iv["topic"] == interview.NO_TOPIC and iv["turns"][0]["question"] == BANK["technical"][0]["q"]
    url = f"/api/interviews/{iv['id']}"
    assert client.post(f"{url}/answer", data={"user_id": other, "text": "x"}).status_code == 404
    reply = ok(client.post(f"{url}/answer", data={"user_id": uid, "confidence": 90, "text": "It moves heat from "
                           "cold air because the compressor does work, therefore electricity moves more heat."}))
    assert reply["feedback"]["strengths"] and reply["calibration"] is not None
    assert reply["next_question"] == BANK["technical"][0]["follow"]
    ok(client.post(f"{url}/answer", data={"user_id": uid, "text": "short"}))
    assert ok(client.patch(url, json={"user_id": uid, "pressure": True}))["pressure"]
    done = ok(client.post(f"{url}/end", json={"user_id": uid}))
    assert done["summary"]["questions_answered"] == 2 and done["xp_awarded"][0]["kind"] == "mock_interview"
    assert client.post(f"{url}/answer", data={"user_id": uid, "text": "x"}).status_code == 409
    assert ok(client.post(f"{url}/end", json={"user_id": uid}))["xp_awarded"] == []
    empty = ok(client.post("/api/interviews", json={"user_id": uid, "mode": "behavioural", "topic": "Teams"}))
    assert ok(client.post(f"/api/interviews/{empty['id']}/end", json={"user_id": uid}))["summary"]["average_score"] is None
    for mode_text in ("no", "It moves heat from cold air because the compressor does the work, therefore it helps. " * 2):
        again = ok(client.post("/api/interviews", json={"user_id": uid, "mode": "graduate"}))
        ok(client.post(f"/api/interviews/{again['id']}/answer", data={"user_id": uid, "text": mode_text}))
        end = ok(client.post(f"/api/interviews/{again['id']}/end", json={"user_id": uid}))
    assert "average_score" in end["summary"]


def test_interview_improvement(client, make_user, monkeypatch):
    uid = make_user("Better")
    for mark, expected in ((2, ["mock_interview"]), (5, ["mock_interview", "improvement"])):
        ai(monkeypatch, interview, replies={
            schemas.InterviewQuestion: {"question": "Why?", "focus": "f"},
            schemas.InterviewFeedback: {"clarity": mark, "relevance": mark, "reasoning": 9, "technical_accuracy": 0,
                                        "strengths": [], "improvements": [], "targeted_exercise": "e",
                                        "follow_up_question": "f"}})
        iv = ok(client.post("/api/interviews", json={"user_id": uid, "topic": "T", "pressure": True}))
        reply = ok(client.post(f"/api/interviews/{iv['id']}/answer", data={"user_id": uid, "text": "x"}))
        assert reply["feedback"]["reasoning"] == 5 and reply["feedback"]["technical_accuracy"] == 1
        end = ok(client.post(f"/api/interviews/{iv['id']}/end", json={"user_id": uid}))
        assert [x["kind"] for x in end["xp_awarded"]] == expected


def test_offline_gap_interview(client, make_user):
    owner, uid = make_user("Lee", "educator"), make_user("Gap")
    code = chain(client, owner, offline=True)
    ok(client.post(f"/api/sessions/{code}/turns", data={"turn_index": 0, "user_id": uid, "text": WRONG}))
    ok(client.post(f"/api/sessions/{code}/finish", json={"user_id": owner}))
    iv = ok(client.post("/api/interviews", json={"user_id": uid}))
    assert iv["target_gap"] and iv["turns"][0]["question"].startswith("Explain")
    ok(client.post(f"/api/interviews/{iv['id']}/answer", data={"user_id": uid, "text": "It moves heat"}))
    assert client.post(f"/api/interviews/{iv['id']}/end", json={"user_id": uid},
                       headers={"x-whisper-client": "agent"}).status_code == 403
    questions = [t["question"] for t in ok(client.patch(f"/api/interviews/{iv['id']}",
                                                         json={"user_id": uid, "pressure": False}))["turns"]]
    for _ in range(12):
        questions.append(ok(client.post(f"/api/interviews/{iv['id']}/answer",
                                        data={"user_id": uid, "text": "Because heat"}))["next_question"])
    assert len(set(questions[:6])) == 6


def test_question_bank_runs_out(run):
    class Turn:
        def __init__(self, question):
            self.question, self.answer, self.feedback = question, "a", None

    class Interview:
        mode, topic, target_gap, pressure = "technical", interview.NO_TOPIC, None, False
        turns = [Turn(q["q"]) for q in BANK["technical"]]

    assert run(interview.next_question, Interview()) not in [q["q"] for q in BANK["technical"]]


def test_tutor_pack(run, monkeypatch, setting, web):
    class Item:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    session = Item(topic="Heat", reference_text="Heat moves", offline=False,
                   key_points=[Item(id="k", text="Heat moves")])
    turn = Item(id="t", display_name="Sam", transcript="Heat is made",
                changes=[Item(key_point_id="k", status="distorted", note="changed")])
    pack = run(tutor.tutor_pack, session, turn)
    assert pack["notes"]["key_points"] == ["Heat moves"] and pack["videos"][0]["url"].startswith("https://www.youtube")
    turn.changes = []
    assert run(tutor.tutor_pack, session, turn)["agent_variables"]["correct_fact"] == "Heat moves"
    setting(youtube_api_key="y")
    web.on("youtube/v3/search", body={"items": [{"id": {"videoId": "v"}, "snippet": {"title": "T"}}]})
    assert run(tutor.search_youtube, "heat") == [
        {"title": "T", "channel": None, "url": "https://www.youtube.com/watch?v=v"}]
    web.on("youtube/v3/search", status=403, body={})
    assert len(run(tutor.search_youtube, "heat")) == 2
    ai(monkeypatch, tutor, replies={schemas.TutorNotes: {
        "headline": "h", "explanation": "e", "key_points": [], "check_question": "q", "youtube_query": "y"}})
    assert run(tutor.tutor_pack, session, turn)["notes"]["headline"] == "h"


def test_sample_lecture_and_dashboard(client, make_user):
    uid = make_user("Dash", "educator")
    empty = ok(client.get("/api/dashboard", params={"user_id": uid}))
    assert empty["sessions"] == 0 and empty["hardest_turn"] is None
    sample = ok(client.post("/api/sample", json={"user_id": uid}))
    assert sample["status"] == "repair"
    body = {"user_id": uid, "notes": "short notes that are not sentences", "title": "  "}
    assert client.post("/api/lecture", json=body).status_code == 422
    body["notes"] = ("A heat pump moves heat from outside. The compressor raises the refrigerant pressure. "
                     "The expansion valve lowers the pressure again.")
    made = ok(client.post("/api/lecture", json={**body, "course": " Physics ", "students": 5}))
    assert made["topic"] == "Lecture notes" and len(made["turns"]) == 5
    ok(client.post("/api/lecture", json={**body, "offline": True, "students": 5}))
    board = ok(client.get("/api/dashboard", params={"user_id": uid}))
    assert board["sessions"] == 3 and board["hardest_turn"] and board["points"][0]["rate"] > 0
    assert ok(client.get("/api/dashboard", params={"user_id": uid},
                         headers={"x-whisper-client": "agent"}))["sessions"] == 1
    assert ok(client.get("/api/leaderboard", params={"scope": "group"})) is not None
    assert isinstance(ok(client.get("/api/data-log", params={"user_id": uid})), list)


def test_leaderboard(client, make_user, db):
    from app.services import xp

    owner, a = make_user("Lee", "educator"), make_user("Top")
    ok(client.patch(f"/api/users/{a}", json={"leaderboard_opt_in": True}))
    code = chain(client, owner, visibility="public")
    session = ok(client.get(f"/api/sessions/{code}", params={"user_id": owner}))

    async def earn(s):
        await xp.award(s, a, "knowledge_repair", session_id=session["id"], ref_id="lb")

    db(earn)
    people = ok(client.get("/api/leaderboard"))
    assert any(r["user_id"] == a and r["xp"] >= 50 for r in people)
    def ranked():
        return [r for r in ok(client.get("/api/leaderboard", params={"scope": "group"}))
                          if r["session_code"] == code]
    assert ranked() == []
    b = make_user("Second")

    async def join(s):
        await xp.award(s, b, "knowledge_repair", session_id=session["id"], ref_id="lb")

    db(join)
    assert [r["members"] for r in ranked()] == [2]


def test_upload_scan_route(client, make_user, setting, monkeypatch):
    uid = make_user("Scan")
    def send(data, name="a.txt", **form):
        return client.post(
            "/api/scan", data={"user_id": uid, **form}, files={"file": (name, data)})
    assert send(b"").status_code == 400
    monkeypatch.setattr(extras.uploadscan, "MAX_UPLOAD", 4)
    assert send(b"12345").status_code == 413
    monkeypatch.undo()
    assert send(b"\x00\x01\x02\x03", "a.exe").status_code in (200, 400)
    assert send(b"%PDF-broken", "a.pdf").status_code == 400
    text = b"Photosynthesis lets plants turn light energy into chemical energy stored in sugars every day. " * 4
    first = ok(send(text))
    assert first["text"].startswith("Photosynthesis") and first["truncated"] is False
    long = ok(send(b"word " * 7000, "long.txt"))
    assert len(long["text"]) == extras.TEXT_LIMIT and long["truncated"]
    assert ok(send(text, "copy.txt"))
    setting(offline_only=True)
    assert "Offline only" in str(ok(send(text, "b.txt", web_consent="true")))
    setting(offline_only=False)

    def scan(name, data, library, allowed, log, reason):
        log("web", "search", 3)
        return {"flagged": True, "text": "withheld"}

    monkeypatch.setattr(extras.uploadscan, "scan", scan)
    assert ok(send(text, web_consent="true")) == {"flagged": True}
    log = ok(client.get("/api/data-log", params={"user_id": uid}))
    assert log[-1]["service"] == "web"
