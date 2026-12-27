import tempfile
import unittest
from pathlib import Path
import pandas as pd
from scripts.evaluate_reqeval import validate_span, overlap, metrics, prepare, read_reference, read_predictions


class ReqEvalTest(unittest.TestCase):
    def test_target_overlap(self):
        self.assertTrue(overlap((2, 4), (3, 5)))
        self.assertFalse(overlap((2, 4), (4, 5)))
        with self.assertRaises(ValueError):
            validate_span("it goes", 1, 3, "it")

    def test_metrics_abstention_and_cohorts(self):
        ref = {"a": dict(label=1, train_overlap=False, targets=[(0,2)]),
               "b": dict(label=0, train_overlap=True, targets=[(0,2)]),
               "c": dict(label=1, train_overlap=False, targets=[(0,2),(5,7)])}
        pred = {m: {k: {"prediction": v} for k,v in zip(ref, vals)}
                for m,vals in {"RULE_BASED":[1,1,1],"LLM_ONLY":[1,0,None],
                               "HYBRID":[0,0,1]}.items()}
        rows = metrics(ref,pred)
        rule = rows[0]
        self.assertEqual((rule["n"],rule["TP"],rule["FP"]), (2,1,1))
        self.assertEqual(rows[1]["n"], 3)
        self.assertEqual(rows[2]["coverage"], 2/3)
        self.assertEqual([r for r in rows if r["cohort"]=="NO_TRAIN_SENTENCE_OVERLAP"][0]["total"],2)

    def test_blind_input_and_span_matching(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/"source.xlsx"
            base = dict(requirement_text="it and it", original_label="NOCUOUS",
                        target_spans='[{"text":"it","start":7,"end":9}]',
                        target_span_count=1, span_review_status="Valid")
            pd.DataFrame([dict(base, record_id="train", original_split="training"),
                          dict(base, record_id="test", original_split="test")]).to_excel(
                              source,index=False,sheet_name="Requirements")
            output = root/"blind.xlsx"
            prepare(source,output)
            blind = pd.read_excel(output)
            self.assertEqual(list(blind),["requirement_id","requirement_text"])
            self.assertEqual(list(blind.requirement_id),["test"])
            pred = root/"rule.xlsx"
            with pd.ExcelWriter(pred) as w:
                pd.DataFrame([dict(requirement_id="test",requirement_text="it and it",
                                   method="RULE_BASED",rules_version="0.5.0",
                                   evaluated_types="AMB04",candidate_status="CANDIDATE_FOUND",
                                   AMB04_rule_prediction=1)]).to_excel(w,index=False,sheet_name="Predictions")
                pd.DataFrame([dict(requirement_id="test",ambiguity_type="AMB04",
                                   span="it",span_start=0,span_end=2)]).to_excel(w,index=False,sheet_name="Candidates")
            r,_ = read_predictions(pred,"RULE_BASED",read_reference(source))
            self.assertEqual(r["test"]["prediction"],0)


if __name__ == "__main__":
    unittest.main()
