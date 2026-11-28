import os
import unittest

from tests.test_arena import ArenaBase


class MastraRoutes(ArenaBase):
    def make(self, **kw):
        body = {"name": "Ana", "kind": "technical", "count": 1}
        body.update(kw)
        return self.call("POST", "/api/interviews", body)[1]["id"]

    def test_consent_view(self):
        a = self.make()
        self.assertFalse(self.call("GET", "/api/arena/consent/interview/%s" % a)[1]["gemini"])
        b = self.make(cloud_consent=True, consent_names=["Ana"])
        c = self.call("GET", "/api/arena/consent/interview/%s" % b)[1]
        self.assertTrue(c["gemini"])
        self.assertEqual(c["names"], ["Ana"])

    def test_log_needs_consent(self):
        a = self.make()
        code, _ = self.call("POST", "/api/arena/mastra-log", {"kind": "interview", "id": a, "purpose": "x", "bytes": 3})
        self.assertEqual(code, 403)
        b = self.make(cloud_consent=True, consent_names=["Ana"])
        code, _ = self.call("POST", "/api/arena/mastra-log", {"kind": "interview", "id": b, "purpose": "x", "bytes": 3})
        self.assertEqual(code, 200)
        eg = self.call("GET", "/api/arena/egress/%s" % b)[1]["egress"]
        self.assertEqual(eg[-1]["service"], "mastra-gemini")

    def test_offline_only_blocks_log(self):
        os.environ["WHISPER_OFFLINE_ONLY"] = "1"
        try:
            b = self.make(cloud_consent=True, consent_names=["Ana"])
            code, _ = self.call("POST", "/api/arena/mastra-log", {"kind": "interview", "id": b, "purpose": "x", "bytes": 3})
            self.assertEqual(code, 403)
        finally:
            os.environ.pop("WHISPER_OFFLINE_ONLY")

    def test_unknown_kind(self):
        self.assertEqual(self.call("POST", "/api/arena/mastra-log", {"kind": "room", "id": "x"})[0], 400)


if __name__ == "__main__":
    unittest.main()
