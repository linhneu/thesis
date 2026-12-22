"""Load versioned rules and expose a reusable multi-type candidate detector."""
from pathlib import Path
import yaml

from .vagueness import VaguenessDetector
from .referential import ReferentialDetector
from .lexical import LexicalDetector
from .syntactic import SyntacticDetector, PATTERNS
from .semantic import SemanticDetector, PATTERNS as SEMANTIC_PATTERNS
from .pragmatic import PragmaticDetector

CONFIG_DIR = Path(__file__).resolve().parents[2] / "configs"
DEFAULT_RULES = CONFIG_DIR / "ambiguity_rules_v05.yaml"
V04_RULES = CONFIG_DIR / "ambiguity_rules_v04.yaml"
V03_RULES = CONFIG_DIR / "ambiguity_rules_v03.yaml"
V02_RULES = CONFIG_DIR / "ambiguity_rules_v02.yaml"
LEGACY_RULES = CONFIG_DIR / "ambiguity_rules.yaml"
SUPPORTED_TYPES = ("AMB01", "AMB02", "AMB03", "AMB04", "AMB05", "AMB06")
REQUIRED_FIELDS = {"id", "type", "dimension", "phrases", "explanation",
                   "missing_criterion", "impact", "clarification_question"}


class RuleBasedDetector:
    def __init__(self, rules_path=DEFAULT_RULES, types=None, lexical_backend=None, syntactic_backend=None):
        with Path(rules_path).open(encoding="utf-8") as file:
            config = yaml.safe_load(file)
        if (not isinstance(config, dict) or not isinstance(config.get("version"), str)
                or config.get("language") != "EN" or not isinstance(config.get("rules"), list)
                or not config["rules"]):
            raise ValueError("Invalid English rules configuration")
        seen = set()
        for rule in config["rules"]:
            if not isinstance(rule, dict) or not REQUIRED_FIELDS.issubset(rule):
                raise ValueError("Rule is missing required fields")
            if any(not isinstance(rule[k], str) or not rule[k].strip()
                   for k in REQUIRED_FIELDS - {"phrases", "missing_criterion"}):
                raise ValueError("Rule fields must be nonempty strings")
            if rule["id"] in seen or rule["type"] not in SUPPORTED_TYPES:
                raise ValueError("Duplicate ID or unsupported ambiguity type")
            seen.add(rule["id"])
            criterion = rule["missing_criterion"]
            if rule["type"] == "AMB06" and (not isinstance(criterion, str) or not criterion.strip()):
                raise ValueError("AMB06 needs a missing criterion")
            if rule["type"] in {"AMB01", "AMB02", "AMB03", "AMB04", "AMB05"} and criterion is not None:
                raise ValueError("AMB01–AMB05 missing_criterion must be null")
            if (not isinstance(rule["phrases"], list) or not rule["phrases"]
                    or any(not isinstance(p, str) or not p.strip() for p in rule["phrases"])):
                raise ValueError("Rule phrases must be a nonempty list of nonempty strings")
            if rule["type"] == "AMB01":
                pos = rule.get("allowed_pos")
                minimum = rule.get("min_senses")
                if (not isinstance(pos, list) or not pos
                        or any(p not in ("n", "v", "a", "r") for p in pos)
                        or type(minimum) is not int or minimum < 2
                        or any(not p.isalpha() or p != p.casefold() for p in rule["phrases"])):
                    raise ValueError("AMB01 requires lowercase lemmas, allowed POS, min_senses >= 2")
            if rule["type"] == "AMB02" and rule.get("pattern") not in PATTERNS:
                raise ValueError("AMB02 requires a supported syntactic pattern")
            if rule["type"] in {"AMB03", "AMB05"}:
                hypotheses = rule.get("interpretation_hypotheses")
                valid_patterns = SEMANTIC_PATTERNS if rule["type"] == "AMB03" else {"context_phrase"}
                if (rule.get("pattern") not in valid_patterns or not isinstance(hypotheses, list)
                        or len(hypotheses) < 2 or any(not isinstance(h, str) or not h.strip() for h in hypotheses)):
                    raise ValueError("AMB03/AMB05 require supported patterns and at least two hypothesis templates")
            guard = rule.get("numeric_follow_phrases", [])
            if not isinstance(guard, list) or any(not isinstance(p, str) or p not in rule["phrases"] for p in guard):
                raise ValueError("numeric_follow_phrases must be a subset of phrases")
            if "skip_dummy_it" in rule and not isinstance(rule["skip_dummy_it"], bool):
                raise ValueError("skip_dummy_it must be boolean")
        self.version = config["version"]
        available = {r["type"] for r in config["rules"]}
        requested = available if types is None else set(types)
        if not requested or not requested.issubset(available):
            raise ValueError(f"Selected types must be available in rules: {sorted(available)}")
        self.types = tuple(t for t in SUPPORTED_TYPES if t in requested)
        self.detectors = {
            "AMB03": SemanticDetector(r for r in config["rules"] if r["type"] == "AMB03"),
            "AMB05": PragmaticDetector(r for r in config["rules"] if r["type"] == "AMB05"),
            "AMB06": VaguenessDetector(r for r in config["rules"] if r["type"] == "AMB06"),
            "AMB04": ReferentialDetector(r for r in config["rules"] if r["type"] == "AMB04"),
        }
        self.backend_metadata = {}
        if "AMB01" in self.types:
            lexical = LexicalDetector((r for r in config["rules"] if r["type"] == "AMB01"), backend=lexical_backend)
            self.detectors["AMB01"] = lexical
            self.backend_metadata = dict(lexical.backend.metadata)
        if "AMB02" in self.types:
            # Reuse the real or injected POS backend when lexical is also selected.
            backend = syntactic_backend if syntactic_backend is not None else (
                self.detectors["AMB01"].backend if "AMB01" in self.detectors else None)
            syntax = SyntacticDetector((r for r in config["rules"] if r["type"] == "AMB02"), backend=backend)
            self.detectors["AMB02"] = syntax
            self.backend_metadata.update(syntax.backend.metadata)

    def detect(self, requirement_id: str, requirement_text: str) -> dict:
        if not isinstance(requirement_id, str) or not requirement_id.strip():
            raise ValueError("requirement_id must be a nonempty string")
        if not isinstance(requirement_text, str):
            raise TypeError("requirement_text must be a string")
        candidates = sorted(
            (candidate for t in self.types for candidate in self.detectors[t].detect(requirement_text)),
            key=lambda h: (h.span_start, h.span_end, h.ambiguity_type, h.rule_id),
        )
        status = "CANDIDATE_FOUND" if candidates else "NO_SIGNAL" if requirement_text.strip() else "EMPTY_TEXT"
        return {
            "requirement_id": requirement_id,
            "requirement_text": requirement_text,
            "method": "RULE_BASED",
            "rules_version": self.version,
            "evaluated_types": list(self.types),
            "candidate_status": status,
            "rule_prediction": int(bool(candidates)) if requirement_text.strip() else None,
            "candidates": [candidate.to_dict() for candidate in candidates],
        }
