import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from src.llm.detector import LLMDetector, MODEL
from scripts.run_llm import run_workbook

TEXT = "The system shall respond quickly."
ID = "R1"


def annotation():
    return {"requirement_id": ID, "ambiguity_label": 1, "ambiguity_types": ["AMB06"],
            "issues": [{"type": "AMB06", "span": "quickly", "span_start": 0, "span_end": 7,
                        "explanation": "No response time specified.", "interpretations": [],
                        "missing_criterion": "Maximum response time", "impact": "No measurable test.",
                        "context_evidence": [], "resolution_status": "NOT_SEARCHED", "resolved_meaning": None}],
            "review_note": None, "annotation_source": "LLM", "review_status": "PENDING"}


def fake(result, reason="stop"):
    def transport(path, payload=None):
        if path == "/api/version":
            return {"version": "test"}
        if path == "/api/tags":
            return {"models": [{"name": MODEL, "digest": "test-digest"}]}
        assert path == "/api/chat"
        assert payload["stream"] is False
        assert isinstance(payload["format"], dict)
        assert set(json.loads(payload["messages"][1]["content"])) == {"requirement_id", "requirement_text"}
        return {"message": {"content": json.dumps(result)}, "done": True,
                "done_reason": reason, "prompt_eval_count": 100, "eval_count": 100}
    return transport


class TestLLM(unittest.TestCase):
    def test_valid_and_repair(self):
        r = LLMDetector(version="0.1", transport=fake(annotation())).detect(ID, TEXT)
        self.assertEqual(r["status"], "OK", r["error"])
        self.assertEqual(r["annotation"]["issues"][0]["span_start"], TEXT.index("quickly"))
        self.assertEqual(len(r["repairs"]), 1)

    def test_reject_invalid(self):
        for mutate in (
            lambda a: a.update(requirement_id="wrong"),
            lambda a: a.update(ambiguity_types=["AMB01"]),
            lambda a: a["issues"][0].update(span="invented"),
            lambda a: a["issues"][0].update(missing_criterion=None),
            lambda a: a["issues"][0].update(resolution_status="RESOLVED"),
            lambda a: a.update(ambiguity_label=0),
        ):
            a = annotation()
            mutate(a)
            r = LLMDetector(version="0.1", transport=fake(a)).detect(ID, TEXT)
            self.assertEqual(r["status"], "INVALID_OUTPUT")
            self.assertIsNone(r["annotation"])

    def test_repeated_span(self):
        r = LLMDetector(version="0.1", transport=fake(annotation())).detect(ID, TEXT + " quickly")
        self.assertEqual(r["status"], "INVALID_OUTPUT")

    def test_truncation(self):
        r = LLMDetector(version="0.1", transport=fake(annotation(), "length")).detect(ID, TEXT)
        self.assertEqual(r["status"], "INCOMPLETE")
        self.assertIsNone(r["annotation"])

    def test_uncertain(self):
        a = annotation()
        a.update(ambiguity_label="U", ambiguity_types=[], issues=[], review_note="Need review")
        r = LLMDetector(version="0.1", transport=fake(a)).detect(ID, TEXT)
        self.assertEqual(r["status"], "OK")

    def test_too_long(self):
        r = LLMDetector(version="0.1", transport=fake(annotation())).detect(ID, "x" * 20000)
        self.assertEqual(r["status"], "INPUT_TOO_LONG")

    def test_workbook_resume(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            inp, out = root / "input.xlsx", root / "output.xlsx"
            pd.DataFrame([{"requirement_id": ID, "requirement_text": TEXT,
                           "gold_label": "SECRET"}]).to_excel(inp, sheet_name="Requirements", index=False)
            d = LLMDetector(version="0.1", transport=fake(annotation()))
            with patch("scripts.run_llm.ROOT", root):
                stats = run_workbook(d, inp, out)
                self.assertEqual(stats["ok"], 1)
                self.assertEqual(run_workbook(d, inp, out, resume=True), stats)
                with self.assertRaises(ValueError):
                    run_workbook(d, inp, out, seed=43, resume=True)
            self.assertEqual(pd.ExcelFile(out).sheet_names,
                             ["Predictions", "Issues", "Statistics", "Run_Config"])
            self.assertNotIn("gold_label", pd.read_excel(out).columns)


if __name__ == "__main__":
    unittest.main()
