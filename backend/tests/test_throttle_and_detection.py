from app.wc import language, translate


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
