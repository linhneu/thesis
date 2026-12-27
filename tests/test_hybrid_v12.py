import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from src.hybrid.detector import HybridDetector
from scripts.run_llm import run_workbook
from test_hybrid import FakeRules, cue, fake_llm
from test_llm import ID, TEXT
from test_hybrid_v11 import answer
from test_llm_v02 import reduced


class TestV12(unittest.TestCase):
    def detector(self, a, hits=None, calls=None):
        return HybridDetector(version="1.2",
            rule_detector=FakeRules([cue()] if hits is None else hits),
            transport=fake_llm(a, [] if calls is None else calls))

    def test_conflicts_retained_without_rewriting(self):
        for verdict, positive in [("ACCEPT", False), ("REJECT", True), ("UNCERTAIN", True)]:
            with self.subTest(verdict=verdict):
                calls = []
                a = answer(verdict, positive)
                r = self.detector(a, calls=calls).detect(ID, TEXT)
                self.assertEqual(r["status"], "OK", r["error"])
                self.assertEqual(r["annotation"]["ambiguity_label"], int(positive))
                self.assertEqual(r["candidate_reviews"][0]["verdict"], verdict)
                self.assertEqual(r["rule_candidates"][0]["review_status"], verdict)
                self.assertEqual(r["review_consistency"], "CONFLICT")
                self.assertEqual(r["rule_candidates"][0]["review_consistency"], "CONFLICT")
                self.assertEqual(r["review_conflict_count"], 1)
                self.assertEqual(json.loads(r["raw_response"]), a)
                self.assertEqual(len(calls), 1)

    def test_consistent_and_empty(self):
        for verdict, positive in [("ACCEPT", True), ("REJECT", False), ("UNCERTAIN", False)]:
            r = self.detector(answer(verdict, positive)).detect(ID, TEXT)
            self.assertEqual(r["status"], "OK")
            self.assertEqual(r["review_consistency"], "CONSISTENT")
            self.assertEqual(r["review_conflict_count"], 0)
        a = reduced()
        a["candidate_reviews"] = []
        r = self.detector(a, hits=[]).detect(ID, TEXT)
        self.assertEqual(r["review_consistency"], "NOT_APPLICABLE")

    def test_structural_errors_still_invalid(self):
        invalid = [answer(candidate_id="C999")]
        a = answer(); a["candidate_reviews"] = []; invalid.append(a)
        a = answer(); a["candidate_reviews"] *= 2; invalid.append(a)
        a = answer(); a["candidate_reviews"][0]["reason"] = " "; invalid.append(a)
        a = answer(); a["issues"][0]["span"] = "not in requirement"; invalid.append(a)
        for a in invalid:
            r = self.detector(a).detect(ID, TEXT)
            self.assertEqual(r["status"], "INVALID_OUTPUT", r["error"])
            self.assertIsNone(r["annotation"])
            self.assertEqual(r["review_consistency"], "UNAVAILABLE")
            self.assertIsNone(r["review_conflict_count"])

    def test_generation_unchanged_from_v11(self):
        a = answer()
        d = self.detector(a)
        old = HybridDetector(version="1.1", rule_detector=FakeRules([cue()]),
                             transport=fake_llm(a, []))
        self.assertEqual(d.system, old.system)
        self.assertEqual(d.generation_schema, old.generation_schema)
        self.assertEqual(d.metadata["options"], old.metadata["options"])

    def test_conflict_export_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inp, out = root / "input.xlsx", root / "output.xlsx"
            pd.DataFrame([{"requirement_id": ID, "requirement_text": TEXT}]).to_excel(
                inp, sheet_name="Requirements", index=False)
            calls = []
            d = self.detector(answer("REJECT"), calls=calls)
            with patch("scripts.run_llm.ROOT", root):
                stats = run_workbook(d, inp, out)
                self.assertEqual(run_workbook(d, inp, out, resume=True), stats)
            self.assertEqual(len(calls), 1)
            self.assertEqual(stats["ok"], 1)
            self.assertEqual(stats["review_CONFLICT_records"], 1)
            self.assertEqual(stats["review_conflict_candidates"], 1)
            self.assertEqual(pd.read_excel(out, "Predictions").loc[0, "review_consistency"], "CONFLICT")
            row = pd.read_excel(out, "Candidate_Reviews").iloc[0]
            self.assertEqual(row["verdict"], "REJECT")
            self.assertEqual(row["consistency"], "CONFLICT")


if __name__ == "__main__":
    unittest.main()
