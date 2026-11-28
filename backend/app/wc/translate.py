from __future__ import annotations

import re

LEX = {
    "es": {"una": "", "un": "", "el": "", "la": "", "de": "", "y": "and", "bomba": "pump", "calor": "heat", "mueve": "moves", "mover": "move",
           "frio": "cold", "frío": "cold", "caliente": "warm", "lugar": "place", "usa": "uses", "electricidad": "electricity",
           "compresor": "compressor", "aire": "air", "exterior": "outdoor", "interior": "inside", "crea": "creates", "genera": "makes",
           "hace": "makes", "existente": "existing", "desde": "from", "hacia": "to", "para": "to", "puede": "can", "incluso": "even",
           "clima": "weather", "solo": "only", "funciona": "works", "si": "if", "no": "not", "en": "", "del": "", "al": "to", "que": "",
           "energia": "energy", "energía": "energy", "es": "", "se": "", "lo": ""},
    "fr": {"une": "", "un": "", "le": "", "la": "", "de": "", "du": "", "et": "and", "pompe": "pump", "chaleur": "heat", "deplace": "moves",
           "déplace": "moves", "froid": "cold", "chaud": "warm", "endroit": "place", "utilise": "uses", "electricite": "electricity",
           "électricité": "electricity", "compresseur": "compressor", "air": "air", "exterieur": "outdoor", "extérieur": "outdoor",
           "interieur": "inside", "intérieur": "inside", "cree": "creates", "crée": "creates", "produit": "makes", "existante": "existing",
           "depuis": "from", "vers": "to", "pour": "to", "peut": "can", "meme": "even", "même": "even", "par": "", "temps": "weather",
           "seulement": "only", "fonctionne": "works", "si": "if", "ne": "not", "pas": "not", "en": "", "dans": "", "energie": "energy",
           "énergie": "energy", "les": "", "des": ""},
    "de": {"eine": "", "ein": "", "die": "", "der": "", "das": "", "und": "and", "waermepumpe": "heat pump", "wärmepumpe": "heat pump",
           "waerme": "heat", "wärme": "heat", "bewegt": "moves", "kalt": "cold", "kalten": "cold", "warm": "warm", "ort": "place",
           "nutzt": "uses", "strom": "electricity", "verdichter": "compressor", "kompressor": "compressor", "luft": "air",
           "aussen": "outdoor", "außen": "outdoor", "innen": "inside", "erzeugt": "creates", "macht": "makes", "vorhandene": "existing",
           "von": "from", "nach": "to", "zu": "to", "kann": "can", "sogar": "even", "wetter": "weather", "nur": "only", "funktioniert": "works",
           "wenn": "if", "nicht": "not", "in": "", "aus": "from", "energie": "energy", "es": "", "bei": ""},
}


def translate_offline(text: str, lang: str) -> tuple[str, list[str], int]:
    lex = LEX.get(lang)
    if not lex:
        raise ValueError("Language must be en, es, fr or de")
    out, unknown = [], []
    found = re.findall(r"[^\W\d_]+", text.lower())
    for word in found:
        if word in lex:
            if lex[word]:
                out.append(lex[word])
        else:
            unknown.append(word)
    return " ".join(out), unknown, len(found)


# Function words that are common in each language but are not also everyday English words, so a turn spoken in
# Spanish, French or German is caught even when the speaker left the language picker on English.
_MARKERS = {
    "es": set("el los las y una uno yo tú él ella nosotros ellos para por del al que muy pero ser está están es "
              "son como más sí también porque cuando donde hay".split()) - {"son"},
    "fr": set("le les des du et est sont une je tu il elle nous vous ils elles avec dans sur pas ne que qui très "
              "mais ou être avoir au aux ce cette c'est sont aussi parce quand où".split()),
    "de": set("der das und ist nicht ein eine einen des dem den ich du er sie wir ihr sind bist mit für auf auch "
              "sich zu von wird werden haben oder aber wie wenn nur noch schon sehr ja nein groß klein".split()),
}
_MARKERS["es"] |= {"la", "en"}
_MARKERS["fr"] |= {"la", "en", "un"}
_ENGLISH = set("the a an and is are was were be been to of in on it this that i you he she we they not with for "
               "have has had do does did very but or my your their its at by from as so can will".split())
_LETTERS = {"de": "ßäöü", "fr": "àâçèêëîïôùûœ", "es": "ñ¿¡áíóú"}
_SUFFIXES = {"de": ("ung", "ungen", "heit", "keit", "schaft", "lich"), "es": ("ción", "mente"), "fr": ("eux", "eau", "aux")}


def guess_language(text: str) -> str:
    """Best guess at whether a turn is in en, es, fr or de. Defaults to en when there's no clear sign."""
    lowered = text.lower()
    words = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", lowered)
    if not words:
        return "en"
    english = sum(w in _ENGLISH for w in words)
    scores = {}
    for lang, markers in _MARKERS.items():
        score = sum(w in markers for w in words)
        score += 2 * sum(ch in _LETTERS[lang] for ch in lowered)
        score += sum(len(w) > 5 and w.endswith(_SUFFIXES[lang]) for w in words)
        scores[lang] = score
    best = max(scores, key=scores.get)
    return best if scores[best] >= 1 and scores[best] > english else "en"
