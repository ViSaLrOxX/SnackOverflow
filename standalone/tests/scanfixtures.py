import base64
import io
import struct
import zlib
import zipfile

TOPICS = [
    ("tides", "The moon pulls on the oceans and raises a bulge of water on the side facing it. A second bulge forms on the far side because the earth is pulled away from the water there. As the planet turns, each coast passes through both bulges, so most places see two high tides a day. The sun adds a smaller pull, and when the sun and moon line up the tides grow larger. These larger tides are called spring tides and they have nothing to do with the season."),
    ("vaccines", "A vaccine shows the immune system a harmless piece or weakened form of a germ. The body learns to make antibodies against it without becoming ill. Memory cells stay behind afterwards and respond quickly if the real germ arrives later. Some vaccines need booster doses because the memory fades over time. When enough people are protected the germ finds it hard to spread, which also shields people who cannot be vaccinated."),
    ("compilers", "A compiler reads source code and turns it into instructions a processor can run. The first stage splits the text into tokens such as names, numbers and symbols. The second stage arranges the tokens into a tree that records how the program is nested. Later stages check types, simplify the tree and choose machine instructions. Errors found early save the programmer from confusing failures when the program is already running."),
    ("inflation", "Inflation describes a general rise in prices over time, which means each unit of money buys less than before. Central banks watch it closely and raise interest rates when prices climb too fast. Higher rates make borrowing costlier, so households and firms spend less and demand cools. If rates rise too far the economy can slow sharply and unemployment can increase. Policy therefore tries to balance steady prices against steady jobs."),
    ("glaciers", "A glacier forms where more snow falls in winter than melts in summer. Over many years the snow is pressed into dense ice that begins to flow downhill under its own weight. Moving ice scrapes rock from the valley floor and carries it along as debris. When the ice melts the debris is dropped in ridges called moraines. Measuring where the front of a glacier sits each year shows whether the climate is warming."),
    ("sorting", "Sorting arranges items in order so that searching becomes faster. Insertion sort builds the sorted list one item at a time and works well for small inputs. Merge sort splits the list in halves, sorts each half and merges the results, which keeps the running time close to n log n. Quick sort picks a pivot and partitions the rest around it, and it is fast in practice but can slow down on unlucky inputs. Choosing among them depends on the size of the data and whether memory is limited."),
    ("photosynthesis", "Plants make food from light, water and carbon dioxide. Chlorophyll in the leaves absorbs sunlight and passes the energy to reactions that split water. The oxygen from the water is released into the air as a by-product. The carbon from the carbon dioxide is built into sugars that the plant uses to grow. Without light the plant cannot run the first stage, so growth stops in deep shade."),
    ("contracts", "A contract is a promise that the law will enforce. For one to exist there must usually be an offer, an acceptance and something of value exchanged. Both sides must intend to be bound and have the capacity to agree. If one side fails to do what was promised the other may claim damages. Courts try to put the injured party in the position they would have been in if the promise had been kept."),
    ("batteries", "A battery stores energy in chemicals and releases it as an electric current. Inside there are two electrodes separated by an electrolyte that lets ions move between them. During discharge ions travel one way while electrons are forced around the outside circuit, where they can do useful work. Charging pushes the ions back the other way. Each cycle slightly damages the electrodes, which is why capacity falls as a battery ages."),
    ("printing", "Movable type let printers arrange individual letters into pages and reuse them many times. Before this, books were copied by hand or carved into whole wooden blocks, which was slow and costly. Cheaper books raised literacy and spread new ideas across Europe within a few decades. Printers also began to standardise spelling because they needed consistent letters. The change in how knowledge moved is often compared with the arrival of the internet."),
]

NOTICES = [
    "Copyright 2023 Harcourt Education Ltd. All rights reserved. Do not copy or distribute without written permission.",
    "(c) 2021 Pearson Education. Reproduced with permission. Not to be redistributed.",
    "\u00a9 2022 Oxford University Press. All rights reserved.",
    "Copyright (c) 2019 McGraw Hill. All rights reserved. This slide deck may not be reproduced.",
]

CC = "This lecture is licensed under Creative Commons CC-BY 4.0. You may share and adapt it with credit."


def minimal_png(w=64, h=64, rgb=(120, 160, 200), text=None):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    if text:
        out += chunk(b"tEXt", text)
    return out + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def pptx(slides, props=None, images=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        for i, t in enumerate(slides, 1):
            z.writestr("ppt/slides/slide%d.xml" % i,
                       '<p:sld xmlns:p="p" xmlns:a="a"><a:p><a:r><a:t>%s</a:t></a:r></a:p></p:sld>' % t.replace("&", "&amp;").replace("<", "&lt;"))
        if props:
            inner = "".join("<dc:%s>%s</dc:%s>" % (k, v, k) for k, v in props.items())
            z.writestr("docProps/core.xml", '<cp:coreProperties xmlns:cp="cp" xmlns:dc="dc">%s</cp:coreProperties>' % inner)
        for n, d in images:
            z.writestr("ppt/media/" + n, d)
    return buf.getvalue()


def docx(paragraphs, props=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        body = "".join("<w:p><w:r><w:t>%s</w:t></w:r></w:p>" % p for p in paragraphs)
        z.writestr("word/document.xml", '<w:document xmlns:w="w"><w:body>%s</w:body></w:document>' % body)
        if props:
            inner = "".join("<dc:%s>%s</dc:%s>" % (k, v, k) for k, v in props.items())
            z.writestr("docProps/core.xml", '<cp:coreProperties xmlns:cp="cp" xmlns:dc="dc">%s</cp:coreProperties>' % inner)
    return buf.getvalue()


def pdf(text, info=""):
    return ("%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n" + "2 0 obj << " + info + " >> endobj\n" +
            "3 0 obj << /Length 0 >> stream\n" + text + "\nendstream endobj\ntrailer << /Info 2 0 R >>\n%%EOF").encode()


def b64(data):
    return base64.b64encode(data).decode()


def paraphrase_light(text):
    swaps = {"the": "a", "and": "plus", "is": "was", "because": "since", "so": "thus", "which": "that"}
    out = []
    for i, w in enumerate(text.split()):
        out.append(swaps.get(w.lower(), w) if i % 9 == 4 else w)
    return " ".join(out)
