"""AMB02 shallow POS-based attachment cues, not a full syntactic parser."""
from dataclasses import dataclass

from .lexical import TOKEN_PATTERN
from .vagueness import VaguenessCandidate

PATTERNS = {"coordination_trailing", "coordination_leading", "verb_object_pp"}
NOUN = {"NN", "NNS", "NNP", "NNPS"}
ADJECTIVE = {"JJ", "JJR", "JJS", "VBN", "VBG"}  # also allow participial premodifiers
NP_PREFIX = {"DT", "PRP$", "CD", "PDT", *ADJECTIVE}
PP = {"with", "without", "in", "on", "of", "for"}
REL = {"who", "which", "that"}
AUX = {"be", "is", "are", "was", "were", "been", "being", "have", "has", "had", "do", "does", "did"}


class NltkPosBackend:
    """Only POS data required; no WordNet dependency for AMB02 alone."""
    def __init__(self):
        try:
            import nltk
            nltk.pos_tag(["test"], lang="eng")
        except (ImportError, LookupError) as exc:
            raise RuntimeError(
                "AMB02 requires NLTK and the English POS tagger. Run "
                "python -m pip install -r requirements-nlp.txt; then "
                "python -m nltk.downloader averaged_perceptron_tagger_eng"
            ) from exc
        self.nltk = nltk
        self.metadata = {"nltk_version": nltk.__version__}

    def tag(self, tokens):
        return [tag for _, tag in self.nltk.pos_tag(tokens, lang="eng")]


@dataclass(frozen=True)
class SyntacticCandidate(VaguenessCandidate):
    syntax_pattern: str
    pos_sequence: tuple
    attachment_hypotheses: tuple


def _np_forward(tags, start):
    """Conservative NP: optional determiners/adjectives, then one or more nouns."""
    i = start
    while i < len(tags) and tags[i] in NP_PREFIX:
        i += 1
    noun_start = i
    while i < len(tags) and tags[i] in NOUN:
        i += 1
    return i if i > noun_start else None


def _np_backward(tags, end):
    """Find an NP ending immediately before end; return inclusive start."""
    i = end - 1
    if i < 0 or tags[i] not in NOUN:
        return None
    while i >= 0 and tags[i] in NOUN:
        i -= 1
    while i >= 0 and tags[i] in NP_PREFIX:
        i -= 1
    return i + 1


class SyntacticDetector:
    def __init__(self, rules, backend=None):
        self.rules = list(rules)
        self.backend = backend if backend is not None else NltkPosBackend()

    def detect(self, text):
        tokens = list(TOKEN_PATTERN.finditer(text))
        if not tokens:
            return []
        words = [m.group() for m in tokens]
        lower = [w.casefold() for w in words]
        tags = self.backend.tag(words)
        if len(tags) != len(tokens):
            raise RuntimeError("POS tagger returned a different number of tokens")
        hits = []

        def piece(start, end):
            return text[tokens[start].start():tokens[end-1].end()]

        def emit(rule, start, end, hypotheses):
            if start >= end:
                return
            hits.append(SyntacticCandidate(
                rule_id=rule["id"], ambiguity_type="AMB02", dimension=rule["dimension"],
                span=piece(start, end), span_start=tokens[start].start(), span_end=tokens[end-1].end(),
                explanation=rule["explanation"], missing_criterion=None, impact=rule["impact"],
                clarification_question=rule["clarification_question"],
                syntax_pattern=rule["pattern"],
                pos_sequence=tuple(f"{words[i]}/{tags[i]}" for i in range(start, end)),
                attachment_hypotheses=tuple(hypotheses),
            ))

        for rule in self.rules:
            pattern = rule["pattern"]
            if pattern.startswith("coordination"):
                for cc, word in enumerate(lower):
                    if word not in rule["phrases"] or tags[cc] != "CC":
                        continue
                    left = _np_backward(tags, cc)
                    right_end = _np_forward(tags, cc + 1)
                    if left is None or right_end is None:
                        continue
                    first, second = piece(left, cc), piece(cc + 1, right_end)
                    if pattern == "coordination_leading":
                        j = left
                        while j < cc and tags[j] in {"DT", "PRP$", "PDT", "CD"}:
                            j += 1
                        start_adj = j
                        while j < cc and tags[j] in ADJECTIVE:
                            j += 1
                        if j == start_adj:
                            continue
                        modifier = piece(start_adj, j)
                        emit(rule, left, right_end, [
                            f'"{modifier}" describes only the first noun phrase ("{first}").',
                            f'"{modifier}" describes both "{first}" and "{second}".',
                        ])
                    elif right_end < len(tokens):
                        modifier_start = right_end
                        modifier_end = None
                        if lower[modifier_start] in PP:
                            modifier_end = _np_forward(tags, modifier_start + 1)
                        elif lower[modifier_start] in REL:
                            # Narrow relative clause cue: relative word + verb/modal,
                            # capture until punctuation/conjunction, capped at 8 following tokens.
                            k = modifier_start + 1
                            if k < len(tags) and (tags[k].startswith("VB") or tags[k] == "MD"):
                                while k < min(len(tags), modifier_start + 9) and tags[k] != "CC" and words[k] not in {".", ",", ";", ":", "!", "?", ")", "]"}:
                                    k += 1
                                modifier_end = k
                        if modifier_end is None or modifier_end <= modifier_start + 1:
                            continue
                        modifier = piece(modifier_start, modifier_end)
                        emit(rule, left, modifier_end, [
                            f'"{modifier}" modifies only the second noun phrase ("{second}").',
                            f'"{modifier}" modifies both "{first}" and "{second}".',
                        ])
            elif pattern == "verb_object_pp":
                for v, tag in enumerate(tags):
                    if not tag.startswith("VB") or lower[v] in AUX:
                        continue
                    object_end = _np_forward(tags, v + 1)
                    if object_end is None or object_end >= len(tokens):
                        continue
                    if lower[object_end] not in rule["phrases"]:
                        continue
                    pp_end = _np_forward(tags, object_end + 1)
                    if pp_end is None:
                        continue
                    obj, pp = piece(v + 1, object_end), piece(object_end, pp_end)
                    emit(rule, v, pp_end, [
                        f'"{pp}" describes the object ("{obj}").',
                        f'"{pp}" specifies how the action "{words[v]}" is performed.',
                    ])
        unique = {(h.rule_id, h.span_start, h.span_end): h for h in hits}
        return sorted(unique.values(), key=lambda h: (h.span_start, h.span_end, h.rule_id))
