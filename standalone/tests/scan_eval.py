import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.scanfixtures import CC, NOTICES, TOPICS, docx, minimal_png, paraphrase_light, pdf, pptx
from whisperchain import uploadscan


def build():
    lib = [uploadscan.fingerprint("earlier-%d" % i, t) for i, (_, t) in enumerate(TOPICS[:5])]
    pos, neg = [], []
    for i, (name, t) in enumerate(TOPICS):
        n = NOTICES[i % len(NOTICES)]
        pos.append(("text with notice: " + name, "a.txt", (t + " " + n).encode(), "marker"))
        pos.append(("pptx metadata: " + name, "a.pptx", pptx([t], {"rights": "All rights reserved " + name}), "metadata"))
    for i, (name, t) in enumerate(TOPICS[:5]):
        pos.append(("pdf copyright info: " + name, "a.pdf", pdf(t, "/Copyright (2020 Wiley)"), "metadata"))
    pos.append(("png copyright text chunk", "a.png", minimal_png(text=b"Copyright\x00(c) 2020 Getty Images all rights reserved"), "metadata"))
    for i, (name, t) in enumerate(TOPICS[5:]):
        neg.append(("own notes: " + name, "a.txt", t.encode(), ""))
        neg.append(("cc licensed: " + name, "a.txt", (t + " " + CC).encode(), ""))
        neg.append(("docx without marks: " + name, "a.docx", docx([t]), ""))
    neg.append(("plain png", "a.png", minimal_png(), ""))
    hard_neg = [
        ("a lecture about copyright law", "a.txt", ("Copyright law protects expression and not ideas. In 2019 the court held that the work was original. The term all rights reserved appears on many old books but has little legal effect today. Students should be able to explain fair dealing and why a copyright notice is not required for protection to exist.").encode()),
        ("own notes quoting a licence line", "a.txt", ("Our department shares these notes openly. " + TOPICS[0][1] + " Last year we added the line: copyright 2022 the department, all rights reserved, to the cover and then removed it again.").encode()),
    ]
    hard_pos = [
        ("copied text, no notice, not in library, no web search", "a.txt", ("The process starts when a request arrives at the front desk. The clerk checks the form for missing signatures and sends it to the second office. The second office stamps the form and files a copy before sending the original to the archive. Delays usually happen at the second office when stamps run out of ink.").encode()),
        ("heavily paraphrased known upload", "a.txt", ("Seas rise on the side facing the satellite because of its gravity. On the opposite side another rise appears because the globe is dragged away from its own water. When the globe rotates, shorelines cross both rises, giving most locations a pair of high waters daily.").encode()),
    ]
    overlap = [("light rewording of a known upload: " + n, "a.txt", paraphrase_light(t).encode(), "notice")
               for n, t in TOPICS[:5]]
    return lib, pos, neg, hard_pos, hard_neg, overlap


def run(items, lib):
    out = []
    for item in items:
        label, fname, data = item[0], item[1], item[2]
        r = uploadscan.scan(fname, data, lib)
        out.append((label, r["flagged"]))
    return out


def main():
    lib, pos, neg, hard_pos, hard_neg, overlap = build()
    rp = run(pos, lib)
    rn = run(neg, lib)
    fn = [label for label, f in rp if not f]
    fp = [label for label, f in rn if f]
    print("Easy set, local scan only (no web search)")
    print("  flag cases: %d, missed: %d (false negative rate %.0f%%)" % (len(rp), len(fn), 100.0 * len(fn) / len(rp)))
    print("  clean cases: %d, wrongly flagged: %d (false positive rate %.0f%%)" % (len(rn), len(fp), 100.0 * len(fp) / len(rn)))
    for label in fn:
        print("  missed:", label)
    for label in fp:
        print("  wrongly flagged:", label)
    hp = run([(a, b, c) for a, b, c in hard_pos], lib)
    hn = run([(a, b, c) for a, b, c in hard_neg], lib)
    noted = sum(bool(uploadscan.scan(fname, data, lib)["notices"]) for _, fname, data, _ in overlap)
    print("  light rewording of an earlier upload: %d, shown as an overlap notice: %d (not flagged)" % (len(overlap), noted))
    print("Hard cases")
    for label, f in hp:
        print("  should flag, %s: %s" % ("flagged" if f else "MISSED", label))
    for label, f in hn:
        print("  should not flag, %s: %s" % ("WRONGLY FLAGGED" if f else "clean", label))


if __name__ == "__main__":
    main()
