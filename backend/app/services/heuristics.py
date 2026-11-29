from __future__ import annotations

import re

from ..config import settings
from ..wc import judge
from ..wc.textutil import NEG, stem, stems

STOPWORDS = set(
    """a an the and or but of to in on at by for with from as is are was were be been being it its this that
    these those which who what when where how why than then so such into onto over under about also not no can
    will would should could may might must do does did has have had you your we our they their he she his her
    them us i me my there here just very more most less use uses used using directly""".split()
)

_GROUPS = {
    "transfer": "move moves moved moving carry carries carried transfer transfers transferred transferring shift shifts pump pumps pumped",
    "create": "produce produces produced producing generate generates generated generating create creates created creating make makes made making",
    "convert": "convert converts converted converting turn turns transform transforms",
    "release": "release releases released releasing liberate liberates emit emits emitted emitting",
    "cold": "cold colder cool cooler coldest",
    "warm": "warm warmer hot hotter heat-up",
    "energy": "energy work power electricity electrical",
    "region": "region regions place places area areas side sides space",
    "increase": "increase increases increased increasing rise rises raise raises grow grows speed speeds speeding",
    "decrease": "decrease decreases decreased decreasing fall falls drop drops lower lowers shrink shrinks slow slows slowed slowing",
    "virus": "virus viruses viral",
    "price": "price prices priced pricing",
    "supply": "supply supplies supplied supplier suppliers",
    "demand": "demand demands demanded",
    "consume": "consume consumes consumed use-up uses-up",
    "conserve": "conserve conserves conserved conservation",
    "closed": "closed",
}
CANON = {w: canon for canon, words in _GROUPS.items() for w in words.split()}


FLIPS = [
    ("transfer", "create"), ("transfer", "convert"), ("release", "create"), ("convert", "create"),
    ("conserve", "consume"), ("conserve", "create"), ("increase", "decrease"), ("cold", "warm"),
    ("absorb", "release"), ("attract", "repel"), ("positive", "negative"), ("exothermic", "endothermic"),
    ("some", "all"), ("sometimes", "always"), ("often", "always"), ("may", "must"),
    ("pull", "push"), ("open", "closed"), ("recognise", "ignore"), ("recognize", "ignore"),
    ("oxygen", "carbondioxide"), ("create", "consume"), ("medium", "vacuum"), ("pull", "repel"),
    ("single", "multi"), ("oxygen", "nitrogen"), ("supply", "demand"),
]

_PARTNERS = {}
for _x, _y in FLIPS:
    _PARTNERS.setdefault(_x, set()).add(_y)
    _PARTNERS.setdefault(_y, set()).add(_x)

_NUM_WORDS = {"two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"}


_PLANT = {"transfer": "creates", "release": "creates", "convert": "creates", "conserve": "consumes",
          "increase": "decreases", "decrease": "increases", "cold": "warm", "absorb": "releases"}


