import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd

from src.hybrid.verification import (VerificationDetector, read_cached_stage1,
                                     verify_source_selection, compact_payload)
from src.llm.detector import LLMDetector, digest
from src.hybrid.detector import HybridDetector
from scripts.run_llm import run_workbook
from test_hybrid import FakeRules, cue, fake_llm
from test_llm import ID, TEXT
from test_hybrid_v11 import answer
from test_llm_v02 import reduced


class TestVerification(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.input=self.root/"input.xlsx"
        self.stage1=self.root/"v12.xlsx"
        pd.DataFrame([{"requirement_id":ID,"requirement_text":TEXT}]).to_excel(
            self.input,sheet_name="Requirements",index=False)
        h=HybridDetector(version="1.2",rule_detector=FakeRules([cue()]),transport=fake_llm(answer(),[]))
        with patch("scripts.run_llm.ROOT",self.root):
            run_workbook(h,self.input,self.stage1,limit=50,seed=123)
        self.records,self.meta,self.sha=read_cached_stage1(self.stage1)

    def detector(self,a,calls):
        return VerificationDetector(self.records,self.meta,self.sha,transport=fake_llm(a,calls))

    def test_validation_and_minimal_hints(self):
        verify_source_selection(self.input,"Requirements",50,123,self.records,self.meta)
        with self.assertRaisesRegex(ValueError,"sample settings differ"):
            verify_source_selection(self.input,"Requirements",50,124,self.records,self.meta)
        calls=[]
        d=self.detector(reduced(),calls);d.check_server()
        r=d.detect(ID,TEXT)
        self.assertEqual(r["status"],"OK",r["error"])
        self.assertEqual(len(calls),1)
        u=json.loads(calls[0]["messages"][1]["content"])
        self.assertEqual(set(u),{"requirement_id","requirement_text","previous_issues"})
        self.assertEqual(set(u["previous_issues"][0]),{"id","span","type"})
        self.assertEqual(r["stage1_proposal_transitions"][0]["transition"],"SAME_TYPE_OVERLAP")
        self.assertEqual(r["stage1_status"],"OK")
        self.assertGreaterEqual(r["combined_elapsed_seconds"],r["elapsed_seconds"])

    def test_can_discard_previous_issue(self):
        a=reduced();a.update(ambiguity_label=0,ambiguity_types=[],issues=[])
        r=self.detector(a,[]).detect(ID,TEXT)
        self.assertEqual(r["annotation"]["ambiguity_label"],0)
        self.assertEqual(r["stage1_proposal_transitions"][0]["transition"],"NO_SAME_TYPE_OVERLAP")

    def test_recovers_no_proposal_or_invalid_stage1(self):
        for status,label in (("OK",0),("INVALID_OUTPUT",None)):
            self.records[ID].update(status=status,label=label,types="",proposals=[])
            calls=[]
            r=self.detector(reduced(),calls).detect(ID,TEXT)
            self.assertEqual(r["status"],"OK",r["error"])
            self.assertEqual(json.loads(calls[0]["messages"][1]["content"])["previous_issues"],[])
            self.assertEqual(r["stage1_proposal_transitions"][0]["transition"],"NEW_NO_STAGE1_OVERLAP")

    def test_invalid_stage2_no_fallback(self):
        a=reduced();a["issues"][0]["span"]="invented"
        r=self.detector(a,[]).detect(ID,TEXT)
        self.assertEqual(r["status"],"INVALID_OUTPUT")
        self.assertIsNone(r["annotation"])
        self.assertEqual(r["stage1_proposal_transitions"][0]["transition"],"UNAVAILABLE")

    def test_budget(self):
        many=[dict(id=f"I{i:03d}",type="AMB06",span="quickly",start=25,end=32) for i in range(100)]
        d=self.detector(reduced(),[])
        payload,supplied=compact_payload(ID,TEXT,many,d.system)
        self.assertEqual(len(payload["previous_issues"]),len(supplied))
        self.assertLess(len(supplied),100)

    def test_workbook_and_resume(self):
        calls=[];d=self.detector(reduced(),calls)
        out=self.root/"v20.xlsx"
        with patch("scripts.run_llm.ROOT",self.root):
            stats=run_workbook(d,self.input,out,limit=50,seed=123)
            self.assertEqual(run_workbook(d,self.input,out,limit=50,seed=123,resume=True),stats)
        self.assertEqual(len(calls),1)
        self.assertEqual(stats["stage1_proposals"],1)
        self.assertEqual(stats["transition_SAME_TYPE_OVERLAP"],1)
        self.assertIn("Verification_Transitions",pd.ExcelFile(out).sheet_names)
        self.assertEqual(pd.read_excel(out,"Predictions").loc[0,"stage1_label"],1)


if __name__=="__main__":
    unittest.main()
