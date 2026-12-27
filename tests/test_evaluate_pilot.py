import tempfile
import unittest
from pathlib import Path

import pandas as pd

from scripts.evaluate_pilot import TYPES, compare, confusion, read_predictions, read_reference


def ref(label, types=()):
    return dict(label=label, types=set(types), requirement_text="Original requirement.",
                review_note="Draft rationale")


def pred(label, types=(), status="OK"):
    return dict(label=label, types=set(types), status=status, error="", review_consistency="")


class TestEvaluation(unittest.TestCase):
    def test_confusion_and_undefined(self):
        m = confusion([(1,1),(0,1),(0,0),(1,0),(1,1)])
        self.assertEqual((m["TP"],m["TN"],m["FP"],m["FN"]), (2,1,1,1))
        self.assertAlmostEqual(m["f1"], 2/3)
        m = confusion([(0,0)])
        self.assertIsNone(m["precision"])
        self.assertIsNone(m["recall"])
        self.assertIsNone(m["f1"])
        self.assertEqual(confusion([])["n"], 0)
        self.assertIsNone(confusion([])["accuracy"])
        self.assertEqual(confusion([(0,1)])["f1"], 0)

    def test_common_cohort_excludes_u_and_invalid(self):
        refs = {"a":ref(1,["AMB01"]), "b":ref(0), "c":ref(None), "d":ref(1,["AMB06"])}
        methods = {
            "RULE_BASED":{"a":pred(1,["AMB01"]),"b":pred(1,["AMB02"]),
                          "c":pred(0),"d":pred(0)},
            "LLM_ONLY":{"a":pred(1,["AMB03"]),"b":pred(0),
                        "c":pred(1,["AMB05"]),"d":pred(None,status="INVALID_OUTPUT")},
            "HYBRID":{"a":pred(1,["AMB01","AMB03"]),"b":pred(0),"c":pred(0),"d":pred(1,["AMB06"])}
        }
        m, t, d, common = compare(refs,methods)
        self.assertEqual(common, ["a","b"])
        lookup = {(r["method"],r["cohort"]):r for r in m}
        self.assertEqual(lookup["LLM_ONLY","COMMON_BINARY"]["reference_U"],1)
        self.assertEqual(lookup["RULE_BASED","COMMON_BINARY"]["FP"],1)
        self.assertEqual(lookup["RULE_BASED","METHOD_AVAILABLE_BINARY"]["FN"],1)
        self.assertEqual(lookup["LLM_ONLY","METHOD_AVAILABLE_BINARY"]["method_unavailable_on_known"],1)
        self.assertEqual(lookup["HYBRID","METHOD_AVAILABLE_BINARY"]["TP"],2)
        ty = {(r["method"],r["cohort"],r["type"]):r for r in t}
        self.assertEqual(ty["LLM_ONLY","COMMON_BINARY","AMB01"]["FN"],1)
        self.assertEqual(ty["LLM_ONLY","COMMON_BINARY","AMB03"]["FP"],1)
        self.assertEqual(ty["HYBRID","COMMON_BINARY","MICRO_ALL_TYPES"]["n"],12)
        self.assertEqual(len(d),12)
        self.assertEqual({r["outcome_vs_AI_DRAFT"] for r in d if r["requirement_id"]=="c"},{"REFERENCE_U"})
        row = next(r for r in d if r["requirement_id"]=="d" and r["method"]=="LLM_ONLY")
        self.assertEqual(row["outcome_vs_AI_DRAFT"],"PREDICTION_UNAVAILABLE")

    def test_alignment_and_rule_flags(self):
        def row(rid, text="Original requirement."):
            return dict(requirement_id=rid,requirement_text=text,method="RULE_BASED",
                        candidate_status="CANDIDATE_FOUND",rule_prediction=1,
                        evaluated_types=",".join(TYPES),rules_version="0.5.0",
                        **{f"{t}_rule_prediction":int(t=="AMB01") for t in TYPES})
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"rule.xlsx"
            refs = {"a":ref(1,["AMB01"])}
            pd.DataFrame([row("a"),row("extra")]).to_excel(p,sheet_name="Predictions",index=False)
            result,_ = read_predictions(p,"RULE_BASED",refs)
            self.assertEqual(set(result),{"a"})
            self.assertEqual(result["a"]["types"],{"AMB01"})
            pd.DataFrame([row("a","changed text")]).to_excel(p,sheet_name="Predictions",index=False)
            with self.assertRaisesRegex(ValueError,"source text mismatch"):
                read_predictions(p,"RULE_BASED",refs)
            pd.DataFrame([row("a"),row("a")]).to_excel(p,sheet_name="Predictions",index=False)
            with self.assertRaisesRegex(ValueError,"duplicate"):
                read_predictions(p,"RULE_BASED",refs)
            broken = row("a"); broken["AMB01_rule_prediction"]=0
            pd.DataFrame([broken]).to_excel(p,sheet_name="Predictions",index=False)
            with self.assertRaisesRegex(ValueError,"label/type flags disagree"):
                read_predictions(p,"RULE_BASED",refs)

    def test_reference_requires_provenance_and_valid_span(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"reference.xlsx"
            labels = pd.DataFrame([dict(requirement_id="a",requirement_text="Respond quickly.",
                                        **{"label (0/1/U)":1,"review_note":"Draft"})])
            issues = pd.DataFrame([dict(requirement_id="a",type="AMB06",span="quickly",
                interpretation_1="",interpretation_2="",missing_criterion="Response threshold",
                explanation="Vague",impact="Testing")])
            def save(provenance):
                with pd.ExcelWriter(p,engine="openpyxl") as w:
                    labels.to_excel(w,sheet_name="Labels",startrow=5,index=False)
                    w.sheets["Labels"]["B5"]=provenance
                    issues.to_excel(w,sheet_name="Issues",startrow=5,index=False)
            save("Unknown")
            with self.assertRaisesRegex(ValueError,"AI_DRAFT"):
                read_reference(p)
            save("AI_DRAFT")
            self.assertEqual(read_reference(p)["a"]["types"],{"AMB06"})
            issues.loc[0,"span"]="slowly"; save("AI_DRAFT")
            with self.assertRaisesRegex(ValueError,"not verbatim"):
                read_reference(p)


if __name__ == "__main__":
    unittest.main()
