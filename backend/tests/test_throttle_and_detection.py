import asyncio
import time
from collections import Counter

import httpx
import pytest
from fastapi import HTTPException

from app.main import app
from app.services import throttle
from app.services.throttle import Limiter, attempt
from app.wc import language, translate

LIMITERS = (throttle.join_by_user, throttle.join_by_ip, throttle.module_by_user, throttle.module_by_ip)


def test_limiter_expires_old_failures_and_prunes():
    limiter = Limiter(2, 0.05, "test")
    limiter.record("a")
    limiter.record("a")
    with pytest.raises(HTTPException) as caught:
        limiter.check("a")
    assert caught.value.status_code == 429 and caught.value.headers["Retry-After"]
    time.sleep(0.08)
    limiter.check("a")
    assert "a" not in limiter.hits
    limiter.record("b")
    time.sleep(0.08)
    limiter.record("b")
    assert len(limiter.hits["b"]) == 1
    big = Limiter(5, 0.01, "big")
    for n in range(10001):
        big.hits[str(n)].append(time.monotonic() - 1)
    big.record("trigger")
    assert len(big.hits) < 10002
    big.refund("trigger")
    big.refund("trigger")
    big.reset()
    assert not big.hits


def test_language_guess_edges():
    assert language.guess_language("12") == "en"
    assert language.guess_language("") == "en"
    assert language.guess_language("热") == "zh"
    assert language.guess_language("1 2") == "en"
    text, unknown, _ = translate.translate_offline("热 heat", "zh")
    assert "heat" in text


def test_mixed_language_text_stays_english():
    assert language.guess_language("The bomba de calor mueve el calor") == "en"
    assert language.guess_language("bomba de calor and the pump moves heat from la casa") == "en"


def test_romanized_hindi_urdu_and_bengali():
    assert language.guess_language("garmi thandi jagah se garam jagah jaati hai") == "hi"
    assert language.guess_language("kya yeh sab theek hai") == "hi"
    assert language.guess_language("tapmatra gorom jayga theke thanda jayga e jay, ami bhalo kore bujhi") == "bn"
    assert language.guess_language("Hai is a word. Ka and ki are letters. The sea is calm.") == "en"
    assert language.guess_language("I think the heat flows from the hot kitchen to the cold garden and that is why it is warm") == "en"
    assert language.guess_language("The teacher said garam and thanda and jagah are words in a lesson about heat today") == "en"
    assert language.guess_language("Heat moves from the hot place to the cold place and it is very simple") == "en"


def test_attempts_are_counted_before_any_lookup_and_refunded():
    user, address = Limiter(2, 60, "test"), Limiter(3, 60, "test")
    attempt((user, "u"), (address, "ip"))
    attempt((user, "u"), (address, "ip"))
    with pytest.raises(HTTPException):
        attempt((user, "u"), (address, "ip"))
    assert len(address.hits["ip"]) == 2
    address.refund("ip")
    assert len(address.hits["ip"]) == 1
    address.refund("ip")
    address.refund("ip")
    assert "ip" not in address.hits


@pytest.mark.parametrize("path", ["/api/orgs/join", "/api/modules/join"])
def test_wrong_codes_sent_all_at_once_are_still_limited(run, path):
    for limiter in LIMITERS:
        limiter.reset()

    async def burst():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            user = (await client.post("/api/users", json={"name": "L", "role": "educator"})).json()["id"]
            sent = [client.post(path, json={"user_id": user, "code": f"NOPE{n:04d}", "agree": True})
                    for n in range(40)]
            return Counter(r.status_code for r in await asyncio.gather(*sent))

    assert run(burst) == {404: 5, 429: 35}
    for limiter in LIMITERS:
        limiter.reset()
