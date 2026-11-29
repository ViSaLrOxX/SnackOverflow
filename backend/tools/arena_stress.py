"""Stress test the Arena against a running backend.

    uvicorn app.main:app --port 8000            # in one terminal (use a throwaway DATABASE_URL)
    python tools/arena_stress.py --players 120  # in another

Every player plays every Arena game at once, deliberately double-submitting. The script then checks the rules that
must hold however the requests interleave, and exits non-zero if any request errors or any rule is broken.
It creates real users and XP, so don't point it at a database you care about."""
from __future__ import annotations

import argparse
import asyncio
import random
import re
import sys
import time
from collections import Counter

import httpx

XP_CAP = 5


class Run:
    def __init__(self, client: httpx.AsyncClient, in_flight: int):
        self.client = client
        self.slots = asyncio.Semaphore(in_flight)
        self.latency: list[float] = []
        self.routes: dict[str, list[float]] = {}
        self.statuses: Counter = Counter()
        self.problems: list[str] = []

    async def call(self, method: str, url: str, expect=(200,), **kwargs):
        async with self.slots:
            started = time.perf_counter()   # time the server, not this script's own queue
            try:
                reply = await self.client.request(method, url, **kwargs)
            except httpx.HTTPError as e:
                self.problems.append(f"{method} {url}: {type(e).__name__}")
                return 0, {}
            spent_on_it = time.perf_counter() - started
        self.latency.append(spent_on_it)
        route = method + " " + re.sub(r"/(?=[^/]*\d)[0-9a-f]{12}", "/{id}", url)
        self.routes.setdefault(route, []).append(self.latency[-1])
        self.statuses[reply.status_code] += 1
        if reply.status_code not in expect:
            self.problems.append(f"{method} {url} -> {reply.status_code}: {reply.text[:200]}")
        is_json = reply.headers.get("content-type", "").startswith("application/json")
        return reply.status_code, reply.json() if is_json else {}

    def check(self, condition: bool, rule: str):
        if not condition:
            self.problems.append(f"rule broken: {rule}")

    async def together(self, *calls):
        return await asyncio.gather(*calls)


async def detective(run: Run, user: str):
    for _ in range(7):
        status, case = await run.call("POST", "/api/challenges/detective", json={"user_id": user, "source": "bank"})
        if status != 200:
            return
        # The statement itself never wins; a double click is marked once.
        url = f"/api/challenges/{case['id']}/answer"
        body = {"user_id": user, "answer": case["statement"], "confidence": random.randint(0, 100)}
        replies = await run.together(*[run.call("POST", url, expect=(200, 409), json=body) for _ in range(3)])
        run.check(sorted(s for s, _ in replies) == [200, 409, 409], "a case is marked exactly once")
        run.check(not any(r.get("solved") for _, r in replies), "echoing the statement never solves a case")


async def daily(run: Run, user: str, statement: str):
    body = {"user_id": user, "text": statement, "confidence": 50}
    replies = await run.together(*[run.call("POST", "/api/daily/answer", json=body) for _ in range(3)])
    run.check(not any(r.get("correct") for _, r in replies), "echoing the daily statement is never correct")


async def boss(run: Run, players: list[str], key: str, ideas: list[str], win: bool):
    status, made = await run.call("POST", "/api/boss", json={"user_id": players[0], "boss": key})
    if status != 200:
        return
    url = f"/api/boss/{made['id']}"
    joins = await run.together(*[run.call("POST", f"{url}/join", expect=(200, 409), json={"user_id": u})
                                 for u in players[1:]])
    run.check(sum(s == 200 for s, _ in joins) == min(len(players) - 1, 5), "a battle holds six players")
    # Whoever's join arrived first got the five free places.
    inside = [players[0], *(u for u, (s, _) in zip(players[1:], joins) if s == 200)]
    texts = [ideas[i % len(ideas)] if win else f"complete nonsense number {i}" for i in range(18)]
    await run.together(*[run.call("POST", f"{url}/answer", expect=(200, 409),
                                  json={"user_id": inside[i % len(inside)], "text": t}) for i, t in enumerate(texts)],
                       *[run.call("GET", url, params={"user_id": u}) for u in inside])
    _, end = await run.call("GET", url, params={"user_id": players[0]})
    if win:
        run.check(end.get("status") == "won" and end.get("hp") == 0, f"{key}: every idea explained wins")
    else:
        run.check(end.get("status") == "lost" and end.get("hearts") == 0 and len(end.get("turns", [])) == 5,
                  f"{key}: five misses lose, no more are counted")


