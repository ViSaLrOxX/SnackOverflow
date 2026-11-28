import time

import pytest
from fastapi import HTTPException

from app.services.throttle import Limiter
from app.wc import translate


def test_limiter_expires_old_failures_and_prunes():
    limiter = Limiter(2, 0.05, "test")
    limiter.fail("a")
    limiter.fail("a")
    with pytest.raises(HTTPException) as caught:
        limiter.check("a")
    assert caught.value.status_code == 429 and caught.value.headers["Retry-After"]
    time.sleep(0.08)
    limiter.check("a")
    assert "a" not in limiter.hits
    limiter.fail("b")
    time.sleep(0.08)
    limiter.fail("b")
    assert len(limiter.hits["b"]) == 1
    big = Limiter(5, 0.01, "big")
    for n in range(10001):
        big.hits[str(n)].append(time.monotonic() - 1)
    big.fail("trigger")
    assert len(big.hits) < 10002
    big.clear("trigger")
    big.reset()
    assert not big.hits


def test_language_guess_edges():
    assert translate.guess_language("12") == "en"
    assert translate.guess_language("") == "en"
    assert translate.guess_language("热") == "zh"
    assert translate.guess_language("1 2") == "en"
    text, unknown, _ = translate.translate_offline("热 heat", "zh")
    assert "heat" in text


def test_mixed_language_text_stays_english():
    assert translate.guess_language("The bomba de calor mueve el calor") == "en"
    assert translate.guess_language("bomba de calor and the pump moves heat from la casa") == "en"


def test_romanized_hindi_urdu_and_bengali():
    assert translate.guess_language("garmi thandi jagah se garam jagah jaati hai") == "hi"
    assert translate.guess_language("kya yeh sab theek hai") == "hi"
    assert translate.guess_language("tapmatra gorom jayga theke thanda jayga e jay, ami bhalo kore bujhi") == "bn"
    assert translate.guess_language("Hai is a word. Ka and ki are letters. The sea is calm.") == "en"
    assert translate.guess_language("I think the heat flows from the hot kitchen to the cold garden and that is why it is warm") == "en"
    assert translate.guess_language("The teacher said garam and thanda and jagah are words in a lesson about heat today") == "en"
    assert translate.guess_language("Heat moves from the hot place to the cold place and it is very simple") == "en"
