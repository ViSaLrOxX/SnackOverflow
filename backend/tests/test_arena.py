"""The Arena: every built-in game can be won, can't be gamed, and pays XP once."""
import asyncio

import httpx
import pytest
from sqlalchemy import func, select

from app import check, datalog
from app.ai import schemas
from app.db import (ChainSession, ConfidenceRecord, CourseMember, GameDoc, Practice, Turn, XPEvent, new_id)
from app.main import app
from app.routers import arena, games, sessions
from app.services import detective, guided, knowledge_dna, xp
from app.wc import interview_rules, textutil
from app.wc.content import BOSSES, CASES, DETECTIVE, DUEL_TOPICS

from .conftest import ok
from .test_games import AGAIN, HEAT, RIGHT, WRONG, ai, chain

AGENT = {"x-whisper-client": "agent"}


def all_of(points):
    lines = points.split("\n") if isinstance(points, str) else points
    return " ".join(p["text"] + "." for p in games._points(lines))


def kinds(db, uid):
    async def read(s):
        return sorted(await s.scalars(select(XPEvent.kind).where(XPEvent.user_id == uid)))
    return db(read)


def new_case(client, uid, **extra):
    return ok(client.post("/api/challenges/detective", json={"user_id": uid, **extra}))


def solve(client, uid, case, answer, **extra):
    return client.post(f"/api/challenges/{case['id']}/answer", json={"user_id": uid, "answer": answer, **extra})


@pytest.fixture
def at_once(run):
    """Send requests to the app at the same moment and return the replies in order."""
    def go(*requests):
        async def send():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
                return await asyncio.gather(*[c.request(method, url, **kwargs) for method, url, kwargs in requests])
        return run(send)
    return go


# ---------------------------------------------------------------- hub

def test_catalog_lists_games_without_answers(client):
    seen = ok(client.get("/api/arena/catalog"))
    assert [b["id"] for b in seen["bosses"]] == list(BOSSES)
    assert [t["id"] for t in seen["duel_topics"]] == [t["id"] for t in DUEL_TOPICS]
    assert seen["rules"]["boss_hearts"] == 5 and seen["rules"]["xp"]["detective_solved"] == 20
    assert seen["rules"]["daily_cap"]["daily_challenge"] == 1
    answers = [p["text"] for b in BOSSES.values() for p in games._points(b["points"].split("\n"))]
    assert not any(a in str(seen) for a in answers)


def test_summary_follows_a_players_progress(client, make_user):
    uid, other = make_user("Hub"), make_user("Mate")
    empty = ok(client.get("/api/arena/summary", params={"user_id": uid}))
    assert empty["xp"] == 0 and empty["level"] == 1 and empty["weekly_rank"] is None
    assert empty["games"] == [] and empty["open_case"] is None and not empty["daily"]["solved"]

    case = new_case(client, uid)
    assert ok(client.get("/api/arena/summary", params={"user_id": uid}))["open_case"]["id"] == case["id"]
    boss = ok(client.post("/api/boss", json={"user_id": uid, "boss": "ohm"}))
    ok(client.post("/api/boss", json={"user_id": other}))  # somebody else's battle stays out of my list
    theirs = ok(client.post("/api/duels", json={"user_id": other, "preset": "series"}))
    mine = ok(client.post("/api/duels", json={"user_id": uid, "preset": "heat-pump"}))
    games_now = lambda: {g["id"]: g["status"] for g in
                         ok(client.get("/api/arena/summary", params={"user_id": uid}))["games"]}
    assert games_now() == {boss["id"]: "active", mine["id"]: "your turn"}
    ok(client.post(f"/api/duels/{theirs['id']}/submit", json={"user_id": uid, "text": "Not sure"}))
    assert games_now()[theirs["id"]] == "waiting"
    ok(client.post(f"/api/duels/{theirs['id']}/submit", json={"user_id": other, "text": "Not sure"}))
    assert games_now()[theirs["id"]] == "done"

    answer = next(c for c in CASES if c["id"] == "c1")["fact"]
    assert ok(solve(client, uid, case, answer))["solved"]
    day = games.todays_case()[0]
    ok(client.post("/api/daily/answer", json={"user_id": uid, "text": all_of(day["points"])}))
    ok(client.patch(f"/api/users/{uid}", json={"leaderboard_opt_in": True}))
    now = ok(client.get("/api/arena/summary", params={"user_id": uid}))
    assert now["xp"] == 40 and now["cases_solved"] == 1 and now["daily"]["solved"] and now["open_case"] is None
    assert now["weekly_rank"] >= 1 and now["weekly_ranked"] >= now["weekly_rank"]
    assert {b["id"] for b in now["badges"]} == {"detective", "daily"} and now["streak_days"] == 1


