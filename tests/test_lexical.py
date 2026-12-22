"""Unit tests inject an offline fake backend; integration test uses actual NLTK data."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.nlp import RuleBasedDetector
from src.nlp.detector import V03_RULES
from scripts.run_rule_based import run_workbook


class FakeBackend:
    metadata = {"nltk_version": "test-fixture", "wordnet_version": "test-fixture"}

    def tag(self, tokens):
        return ["NN" if t.casefold() in {"balance", "balances", "ports", "port", "key", "file"} else
                "VB" if t.casefold() == "run" else "JJ" for t in tokens]

    def lemma(self, token, pos):
        return {"balances": "balance", "ports": "port"}.get(token, token)

    def senses(self, lemma, pos):
        count = 1 if lemma == "key" else 6
        return [{"id": f"{lemma}.{pos}.{i}", "definition": f"fixture sense {i}"} for i in range(count)]


class LexicalTests(unittest.TestCase):
    def setUp(self):
        self.detector = RuleBasedDetector(types=["AMB01"], lexical_backend=FakeBackend())

    def test_lemma_pos_senses_offsets(self):
        text = "é: The system displays balances."
        hit = self.detector.detect("L1", text)["candidates"][0]
        self.assertEqual(hit["lemma"], "balance")
        self.assertEqual(hit["pos_tag"], "NN")
        self.assertEqual(hit["wordnet_sense_count"], 6)
        self.assertEqual(len(hit["wordnet_senses"]), 5)
        self.assertEqual(text[hit["span_start"]:hit["span_end"]], "balances")

    def test_same_pos_single_sense_does_not_trigger(self):
        self.assertEqual(self.detector.detect("L2", "The key.")["candidates"], [])

    def test_acronym_and_unlisted(self):
        self.assertEqual(self.detector.detect("L3", "PORT breakfast.")["candidates"], [])

    def test_verb_rule(self):
        hit = self.detector.detect("L4", "Run the program.")["candidates"][0]
        self.assertEqual(hit["rule_id"], "LEX002")

    def test_multiple_types(self):
        detector = RuleBasedDetector(V03_RULES, lexical_backend=FakeBackend())
        result = detector.detect("L5", "They shall display the balance quickly.")
        self.assertEqual([h["ambiguity_type"] for h in result["candidates"]], ["AMB04", "AMB01", "AMB06"])

    def test_no_lexical_loading_without_amb01(self):
        d = RuleBasedDetector(types=["AMB04", "AMB06"])
        self.assertNotIn("AMB01", d.detectors)

    def test_excel_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            source, dest = Path(folder)/"in.xlsx", Path(folder)/"out.xlsx"
            pd.DataFrame({"requirement_id": ["x"], "requirement_text": ["The balance."]}).to_excel(
                source, sheet_name="Requirements", index=False)
            result = run_workbook(self.detector, source, dest)
            self.assertEqual(result["AMB01_total_candidates"], 1)
            row = pd.read_excel(dest, "Candidates").iloc[0]
            self.assertEqual(row["wordnet_sense_count"], 6)
            self.assertIn("balance.n.0", row["wordnet_senses"])

    def test_resource_backed_integration(self):
        try:
            d = RuleBasedDetector(types=["AMB01"])
        except RuntimeError as exc:
            self.skipTest(str(exc))
        hits = d.detect("L6", "The system shall display the current balance.")["candidates"]
        hit = next(h for h in hits if h["span"] == "balance")
        self.assertGreaterEqual(hit["wordnet_sense_count"], 2)
        self.assertTrue(hit["wordnet_senses"][0]["definition"])


if __name__ == "__main__":
    unittest.main()
