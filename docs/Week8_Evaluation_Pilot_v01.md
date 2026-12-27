# Evaluation pilot v0.1 — exploratory agreement with AI_DRAFT

The 50-row PURE development annotation is ChatGPT-proposed, pending human review. It is not an independent gold standard. This evaluator deliberately requires AI_DRAFT provenance and marks outputs accordingly. Do not treat these metrics as validated accuracy or use this development sample as a held-out test set. A separately human-reviewed reference and evaluation protocol are needed for the final experiment.

## Run from the repository root

Download the AI draft workbook into data/annotated. Adjust actual paths if the files are in another folder. The rule-only workbook may contain the entire PURE dataset; evaluation selects the 50 IDs from the reference. LLM_ONLY and HYBRID must contain exactly the reference IDs. Each workbook must have the same original text per matched ID. Model digest, options, data hash, seed, annotation schema, and rule version are checked for the relevant methods. No model calls, no Ollama instance, no reprocessing.

    python scripts/evaluate_pilot.py --reference data/annotated/PURE_Annotation_Pilot50_AI_Draft.xlsx --rule data/processed/PURE_ALL_v05.xlsx --llm data/processed/PURE_LLM_Pilot50_v02.xlsx --hybrid data/processed/PURE_HYBRID_Pilot50_v03.xlsx --output-dir results/evaluation_pilot50_ai_v01

The destination must not already exist. CSV uses UTF-8 BOM for Excel; JSON retains exact text. Input hashes are included for reproducibility. Formula-like strings are escaped in CSV exports.

## Outputs

- metrics.csv: requirement-level confusion matrix counts and precision/recall/F1/accuracy in two cohorts. COMMON_BINARY includes only references 0/1 with binary predictions from all three methods (primary fair comparison). METHOD_AVAILABLE_BINARY includes all binary predictions from the individual method. Reference U and unavailable prediction statuses are audited, never converted to 0. Metrics are fractions; undefined values are blank/null. Coverage is reported separately.
- per_type_metrics.csv: per-category multilabel metrics and pooled micro scores on the same cohorts. Rows are requirement-by-type indicator comparisons, not span matching. No inference about explanation quality. No-positive reference categories have undefined recall.
- details.csv: one row per requirement/method, draft labels/types and predictions, relative disagreement, error and consistency status. review_queue.csv retains binary disagreements, type disagreements, unavailable statuses, reference U and hybrid CONFLICT cases. TP/TN/FP/FN mean relative to AI_DRAFT only.
- report.json: configurations, file hashes, eligible IDs, metrics and full detail for machine-readable analysis.

## Initial development results (PURE Pilot50)

AI draft: 19 positive, 25 negative, 6 U. LLM-only and Hybrid each have one invalid output on different known-reference IDs. COMMON_BINARY contains 42 rows, of which 18 are draft-positive and 24 draft-negative.

| Method | TP | TN | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Rule-based 0.5.0 | 13 | 5 | 19 | 5 | 0.406 | 0.722 | 0.520 |
| LLM-only 0.2 | 13 | 13 | 11 | 5 | 0.542 | 0.722 | 0.619 |
| Hybrid 1.2 | 17 | 4 | 20 | 1 | 0.459 | 0.944 | 0.618 |

Hybrid increases draft-relative recall and reduces missed draft-positive records, at the expense of precision. F1 is approximately unchanged compared to LLM-only. AMB01 has no draft positives in this common cohort; Hybrid predicts 21 AMB01 positives, so all are disagreements against the draft and recall is undefined. Human validation is required before interpreting these as true false positives. Potential next development experiment: reduce anchoring via contextual rejection with separately evaluated evidence. Freeze and assess on independent data after development.
