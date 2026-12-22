import tempfile
import unittest
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from src.nlp import RuleBasedDetector
from scripts.run_rule_based import run_workbook


class RuleBasedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.detector = RuleBasedDetector()

    def test_positive(self):
        result = self.detector.detect("R1", "The system shall respond quickly.")
        self.assertEqual(result["rule_prediction"], 1)
        self.assertEqual(result["candidates"][0]["span"], "quickly")
        self.assertEqual(result["candidates"][0]["rule_id"], "VAG001")
        self.assertNotIn("ambiguity_label", result)

    def test_negative(self):
        result = self.detector.detect("R2", "The system shall respond within 2 seconds.")
        self.assertEqual(result["candidate_status"], "NO_SIGNAL")
        self.assertEqual(result["rule_prediction"], 0)

    def test_case_whitespace_and_unicode_offsets(self):
        text = "é: The screen shall be EASY\nTO USE and respond Quickly."
        result = self.detector.detect("R3", text)
        self.assertEqual(len(result["candidates"]), 2)
        for hit in result["candidates"]:
            self.assertEqual(text[hit["span_start"]:hit["span_end"]], hit["span"])

    def test_word_boundaries(self):
        result = self.detector.detect("R4", "The system shall display breakfast and secured records.")
        self.assertEqual(result["candidates"], [])

    def test_longer_overlap(self):
        result = self.detector.detect("R5", "A large number of transactions.")
        self.assertEqual([h["span"] for h in result["candidates"]], ["A large number of"])

    def test_repeated_occurrences(self):
        result = self.detector.detect("R6", "Respond quickly and retry quickly.")
        self.assertEqual(len(result["candidates"]), 2)

    def test_empty_is_not_negative(self):
        result = self.detector.detect("R7", " ")
        self.assertEqual(result["candidate_status"], "EMPTY_TEXT")
        self.assertIsNone(result["rule_prediction"])

    def test_candidate_even_when_threshold_present(self):
        # Lexical evidence is not sufficient to decide semantic ambiguity.
        result = self.detector.detect("R8", "Respond quickly, within 2 seconds.")
        self.assertEqual(result["candidate_status"], "CANDIDATE_FOUND")

    def test_workbook_roundtrip_and_no_label_leakage(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.xlsx"
            dest = Path(directory) / "output.xlsx"
            pd.DataFrame({
                "record_id": ["a", "b", "c"],
                "requirement_text": ["Respond quickly.", "", "Respond within 2 seconds."],
                "ambiguity_label": [0, 1, 1],
            }).to_excel(source, sheet_name="Requirements", index=False)
            stats = run_workbook(self.detector, source, dest)
            self.assertEqual(stats["records_with_candidates"], 1)
            self.assertEqual(stats["empty_text_records"], 1)
            book = load_workbook(dest)
            self.assertEqual(book.sheetnames, ["Predictions", "Candidates", "Statistics"])
            self.assertNotIn("ambiguity_label", [c.value for c in book["Predictions"][1]])
            self.assertEqual(book["Candidates"]["F2"].value, "quickly")
            with self.assertRaises(FileExistsError):
                run_workbook(self.detector, source, dest)

    def test_invalid_or_duplicate_id(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.xlsx"
            dest = Path(directory) / "output.xlsx"
            pd.DataFrame({"requirement_id": ["a", "a"], "requirement_text": ["x", "y"]}).to_excel(
                source, sheet_name="Requirements", index=False)
            with self.assertRaises(ValueError):
                run_workbook(self.detector, source, dest)


if __name__ == "__main__":
    unittest.main()
