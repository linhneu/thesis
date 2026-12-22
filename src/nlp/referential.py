"""AMB04 surface cues: personal, possessive and demonstrative references."""
import re

from .vagueness import VaguenessDetector


class ReferentialDetector(VaguenessDetector):
    """Detect reference expressions, not resolve coreference or assert ambiguity."""

    def _accept(self, text, match, rule):
        # Avoid a narrow set of common expletive "it" constructions.
        # Do not suppress normal subject pronouns, or guess their antecedents.
        if rule.get("skip_dummy_it") and match.group().casefold() == "it":
            prefix = text[:match.start()].rstrip()
            clause_start = not prefix or prefix.endswith((".", "!", "?", ";", ":"))
            dummy = re.match(
                r"\s+(?:is|was|(?:shall|should|must|may|will|can|could)\s+be)"
                r"\s+(?:not\s+)?(?:possible|necessary|required|recommended|desirable|"
                r"important|expected|advisable)\s+(?:to|that)\b",
                text[match.end():], re.IGNORECASE,
            )
            if clause_start and dummy:
                return False
        return super()._accept(text, match, rule)
