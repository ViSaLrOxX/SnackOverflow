from __future__ import annotations

import re

LANGUAGES = ("en", "es", "fr", "de", "zh", "hi", "ar", "bn", "pt", "ru", "ur")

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

LEX.update({
    "pt": {"uma": "", "um": "", "o": "", "a": "", "os": "", "as": "", "de": "", "do": "", "da": "", "e": "and", "bomba": "pump",
           "calor": "heat", "move": "moves", "mover": "move", "frio": "cold", "quente": "warm", "lugar": "place", "usa": "uses",
           "eletricidade": "electricity", "compressor": "compressor", "ar": "air", "exterior": "outdoor", "interior": "inside",
           "cria": "creates", "gera": "makes", "faz": "makes", "existente": "existing", "desde": "from", "para": "to",
           "pode": "can", "ate": "even", "até": "even", "clima": "weather", "so": "only", "só": "only", "funciona": "works",
           "se": "if", "nao": "not", "não": "not", "energia": "energy", "em": "", "no": "", "na": "", "que": ""},
    "ru": {"тепловой": "heat", "насос": "pump", "тепло": "heat", "перемещает": "moves", "двигает": "moves", "холодный": "cold",
           "холодного": "cold", "теплый": "warm", "тёплый": "warm", "теплого": "warm", "место": "place", "использует": "uses",
           "электричество": "electricity", "электроэнергию": "electricity", "компрессор": "compressor", "воздух": "air",
           "снаружи": "outdoor", "внутри": "inside", "создает": "creates", "создаёт": "creates", "производит": "makes",
           "из": "from", "от": "from", "в": "", "к": "to", "на": "to", "может": "can", "даже": "even", "погода": "weather",
           "только": "only", "работает": "works", "если": "if", "не": "not", "и": "and", "энергия": "energy", "энергию": "energy",
           "это": "", "для": "to"},
    "hi": {"हीट": "heat", "पंप": "pump", "गर्मी": "heat", "ऊष्मा": "heat", "ले": "takes", "जाता": "moves", "है": "", "हैं": "",
           "ठंडी": "cold", "ठंडा": "cold", "गर्म": "warm", "जगह": "place", "उपयोग": "uses", "बिजली": "electricity",
           "कंप्रेसर": "compressor", "हवा": "air", "बाहर": "outdoor", "अंदर": "inside", "बनाता": "makes", "से": "from",
           "को": "to", "तक": "to", "सकता": "can", "भी": "even", "मौसम": "weather", "केवल": "only", "काम": "works",
           "अगर": "if", "नहीं": "not", "और": "and", "ऊर्जा": "energy", "का": "", "की": "", "के": "", "में": "", "यह": ""},
    "bn": {"হিট": "heat", "পাম্প": "pump", "তাপ": "heat", "সরায়": "moves", "ঠান্ডা": "cold", "গরম": "warm", "জায়গা": "place",
           "ব্যবহার": "uses", "বিদ্যুৎ": "electricity", "কম্প্রেসার": "compressor", "বাতাস": "air", "বাইরে": "outdoor",
           "ভিতরে": "inside", "তৈরি": "creates", "থেকে": "from", "এ": "to", "পারে": "can", "এমনকি": "even", "আবহাওয়া": "weather",
           "শুধু": "only", "কাজ": "works", "যদি": "if", "না": "not", "এবং": "and", "শক্তি": "energy", "একটি": "", "এই": ""},
    "ar": {"مضخة": "pump", "حرارية": "heat", "الحرارة": "heat", "حرارة": "heat", "تنقل": "moves", "يحرك": "moves",
           "بارد": "cold", "الباردة": "cold", "دافئ": "warm", "الدافئ": "warm", "مكان": "place", "تستخدم": "uses",
           "الكهرباء": "electricity", "كهرباء": "electricity", "ضاغط": "compressor", "هواء": "air", "الهواء": "air",
           "خارج": "outdoor", "داخل": "inside", "تصنع": "makes", "من": "from", "إلى": "to", "الى": "to", "يمكن": "can",
           "حتى": "even", "الطقس": "weather", "فقط": "only", "تعمل": "works", "إذا": "if", "لا": "not", "ليس": "not",
           "و": "and", "طاقة": "energy", "الطاقة": "energy", "في": "", "هو": "", "هي": ""},
    "ur": {"ہیٹ": "heat", "پمپ": "pump", "گرمی": "heat", "حرارت": "heat", "منتقل": "moves", "ٹھنڈی": "cold", "ٹھنڈا": "cold",
           "گرم": "warm", "جگہ": "place", "استعمال": "uses", "بجلی": "electricity", "کمپریسر": "compressor", "ہوا": "air",
           "باہر": "outdoor", "اندر": "inside", "بناتا": "makes", "سے": "from", "کو": "to", "تک": "to", "سکتا": "can",
           "بھی": "even", "موسم": "weather", "صرف": "only", "کام": "works", "اگر": "if", "نہیں": "not", "اور": "and",
           "توانائی": "energy", "ہے": "", "ہیں": "", "کا": "", "کی": "", "کے": "", "میں": "", "یہ": "", "کرتا": "does"},
    "zh": {"热泵": "heat pump", "热量": "heat", "热": "heat", "泵": "pump", "移动": "moves", "转移": "moves", "冷": "cold",
           "暖": "warm", "温暖": "warm", "地方": "place", "使用": "uses", "用": "uses", "电": "electricity", "电力": "electricity",
           "压缩机": "compressor", "空气": "air", "室外": "outdoor", "室内": "inside", "产生": "creates", "制造": "makes",
           "从": "from", "到": "to", "可以": "can", "甚至": "even", "天气": "weather", "只": "only", "工作": "works",
           "如果": "if", "不": "not", "没有": "not", "和": "and", "能量": "energy", "能": "can", "的": "", "是": "", "把": ""},
})
_WORD = re.compile(r"[\w\u0900-\u097f\u0980-\u09ff\u0600-\u06ff]+")
_CHINESE = re.compile(r"[\u4e00-\u9fff]")


