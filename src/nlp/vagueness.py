"""Phrase-level candidate detection, not semantic confirmation."""
from dataclasses import dataclass, asdict
import re
from typing import Iterable


@dataclass(frozen=True)
class VaguenessCandidate:
    rule_id: str
    ambiguity_type: str
    dimension: str
    span: str
    span_start: int
    span_end: int
    explanation: str
    missing_criterion: str | None
    impact: str
    clarification_question: str

    def to_dict(self):
        return asdict(self)


def _phrase_pattern(phrase: str):
    # Word boundaries prevent matching "fast" inside "breakfast".
    # Whitespace may differ in extracted PDF text. Never normalize the source.
    parts = phrase.split()
    return re.compile(r"(?<!\w)" + r"\s+".join(re.escape(p) for p in parts) + r"(?!\w)", re.IGNORECASE)


class VaguenessDetector:
    def __init__(self, rules: Iterable[dict]):
        self._patterns = []
        for rule in rules:
            for phrase in rule["phrases"]:
                self._patterns.append((rule, _phrase_pattern(phrase)))

    def _accept(self, text: str, match, rule: dict) -> bool:
        # "about" followed by a numeric expression is approximation evidence;
        # "information about users" is not. This is a heuristic, not semantics.
        phrase = " ".join(match.group().casefold().split())
        if phrase in rule.get("numeric_follow_phrases", []):
            tail = text[match.end():]
            return bool(re.match(
                r"\s+(?:[+−-]?\d|zero\b|one\b|two\b|three\b|four\b|five\b|"
                r"six\b|seven\b|eight\b|nine\b|ten\b|eleven\b|twelve\b|"
                r"twenty\b|thirty\b|forty\b|fifty\b|sixty\b|seventy\b|"
                r"eighty\b|ninety\b|hundred\b|thousand\b|a hundred\b|a thousand\b)",
                tail, re.IGNORECASE))
        return True

    def detect(self, text: str) -> list[VaguenessCandidate]:
        if not isinstance(text, str):
            raise TypeError("requirement text must be a string")
        hits = []
        for rule, pattern in self._patterns:
            for match in pattern.finditer(text):
                if not self._accept(text, match, rule):
                    continue
                hits.append(VaguenessCandidate(
                    rule_id=rule["id"], ambiguity_type=rule["type"],
                    dimension=rule["dimension"], span=match.group(),
                    span_start=match.start(), span_end=match.end(),
                    explanation=rule["explanation"],
                    missing_criterion=rule["missing_criterion"],
                    impact=rule["impact"],
                    clarification_question=rule["clarification_question"],
                ))
        # Prefer longer matches when two phrases overlap; retain distinct occurrences.
        selected = []
        for hit in sorted(hits, key=lambda h: (-(h.span_end - h.span_start), h.span_start, h.rule_id)):
            if not any(hit.span_start < other.span_end and other.span_start < hit.span_end
                       for other in selected):
                selected.append(hit)
        return sorted(selected, key=lambda h: (h.span_start, h.span_end, h.rule_id))