def test_summary_keeps_offline_games_from_agents_and_lists_only_recent_ones(client, make_user):
    uid = make_user("Quiet")
    ok(client.post("/api/boss", json={"user_id": uid, "offline": True}))
    case = new_case(client, uid)
    view = lambda **kw: ok(client.get("/api/arena/summary", params={"user_id": uid}, **kw))
    assert len(view()["games"]) == 1 and view(headers=AGENT)["games"] == []
    assert view(headers=AGENT)["open_case"]["id"] == case["id"]
    for _ in range(arena.RECENT_GAMES + 2):
        ok(client.post("/api/boss", json={"user_id": uid}))
    assert len(view()["games"]) == arena.RECENT_GAMES


def test_levels():
    assert xp.level(0) == {"level": 1, "into_level": 0, "level_size": 200}
    assert xp.level(450) == {"level": 3, "into_level": 50, "level_size": 200}


# ---------------------------------------------------------------- detective

@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_every_built_in_case_can_be_solved_and_cannot_be_echoed(client, make_user, case):
    uid = make_user(case["id"])
    made = new_case(client, uid, topic=case["topic"])
    assert made["statement"] == case["statement"] and made["source"] == "bank" and made["xp_available"]
    for useless in (case["statement"], "That is wrong.", "I really have no idea about this one"):
        verdict = ok(solve(client, uid, new_case(client, uid, topic=case["topic"]), useless))
        assert not verdict["solved"] and verdict["xp_awarded"] == [], useless
    won = ok(solve(client, uid, new_case(client, uid, topic=case["topic"]),
                   f"That statement is wrong. {case['fact']}.", confidence=80))
    assert won["found_error"] and won["explained_correctly"] and won["solved"]
    assert won["correct_fact"] == case["fact"] and won["calibration"]["accuracy"] == 100
    assert won["xp_awarded"] == [{"kind": "detective_solved", "points": 20}]
    again = new_case(client, uid, topic=case["topic"])
    assert not again["xp_available"]
    assert ok(solve(client, uid, again, case["fact"]))["xp_awarded"] == []


def test_the_offline_judge_reads_negation_and_opposites():
    fact, planted = "A resistor does not consume current", "A resistor consumes current"
    assert detective.offline_marks(fact, planted, "No, current is not consumed; it is the same on both sides")[0]
    for c in CASES:
        assert detective.offline_marks(c["fact"], c["statement"], c["statement"]) == (False, False)
        assert detective.offline_marks(c["fact"], c["statement"], c["fact"]) == (True, True)
    assert detective.offline_marks("Heat pumps move heat", "Heat pumps create heat",
                                   "Heat pumps create heat, that is how they work") == (False, False)


def test_cases_cycle_through_unsolved_ideas_first(client, make_user):
    uid = make_user("Cycle")
    seen = []
    for _ in CASES:
        made = new_case(client, uid, source="bank")
        seen.append(made["statement"])
        ok(solve(client, uid, made, "No idea at all"))
    assert sorted(seen) == sorted(c["statement"] for c in CASES)
    assert new_case(client, uid)["statement"] == seen[0]


def test_a_case_can_be_resumed_or_skipped(client, make_user):
    uid, other = make_user("Resume"), make_user("Peek")
    url = "/api/challenges/detective/open"
    assert ok(client.get(url, params={"user_id": uid})) == {"case": None}
    case = new_case(client, uid)
    assert ok(client.get(url, params={"user_id": uid}))["case"] == case
    skip = f"/api/challenges/{case['id']}/skip"
    assert client.post(skip, json={"user_id": other}).status_code == 404
    shown = ok(client.post(skip, json={"user_id": uid}))
    assert shown["correct_fact"] and shown["error_explanation"]
    assert client.post(skip, json={"user_id": uid}).status_code == 409
    assert solve(client, uid, case, "too late now").status_code == 409
    assert ok(client.get(url, params={"user_id": uid})) == {"case": None}