def _stem(word: str) -> str:
    for suffix in ("ation", "ing", "ed", "es", "s", "ly"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


_PHRASES = [
    (re.compile(r"\b(?:give|gives|gave|given|giving)\s+off\b"), "release"),
    (re.compile(r"\bby-?\s?products?\b"), " "),
    (re.compile(r"\bheat[-\s]?pumps?\b"), "heat"),
    (re.compile(r"\bcarbon\s+dioxide\b"), "carbondioxide"),
    (re.compile(r"\bco2\b"), "carbondioxide"),
    (re.compile(r"\bmulticellular\b"), "multi celled"),
    (re.compile(r"\beffective\s+against\b"), "work against"),
    (re.compile(r"\bcures?\b"), "work"),
]

_DENIABLE = {"create": {"transfer"}, "convert": {"transfer"}, "consume": {"conserve"}}


def _words(text: str) -> list[str]:
    lowered = re.sub(r"\b(?:rather\s+than|instead\s+of)\b", "not", text.lower())
    for pattern, replacement in _PHRASES:
        lowered = pattern.sub(replacement, lowered)
    return judge.tokens(lowered)


def _canon_of(word: str) -> str | None:
    if word in STOPWORDS or len(word) < 3:
        return None
    return CANON.get(word, _stem(word))


def _split_denied(text: str) -> tuple[set[str], set[str]]:
    words = _words(text)
    kept, denied = set(), set()
    for i, w in enumerate(words):
        c = _canon_of(w)
        if c is None:
            continue
        if c in _DENIABLE and (any(t in NEG for t in words[max(0, i - 2):i])
                               or (i + 1 < len(words) and words[i + 1] == "none")):
            denied.add(c)
        else:
            kept.add(c)
    return kept, denied


def tokens(text: str) -> set[str]:
    out = set()
    lowered = text.lower()
    for pattern, replacement in _PHRASES:
        lowered = pattern.sub(replacement, lowered)
    for w in re.findall(r"[a-z]+", lowered):
        if w in STOPWORDS or len(w) < 3:
            continue
        out.add(CANON.get(w, _stem(w)))
    return out


def flips(before: str, after: str) -> list[tuple[str, str]]:
    (b, b_denied), (a, _) = _split_denied(before), _split_denied(after)
    found = []
    for d in b_denied - b:
        for good in _DENIABLE[d] & b:
            if d in a:
                found.append((good, d))
    for x, y in FLIPS:
        for old, new in ((x, y), (y, x)):
            if old in b and new in a and old not in a and new not in b:
                found.append((old, new))
    b_num = sorted(b & _NUM_WORDS)
    a_num = sorted(a & _NUM_WORDS)
    for old in b_num:
        if old in a_num:
            continue
        for new in a_num:
            if new not in b_num:
                found.append((old, new))
    return found


_CLAUSE_BREAK = re.compile(r"[.!?;:,]|\b(?:and|but|while|whereas|which|then|when)\b", re.IGNORECASE)


def local_flips(key_point: str, text: str) -> list[tuple[str, str]]:
    found = flips(key_point, text)
    if not found:
        return found
    point = tokens(key_point)
    neg_heads = set()
    for clause in _CLAUSE_BREAK.split(text):
        words = _words(clause)
        for i, w in enumerate(words):
            if w in NEG:
                head = next((x for x in words[i + 1:i + 4] if _canon_of(x) is not None), None)
                if head is not None:
                    neg_heads.add(_canon_of(head))
    if neg_heads & point:
        return []
    clauses = [tokens(c) for c in _CLAUSE_BREAK.split(text)]
    return [(old, new) for old, new in found
            if not (point - {old, new})
            or any(new in c and old not in c and (point - {old, new}) & c for c in clauses)]


def judge_key_point(key_point: str, text: str, wrong: list[str] | None = None,
                    reference: str = "") -> tuple[str, str, str]:
    kp, t = tokens(key_point), tokens(text)
    kept, denied = _split_denied(text)
    partners = {c for d in denied for c in _DENIABLE[d]}
    if denied and not partners & kept:
        t = t - (denied - _split_denied(key_point)[1])
    t = t | {p for p in kp if _PARTNERS.get(p, set()) & kept}
    recall = len(kp & t) / max(1, len(kp))
    quote = judge.closest_sentence(text, kp, tokens)

    said = next((p for p in wrong or [] if judge.wrong_present(text, p)), None)
    if said:
        wrong_quote = next((s for s in judge.sentence_list(text) if judge.wrong_present(s, said)), quote)
        return "distorted", wrong_quote, f'It states the known mistake "{said}".'

    ruled = _ruled_out(key_point, text, kept)
    if ruled:
        return "distorted", quote, f'It states "{ruled}", which the point itself rules out.'

    swapped = local_flips(key_point, text)
    if swapped:
        old, new = swapped[0]
        return "distorted", quote, f'"{old}" became "{new}", which changes the meaning.'

    negated = _new_negations(key_point, text, reference)
    if negated and recall >= 0.34:
        return "distorted", quote, f'"{negated[0]}" is now denied, which reverses the point.'

    denied_head = _denied_claim(key_point, text, reference)
    if denied_head:
        return "distorted", quote, f'"{denied_head}" is now denied, which reverses the point.'

    if recall >= settings.retained_threshold:
        return "retained", quote, ""
    if recall >= 0.34:
        missing = ", ".join(sorted(kp - t)) or "part of the point"
        return "partial", quote, f"Missing: {missing}."
    return "omitted", "", "This point was not mentioned."


def _new_negations(key_point: str, text: str, reference: str) -> list[str]:
    keywords = set(stems(key_point))
    expected = {w for w, _ in judge.negated_keywords(key_point, keywords)}
    expected |= {w for w, _ in judge.negated_keywords(reference, keywords)}
    point = tokens(key_point)
    kp_denied = _split_denied(key_point)[1]
    opposites = {y for x, y in FLIPS if x in point} | {x for x, y in FLIPS if y in point}
    found = []
    kept, denied = _split_denied(text)
    if (opposites - point) & kept:
        return found
    neg_clause_stems = set()
    for clause in _CLAUSE_BREAK.split(key_point):
        words = _words(clause)
        if any(w in NEG for w in words):
            neg_clause_stems.update(stem(x) for x in words if _canon_of(x) is not None)
    for word, window in judge.negated_keywords(text, keywords):
        c = _canon_of(word)
        if c in kp_denied:
            continue
        if stem(word) in neg_clause_stems:
            continue
        if c in denied and _DENIABLE[c] & kept and _DENIABLE[c] & point:
            continue
        if word in expected:
            continue
        found.append(word)
    return found


def _ruled_out(key_point: str, text: str, kept: set[str]) -> str | None:
    denied = _split_denied(key_point)[1]
    ruled = sorted(denied & kept)
    if ruled:
        return ruled[0]
    for clause in _CLAUSE_BREAK.split(key_point):
        words = _words(clause)
        content_words = [x for x in words if _canon_of(x) is not None]
        concepts = {_canon_of(x) for x in content_words}
        flagged = {stem(w) for w, _ in judge.negated_keywords(text, {stem(x) for x in content_words})}
        for i, w in enumerate(words):
            if w not in NEG:
                continue
            head = next((x for x in words[i + 1:i + 4] if _canon_of(x) is not None), None)
            if head is None:
                continue
            c = _canon_of(head)
            if c not in kept or stem(head) in flagged:
                continue
            for other in content_words:
                if _canon_of(other) != c and _canon_of(other) in kept and stem(other) not in flagged:
                    return head
    return None


def _denied_claim(key_point: str, text: str, reference: str) -> str | None:
    point = tokens(key_point)
    if not point:
        return None
    kp_denied = _split_denied(key_point)[1]
    keywords = set(stems(key_point))
    expected = {w for w, _ in judge.negated_keywords(key_point, keywords)}
    expected |= {w for w, _ in judge.negated_keywords(reference, keywords)}
    opposites = {y for x, y in FLIPS if x in point} | {x for x, y in FLIPS if y in point}
    text_kept = _split_denied(text)[0]
    if (opposites - point) & text_kept:
        return None
    for clause in _CLAUSE_BREAK.split(text):
        words = _words(clause)
        for i, w in enumerate(words):
            if w not in NEG:
                continue
            if w == "nor" and "neither" in words[:i]:
                continue
            head = next((x for x in words[i + 1:i + 4] if _canon_of(x) is not None), None)
            if head is None:
                continue
            c = _canon_of(head)
            if c in kp_denied or c in opposites - point or head in expected:
                continue
            if len(tokens(clause) & point) * 5 >= len(point) * 2:
                return head
    return None


def split_key_points(reference: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;])\s+", reference.strip())
    return [p.strip().rstrip(".") for p in parts if len(p.split()) >= 3][:6] or [reference.strip()]


