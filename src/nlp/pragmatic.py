"""AMB05 contextual-convention clues, not resolution of stakeholder intent."""
from .semantic import InterpretationCandidate
from .vagueness import VaguenessDetector


class PragmaticDetector:
    def __init__(self, rules):
        self.rules = {r["id"]: r for r in rules}
        self.phrase_detector = VaguenessDetector(self.rules.values())

    def detect(self, text):
        return [
            InterpretationCandidate(
                **hit.to_dict(),
                interpretation_pattern=self.rules[hit.rule_id]["pattern"],
                interpretation_hypotheses=tuple(self.rules[hit.rule_id]["interpretation_hypotheses"]),
            )
            for hit in self.phrase_detector.detect(text)
        ]
