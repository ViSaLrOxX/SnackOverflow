import re

STOP = set("""a an the and or but of to in on at for from with by as is are was were be been being it its this that
these those i you he she we they them his her their our your my me do does did done so if then than too very can could
would should will just also into onto about over under up down out off some any each more most such""".split())

NEG = {"not", "no", "never", "cannot", "dont", "doesnt", "isnt", "arent", "wont", "without", "nothing", "neither", "nor", "none"}

SUFFIXES = ("ing", "ed", "es", "s", "e", "ly")


def tokens(text):
    text = text.lower().replace("'", "").replace("\u2019", "")
    return re.findall(r"[^\W_]+", text)


def stem(word):
    for suf in SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            return word[: -len(suf)]
    return word


def content(text):
    out = []
    for w in tokens(text):
        if w in STOP or w in NEG:
            continue
        out.append((w, stem(w)))
    return out


def stems(text):
    return [s for _, s in content(text)]


def surface_map(text):
    m = {}
    for w, s in content(text):
        m.setdefault(s, w)
    return m


REWORD_LIMIT = 0.75


def wording_overlap(previous, text):
    """How closely text repeats the wording of previous, from 0 (different) to 1 (identical)."""
    from difflib import SequenceMatcher
    before, after = tokens(previous or ""), tokens(text or "")
    if not before or not after:
        return 0.0
    return SequenceMatcher(None, before, after, autojunk=False).ratio()


def needs_rewording(previous, text):
    return wording_overlap(previous, text) >= REWORD_LIMIT
