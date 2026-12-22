"""Logical-scope and contextual-convention rule tests; no NLTK data required."""
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.nlp import RuleBasedDetector
from scripts.run_rule_based import run_workbook


class SemanticPragmaticTests(unittest.TestCase):
    def setUp(self):
        self.d = RuleBasedDetector(types=["AMB03", "AMB05"])

    def hits(self, text):
        return self.d.detect("SP", text)["candidates"]

    def test_distributive_indefinite(self):
        hits = self.hits("Every department shall have access to a report.")
        self.assertEqual([h["rule_id"] for h in hits], ["SEM001"])
        self.assertEqual(len(hits[0]["interpretation_hypotheses"]), 2)

    def test_explicit_scope_guard(self):
        self.assertFalse(self.hits("Every department shall have access to a separate report."))
        self.assertFalse(self.hits("Every department shall have access to the same report."))

    def test_negation(self):
        self.assertIn("SEM002", [h["rule_id"] for h in self.hits("The system shall not store and transmit the logs.")])

    def test_not_only_guard(self):
        self.assertFalse(self.hits("The system shall not only store but also transmit the logs."))

    def test_mixed_connectives(self):
        self.assertIn("SEM003", [h["rule_id"] for h in self.hits("Allow access if A and B or C.")])

    def test_mixed_connectives_parentheses(self):
        self.assertFalse(self.hits("Allow access if (A and B) or C."))

    def test_no_cross_sentence(self):
        self.assertFalse(self.hits("Every department shall report. A report is stored."))

    def test_pragmatic_calendar(self):
        text = "é: The system shall operate during business hours."
        hit = self.hits(text)[0]
        self.assertEqual(hit["rule_id"], "PRA001")
        self.assertEqual(text[hit["span_start"]:hit["span_end"]], "business hours")

    def test_pragmatic_condition_and_convention(self):
        hits = self.hits("Notify the operator if necessary under company policy.")
        self.assertEqual([h["rule_id"] for h in hits], ["PRA002", "PRA003"])

    def test_pragmatic_negative(self):
        self.assertFalse(self.hits("The system shall run Monday to Friday from 09:00 to 17:00 UTC."))

    def test_clear_text(self):
        self.assertFalse(self.hits("The system shall display the status."))

    def test_excel_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            src, dst = Path(folder)/"in.xlsx", Path(folder)/"out.xlsx"
            pd.DataFrame({
                "requirement_id": ["a", "b", "c"],
                "requirement_text": ["Every department shall have a report during business hours.", "Display the status.", ""],
            }).to_excel(src, sheet_name="Requirements", index=False)
            stats = run_workbook(self.d, src, dst)
            self.assertEqual(stats["AMB03_total_candidates"], 1)
            self.assertEqual(stats["AMB05_total_candidates"], 1)
            p = pd.read_excel(dst, "Predictions")
            self.assertEqual(p.loc[0, "AMB03_rule_prediction"], 1)
            self.assertTrue(pd.isna(p.loc[2, "AMB05_rule_prediction"]))
            for row in pd.read_excel(dst, "Candidates").itertuples():
                self.assertEqual(len(json.loads(row.interpretation_hypotheses)), 2)

    def test_full_six_type_pipeline_with_fixture(self):
        class Backend:
            metadata = {"nltk_version": "fixture", "wordnet_version": "fixture"}
            def tag(self, words):
                tags = {"approved": "JJ", "users": "NNS", "and": "CC",
                        "managers": "NNS", "balance": "NN"}
                return [tags.get(w.casefold(), "RB") for w in words]
            def lemma(self, token, pos):
                return token
            def senses(self, lemma, pos):
                return [{"id": "balance.n.01", "definition": "fixture A"},
                        {"id": "balance.n.02", "definition": "fixture B"}]
        detector = RuleBasedDetector(lexical_backend=Backend())
        text = ("They shall notify approved users and managers. "
                "Every department shall have a report during business hours. "
                "Display the balance quickly.")
        result = detector.detect("ALL", text)
        self.assertEqual(set(result["evaluated_types"]), {f"AMB{i:02d}" for i in range(1, 7)})
        self.assertEqual({h["ambiguity_type"] for h in result["candidates"]}, set(result["evaluated_types"]))
        for h in result["candidates"]:
            self.assertEqual(text[h["span_start"]:h["span_end"]], h["span"])

    def test_all_six_config_without_loading_optional_models(self):
        # Existing types remain independently runnable.
        d = RuleBasedDetector(types=["AMB03", "AMB04", "AMB05", "AMB06"])
        result = d.detect("R", "They shall notify every department of a report during business hours and respond quickly.")
        self.assertTrue(set(result["evaluated_types"]) == {"AMB03", "AMB04", "AMB05", "AMB06"})
        self.assertTrue({"AMB03", "AMB04", "AMB05", "AMB06"}.issubset({h["ambiguity_type"] for h in result["candidates"]}))


if __name__ == "__main__":
    unittest.main()
