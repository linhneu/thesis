import tempfile
import unittest
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from src.nlp import RuleBasedDetector
from src.nlp.detector import LEGACY_RULES, V02_RULES
from scripts.run_rule_based import run_workbook


class RuleBasedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.detector = RuleBasedDetector(types=["AMB06"])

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

    def test_about_non_numeric(self):
        result = self.detector.detect("R9", "The system shall store information about users.")
        self.assertEqual(result["candidates"], [])

    def test_about_approximation(self):
        for phrase in ("about 5 seconds", "about five seconds", "ABOUT 10 users"):
            result = self.detector.detect("R10", phrase)
            self.assertEqual(result["candidates"][0]["span"].casefold(), "about")

    def test_legacy_rules_reproducible(self):
        legacy = RuleBasedDetector(LEGACY_RULES)
        result = legacy.detect("R11", "Information about users.")
        self.assertEqual(result["rules_version"], "0.1.0")
        self.assertEqual(result["candidates"][0]["span"], "about")

    def test_new_vagueness_phrases(self):
        result = self.detector.detect("R12", "Displays shall be clearly readable at normal reading distance.")
        self.assertEqual([h["span"] for h in result["candidates"]], ["clearly readable", "normal reading distance"])

    def test_referential_candidates(self):
        detector = RuleBasedDetector(types=["AMB04"])
        result = detector.detect("R13", "The manager shall tell the employee when they must update their record.")
        self.assertEqual([h["span"] for h in result["candidates"]], ["they", "their"])
        self.assertTrue(all(h["ambiguity_type"] == "AMB04" and h["missing_criterion"] is None for h in result["candidates"]))

    def test_dummy_it(self):
        d = RuleBasedDetector(types=["AMB04"])
        self.assertEqual(d.detect("R14", "It shall be possible to reset the system.")["candidates"], [])
        self.assertEqual(d.detect("R15", "The system shall restart it.")["candidates"][0]["span"], "it")

    def test_demonstrative_and_word_boundary(self):
        d = RuleBasedDetector(types=["AMB04"])
        result = d.detect("R16", "Use this option to submit the item.")
        self.assertEqual([h["span"] for h in result["candidates"]], ["this"])

    def test_mixed_types_and_selection(self):
        text = "They shall respond quickly."
        d = RuleBasedDetector(V02_RULES)
        result = d.detect("R17", text)
        self.assertEqual([h["ambiguity_type"] for h in result["candidates"]], ["AMB04", "AMB06"])
        self.assertEqual(RuleBasedDetector(types=["AMB06"]).detect("R17", text)["candidates"][0]["span"], "quickly")
        with self.assertRaises(ValueError):
            RuleBasedDetector(LEGACY_RULES, types=["AMB04"])

    def test_workbook_type_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.xlsx"
            dest = Path(directory) / "output.xlsx"
            pd.DataFrame({"requirement_id": ["a", "b", "c"],
                          "requirement_text": ["They shall respond quickly.", "Respond within two seconds.", ""]}).to_excel(
                source, sheet_name="Requirements", index=False)
            stats = run_workbook(RuleBasedDetector(V02_RULES), source, dest)
            self.assertEqual(stats["AMB04_total_candidates"], 1)
            self.assertEqual(stats["AMB06_total_candidates"], 1)
            self.assertEqual(stats["records_with_candidates"], 1)
            p = pd.read_excel(dest, sheet_name="Predictions")
            self.assertEqual(p.loc[0, "AMB04_rule_prediction"], 1)
            self.assertEqual(p.loc[1, "AMB04_rule_prediction"], 0)
            self.assertTrue(pd.isna(p.loc[2, "AMB04_rule_prediction"]))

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
