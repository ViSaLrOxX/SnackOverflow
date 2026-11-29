import asyncio
import logging
import os
import tempfile

tmp = tempfile.mkdtemp(prefix="whisper-lang-")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tmp}/lang.db"
os.environ["STORAGE_DIR"] = f"{tmp}/storage"
for key in list(os.environ):
    if key.endswith("_API_KEY") or key.endswith("_TOKEN"):
        os.environ[key] = ""
logging.disable(logging.CRITICAL)

from fastapi.testclient import TestClient

from app.ai.schemas import KeyPointResult, TurnAnalysis
from app.db import KeyPoint
from app.main import app
from app.services import knowledge_dna
from app.wc.language import LANGUAGES, guess_language, resolve_language
from app.wc.translate import translate_offline

failures = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        failures.append(name)


english = ["Müller and Schrödinger worked on quantum mechanics.", "Café au lait is made with coffee and milk.",
           "Heat pumps, er, move heat.", "Er, um, heat pumps move heat.", "Das Kapital was written by Marx.",
           "In Spanish, el niño means the boy.", "The Sun is a star, la la la.", "Naïve Bayes is a classifier."]
check("English with names, loanwords and fillers stays en", all(guess_language(t) == "en" for t in english))
check("Spanish with un and de is detected",
      guess_language("Una bomba de calor mueve calor de un lugar frio a un lugar caliente.") == "es")
check("French and German are detected",
      guess_language("La chaleur passe de la boisson à la glace.") == "fr"
      and guess_language("Die Wärme fließt vom Getränk ins Eis.") == "de")

samples = {
    "zh": "热泵把热量从冷的地方移动到暖的地方", "hi": "हीट पंप गर्मी को ठंडी जगह से गर्म जगह ले जाता है",
    "bn": "তাপ পাম্প ঠান্ডা জায়গা থেকে গরম জায়গায় তাপ সরায়", "ar": "مضخة الحرارة تنقل الحرارة من مكان بارد إلى مكان دافئ",
    "ur": "ہیٹ پمپ گرمی کو ٹھنڈی جگہ سے گرم جگہ منتقل کرتا ہے", "ru": "Тепловой насос перемещает тепло из холодного места в тёплое",
    "pt": "A bomba de calor move o calor de um lugar frio para um lugar quente, não cria calor.",
}
check("the ten most spoken languages plus German are supported",
      set(LANGUAGES) == {"en", "zh", "hi", "es", "ar", "fr", "bn", "pt", "ru", "ur", "de"})
check("each new language is detected from its own script or words",
      all(guess_language(t) == lang for lang, t in samples.items()))
check("a foreign word inside an English sentence does not switch language",
      guess_language("The Russian word Привет means hello") == "en" and guess_language("The word 热 means heat") == "en")
check("every new language has an offline glossary that translates its sample",
      all("heat" in translate_offline(t, lang)[0] for lang, t in samples.items()))

translation, note = asyncio.run(knowledge_dna.translate("El zxyqw blorp nada aqui para todos.", "es"))
check("mostly unknown words keep the original text", translation == "El zxyqw blorp nada aqui para todos." and "kept" in note)
translation, _ = asyncio.run(knowledge_dna.translate("El calor fluye del objeto caliente al frío.", "es"))
check("unknown words stay in place in a partial translation", "fluye" in translation and "heat" in translation)

points = [KeyPoint(id=f"k{i}", idx=i, text=f"point {i}", approved=True) for i in range(3)]
response = TurnAnalysis(results=[
    KeyPointResult(key_point_index=0, status="retained", evidence="", note=""),
    KeyPointResult(key_point_index=1, status="retained", evidence="said it", note=""),
    KeyPointResult(key_point_index=2, status="partial", evidence="  ", note="")],
    transcription_concerns="", summary="All 3 key points came through intact.")


async def fake(*args, **kwargs):
    return response, "mock"


real = knowledge_dna.structured
knowledge_dna.structured = fake
results, _, summary, _ = asyncio.run(knowledge_dna.analyse_text("t", points, "prev", "text"))
knowledge_dna.structured = real
check("evidence guard downgrades empty evidence", [r.status for r in results] == ["omitted", "retained", "omitted"])
check("summary matches the downgraded results", summary == "1 of 3 key points came through intact.")

