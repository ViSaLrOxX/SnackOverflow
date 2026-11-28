import sys
import unittest
from pathlib import Path

from app.wc import uploadscan

sys.path.append(str(Path(__file__).resolve().parents[2] / "standalone"))

from tests_extra.scanner_cases import LONG, ScannerCases


class BackendScanner(ScannerCases, unittest.TestCase):
    scan = uploadscan

    def test_library_file(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            path = f"{folder}/new/library.json"
            self.assertEqual(uploadscan.load_library(path), [])
            uploadscan.remember(path, "a", "too short")
            self.assertEqual(uploadscan.load_library(path), [])
            uploadscan.remember(path, "a", LONG)
            uploadscan.remember(path, "a", LONG)
            self.assertEqual([x["name"] for x in uploadscan.load_library(path)], ["a"])