def translate_offline(text: str, lang: str) -> tuple[str, list[str], int]:
    lex = LEX.get(lang)
    if not lex:
        raise ValueError("Language must be one of " + ", ".join(LANGUAGES))
    out, unknown = [], []
    if lang == "zh":
        found = []
        for run in re.findall(r"[\u4e00-\u9fff]+|[^\W\d_]+", text.lower()):
            i = 0
            while i < len(run):
                if not _CHINESE.match(run[i]):
                    found.append(run)
                    break
                size = next((n for n in range(min(4, len(run) - i), 0, -1) if run[i:i + n] in lex), 1)
                found.append(run[i:i + size])
                i += size
    elif lang in ("es", "fr", "de"):
        found = re.findall(r"[^\W\d_]+", text.lower())
    else:
        found = [w for w in _WORD.findall(text.lower()) if not w.isdigit()]
    for word in found:
        if word in lex:
            if lex[word]:
                out.append(lex[word])
        else:
            unknown.append(word)
            out.append(word)
    return " ".join(out), unknown, len(found)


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


def _script_language(text: str) -> str:
    letters = [ch for ch in text if ch.isalpha()]
    if len(letters) == 1:
        return "zh" if _SCRIPTS[0][1].fullmatch(letters[0]) else ""
    if len(letters) < 2:
        return ""
    for lang, pattern in _SCRIPTS:
        hits = len(pattern.findall(text))
        if hits >= 2 and hits >= 0.6 * len(letters):
            if lang == "ar":
                words = set(re.findall(r"[\u0600-\u06ff]+", text))
                urdu = sum(ch in _URDU_LETTERS for ch in text) + 2 * len(words & _URDU_WORDS)
                return "ur" if urdu >= 2 else "ar"
            return lang
    return ""


def _romanized(words: list[str], english: int) -> str:
    best, top = "", 0
    for lang, markers in _ROMAN.items():
        hits = sum(w in markers for w in words)
        if hits > top:
            best, top = lang, hits
    if top >= 3 and top >= 0.3 * len(words) and top > 2 * english:
        return best
    return ""


def guess_language(text: str) -> str:
    """Best guess at the language of a turn, from its script or its common words. Defaults to en when there's no clear sign."""
    scripted = _script_language(text)
    if scripted:
        return scripted
    lowered = text.lower()
    words = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", lowered)
    if not words:
        return "en"
    english = sum(w in _ENGLISH for w in words)
    romanized = _romanized(words, english)
    if romanized:
        return romanized
    plain = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", re.sub(r"(?<=[^.!?]\s)[A-ZÀ-Ý][^\s]*", " ", text))
    lowered_plain = [w.lower() for w in plain]
    scores = {}
    for lang, markers in _MARKERS.items():
        score = sum(w in markers for w in words)
        score += sum(any(ch in _LETTERS[lang] for ch in w) for w in lowered_plain)
        score += sum(len(w) > 5 and w.endswith(_SUFFIXES[lang]) for w in lowered_plain)
        scores[lang] = score
    best = max(scores, key=scores.get)
    top = scores[best]
    if top < 2 or top <= english:
        return "en"
    if english and (top < 3 or top < 2 * english or top < 0.3 * len(words)):
        return "en"
    return best


def looks_english(text: str) -> bool:
    words = re.findall(r"[a-z]+(?:'[a-z]+)?", text.lower())
    if len(words) < 4 or len(re.findall(r"[^\W\d_]+", text)) != len(words):
        return False
    return sum(w in _ENGLISH for w in words) >= 0.25 * len(words) and guess_language(text) == "en"
