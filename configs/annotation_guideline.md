# Annotation Guideline v1.0 (draft)

## Scope
Evaluate the original requirement text in isolation first. Positive means at least one actionable ambiguity or vagueness that can affect design, implementation or testing. Negative means none identified within this scope; it does not certify overall requirement quality. U means unable to decide. Then assess context separately. Never invent stakeholder intent.

| Code | Type | Decision rule | Illustrative example |
|---|---|---|---|
| AMB01 | Lexical | A word has multiple plausible senses | check the balance |
| AMB02 | Syntactic | Alternative grammatical attachments or parses change meaning | notify managers and employees with expired accounts |
| AMB03 | Semantic | Alternative logical scope, quantification or relations remain after parsing | every department shall have access to a report |
| AMB04 | Referential | Multiple plausible referents for an expression | notify him (customer or administrator) |
| AMB05 | Pragmatic | Different plausible interpretations depend on unstated situational assumptions or communicative intent | operate during business hours (whose calendar?) |
| AMB06 | Vagueness | A boundary, threshold or criterion is underdetermined | respond quickly |

## Rules
1. Do not label from keywords alone. Show a material difference between plausible readings or identify an unspecified criterion.
2. Separate ambiguity from missing information, spelling, contradiction and non-atomicity; these are not automatically positive. Vagueness is included explicitly but reported separately.
3. Prefer the most specific category for each issue. Distinct issues can have distinct or repeated categories. For syntactic vs semantic, use AMB02 when different parses cause the ambiguity; AMB03 when logical scope differs without a necessary parse change. Use AMB04 for uncertain referents rather than AMB01. Use AMB06 for unclear thresholds; AMB05 for alternative contextual assumptions. Escalate borderline cases.
4. Preserve exact original text. Mark the smallest contiguous sufficient span (a clause when necessary). Offsets are zero-based Unicode code-point indices, end exclusive. The original text slice must equal span. If a span cannot be located reliably, return null offsets and request review.
5. For AMB01–05, provide at least two plausible readings; for AMB06, describe the missing criterion and optionally alternative hypothetical values, never as confirmed requirements.
6. Record concrete design, implementation or testing impact. If no material issue can be established, use 0 or U as appropriate.
7. Label 1 requires one or more issues; label 0 has no issues; U has no confirmed issues and requires a review note. Types equal the unique types in issues.
8. Assess context only after the isolated decision. Evidence must quote supplied context exactly and identify its source. Never use another project's context or fabricate evidence. Context must actually apply to the requirement.
9. NOT_SEARCHED = context assessment not performed; NOT_FOUND = supplied context assessed but no relevant evidence; PARTIAL = relevant evidence insufficient; RESOLVED = sufficient evidence with a supported resolved meaning. Supplied context is not necessarily exhaustive. Keep isolated label unchanged even when resolved.
10. Existing ReqEval and Replication labels are not automatically equivalent to this taxonomy. Hide existing labels from independent annotators. Preserve original labels separately.
11. LLM output is a proposal, not ground truth. Human review must be recorded separately; independent human test annotations must not see model proposals. Use a pilot to refine this draft before freezing the guideline.
