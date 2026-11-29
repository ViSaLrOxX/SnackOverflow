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
}
_WORD = re.compile(r"[\w\u0900-\u0963\u0966-\u097f\u0980-\u09ff\u0610-\u061a\u0620-\u0669\u066e-\u06d3\u06d5-\u06dc\u06df-\u06e8\u06ea-\u06ff]+")
_CHINESE_RUNS = re.compile(r"[\u4e00-\u9fff]+|[^\W\d_]+")
_CHINESE = re.compile(r"[\u4e00-\u9fff]")
_LATIN = ("es", "fr", "de", "pt")


def _split_chinese(text: str, lex: dict[str, str]) -> list[str]:
    found = []
    for run in _CHINESE_RUNS.findall(text):
        i = 0
        while i < len(run):
            if not _CHINESE.match(run[i]):
                found.append(run)
                break
            size = next((n for n in range(min(4, len(run) - i), 0, -1) if run[i:i + n] in lex), 1)
            found.append(run[i:i + size])
            i += size
    return found


def _split(text: str, lang: str) -> list[str]:
    if lang == "zh":
        return _split_chinese(text, LEX[lang])
    if lang in _LATIN:
        return re.findall(r"[^\W\d_]+", text)
    return [w for w in _WORD.findall(text) if not w.isdigit()]


def translate_offline(text: str, lang: str) -> tuple[str, list[str], int]:
    lex = LEX.get(lang)
    if not lex:
        raise ValueError("Language must be one of " + ", ".join(LEX))
    found = _split(text.lower(), lang)
    out, unknown = [], []
    for word in found:
        if word in lex:
            if lex[word]:
                out.append(lex[word])
        else:
            unknown.append(word)
            out.append(word)
    return " ".join(out), unknown, len(found)