def test_your_own_case_pays_no_xp(client, make_user, db):
    uid = make_user("Own")
    made = new_case(client, uid, topic="Light", fact="Plants absorb light")
    assert made["source"] == "own" and not made["xp_available"] and made["statement"] != "Plants absorb light"
    won = ok(solve(client, uid, made, "Wrong: plants absorb light"))
    assert won["solved"] and won["xp_awarded"] == [] and kinds(db, uid) == []
    assert new_case(client, uid, fact="Plants absorb light")["topic"] == "General"


def test_topics_without_a_built_in_case_need_the_idea(client, make_user):
    uid = make_user("Topic")
    refused = client.post("/api/challenges/detective", json={"user_id": uid, "topic": "Knitting"})
    assert refused.status_code == 422 and "built-in topic" in refused.json()["detail"]
    upper = new_case(client, uid, topic=CASES[2]["topic"].upper())
    assert upper["statement"] == CASES[2]["statement"]
    blank = client.post("/api/challenges/detective", json={"user_id": uid, "source": "gaps"})
    assert blank.status_code == 400 and "no gaps" in blank.json()["detail"]


def test_cases_come_from_your_gaps_until_they_are_solved(client, make_user):
    owner, uid = make_user("Lee", "educator"), make_user("Gappy")
    code = chain(client, owner)
    ok(client.post(f"/api/sessions/{code}/turns", data={"user_id": uid, "text": WRONG}))
    ok(client.post(f"/api/sessions/{code}/finish", json={"user_id": owner}))
    first = new_case(client, uid)
    assert first["source"] == "gaps" and first["xp_available"]
    verdict = ok(solve(client, uid, first, "Wrong. A heat pump moves heat. It uses electricity."))
    assert verdict["solved"], (first, verdict)
    second = new_case(client, uid, source="gaps")
    assert second["source"] == "gaps" and second["statement"] != first["statement"]
    assert new_case(client, uid, source="bank")["source"] == "bank"


def test_an_ai_judge_and_writer_are_used_when_there_is_one(client, make_user, monkeypatch):
    ai(monkeypatch, detective, replies={
        schemas.DetectiveCase: {"planted_statement": "Planted", "error_explanation": "Because."},
        schemas.DetectiveVerdict: {"found_error": True, "explained_correctly": False, "feedback": "Half way"}})
    uid = make_user("Ai")
    made = new_case(client, uid, fact="Anything true")
    assert made["statement"] == "Planted"
    verdict = ok(solve(client, uid, made, "An answer", confidence=90))
    assert not verdict["solved"] and verdict["found_error"] and verdict["calibration"]["revise"]
    assert "marked_by" not in verdict and verdict["feedback"] == "Half way"


def test_offline_cases_stay_away_from_agents(client, make_user):
    owner, uid = make_user("Lee", "educator"), make_user("Hidden")
    code = chain(client, owner, offline=True)
    ok(client.post(f"/api/sessions/{code}/turns", data={"user_id": uid, "text": WRONG}))
    ok(client.post(f"/api/sessions/{code}/finish", json={"user_id": owner}))
    case = new_case(client, uid)
    assert ok(client.get("/api/challenges/detective/open", params={"user_id": uid}, headers=AGENT))["case"] is None
    assert client.post(f"/api/challenges/{case['id']}/skip", json={"user_id": uid}, headers=AGENT).status_code == 403
    assert ok(client.get("/api/challenges/detective/open", params={"user_id": uid}))["case"]["id"] == case["id"]


def test_the_case_cap_holds_when_many_are_solved_at_once(client, make_user, at_once, db):
    uid = make_user("Rush")
    cases = [new_case(client, uid, topic=c["topic"]) for c in CASES]
    replies = at_once(*[("POST", f"/api/challenges/{case['id']}/answer",
                         {"json": {"user_id": uid, "answer": c["fact"]}}) for case, c in zip(cases, CASES)])
    assert [r.status_code for r in replies] == [200] * len(CASES)
    assert all(r.json()["solved"] for r in replies)
    assert kinds(db, uid) == ["detective_solved"] * xp.DEFAULT_CAP < ["detective_solved"] * len(CASES)


