import unittest

from tests.test_api import Base
from whisperchain import analysis, evidence

NOTES = ("A heat pump moves heat from a cold place to a warm place. It needs electricity to run its compressor. "
         "The compressor squeezes the refrigerant so it gets hot. Heat pumps can work even when the air outside is cold. "
         "Many people think heat pumps create heat but they only move it.")


class Lecture(Base):
    def test_lecture_builds_a_compared_chain(self):
        st, d = self.call("POST", "/api/lecture", {"title": "Heat", "notes": NOTES, "students": 3})
        self.assertEqual(st, 201)
        self.assertEqual(len(d["steps"]), 4)
        self.assertTrue(all(s["transcript"] for s in d["steps"]))
        self.assertEqual(len(d["lecture"]["generated"]), 3)
        self.assertIsNotNone(d["analysis"])
        self.assertGreaterEqual(len(d["points"]), 2)

    def test_lecture_needs_real_sentences(self):
        st, d = self.call("POST", "/api/lecture", {"notes": "too short"})
        self.assertEqual(st, 400)
        self.assertIn("sentences", d["error"])

    def test_lecture_picks_are_stable(self):
        from whisperchain import lecture
        self.assertEqual(lecture.pick_sentences(NOTES), lecture.pick_sentences(NOTES))


class Dashboard(Base):
    def test_empty_then_filled(self):
        st, d = self.call("GET", "/api/dashboard")
        self.assertEqual((st, d["sessions"], d["points"]), (200, 0, []))
        self.call("POST", "/api/lecture", {"notes": NOTES, "students": 3})
        self.call("POST", "/api/lecture", {"notes": NOTES, "students": 4})
        st, d = self.call("GET", "/api/dashboard")
        self.assertEqual(d["sessions"], 2)
        self.assertEqual(d["points"][0]["sessions"], 2)
        self.assertTrue(0 <= d["points"][0]["rate"] <= 1)
        self.assertIsNotNone(d["hardest_step"])


class Evidence(Base):
    def test_offline_quotes_are_found_in_the_transcripts(self):
        sid = self.make()
        self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "offline"})
        _, d = self.call("GET", "/api/sessions/%s" % sid)
        a = d["analysis"]
        self.assertEqual(a["evidence_unverified"], 0)
        rows = [e for p in a["points"] for e in p["evidence"]]
        self.assertTrue(rows)
        self.assertTrue(all(e["verified"] is not False for e in rows))
        self.assertTrue(any(e["verified"] for e in rows))

    def test_invented_quote_is_flagged(self):
        pts = analysis.parse_key_points("Heat moves from cold to warm")
        ts = ["Heat moves from cold to warm.", "Heat makes things warm."]
        res = analysis.analyze_offline(pts, ts)
        res["points"][0]["first_change"]["quote"] = "words that were never said"
        evidence.attach(res, ts)
        self.assertFalse(res["points"][0]["first_change"]["verified"])
        self.assertFalse(evidence.verified("", ts[0]))
        self.assertTrue(evidence.verified("heat  moves", ts[0]))


if __name__ == "__main__":
    unittest.main()
