from __future__ import annotations

import re
from typing import Literal, get_args

from .translate import LEX

Language = Literal["en", "es", "fr", "de", "zh", "hi", "ar", "bn", "pt", "ru", "ur"]
LANGUAGES = get_args(Language)
_LATIN_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")

_MARKERS = {
    "es": set("el los las y una uno yo tú él ella nosotros ellos para por del al que muy pero ser está están es "
              "son como más sí también porque cuando donde hay".split()) - {"son"},
    "fr": set("le les des du et est sont une je tu il elle nous vous ils elles avec dans sur pas ne que qui très "
              "mais ou être avoir au aux ce cette c'est sont aussi parce quand où".split()),
    "de": set("der das und ist nicht ein eine einen des dem den ich du er sie wir ihr sind bist mit für auf auch "
              "sich zu von wird werden haben oder aber wie wenn nur noch schon sehr ja nein groß klein vom ins im zum zur".split()),
}
_MARKERS["pt"] = set("os as uma um da dos das na nos nas não são está estão mais muito mas é como também porque quando "
                     "onde há você ele ela nós eles elas para com que em de".split())
_MARKERS["es"] |= {"la", "en", "un", "de"}
_MARKERS["fr"] |= {"la", "en", "un", "de"}
_ENGLISH = set("the a an and is are was were be been to of in on it this that i you he she we they not with for "
               "have has had do does did very but or my your their its at by from as so can will".split())
_ROMAN = {
    "hi": set("hai hain nahi nahin aur ka ki ke ko mein kya yeh woh jagah garam garmi thanda thandi jaati jata jaata "
              "hota hoti hote kuch bahut lekin ek tha thi thay aap hum tum karta karti karte raha rahi rahe liye wala "
              "wali ghar paani pani gaya gayi gaye mera meri tera apna apni sab kaise kyun isliye agar bhi sirf wahan "
              "yahan chalta chalti hota hoga hogi matlab samajh batao bolo".split()),
    "bn": set("ache achhe nei noy ebong theke hoy hobe kore korbe korte ami tumi apni amra tara shob khub kintu karon "
              "jodi kothay keno kichu bhalo jonno moto bole chilo gelo eta ota ekta gorom jayga jaiga niye diye dhore "
              "tai jeta hocche jacche".split()),
}
_LETTERS = {"de": "ßäöü", "fr": "àâçèêëîïôùûœ", "es": "ñ¿¡áíóú", "pt": "ãõç"}
_SUFFIXES = {"de": ("ung", "ungen", "heit", "keit", "schaft", "lich"), "es": ("ción", "mente"), "fr": ("eux", "eau", "aux"), "pt": ("ção", "ções", "dade", "mente")}


_SCRIPTS = (("zh", re.compile(r"[\u4e00-\u9fff]")), ("hi", re.compile(r"[\u0900-\u097f]")),
            ("bn", re.compile(r"[\u0980-\u09ff]")), ("ru", re.compile(r"[\u0400-\u04ff]")),
            ("ar", re.compile(r"[\u0600-\u06ff\u0750-\u077f]")))
_URDU_LETTERS = set("ٹڈڑںھےۓگچپکیہ")
_URDU_WORDS = {"ہے", "ہیں", "کا", "کی", "کے", "اور", "میں", "یہ", "نہیں", "سے", "کو", "بھی"}
_ARABIC_ONLY = re.compile("[\u0643\u064a\u0629\u0649]")


def _arabic_script(text: str, preferred: str) -> str:
    words = set(re.findall(r"[\u0600-\u06ff]+", text))
    urdu = sum(ch in _URDU_LETTERS for ch in text) + 2 * len(words & _URDU_WORDS)
    if urdu >= 2 or (preferred == "ur" and (urdu or not _ARABIC_ONLY.search(text))):
        return "ur"
    return "ar"


def _script_language(text: str, preferred: str) -> str:
    letters = [ch for ch in text if ch.isalpha()]
    if len(letters) == 1:
        return "zh" if _SCRIPTS[0][1].fullmatch(letters[0]) else ""
    if len(letters) < 2:
        return ""
    for lang, pattern in _SCRIPTS:
        hits = len(pattern.findall(text))
        if hits >= 2 and hits >= 0.6 * len(letters):
            return _arabic_script(text, preferred) if lang == "ar" else lang
    return ""


def _romanized(words: list[str], english: int, preferred: str) -> str:
    hits = {lang: sum(w in markers for w in words) for lang, markers in _ROMAN.items()}
    best = max(hits, key=lambda lang: (hits[lang], lang == preferred))
    top = hits[best]
    if top < 3 or top < 0.3 * len(words) or top <= 2 * english:
        return ""
    return "ur" if best == "hi" and preferred == "ur" else best


def _latin_language(text: str, words: list[str], english: int, preferred: str) -> str:
    uncapitalised = re.sub(r"(?<=[^.!?]\s)[A-ZÀ-Ý][^\s]*", " ", text)
    plain = [w.lower() for w in _LATIN_WORD.findall(uncapitalised)]
    scores = {}
    for lang, markers in _MARKERS.items():
        score = sum(w in markers for w in words)
        score += sum(any(ch in _LETTERS[lang] for ch in w) for w in plain)
        score += sum(len(w) > 5 and w.endswith(_SUFFIXES[lang]) for w in plain)
        scores[lang] = score
    best = max(scores, key=lambda lang: (scores[lang], lang == preferred, sum(w in LEX[lang] for w in words)))
    top = scores[best]
    if top < 2 or top <= english:
        return "en"
    if english and (top < 3 or top < 2 * english or top < 0.3 * len(words)):
        return "en"
    return best


def guess_language(text: str, preferred: str = "en") -> str:
    scripted = _script_language(text, preferred)
    if scripted:
        return scripted
    words = _LATIN_WORD.findall(text.lower())
    if not words:
        return "en"
    english = sum(w in _ENGLISH for w in words)
    return _romanized(words, english, preferred) or _latin_language(text, words, english, preferred)


def _reads_as_english(text: str, selected: str) -> bool:
    words = re.findall(r"[a-z]+(?:'[a-z]+)?", text.lower())
    if len(words) < 4 or len(re.findall(r"[^\W\d_]+", text)) != len(words):
        return False
    native = _MARKERS.get(selected, set()) | LEX.get(selected, {}).keys()
    return sum(w in _ENGLISH and w not in native for w in words) >= 0.25 * len(words)


def resolve_language(selected: str, text: str) -> tuple[str, str]:
    guess = guess_language(text, selected)
    if guess == selected:
        return selected, ""
    if guess != "en":
        name = "English" if selected == "en" else selected
        return guess, f"Detected as {guess} although {name} was selected."
    if selected != "en" and _reads_as_english(text, selected):
        return "en", f"Detected as English although {selected} was selected."
    return selected, ""