# ---------------------------------------------------------------- daily

@pytest.mark.parametrize("case", DETECTIVE, ids=lambda c: c["id"])
def test_every_daily_statement_can_be_corrected(client, make_user, monkeypatch, case):
    monkeypatch.setattr(games, "todays_case", lambda: (case, "2030-01-01"))
    uid = make_user(case["id"])
    shown = ok(client.get("/api/daily", params={"user_id": uid}))
    assert shown["statement"] == case["statement"] and not shown["solved"] and "points" not in shown
    answer = lambda text: ok(client.post("/api/daily/answer", json={"user_id": uid, "text": text,
                                                                     "day": "2030-01-01"}))
    echoed = answer(case["statement"])
    assert not echoed["correct"] and not echoed["solved"] and echoed["xp_awarded"] == []
    right = answer(all_of(case["points"]))
    assert right["correct"] and right["solved"] and [a["kind"] for a in right["xp_awarded"]] == ["daily_challenge"]
    assert answer("Changed my mind")["solved"]
    assert ok(client.get("/api/daily", params={"user_id": uid}))["solved"]


def test_yesterdays_statement_is_refused(client, make_user):
    body = {"user_id": make_user("Late"), "text": "words", "day": "2001-01-01"}
    refused = client.post("/api/daily/answer", json=body)
    assert refused.status_code == 409 and "new daily challenge" in refused.json()["detail"]
    assert client.post("/api/daily/answer", json={**body, "day": None, "text": "   "}).status_code == 422


# ---------------------------------------------------------------- boss

def attack(client, boss, uid, text, **extra):
    return client.post(f"/api/boss/{boss['id']}/answer", json={"user_id": uid, "text": text, **extra})


@pytest.mark.parametrize("key", list(BOSSES))
def test_every_boss_can_be_beaten_one_idea_at_a_time(client, make_user, key):
    uid = make_user(key)
    boss = ok(client.post("/api/boss", json={"user_id": uid, "boss": key}))
    assert boss["boss"] == BOSSES[key]["name"] and boss["status"] == "active" and boss["hearts"] == 5
    points = games._points(BOSSES[key]["points"].split("\n"))
    for hits, point in enumerate(points, 1):
        boss = ok(attack(client, boss, uid, point["text"] + "."))
        assert boss["remaining"] == len(points) - hits, "one idea clears exactly one idea"
    assert boss["won"] and boss["status"] == "won" and boss["hp"] == 0 and boss["hearts"] == 5
    assert boss["contributors"] == [key] and boss["earned"] == [{"kind": "boss_defeated", "points": 60}]


def test_an_unknown_boss_is_refused(client, make_user):
    refused = client.post("/api/boss", json={"user_id": make_user("X"), "boss": "nobody"})
    assert refused.status_code == 422 and "entropy" in refused.json()["detail"]


def test_misses_cost_hearts_until_the_boss_wins(client, make_user, db):
    uid, late = make_user("Loser"), make_user("Latecomer")
    boss = ok(client.post("/api/boss", json={"user_id": uid}))
    assert boss["revealed"] == []
    assert attack(client, boss, uid, "!!! ???").status_code == 422
    first = ok(attack(client, boss, uid, "Bananas are yellow"))
    assert first["hearts"] == 4 and first["turns"][0]["damage"] == 0 and first["turns"][0]["hint"]
    assert "player_id" not in first["turns"][0] and "said" not in first["turns"][0]
    repeat = attack(client, boss, uid, "  bananas ARE yellow!  ")
    assert repeat.status_code == 409 and "already been tried" in repeat.json()["detail"]
    for word in ("apples", "pears", "plums", "figs"):
        last = ok(attack(client, boss, uid, f"I like {word}", confidence=10))
    assert last["status"] == "lost" and last["hearts"] == 0 and last["turns"][-1]["hint"] is None
    assert len(last["revealed"]) == last["ideas"] and last["xp_awarded"] == [] and kinds(db, uid) == []
    over = attack(client, boss, uid, "One more go")
    assert over.status_code == 409 and "boss won" in over.json()["detail"]
    assert client.post(f"/api/boss/{boss['id']}/join", json={"user_id": late}).status_code == 409
    assert ok(client.post(f"/api/boss/{boss['id']}/join", json={"user_id": uid}))["status"] == "lost"
    assert ok(client.get(f"/api/boss/{boss['id']}", params={"user_id": uid}))["revealed"]


