import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from src.hybrid.detector import HybridDetector
from src.hybrid.evidence_builder import candidate_evidence
from src.llm.detector import MODEL, LLMDetector, OPTIONS
from scripts.run_llm import run_workbook
from test_llm import ID, TEXT
from test_llm_v02 import reduced


def cue(text=TEXT, span="quickly", typ="AMB06"):
    start = text.index(span)
    return {"ambiguity_type": typ, "rule_id": "R-test", "span": span,
            "span_start": start, "span_end": start + len(span)}


class FakeRules:
    version = "0.5.0"
    backend_metadata = {"backend": "mock"}

    def __init__(self, hits):
        self.hits = hits

    def detect(self, rid, text):
        return {"candidates": self.hits, "candidate_status": "CANDIDATE_FOUND" if self.hits else "NO_SIGNAL",
                "rule_prediction": int(bool(self.hits))}


def fake_llm(answer, calls):
    def transport(path, payload=None):
        if path == "/api/version":
            return {"version": "test"}
        if path == "/api/tags":
            return {"models": [{"name": MODEL, "digest": "test"}]}
        assert path == "/api/chat"
        calls.append(payload)
        return {"message": {"content": json.dumps(answer)}, "done": True,
                "done_reason": "stop", "prompt_eval_count": 100, "eval_count": 100}
    return transport


class TestHybrid(unittest.TestCase):
    def test_same_model_schema_and_options(self):
        calls = []
        h = HybridDetector(version="1.0", rule_detector=FakeRules([cue()]), transport=fake_llm(reduced(), calls))
        b = LLMDetector()
        self.assertEqual(h.generation_schema, b.generation_schema)
        self.assertEqual(h.metadata["options"], b.metadata["options"])
        self.assertEqual(h.metadata["schema_sha256"], b.metadata["schema_sha256"])
        result = h.detect(ID, TEXT)
        self.assertEqual(result["status"], "OK", result["error"])
        self.assertEqual(calls[0]["options"], OPTIONS)
        self.assertEqual(result["evidence_links"][0]["link_status"], "SAME_TYPE_OVERLAP")
        self.assertEqual(result["supplied_candidate_count"], 1)
        self.assertEqual(set(json.loads(calls[0]["messages"][1]["content"])),
                         {"requirement_id", "requirement_text", "rule_candidates"})

    def test_no_candidates_still_calls_llm(self):
        calls = []
        d = HybridDetector(version="1.0", rule_detector=FakeRules([]), transport=fake_llm(reduced(), calls))
        r = d.detect(ID, TEXT)
        self.assertEqual(len(calls), 1)
        self.assertEqual(r["annotation"]["ambiguity_label"], 1)
        self.assertEqual(r["evidence_links"][0]["link_status"], "NO_SUPPLIED_OVERLAP")

    def test_candidate_not_forced_positive(self):
        a = reduced()
        a.update(ambiguity_label=0, ambiguity_types=[], issues=[])
        d = HybridDetector(version="1.0", rule_detector=FakeRules([cue()]), transport=fake_llm(a, []))
        r = d.detect(ID, TEXT)
        self.assertEqual(r["annotation"]["ambiguity_label"], 0)
        self.assertEqual(r["evidence_links"], [])
        self.assertEqual(r["rule_candidate_count"], 1)

    def test_different_type_link(self):
        d = HybridDetector(version="1.0", rule_detector=FakeRules([cue(typ="AMB01")]), transport=fake_llm(reduced(), []))
        r = d.detect(ID, TEXT)
        self.assertEqual(r["evidence_links"][0]["link_status"], "OTHER_TYPE_OVERLAP")

    def test_bound_and_trace(self):
        d = HybridDetector(version="1.0", rule_detector=FakeRules([]))
        hits = [cue() for _ in range(100)]
        payload, complete = candidate_evidence(hits, TEXT, ID, d.system)
        self.assertEqual(len(complete), 100)
        self.assertLess(len(payload["rule_candidates"]), 100)
        self.assertEqual(sum(c["supplied_to_llm"] for c in complete), len(payload["rule_candidates"]))
        self.assertEqual([c["prompt_hint"] for c in complete if c["supplied_to_llm"]], payload["rule_candidates"])
        self.assertLessEqual(len((d.system + json.dumps(payload)).encode()), OPTIONS["num_ctx"] - OPTIONS["num_predict"] - 256)

    def test_invalid_candidate_no_llm(self):
        calls = []
        hit = cue()
        hit["span_start"] = 0
        d = HybridDetector(version="1.0", rule_detector=FakeRules([hit]), transport=fake_llm(reduced(), calls))
        r = d.detect(ID, TEXT)
        self.assertEqual(r["status"], "RULE_ERROR")
        self.assertEqual(len(calls), 0)

    def test_workbook_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inp, out = root / "input.xlsx", root / "output.xlsx"
            pd.DataFrame([{"requirement_id": ID, "requirement_text": TEXT, "gold_label": "secret"}]).to_excel(
                inp, sheet_name="Requirements", index=False)
            calls = []
            d = HybridDetector(version="1.0", rule_detector=FakeRules([cue()]), transport=fake_llm(reduced(), calls))
            with patch("scripts.run_llm.ROOT", root):
                stats = run_workbook(d, inp, out, limit=50, seed=123)
                self.assertEqual(run_workbook(d, inp, out, limit=50, seed=123, resume=True), stats)
            self.assertEqual(len(calls), 1)
            self.assertEqual(stats["issue_SAME_TYPE_OVERLAP"], 1)
            with pd.ExcelFile(out) as x:
                self.assertEqual(x.sheet_names, ["Predictions","Issues","Statistics","Run_Config","Rule_Candidates","Evidence_Links"])
                self.assertEqual(x.parse("Predictions").loc[0, "method"], "HYBRID")
                self.assertEqual(x.parse("Rule_Candidates").loc[0, "candidate_id"], "C001")


if __name__ == "__main__":
    unittest.main()
