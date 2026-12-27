"""Hybrid: rule candidate hints + independent LLM reasoning on every requirement."""
import json
import time
from pathlib import Path

from src.llm.detector import LLMDetector, MODEL, ROOT, digest, request_json
from src.nlp.detector import RuleBasedDetector, DEFAULT_RULES
from .evidence_builder import candidate_evidence, link_evidence

VERSION = "1.0"


class HybridDetector(LLMDetector):
    def __init__(self, model=MODEL, transport=request_json, rule_detector=None,
                 rules_path=DEFAULT_RULES):
        super().__init__(model=model, transport=transport, version="0.2")
        self.rule_detector = rule_detector if rule_detector is not None else RuleBasedDetector(rules_path)
        self.system += (ROOT / "prompts/hybrid_prompt_v01.txt").read_text()
        self.metadata.update(method="HYBRID", version=VERSION, llm_base_version="0.2",
                             prompt_sha256=digest(self.system),
                             rules_version=self.rule_detector.version,
                             rules_sha256=digest(Path(rules_path).read_text()),
                             rule_backend=self.rule_detector.backend_metadata,
                             evidence_policy="round_robin_types_max_1800_bytes",
                             evidence_link_policy="supplied_same_type_or_other_type_span_overlap",
                             gating="NONE")

    def detect(self, rid, text):
        start = time.perf_counter()
        candidates = []
        try:
            rule = self.rule_detector.detect(rid, text)
            payload, candidates = candidate_evidence(rule["candidates"], text, rid, self.system)
        except Exception as exc:
            return {"requirement_id": rid, "requirement_text": text, "status": "RULE_ERROR",
                    "annotation": None, "repairs": [], "raw_response": None,
                    "error": f"{type(exc).__name__}: {exc}", "rule_candidates": [],
                    "evidence_links": [], "rule_candidate_count": None,
                    "supplied_candidate_count": None,
                    "elapsed_seconds": round(time.perf_counter() - start, 3)}
        rule_seconds = time.perf_counter() - start
        result = self._detect(rid, text, payload)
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