def test_only_people_who_land_a_hit_share_the_win(client, make_user, db):
    hero, helper, lurker = make_user("Hero"), make_user("Helper"), make_user("Lurker")
    boss = ok(client.post("/api/boss", json={"user_id": hero, "boss": "ohm"}))
    for uid in (helper, lurker):
        ok(client.post(f"/api/boss/{boss['id']}/join", json={"user_id": uid}))
    points = games._points(BOSSES["ohm"]["points"].split("\n"))
    ok(attack(client, boss, lurker, "I have nothing to add"))
    ok(attack(client, boss, helper, points[0]["text"]))
    end = ok(attack(client, boss, hero, ". ".join(p["text"] for p in points[1:])))
    assert end["won"] and sorted(end["contributors"]) == ["Helper", "Hero"]
    assert end["earned"] == [{"kind": "group_challenge", "points": 100}]
    assert kinds(db, helper) == kinds(db, hero) == ["group_challenge"] and kinds(db, lurker) == []
    mine = ok(client.get(f"/api/boss/{boss['id']}", params={"user_id": helper}))
    assert mine["earned"] == [{"kind": "group_challenge", "points": 100}]
    assert ok(client.get(f"/api/boss/{boss['id']}"))["earned"] == []


def test_a_finished_chain_with_nothing_lost_has_no_wraith(client, make_user):
    owner = make_user("Lee", "educator")
    code = chain(client, owner)
    body = {"user_id": owner, "session_code": code}
    early = client.post("/api/boss", json=body)
    assert early.status_code == 409 and "Finish the chain" in early.json()["detail"]
    for name, words in (("One", RIGHT), ("Two", AGAIN)):
        ok(client.post(f"/api/sessions/{code}/turns", data={"user_id": make_user(name), "text": words}))
    none = client.post("/api/boss", json=body)
    assert none.status_code == 409 and "no lost or distorted" in none.json()["detail"]


def test_a_crowd_attacking_at_once_loses_exactly_five_hearts(client, make_user, at_once, db):
    players = [make_user(f"Mob{n}") for n in range(games.MAX_PLAYERS)]
    boss = ok(client.post("/api/boss", json={"user_id": players[0]}))
    url = f"/api/boss/{boss['id']}"
    joins = at_once(*[("POST", f"{url}/join", {"json": {"user_id": u}}) for u in players[1:]])
    assert [r.status_code for r in joins] == [200] * 5
    hits = at_once(*[("POST", f"{url}/answer", {"json": {"user_id": u, "text": f"nonsense number {n}"}})
                     for n, u in enumerate(players * 3)])
    assert sorted(r.status_code for r in hits) == [200] * 5 + [409] * 13
    end = ok(client.get(url))
    assert end["hearts"] == 0 and len(end["turns"]) == 5 and len(end["players"]) == 6


def test_a_winning_blow_struck_many_times_pays_once(client, make_user, at_once, db):
    uid = make_user("Spam")
    boss = ok(client.post("/api/boss", json={"user_id": uid}))
    text = all_of(BOSSES["entropy"]["points"])
    replies = at_once(*[("POST", f"/api/boss/{boss['id']}/answer", {"json": {"user_id": uid, "text": text}})] * 6)
    assert sorted(r.status_code for r in replies) == [200] + [409] * 5
    assert kinds(db, uid) == ["boss_defeated"]


# ---------------------------------------------------------------- duel

def duel(client, uid, **body):
    return client.post("/api/duels", json={"user_id": uid, **body})


def submit(client, d, uid, text, **extra):
    return client.post(f"/api/duels/{d['id']}/submit", json={"user_id": uid, "text": text, **extra})


