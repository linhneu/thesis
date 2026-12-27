"""Hybrid: rule candidate hints + independent LLM reasoning on every requirement."""
import copy
import json
import time
from pathlib import Path

from jsonschema import Draft202012Validator

from src.llm.detector import LLMDetector, MODEL, ROOT, digest, request_json, ISOLATED_FIELDS
from src.nlp.detector import RuleBasedDetector, DEFAULT_RULES
from .evidence_builder import candidate_evidence, link_evidence

VERSION = "1.2"
VERSIONS = ("1.0", "1.1", "1.2")
REVIEW_STATES = ("ACCEPT", "REJECT", "UNCERTAIN")


class HybridDetector(LLMDetector):
    def __init__(self, model=MODEL, transport=request_json, rule_detector=None,
                 rules_path=DEFAULT_RULES, version=VERSION):
        if version not in VERSIONS:
            raise ValueError(f"Unknown hybrid version: {version}")
        self.hybrid_version = version
        super().__init__(model=model, transport=transport, version="0.2")
        self.rule_detector = rule_detector if rule_detector is not None else RuleBasedDetector(rules_path)
        self.system += (ROOT / ("prompts/hybrid_prompt_v01.txt" if version == "1.0" else "prompts/hybrid_prompt_v02.txt")).read_text()
        self.metadata.update(method="HYBRID", version=version, llm_base_version="0.2",
                             prompt_sha256=digest(self.system),
                             rules_version=self.rule_detector.version,
                             rules_sha256=digest(Path(rules_path).read_text()),
                             rule_backend=self.rule_detector.backend_metadata,
                             evidence_policy="round_robin_types_max_1800_bytes",
                             evidence_link_policy="supplied_same_type_or_other_type_span_overlap",
                             gating="NONE")
        if version in ("1.1", "1.2"):
            self.generation_schema = copy.deepcopy(self.generation_schema)
            self.generation_schema["properties"]["candidate_reviews"] = {
                "type": "array",
                "items": {"type": "object", "additionalProperties": False,
                          "properties": {"candidate_id": {"type": "string"},
                                         "verdict": {"enum": list(REVIEW_STATES)},
                                         "reason": {"type": "string", "minLength": 1, "maxLength": 240}},
                          "required": ["candidate_id", "verdict", "reason"]},
            }
            self.generation_schema["required"].append("candidate_reviews")
            Draft202012Validator.check_schema(self.generation_schema)
            self.metadata.update(
                generation_schema_sha256=digest(json.dumps(self.generation_schema, sort_keys=True)),
                evidence_policy="round_robin_types_max_1800_bytes_no_wordnet_definitions",
                review_policy=("one_pass_all_supplied_ids_and_same_type_overlap_consistency"
                               if version == "1.1" else
                               "one_pass_all_supplied_ids_report_overlap_conflicts"),
            )

    def _decode_generated(self, result, user_data):
        if self.hybrid_version == "1.0":
            return super()._decode_generated(result, user_data)
        Draft202012Validator(self.generation_schema).validate(result)
        reviews = result.pop("candidate_reviews")
        for issue in result["issues"]:
            issue.update(copy.deepcopy(ISOLATED_FIELDS))
        return result, {"candidate_reviews": reviews}

    def _validate_extras(self, result, extras, user_data):
        if self.hybrid_version == "1.0":
            return
        supplied = {c["id"]: c for c in user_data["rule_candidates"]}
        reviews = extras["candidate_reviews"]
        ids = [r["candidate_id"] for r in reviews]
        if len(ids) != len(set(ids)) or set(ids) != set(supplied):
            raise ValueError("Candidate reviews must cover exactly the supplied IDs without duplicates")
        for review in reviews:
            if not review["reason"].strip():
                raise ValueError("Candidate review reason must not be blank")
            c = supplied[review["candidate_id"]]
            matched = self._same_type_overlap(result, c["type"], c["start"], c["end"])
            if self.hybrid_version == "1.1" and (review["verdict"] == "ACCEPT") != matched:
                raise ValueError("Candidate review conflicts with final same-type issue overlap")

    @staticmethod
    def _same_type_overlap(annotation, typ, start, end):
        return any(i["type"] == typ and i["span_start"] < end
                   and start < i["span_end"] for i in annotation["issues"])

    def detect(self, rid, text):
        start = time.perf_counter()
        candidates = []
        try:
            rule = self.rule_detector.detect(rid, text)
            payload, candidates = candidate_evidence(rule["candidates"], text, rid, self.system,
                                                     include_senses=self.hybrid_version == "1.0")
        except Exception as exc:
            return {"requirement_id": rid, "requirement_text": text, "status": "RULE_ERROR",
                    "annotation": None, "repairs": [], "raw_response": None,
                    "error": f"{type(exc).__name__}: {exc}", "rule_candidates": [],
                    "evidence_links": [], "rule_candidate_count": None,
                    "supplied_candidate_count": None,
                    **({"review_consistency": "UNAVAILABLE", "review_conflict_count": None}
                       if self.hybrid_version == "1.2" else {}),
                    "elapsed_seconds": round(time.perf_counter() - start, 3)}
        rule_seconds = time.perf_counter() - start
        result = self._detect(rid, text, payload)
        if self.hybrid_version in ("1.1", "1.2"):
            reviews = {r["candidate_id"]: r for r in result.get("candidate_reviews", [])}
            for candidate in candidates:
                review = reviews.get(candidate["candidate_id"])
                candidate["review_status"] = (review["verdict"] if review else
                    "UNAVAILABLE" if candidate["supplied_to_llm"] else "NOT_SUPPLIED")
                candidate["review_reason"] = review["reason"] if review else None
                if self.hybrid_version == "1.2":
                    if review is None:
                        candidate["review_consistency"] = (
                            "UNAVAILABLE" if candidate["supplied_to_llm"] else "NOT_SUPPLIED")
                    else:
                        hint = candidate["prompt_hint"]
                        matched = self._same_type_overlap(result["annotation"], hint["type"],
                                                          hint["start"], hint["end"])
                        candidate["review_consistency"] = (
                            "CONSISTENT" if (review["verdict"] == "ACCEPT") == matched
                            else "CONFLICT")
            if self.hybrid_version == "1.2":
                conflicts = sum(c["review_consistency"] == "CONFLICT" for c in candidates)
                result["review_conflict_count"] = conflicts if result["status"] == "OK" else None
                result["review_consistency"] = (
                    "UNAVAILABLE" if result["status"] != "OK" else
                    "CONFLICT" if conflicts else
                    "CONSISTENT" if payload["rule_candidates"] else "NOT_APPLICABLE")
        result.update(rule_candidates=candidates,
                      evidence_links=list(link_evidence(candidates, result["annotation"])),
                      rule_candidate_count=len(candidates),
                      supplied_candidate_count=len(payload["rule_candidates"]),
                      omitted_candidate_count=len(candidates)-len(payload["rule_candidates"]),
                      candidate_status=rule["candidate_status"],
                      rule_prediction=rule["rule_prediction"],
                      rule_elapsed_seconds=round(rule_seconds, 3),
                      llm_elapsed_seconds=result["elapsed_seconds"],
                      elapsed_seconds=round(time.perf_counter() - start, 3))
        return result