async def duel(run: Run, a: str, b: str, preset: str, text: str):
    status, made = await run.call("POST", "/api/duels", json={"user_id": a, "preset": preset})
    if status != 200:
        return
    url = f"/api/duels/{made['id']}/submit"
    replies = await run.together(*[run.call("POST", url, expect=(200, 409), json={"user_id": u, "text": text,
                                            "confidence": 70}) for u in (a, b, a, b)])
    run.check(sum(s == 200 for s, _ in replies) == 2, "each side of a duel submits once")
    _, seen = await run.call("GET", f"/api/duels/{made['id']}", params={"user_id": a})
    run.check(seen.get("done") is True, "a duel with two answers is finished")


async def main(base: str, count: int, in_flight: int) -> int:
    from_content = None
    try:
        sys.path.insert(0, ".")
        from app.wc import content as from_content
    except ImportError:
        print("Run this from the backend folder.")
        return 2
    lines = lambda text: [line.split("|")[0].strip() for line in text.split("\n")]
    # Drop idle connections before the server does (uvicorn closes them after 5 seconds).
    limits = httpx.Limits(max_connections=in_flight, max_keepalive_connections=in_flight, keepalive_expiry=2)
    async with httpx.AsyncClient(base_url=base, timeout=60, limits=limits) as client:
        run = Run(client, in_flight)
        started = time.perf_counter()
        made = await run.together(*[run.call("POST", "/api/users", json={"name": f"Stress {i}"}) for i in range(count)])
        users = [u["id"] for s, u in made if s == 200]
        if len(users) < 12:
            print("Could not create players:", run.problems[:3])
            return 1
        await run.together(*[run.call("PATCH", f"/api/users/{u}", json={"leaderboard_opt_in": True}) for u in users])
        _, today = await run.call("GET", "/api/daily")
        topic = from_content.DUEL_TOPICS[0]
        work = [detective(run, u) for u in users] + [daily(run, u, today["statement"]) for u in users]
        keys = list(from_content.BOSSES)
        for n, start in enumerate(range(0, len(users) - 7, 8)):
            key = keys[n % len(keys)]
            work.append(boss(run, users[start:start + 8], key, lines(from_content.BOSSES[key]["points"]), n % 2 == 0))
        work += [duel(run, users[i], users[i + 1], topic["id"], ". ".join(topic["points"]))
                 for i in range(0, len(users) - 1, 2)]
        work += [run.call("GET", "/api/arena/summary", params={"user_id": u}) for u in users]
        work += [run.call("GET", "/api/leaderboard") for _ in range(len(users) // 4)]
        await run.together(*work)

        for user in users:
            _, info = await run.call("GET", f"/api/users/{user}")
            _, hub = await run.call("GET", "/api/arena/summary", params={"user_id": user})
            run.check(info.get("xp") == hub.get("xp"), "profile and Arena agree on XP")
            recent = Counter(e["kind"] for e in info.get("recent_xp", []))
            run.check(all(n <= XP_CAP for n in recent.values()), f"daily XP caps hold ({dict(recent)})")
        took = time.perf_counter() - started

    times = sorted(run.latency) or [0]
    pick = lambda q: times[min(len(times) - 1, int(q * len(times)))] * 1000
    print(f"{in_flight} requests in flight at most")
    print(f"{len(users)} players, {len(times)} requests in {took:.1f}s ({len(times) / took:.0f}/s)")
    print(f"latency ms: median {pick(.5):.0f}, p95 {pick(.95):.0f}, p99 {pick(.99):.0f}, max {times[-1] * 1000:.0f}")
    for route, spent in sorted(run.routes.items(), key=lambda r: -sum(r[1]))[:8]:
        spent.sort()
        print(f"  {route}: {len(spent)} calls, median {spent[len(spent) // 2] * 1000:.0f} ms, "
              f"slowest {spent[-1] * 1000:.0f} ms")
    print("status codes:", dict(sorted(run.statuses.items())), "(409s are the deliberate double submissions)")
    if run.problems:
        print(f"FAILED: {len(run.problems)} problems")
        for problem, n in Counter(run.problems).most_common(15):
            print(f"  {n}x {problem}")
        return 1
    print("PASSED: no errors, every rule held")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--players", type=int, default=80)
    parser.add_argument("--in-flight", type=int, default=50, help="requests sent at the same time")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.url, args.players, args.in_flight)))