@pytest.mark.parametrize("topic", DUEL_TOPICS, ids=lambda t: t["id"])
def test_every_duel_topic_can_be_aced(client, make_user, topic):
    a, b = make_user("A" + topic["id"]), make_user("B" + topic["id"])
    made = ok(duel(client, a, preset=topic["id"]))
    assert made["checklist_by"] is None and made["ideas"] == len(topic["points"]) and not made["full"]
    ok(submit(client, made, a, all_of(topic["points"]), confidence=100))
    end = ok(submit(client, made, b, "I honestly could not say", confidence=0))
    assert end["done"] and end["full"] and end["you"]["score"] == 0 and end["xp_awarded"] == []
    mine = ok(client.get(f"/api/duels/{made['id']}", params={"user_id": a}))
    assert mine["you"]["score"] == 1 and mine["you"]["calibration"]["accuracy"] == 100
    assert mine["earned"] == [{"kind": "duel_completed", "points": 20}]
    assert mine["feedback"]["together"]["covered"] == mine["ideas"] and mine["feedback"]["coach"] is None
    assert end["feedback"]["ask_your_opponent_about"] == [p["text"] for p in games._points(topic["points"])]


def test_duel_setup_is_validated(client, make_user):
    uid = make_user("Setup")
    for body in ({}, {"preset": "nope"}, {"topic": "T"}, {"key_points": ["a"]}, {"topic": "   ", "key_points": ["a"]},
                 {"topic": "T", "key_points": []}, {"topic": "T", "key_points": ["a"] * 6}):
        assert duel(client, uid, **body).status_code == 422, body
    mine = ok(duel(client, uid, topic="T", key_points=["Water boils"]))
    assert mine["checklist_by"] == "Setup"
    assert submit(client, mine, uid, "   ").status_code == 422


def test_improvement_needs_the_same_topic_and_checklist(client, make_user, db):
    a, b = make_user("Better"), make_user("Pal")

    def play(text, **body):
        made = ok(duel(client, a, **body))
        ok(submit(client, made, b, "Water boils"))
        return [x["kind"] for x in ok(submit(client, made, a, text))["xp_awarded"]]

    assert play("No clue whatsoever", topic="Water", key_points=["Water boils", "Ice melts"]) == []
    assert play("Water boils. Ice melts.", topic="Water", key_points=["Steam rises"]) == []
    assert play("Water boils. Ice melts.", topic="water", key_points=["Water boils", "Ice melts"]) == \
        ["duel_completed", "improvement"]


def test_both_sides_submitting_at_once_finish_the_duel_once(client, make_user, at_once, db):
    a, b, c = make_user("Left"), make_user("Right"), make_user("Third")
    made = ok(duel(client, a, preset="series"))
    text = all_of(next(t for t in DUEL_TOPICS if t["id"] == "series")["points"])
    replies = at_once(*[("POST", f"/api/duels/{made['id']}/submit", {"json": {"user_id": u, "text": text}})
                        for u in (a, b, c, a, b)])
    assert sorted(r.status_code for r in replies) == [200, 200, 409, 409, 409]
    totals = kinds(db, a) + kinds(db, b) + kinds(db, c)
    assert totals == ["duel_completed"] * 2


# ---------------------------------------------------------------- shared rules

def test_guard_ignores_nobody_and_releases_on_error(run):
    async def use():
        async with xp.guard(None, "u1", "u1"):
            pass
        with pytest.raises(RuntimeError):
            async with xp.guard("u1"):
                raise RuntimeError
        async with xp.guard("u1"):
            return True

    assert run(use)


def test_course_members_share_how_each_idea_went(client, make_user, db):
    uid = make_user("Member")

    async def join(s):
        s.add(CourseMember(course_id="course-1", user_id=uid))

    db(join)
    boss = ok(client.post("/api/boss", json={"user_id": uid}))
    ok(attack(client, boss, uid, "Entropy of an isolated system never decreases"))

    async def row(s):
        return await s.scalar(select(ConfidenceRecord).where(ConfidenceRecord.user_id == uid))

    saved = db(row)
    assert saved.course_id == "course-1" and saved.confidence == -1 and len(saved.statuses) == len(saved.points)


