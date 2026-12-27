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
from test_llm_v02 import reduced


def answer(verdict="ACCEPT", positive=True, candidate_id="C001"):
    a = reduced()
    if not positive:
        a.update(ambiguity_label=0, ambiguity_types=[], issues=[])
    a["candidate_reviews"] = [{"candidate_id": candidate_id, "verdict": verdict,
                               "reason": "The original sentence has no timing threshold."}]
    return a


class TestV11(unittest.TestCase):
    def test_accept_no_sense_definitions(self):
        hits = [cue()]
        hits[0]["wordnet_senses"] = [{"definition": "a dictionary meaning"}]
        calls = []
        d = HybridDetector(version="1.1", rule_detector=FakeRules(hits), transport=fake_llm(answer(), calls))
        r = d.detect(ID, TEXT)
        self.assertEqual(r["status"], "OK", r["error"])
        self.assertEqual(r["rule_candidates"][0]["review_status"], "ACCEPT")
        self.assertNotIn("candidate_reviews", r["annotation"])
        self.assertNotIn("senses", json.loads(calls[0]["messages"][1]["content"])["rule_candidates"][0])
        self.assertEqual(len(calls), 1)

    def test_reject_or_uncertain_can_be_negative(self):
        for verdict in ("REJECT", "UNCERTAIN"):
            d = HybridDetector(version="1.1", rule_detector=FakeRules([cue()]), transport=fake_llm(answer(verdict, False), []))
            r = d.detect(ID, TEXT)
            self.assertEqual(r["status"], "OK", r["error"])
            self.assertEqual(r["rule_candidates"][0]["review_status"], verdict)

    def test_reject_wrong_type_still_find_other_issue(self):
        d = HybridDetector(version="1.1", rule_detector=FakeRules([cue(typ="AMB01")]),
                           transport=fake_llm(answer("REJECT"), []))
        r = d.detect(ID, TEXT)
        self.assertEqual(r["status"], "OK", r["error"])
        self.assertEqual(r["annotation"]["ambiguity_label"], 1)

    def test_empty_candidates_still_find_issue(self):
        a = reduced()
        a["candidate_reviews"] = []
        calls = []
        d = HybridDetector(version="1.1", rule_detector=FakeRules([]), transport=fake_llm(a, calls))
        r = d.detect(ID, TEXT)
        self.assertEqual(r["status"], "OK")
        self.assertEqual(r["annotation"]["ambiguity_label"], 1)
        self.assertEqual(len(calls), 1)

    def test_reject_missing_duplicate_unknown_or_contradictory_verdict(self):
        invalid = [answer(candidate_id="C999"), answer("REJECT"), answer("ACCEPT", False)]
        a = answer(); a["candidate_reviews"] = []; invalid.append(a)
        a = answer(); a["candidate_reviews"] *= 2; invalid.append(a)
        a = answer(); a["candidate_reviews"][0]["reason"] = " "; invalid.append(a)
        for a in invalid:
            r = HybridDetector(version="1.1", rule_detector=FakeRules([cue()]), transport=fake_llm(a, [])).detect(ID, TEXT)
            self.assertEqual(r["status"], "INVALID_OUTPUT")
            self.assertIsNone(r["annotation"])
            self.assertEqual(r["rule_candidates"][0]["review_status"], "UNAVAILABLE")

    def test_workbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inp, out = root / "input.xlsx", root / "output.xlsx"
            pd.DataFrame([{"requirement_id": ID, "requirement_text": TEXT}]).to_excel(
                inp, sheet_name="Requirements", index=False)
            d = HybridDetector(version="1.1", rule_detector=FakeRules([cue()]), transport=fake_llm(answer(), []))
            with patch("scripts.run_llm.ROOT", root):
                stats = run_workbook(d, inp, out)
            self.assertEqual(stats["candidate_ACCEPT"], 1)
            self.assertEqual(pd.read_excel(out, "Candidate_Reviews").loc[0, "verdict"], "ACCEPT")

    def test_legacy_config_unchanged(self):
        d = HybridDetector(version="1.0", rule_detector=FakeRules([]))
        self.assertEqual(d.metadata["prompt_sha256"], "b7abfb0b2d480e5cbc551c3f75a93fd4c83b6f09700543ae659bfb2f25c49ba2")


if __name__ == "__main__":
    unittest.main()
