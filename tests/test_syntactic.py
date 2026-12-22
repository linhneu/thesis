"""AMB02 rule fixtures and optional actual NLTK integration."""
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.nlp import RuleBasedDetector
from scripts.run_rule_based import run_workbook


class FixturePos:
    metadata = {"nltk_version": "test-fixture"}
    tags = {
        "the": "DT", "a": "DT", "and": "CC", "or": "CC",
        "users": "NNS", "managers": "NNS", "employees": "NNS",
        "accounts": "NNS", "expired": "VBN", "approved": "JJ",
        "server": "NN", "camera": "NN", "logs": "NNS",
        "with": "IN", "without": "IN", "who": "WP", "that": "WDT",
        "are": "VBP", "inactive": "JJ", "notify": "VB", "inspect": "VB",
        "shall": "MD", "system": "NN", "respond": "VB", "quickly": "RB",
        "they": "PRP", "send": "VB", "receive": "VB",
    }

    def tag(self, tokens):
        return [self.tags.get(t.casefold(), ".") for t in tokens]


class SyntacticTests(unittest.TestCase):
    def setUp(self):
        self.d = RuleBasedDetector(types=["AMB02"], syntactic_backend=FixturePos())

    def test_trailing_modifier(self):
        text = "Notify managers and employees with expired accounts."
        hit = self.d.detect("S1", text)["candidates"][0]
        self.assertEqual(hit["rule_id"], "SYN001")
        self.assertEqual(hit["span"], "managers and employees with expired accounts")
        self.assertEqual(len(hit["attachment_hypotheses"]), 2)

    def test_relative_clause(self):
        hits = self.d.detect("S2", "Notify managers and employees who are inactive.")["candidates"]
        self.assertEqual(hits[0]["span"], "managers and employees who are inactive")

    def test_leading_modifier(self):
        hits = self.d.detect("S3", "Notify approved users and managers.")["candidates"]
        self.assertEqual(hits[0]["rule_id"], "SYN002")
        self.assertEqual(hits[0]["span"], "approved users and managers")

    def test_verb_object_pp(self):
        text = "Inspect the server with a camera."
        hits = self.d.detect("S4", text)["candidates"]
        self.assertEqual(hits[0]["rule_id"], "SYN003")
        self.assertEqual(text[hits[0]["span_start"]:hits[0]["span_end"]], hits[0]["span"])

    def test_plain_coordination_no_modifier(self):
        self.assertEqual(self.d.detect("S5", "Notify managers and employees.")["candidates"], [])

    def test_verb_coordination_not_noun_coordination(self):
        self.assertEqual(self.d.detect("S6", "Send and receive logs.")["candidates"], [])

    def test_multiple_types(self):
        detector = RuleBasedDetector(types=["AMB02", "AMB04", "AMB06"], syntactic_backend=FixturePos())
        result = detector.detect("S7", "They shall inspect the server with a camera quickly.")
        self.assertEqual(set(h["ambiguity_type"] for h in result["candidates"]), {"AMB02", "AMB04", "AMB06"})

    def test_excel_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            src, dst = Path(folder)/"in.xlsx", Path(folder)/"out.xlsx"
            pd.DataFrame({"requirement_id": ["a"], "requirement_text": ["Notify approved users and managers."]}).to_excel(
                src, sheet_name="Requirements", index=False)
            stats = run_workbook(self.d, src, dst)
            self.assertEqual(stats["AMB02_total_candidates"], 1)
            hit = pd.read_excel(dst, "Candidates").iloc[0]
            self.assertEqual(len(json.loads(hit["attachment_hypotheses"])), 2)

    def test_resource_backed_integration(self):
        try:
            detector = RuleBasedDetector(types=["AMB02"])
        except RuntimeError as exc:
            self.skipTest(str(exc))
        hits = detector.detect("S8", "The system shall notify managers and employees with expired accounts.")["candidates"]
        self.assertTrue(any(h["rule_id"] == "SYN001" for h in hits))


if __name__ == "__main__":
    unittest.main()