def test_lecturer_only_helper(run, make_user, db):
    from fastapi import HTTPException

    from app.routers.common import get_lecturer

    teacher, student = make_user("T", "educator"), make_user("S")
    assert db(lambda s: get_lecturer(s, teacher)).role == "educator"
    with pytest.raises(HTTPException) as refused:
        db(lambda s: get_lecturer(s, student))
    assert refused.value.status_code == 403


def test_question_bank_lookup_and_clarity_notes():
    from app.wc.content import BANK

    mode, entries = next(iter(BANK.items()))
    assert interview_rules.bank_entry(mode, entries[0]["q"]) == entries[0]
    assert interview_rules.bank_entry(mode, "not a question") is None
    long = " ".join(["because"] + ["detail"] * 50) + "."
    assert interview_rules.score("Why detail?", ["detail"], "f", long)["notes"] == []
    assert textutil.wording_overlap("", "words") == 0.0 and textutil.wording_overlap("words", None) == 0.0


def test_tutor_changes_approach_when_stuck_on_the_same_idea():
    points = [{"text": "Chlorophyll absorbs light", "wrong": []}]
    _, state = guided.guided_turn("Leaves", "q", points, {}, "Hmm maybe something")
    reply, _ = guided.guided_turn("Leaves", "q", points, state, "Possibly the green stuff")
    assert reply.startswith("Let's try another angle.")


def test_a_tutor_reply_needs_a_tutor_conversation(client, make_user, db):
    uid = make_user("Old")
    item = new_id()

    async def seed(s):
        s.add(Practice(id=item, user_id=uid, mode="check", topic="T", question="Q"))

    db(seed)
    refused = client.post(f"/api/practice/{item}/reply", json={"user_id": uid, "text": "hi"})
    assert refused.status_code == 409 and "not a tutor" in refused.json()["detail"]


# ---------------------------------------------------------------- chain edges the Arena leans on

def test_a_translated_turn_is_handed_on_in_english(client, make_user):
    owner = make_user("Lee", "educator")
    code = chain(client, owner, max_turns=3)
    ok(client.post(f"/api/sessions/{code}/turns", data={"user_id": make_user("Es"), "lang": "es",
                                                         "text": "Una bomba de calor mueve calor. Usa electricidad."}))
    heard = ok(client.get(f"/api/sessions/{code}/handoff", params={"user_id": make_user("En")}))
    assert heard["translated_from"] == "es" and heard["lang"] == "en" and heard["audio_url"] is None


def test_a_spoken_copy_is_refused_and_not_kept(client, make_user, setting, web, monkeypatch):
    owner, speaker = make_user("Lee", "educator"), make_user("Echo")
    code = chain(client, owner)
    heard = ok(client.get(f"/api/sessions/{code}/handoff", params={"user_id": speaker}))["transcript"]
    setting(elevenlabs_api_key="e")
    web.on("speech-to-text", body={"text": heard, "language_probability": 0.9})
    removed = []
    monkeypatch.setattr(sessions.storage, "delete_file", removed.append)
    refused = client.post(f"/api/sessions/{code}/turns", data={"user_id": speaker, "consent": "true"},
                          files={"audio": ("a.webm", b"sound")})
    assert refused.status_code == 422 and "own words" in refused.json()["detail"] and len(removed) == 1


def test_recordings_are_only_for_whoever_speaks_next(client, make_user, db):
    owner, speaker, late = make_user("Lee", "educator"), make_user("Ann"), make_user("Bo")
    code = chain(client, owner, max_turns=3, mode="individual")

    async def setup(s):
        room = await s.scalar(select(ChainSession).where(ChainSession.code == code))
        for turn in await s.scalars(select(Turn).where(Turn.session_id == room.id)):
            turn.audio_path = f"{room.id}/turn.webm"
        return room.id

    path = f"{db(setup)}/turn.webm"
    assert db(lambda s: sessions.may_hear(s, path, owner))
    # A solo room: nobody but the owner takes a turn, so nobody else may play what is waiting.
    assert not db(lambda s: sessions.may_hear(s, path, late))
    assert not db(lambda s: sessions.may_hear(s, path.replace("turn", "old"), speaker))


# ---------------------------------------------------------------- operator checks

