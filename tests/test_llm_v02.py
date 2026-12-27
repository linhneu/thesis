import copy
import unittest

from src.llm.detector import LLMDetector, ISOLATED_FIELDS, OPTIONS
from test_llm import annotation, fake, ID, TEXT


def reduced():
    result = annotation()
    for issue in result["issues"]:
        for key in ISOLATED_FIELDS:
            del issue[key]
    return result


class TestV02(unittest.TestCase):
    def test_generation_schema_has_no_context_fields(self):
        d = LLMDetector()
        item = d.generation_schema["properties"]["issues"]["items"]
        self.assertEqual(d.version, "0.2")
        for key in ISOLATED_FIELDS:
            self.assertNotIn(key, item["properties"])
            self.assertNotIn(key, item["required"])
            self.assertIn(key, d.schema["properties"]["issues"]["items"]["required"])
        self.assertIn("generation_schema_sha256", d.metadata)
        self.assertEqual(d.metadata["options"], OPTIONS)

    def test_enrich_and_validate(self):
        a = reduced()
        r = LLMDetector(transport=fake(a)).detect(ID, TEXT)
        self.assertEqual(r["status"], "OK", r["error"])
        for k, v in ISOLATED_FIELDS.items():
            self.assertEqual(r["annotation"]["issues"][0][k], v)
        self.assertNotIn("context_evidence", r["raw_response"])
        self.assertEqual(len(r["repairs"]), 1)
        self.assertEqual(r["annotation"]["ambiguity_label"], a["ambiguity_label"])

    def test_reject_context_injection_even_if_valid_constant(self):
        for field, value in ISOLATED_FIELDS.items():
            a = reduced()
            a["issues"][0][field] = copy.deepcopy(value)
            r = LLMDetector(transport=fake(a)).detect(ID, TEXT)
            self.assertEqual(r["status"], "INVALID_OUTPUT")
            self.assertIsNone(r["annotation"])

    def test_reject_bad_semantics(self):
        for mutate in (
            lambda a: a.update(requirement_id="wrong"),
            lambda a: a["issues"][0].update(span="invented"),
            lambda a: a["issues"][0].update(missing_criterion=None),
            lambda a: a.update(ambiguity_types=["AMB03"]),
            lambda a: a.update(ambiguity_label=0),
        ):
            a = reduced()
            mutate(a)
            r = LLMDetector(transport=fake(a)).detect(ID, TEXT)
            self.assertEqual(r["status"], "INVALID_OUTPUT")

    def test_zero_and_uncertain(self):
        for label in (0, "U"):
            a = reduced()
            a.update(ambiguity_label=label, ambiguity_types=[], issues=[],
                     review_note="Uncertain" if label == "U" else None)
            r = LLMDetector(transport=fake(a)).detect(ID, TEXT)
            self.assertEqual(r["status"], "OK", r["error"])
            self.assertEqual(r["annotation"]["ambiguity_label"], label)

    def test_v01_retained(self):
        d = LLMDetector(version="0.1", transport=fake(annotation()))
        self.assertEqual(d.generation_schema, d.schema)
        self.assertEqual(d.detect(ID, TEXT)["status"], "OK")
        self.assertNotEqual(d.metadata["prompt_sha256"], LLMDetector().metadata["prompt_sha256"])


if __name__ == "__main__":
    unittest.main()
