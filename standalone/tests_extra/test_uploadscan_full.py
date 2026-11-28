import unittest

from whisperchain import uploadscan

from .scanner_cases import ScannerCases


class StandaloneScanner(ScannerCases, unittest.TestCase):
    scan = uploadscan