def test_provider_checks(run, setting, monkeypatch, web):
    setting(offline_only=True)
    assert "OFFLINE_ONLY" in run(check.check, "gemini")[1]
    assert run(check.check, "storage")[0]
    setting(offline_only=False)
    for provider, hint in (("cohere", "COHERE"), ("elevenlabs", "ELEVENLABS"), ("gemini", "No key")):
        assert hint in run(check.check, provider)[1]
    setting(cohere_api_key="c", elevenlabs_api_key="e", gemini_api_key="g")
    web.on("/v2/embed", body={"embeddings": {"float": [[1.0]]}})
    assert run(check.check, "cohere")[0]
    web.on("/v2/embed", status=500, body={})
    assert not run(check.check, "cohere")[0]
    web.on("text-to-speech", content=b"mp3")
    assert run(check.check, "elevenlabs")[0]
    web.on("text-to-speech", status=500, content=b"")
    assert not run(check.check, "elevenlabs")[0]
    replies = ['{"reply": "ok"}', None]

    async def answer(*_):
        return replies.pop(0)

    monkeypatch.setitem(check.llm._CALLS, "gemini", answer)
    assert run(check.check, "gemini") == (True, "gemini answered.")
    assert not run(check.check, "gemini")[0]


def test_the_lecture_is_heard_when_no_turn_kept_every_idea(client, make_user, db):
    owner, speaker = make_user("Lee", "educator"), make_user("Ann")
    code = chain(client, owner, max_turns=3)

    async def clear(s):
        room = await s.scalar(select(ChainSession).where(ChainSession.code == code))
        for turn in await s.scalars(select(Turn).where(Turn.session_id == room.id)):
            await s.delete(turn)

    db(clear)
    heard = ok(client.get(f"/api/sessions/{code}/handoff", params={"user_id": speaker}))
    assert heard["from"] == "Lecturer" and heard["transcript"] == RIGHT and heard["turn_index"] == 0
    copy = client.post(f"/api/sessions/{code}/turns", data={"user_id": speaker, "text": RIGHT})
    assert copy.status_code == 422 and "own words" in copy.json()["detail"]


def test_reading_input_without_screening(run):
    from app.routers.common import read_input

    spoken = run(read_input, "scope", "  plain words ", None, False)
    assert spoken.text == "plain words" and spoken.mode == "text"


def test_marks_are_only_kept_when_they_match_the_ideas():
    from app.services import confidence

    assert confidence._results([{"text": "a"}], None, "a") is None
    assert confidence._results([{"text": "a"}], ["retained", "omitted"], "a") is None


def test_short_clear_sentences_lose_nothing():
    said = "Heat moves because pumps push it along. " * 3
    assert interview_rules.score("How does heat move?", ["heat"], "f", said)["clarity"] == 5


def test_sqlite_is_set_up_for_many_players(run):
    from app import db as database
    from sqlalchemy import text

    async def read():
        async with database.engine.connect() as conn:
            return (await conn.scalar(text("PRAGMA journal_mode")), await conn.scalar(text("PRAGMA busy_timeout")))

    assert run(read) == ("wal", 30000)


def test_deleting_a_room_waits_for_a_replay_being_made(client, make_user, run, db, monkeypatch):
    owner = make_user("Lee", "educator")
    code = chain(client, owner)
    ok(client.post(f"/api/sessions/{code}/turns", data={"user_id": make_user("Ann"), "text": WRONG}))
    room_id = ok(client.post(f"/api/sessions/{code}/finish", json={"user_id": owner}))["id"]
    real = sessions.narrate

    async def slow(*args):
        await asyncio.sleep(0.2)
        return await real(*args)

    monkeypatch.setattr(sessions, "narrate", slow)

    async def race():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            replay = asyncio.create_task(c.post(f"/api/sessions/{code}/replay", json={"user_id": owner}))
            await asyncio.sleep(0.05)
            gone = await c.delete(f"/api/sessions/{code}", params={"user_id": owner})
            return await replay, gone

    replay, gone = run(race)
    assert replay.status_code == 200 and gone.status_code == 200
    assert db(lambda s: s.get(GameDoc, sessions.replay_id(room_id))) is None
