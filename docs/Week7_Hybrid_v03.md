# Hybrid v1.2 — non-destructive consistency audit

Development observation: the first two PURE Pilot50 v1.1 rows (PURE-001-0002 and PURE-001-0007) returned INVALID_OUTPUT because the candidate review conflicted with final same-type issue overlap. The raw responses have not been independently examined in this workspace.

v1.2 changes only the post-generation consistency policy. It retains the v1.1 prompt, generation schema, model settings, rule hints, and annotation validation (including exact spans, ID coverage, distinct IDs, and nonblank review reasons). A same-type overlap disagreement is recorded, not silently corrected. The original LLM verdict, reason, final annotation, and raw response are preserved. OK indicates a structurally valid final annotation and well-formed candidate reviews, not semantic correctness. A CONFLICT requires human review, and neither component is assumed correct. No retry or extra model call is introduced.

Predictions adds review_consistency and review_conflict_count; Candidate_Reviews adds consistency per supplied candidate. Statistics reports requirement-level consistency coverage and conflict candidate counts separately. NOT_APPLICABLE indicates no supplied candidates, UNAVAILABLE indicates invalid inference or rule error, NOT_SUPPLIED indicates an omitted hint. Invalid annotations and malformed candidate review ID coverage remain INVALID_OUTPUT; these are not assigned negative labels.

This is a protocol robustness change, not demonstrated accuracy improvement. Report strict v1.1 valid-output coverage and v1.2 structurally valid coverage plus conflict rate separately. Do not compare OK counts without noting the revised definition. Independent gold labels are still needed. Tests mock Ollama transport, not real inference.

    python -m unittest discover -s tests -p 'test_hybrid*.py' -v
    python scripts/run_hybrid.py --version 1.2 --text "The system shall respond quickly."
    caffeinate -i python scripts/run_hybrid.py --version 1.2 --input data/processed/PURE_Processed.xlsx --output data/processed/PURE_HYBRID_Pilot50_v03.xlsx --limit 50 --seed 123

Use a new output filename for v1.2. The v1.1 checkpoint is retained; cross-version resume is intentionally blocked. v1.0 and v1.1 remain available.