def _inflect(word: str, verb: str) -> str:
    if not verb.endswith("s"):
        return verb
    if word.endswith("ed"):
        return f"{verb[:-1]}d"
    if word.endswith("ing"):
        return f"{verb[:-2]}ing"
    return verb if word.endswith("s") else verb[:-1]


def plant_error(text: str) -> tuple[str, str]:
    for found in re.finditer(r"[A-Za-z]+", text):
        word = found.group()
        if word.lower().startswith("pump") and re.search(r"\bheat[-\s]?$", text[:found.start()], re.IGNORECASE):
            continue
        canon = CANON.get(word.lower(), _stem(word.lower()))
        if canon in _PLANT:
            replacement = _inflect(word.lower(), _PLANT[canon])
            planted = f"{text[:found.start()]}{replacement}{text[found.end():]}"
            return planted, f'"{word}" was changed to "{replacement}".'
    return f"{text.rstrip('.')} in every situation.", "An absolute claim was added."


def oversimplify(text: str) -> tuple[str, str]:
    first = re.split(r",|;| using | because | which ", text, maxsplit=1)[0].strip().rstrip(".")
    return f"{first}.", "Conditions and detail were dropped."


def omit_last(text: str) -> tuple[str, str]:
    words = text.rstrip(".").split()
    cut = max(3, int(len(words) * 0.6))
    return " ".join(words[:cut]) + ".", "The end of the explanation was left out."


JARGON_SWAPS = {
    "use": "leverage", "uses": "leverages", "used": "leveraged", "using": "leveraging",
    "make": "engender", "makes": "engenders", "made": "engendered", "help": "facilitate", "helps": "facilitates",
    "get": "acquire", "gets": "acquires", "need": "necessitate", "needs": "necessitates",
    "show": "evince", "shows": "evinces", "start": "initiate", "starts": "initiates",
    "change": "modulate", "changes": "modulates", "move": "translocate", "moves": "translocates",
    "stop": "attenuate", "stops": "attenuates", "cause": "precipitate", "causes": "precipitates",
    "keep": "maintain", "keeps": "maintains", "build": "instantiate", "builds": "instantiates",
    "because": "by virtue of the fact that", "so": "consequently", "but": "notwithstanding which",
    "about": "vis-à-vis", "also": "concomitantly", "then": "subsequently", "if": "contingent upon whether",
    "more": "a non-trivially greater quantum of", "less": "a diminished quantum of", "big": "macro-scale",
    "small": "micro-scale", "fast": "high-velocity", "slow": "low-velocity", "basically": "fundamentally",
}
JARGON_OPENERS = ("From a first-principles, systems-level perspective, it is axiomatic that",
                  "Furthermore, within the operative paradigm, one must concede that",
                  "Mutatis mutandis, it follows that")


def add_jargon(text: str) -> tuple[str, str]:
    """Overcomplicate an explanation without changing what it says: plain verbs and connectives become
    jargon and every sentence gets an academic preamble, so the listener has to dig the ideas out."""
    def swap(match: re.Match) -> str:
        word = match.group(0)
        new = JARGON_SWAPS.get(word.lower())
        return word if new is None else new[0].upper() + new[1:] if word[0].isupper() else new
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s] or [text]
    out = []
    for i, sentence in enumerate(sentences):
        body = re.sub(r"[A-Za-z]+", swap, sentence).rstrip(".!? ")
        out.append(f"{JARGON_OPENERS[min(i, len(JARGON_OPENERS) - 1)]} {body[:1].lower()}{body[1:]}, ceteris paribus.")
    return " ".join(out), "Overcomplicated with needless jargon and padding (meaning unchanged)."
