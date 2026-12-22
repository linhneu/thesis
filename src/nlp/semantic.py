"""AMB03 logical-scope candidate cues, not a formal semantic parser."""
from dataclasses import dataclass
import re

from .vagueness import VaguenessCandidate

PATTERNS = {"distributive_indefinite", "negation_coordination", "mixed_connectives"}
# Bound processing by punctuation, newlines and short token windows.
CLAUSE = re.compile(r"[^.!?;:\n]+")
WORD = re.compile(r"\w+|[^\w\s]", re.UNICODE)


@dataclass(frozen=True)
class InterpretationCandidate(VaguenessCandidate):
    interpretation_pattern: str
    interpretation_hypotheses: tuple


class SemanticDetector:
    def __init__(self, rules):
        self.rules = list(rules)

    def detect(self, text):
        if not isinstance(text, str):
            raise TypeError("requirement text must be a string")
        hits = []
        for clause in CLAUSE.finditer(text):
            # Explicit parenthesized grouping is outside this narrow scope heuristic.
            tokens = list(WORD.finditer(clause.group()))
            words = [m.group().casefold() for m in tokens]

            def emit(rule, first, second):
                start = max(0, first - 5)
                end = min(len(tokens), second + 9)
                start_idx = clause.start() + tokens[start].start()
                end_idx = clause.start() + tokens[end-1].end()
                hits.append(InterpretationCandidate(
                    rule_id=rule["id"], ambiguity_type="AMB03", dimension=rule["dimension"],
                    span=text[start_idx:end_idx], span_start=start_idx, span_end=end_idx,
                    explanation=rule["explanation"], missing_criterion=None, impact=rule["impact"],
                    clarification_question=rule["clarification_question"],
                    interpretation_pattern=rule["pattern"],
                    interpretation_hypotheses=tuple(rule["interpretation_hypotheses"]),
                ))

            def connector(i):
                return (words[i] in {"and", "or"}
                        and (i == 0 or words[i-1] != "/")
                        and (i+1 == len(words) or words[i+1] != "/"))

            for rule in self.rules:
                pattern, phrases = rule["pattern"], set(rule["phrases"])
                if pattern == "mixed_connectives" and any(w in {"(", ")", "[", "]", "{", "}"} for w in words):
                    continue
                for i, word in enumerate(words):
                    if word not in phrases:
                        continue
                    if pattern == "negation_coordination" and i+1 < len(words) and words[i+1] == "only":
                        continue
                    if pattern == "mixed_connectives" and not connector(i):
                        continue
                    for j in range(i+2, min(len(words), i+19)):
                        if pattern == "distributive_indefinite":
                            if words[j] not in {"a", "an", "one"} or j+1 == len(words):
                                continue
                            # Explicit shared/separate qualifiers reduce this particular cue.
                            local = words[i:min(len(words), j+8)]
                            if any(w in {"own", "same", "shared", "separate", "individual", "common"} for w in local):
                                continue
                            if words[j+1] in {"or", "and", "of", "/", ",", ")", "]"}:
                                continue
                        elif pattern == "negation_coordination":
                            if not connector(j) or j+1 == len(words):
                                continue
                        elif pattern == "mixed_connectives":
                            if not connector(j) or words[j] == word or j+1 == len(words):
                                continue
                        emit(rule, i, j)
                        break
        unique = {(h.rule_id, h.span_start, h.span_end): h for h in hits}
        return sorted(unique.values(), key=lambda h: (h.span_start, h.span_end, h.rule_id))