with TestClient(app) as c:
    def user(n, r="student"):
        return c.post("/api/users", json={"name": n, "role": r}).json()["id"]
    lecturer, a, b, d = user("L", "educator"), user("A"), user("B"), user("C")
    code = c.post("/api/sessions", json={"owner_id": lecturer, "topic": "Heat", "max_turns": 6}).json()["code"]
    c.post(f"/api/sessions/{code}/reference", data={"user_id": lecturer, "text": "Heat flows from hot objects to cold objects."})
    c.put(f"/api/sessions/{code}/key-points", json={"user_id": lecturer, "key_points": ["Heat flows from hot to cold"]})
    handoffs = []
    for uid, text in [(a, "Müller and Schrödinger worked on heat."), (b, "El calor fluye del objeto caliente al frío."),
                      (d, "El zxyqw blorp nada aqui para todos.")]:
        c.post(f"/api/sessions/{code}/turns", data={"turn_index": len(handoffs), "user_id": uid, "text": text})
        handoffs.append(c.get(f"/api/sessions/{code}/handoff", params={"user_id": lecturer}).json())
    check("English turn is passed on as it was", handoffs[0]["translated_from"] is None
          and handoffs[0]["transcript"] == "Müller and Schrödinger worked on heat.")
    check("Spanish turn is passed on in English and flagged", handoffs[1]["translated_from"] == "es"
          and handoffs[1]["audio_url"] is None and handoffs[1]["lang"] == "en")
    check("untranslatable turn keeps its wording and the flag", handoffs[2]["translated_from"] == "es"
          and handoffs[2]["transcript"] == "El zxyqw blorp nada aqui para todos.")
    check("untranslatable turn reports its own language", handoffs[2]["lang"] == "es")
    check("romanized Hindi and Bengali are detected", guess_language("garmi thandi jagah se garam jagah jaati hai") == "hi"
          and guess_language("gorom jayga theke thanda jayga e jay, ami bhalo kore bujhi") == "bn")
    check("English that mentions a few of those words stays English",
          guess_language("The teacher said garam and thanda and jagah are words in a lesson about heat today") == "en")
    check("a single Chinese character is detected", guess_language("热") == "zh" and guess_language("a") == "en"
          and guess_language("ع") == "en")
    wide = c.post("/api/sessions", json={"owner_id": lecturer, "topic": "Heat", "max_turns": 12}).json()["code"]
    c.post(f"/api/sessions/{wide}/reference", data={"user_id": lecturer, "text": "Heat flows from hot objects to cold objects."})
    c.put(f"/api/sessions/{wide}/key-points", json={"user_id": lecturer, "key_points": ["Heat flows from hot to cold"]})
    codes = {}
    for i, (lang, text) in enumerate(samples.items()):
        r = c.post(f"/api/sessions/{wide}/turns", data={"turn_index": i, "user_id": [a, b][i % 2], "text": text, "lang": lang})
        codes[lang] = (r.status_code, r.json().get("lang"))
    check("the turn endpoint accepts and records every supported language", all(v == (200, k) for k, v in codes.items()))
    check("an unsupported language code is refused",
          c.post(f"/api/sessions/{code}/turns", data={"turn_index": 3, "user_id": d, "text": "hello", "lang": "xx"}).status_code == 422)

    mixed = c.post("/api/sessions", json={"owner_id": lecturer, "topic": "Heat", "max_turns": 8}).json()["code"]
    c.post(f"/api/sessions/{mixed}/reference", data={"user_id": lecturer, "text": "Heat flows from hot objects to cold objects."})
    c.put(f"/api/sessions/{mixed}/key-points", json={"user_id": lecturer, "key_points": ["Heat flows from hot to cold"]})
    wrong_picker = c.post(f"/api/sessions/{mixed}/turns", data={
        "user_id": a, "turn_index": 0, "text": "Die Wärme fließt vom Getränk ins Eis.", "lang": "es"}).json()
    check("a picker on the wrong language is corrected by detection", wrong_picker["lang"] == "de")
    english_picker = c.post(f"/api/sessions/{mixed}/turns", data={
        "user_id": b, "turn_index": 1, "text": "Heat flows from the hot drink into the cold ice.", "lang": "fr"}).json()
    check("English text under a foreign picker stays English with the source kept",
          english_picker["lang"] == "en" and english_picker.get("translation") is None
          and "English" in (english_picker.get("transcription_concerns") or ""))
    handoff = c.get(f"/api/sessions/{mixed}/handoff", params={"user_id": lecturer}).json()
    check("that turn is handed on untranslated", handoff["translated_from"] is None
          and handoff["transcript"] == "Heat flows from the hot drink into the cold ice.")

check("with no clear sign either way, the speaker's pick stands",
      resolve_language("fr", "Oui, absolument.") == ("fr", ""))
check("a tie between languages keeps the one the speaker picked",
      resolve_language("fr", "La pompe deplace la chaleur") == ("fr", ""))
check("with English picked, a tie goes to the language whose words fit best",
      resolve_language("en", "La pompe deplace la chaleur")[0] == "fr")
check("Portuguese words that look English do not override a Portuguese picker",
      resolve_language("pt", "A chave do carro e a bomba") == ("pt", ""))
check("Urdu without Urdu-only letters stays Urdu when Urdu is picked",
      all(resolve_language("ur", t) == ("ur", "") for t in ("اردو زبان", "گرم")))
check("Arabic letters still win over an Urdu picker", resolve_language("ur", "كتاب جديد")[0] == "ar")
check("romanized Urdu stays Urdu when Urdu is picked",
      resolve_language("ur", "garmi thandi jagah se garam jagah jaati hai") == ("ur", ""))
check("punctuation does not hide a word from the glossary",
      all(translate_offline(t, lang)[1] == [] for lang, t in (
          ("hi", "ऊष्मा गर्म जगह से ठंडी जगह को जाता है।"), ("ur", "گرمی ٹھنڈی جگہ سے گرم جگہ۔"),
          ("ar", "الحرارة تنقل من مكان بارد، إلى مكان دافئ؟"))))

assert not failures, failures
print("LANGUAGE CHECKS PASSED")
