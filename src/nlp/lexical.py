"""AMB01 candidates using a curated lemma shortlist and same-POS WordNet senses."""
from dataclasses import dataclass
from functools import lru_cache
import re

from .vagueness import VaguenessCandidate

TOKEN_PATTERN = re.compile(r"\w+(?:['’]\w+)?|[^\w\s]", re.UNICODE)
POS_MAP = {"N": "n", "V": "v", "J": "a", "R": "r"}
RESOURCE_HELP = (
    "AMB01 requires NLTK and its English resources. Run: "
    "python -m pip install -r requirements-nlp.txt; then "
    "python -m nltk.downloader averaged_perceptron_tagger_eng wordnet"
)


class NltkBackend:
    def __init__(self):
        try:
            import nltk
            from nltk.corpus import wordnet
            from nltk.stem import WordNetLemmatizer
        except ImportError as exc:
            raise RuntimeError(RESOURCE_HELP) from exc
        self.nltk = nltk
        self.wordnet = wordnet
        self.lemmatizer = WordNetLemmatizer()
        try:
            # Check the actual resources before processing any requirement.
            nltk.pos_tag(["test"], lang="eng")
            wordnet.ensure_loaded()
        except LookupError as exc:
            raise RuntimeError(RESOURCE_HELP) from exc
        self.metadata = {"nltk_version": nltk.__version__, "wordnet_version": wordnet.get_version()}

    def tag(self, tokens):
        return [tag for _, tag in self.nltk.pos_tag(tokens, lang="eng")]

    @lru_cache(maxsize=4096)
    def lemma(self, token, pos):
        return self.lemmatizer.lemmatize(token, pos=pos)

    @lru_cache(maxsize=4096)
    def senses(self, lemma, pos):
        return tuple(
            {"id": synset.name(), "definition": synset.definition()}
            for synset in self.wordnet.synsets(lemma, pos=pos)
        )


@dataclass(frozen=True)
class LexicalCandidate(VaguenessCandidate):
    lemma: str
    pos_tag: str
    wordnet_sense_count: int
    wordnet_senses: tuple


class LexicalDetector:
    def __init__(self, rules, backend=None):
        self.rules = list(rules)
        self.backend = backend if backend is not None else NltkBackend()
        self.by_lemma_pos = {}
        for rule in self.rules:
            for lemma in rule["phrases"]:
                for pos in rule["allowed_pos"]:
                    key = (lemma.casefold(), pos)
                    if key in self.by_lemma_pos:
                        raise ValueError(f"Duplicate lexical lemma/POS: {key}")
                    self.by_lemma_pos[key] = rule

    def detect(self, text):
        if not isinstance(text, str):
            raise TypeError("requirement text must be a string")
        tokens = list(TOKEN_PATTERN.finditer(text))
        if not tokens:
            return []
        tags = self.backend.tag([t.group() for t in tokens])
        if len(tags) != len(tokens):
            raise RuntimeError("POS tagger returned a different number of tokens")
        hits = []
        for token, tag in zip(tokens, tags):
            pos = POS_MAP.get(tag[:1])
            original = token.group()
            if pos is None or not original.isalpha():
                continue
            # Do not treat acronyms such as IT or uppercase port identifiers as lower-case words.
            if len(original) > 1 and original.isupper():
                continue
            lemma = self.backend.lemma(original.casefold(), pos)
            rule = self.by_lemma_pos.get((lemma, pos))
            if rule is None:
                continue
            senses = self.backend.senses(lemma, pos)
            if len(senses) < rule["min_senses"]:
                continue
            hits.append(LexicalCandidate(
                rule_id=rule["id"], ambiguity_type="AMB01", dimension=rule["dimension"],
                span=original, span_start=token.start(), span_end=token.end(),
                explanation=rule["explanation"], missing_criterion=None, impact=rule["impact"],
                clarification_question=rule["clarification_question"], lemma=lemma, pos_tag=tag,
                wordnet_sense_count=len(senses), wordnet_senses=tuple(senses[:5]),
            ))
        return hits
