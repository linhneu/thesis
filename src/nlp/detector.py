"""Load versioned rules and expose a reusable candidate detection interface."""
from pathlib import Path
import yaml

from .vagueness import VaguenessDetector

DEFAULT_RULES = Path(__file__).resolve().parents[2] / "configs" / "ambiguity_rules.yaml"
REQUIRED_FIELDS = {"id", "type", "dimension", "phrases", "explanation",
                   "missing_criterion", "impact", "clarification_question"}


class RuleBasedDetector:
    def __init__(self, rules_path=DEFAULT_RULES):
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
                   for k in REQUIRED_FIELDS - {"phrases"}):
                raise ValueError("Rule fields must be nonempty strings")
            if rule["id"] in seen or rule["type"] != "AMB06":
                raise ValueError("Duplicate ID or unsupported ambiguity type")
            seen.add(rule["id"])
            if (not isinstance(rule["phrases"], list) or not rule["phrases"]
                    or any(not isinstance(p, str) or not p.strip() for p in rule["phrases"])):
                raise ValueError("Rule phrases must be a nonempty list of nonempty strings")
        self.version = config["version"]
        self.vagueness = VaguenessDetector(config["rules"])

    def detect(self, requirement_id: str, requirement_text: str) -> dict:
        if not isinstance(requirement_id, str) or not requirement_id.strip():
            raise ValueError("requirement_id must be a nonempty string")
        if not isinstance(requirement_text, str):
            raise TypeError("requirement_text must be a string")
        candidates = self.vagueness.detect(requirement_text)
        status = "CANDIDATE_FOUND" if candidates else "NO_SIGNAL" if requirement_text.strip() else "EMPTY_TEXT"
        return {
            "requirement_id": requirement_id,
            "requirement_text": requirement_text,
            "method": "RULE_BASED",
            "rules_version": self.version,
            "evaluated_types": ["AMB06"],
            "candidate_status": status,
            "rule_prediction": int(bool(candidates)) if requirement_text.strip() else None,
            "candidates": [candidate.to_dict() for candidate in candidates],
        }
