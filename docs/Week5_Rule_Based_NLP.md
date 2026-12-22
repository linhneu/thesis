# Week 5 – Rule-based NLP: AMB06 candidate baseline

## Goal and scope
This first module searches English software requirements for lexical signals of vagueness. It implements only AMB06, not all six categories from `configs/annotation_guideline.md`. The seven rule families are exploratory hypotheses to be refined on development data, not verified rules from a published source. No LLM, network access or model download is required.

A candidate is not a confirmed ambiguity: e.g., "respond quickly, within 2 seconds" still matches even though the threshold may resolve the issue. Likewise, no signal does not mean a requirement is unambiguous. The binary `rule_prediction` is a candidate-presence proxy for a future AMB06-only baseline, not a gold label. Empty input is unscored. Use independent human AMB06 labels before calculating precision/recall/F1; never use ReqEval's referential labels or unverified replication labels as AMB06 truth.

## Method
1. Load versioned YAML rules and validate required fields.
2. Compile case-insensitive literal phrase patterns with word boundaries and flexible whitespace.
3. Match on the original `requirement_text` (not `normalized_text`).
4. Keep the longest overlapping candidate and preserve non-overlapping occurrences.
5. Return exact matched text and zero-based, end-exclusive Unicode offsets, rule ID, an explanation hypothesis, missing criterion, impact and clarification question.
6. Save results separately from the annotated or raw dataset.

The output deliberately uses `candidates` instead of `issues` and does not claim to conform to the LLM-specific annotation JSON Schema. A later hybrid module can consume these candidates, verify them against the requirement and supplied context, then return the validated annotation schema.

## Run locally
From repository root with Python 3.10+ and pandas, openpyxl, PyYAML installed (already in the existing dependency list):

```bash
python -m unittest discover -s tests -v
python scripts/run_rule_based.py --text "The system shall respond quickly and be easy to use."
python scripts/run_rule_based.py --input data/processed/PURE_Processed.xlsx --output results/rule_based/PURE_AMB06_v01.xlsx
```

To try Replication2026, replace the input with `data/processed/Replication2026_Processed.xlsx` and use a different output filename. ReqEval can be scanned as text but cannot evaluate AMB06. The script refuses to overwrite input or existing output; use a new output name for reruns.

## Workbook
- Predictions: one row per requirement, prediction/status and candidate count.
- Candidates: one row per matched span, including traceable rule ID and offsets.
- Statistics: counts, rules version and evaluated type.
- Original labels are not read as predictive input and not copied to the results.
- `source_row` is the row number in the input Excel worksheet, including header as row 1.

## Next steps
- Review false-positive and missed-issue examples using development data only; keep the held-out test set hidden.
- Add AMB04 referential candidate detection, then other taxonomy modules.
- Compare rule-only, LLM-only and hybrid on the same independently labeled evaluation set.
- Record rule versions and freeze the rules before assessing held-out performance.
