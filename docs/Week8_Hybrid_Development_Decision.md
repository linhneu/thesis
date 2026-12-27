# Development decision — retain Hybrid v1.2
Date: 2026-12-27. Status: accepted for further development, not a final model-selection or accuracy claim.

## Decision
Hybrid v1.2 remains the default development candidate (`scripts/run_hybrid.py --version 1.2`). Preserve Rule-based 0.5.0, LLM-only 0.2, Hybrid 1.0, 1.1, 1.2 and 2.0 as experiment variants. Do not delete or overwrite prior results/checkpoints. No algorithm or default change is needed.

## Evidence
All comparisons below use the PURE development pilot with ChatGPT-proposed AI_DRAFT labels. This reference is not independent human ground truth. Of 50 requirements, 6 have reference U. For all four methods (Rule-based, LLM-only, v1.2 and v2.0), 32 rows have binary reference and binary predictions from every method. Scores on this common cohort are exploratory agreement, rounded to three decimals.

| Method | TP | TN | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Rule-based 0.5.0 | 10 | 5 | 12 | 5 | 0.455 | 0.667 | 0.541 |
| LLM-only 0.2 | 11 | 11 | 6 | 4 | 0.647 | 0.733 | 0.688 |
| Hybrid v1.2 | 14 | 4 | 13 | 1 | 0.519 | 0.933 | 0.667 |
| Hybrid v2.0 | 14 | 3 | 14 | 1 | 0.500 | 0.933 | 0.651 |

On all 50 processed rows, v1.2 has 49 structurally valid results (98%) and takes 1,446.536 s aggregate processing time. v2.0 has 37 structurally valid results (74%), 13 invalid outputs, 1,111.777 s additional verification time and 2,558.313 s combined stage-1 + stage-2 processing time. The v2.0 validation errors comprise ten repeated-span offset failures, one non-verbatim span, one missing vagueness criterion, and one insufficient distinct-interpretations error. The 68 stage-1 issues were all supplied for verification: 39 same-type span overlap transitions, 29 unavailable due to invalid outputs, zero supplied issues with no same-type overlap in a valid output. There are two new issues without same-type stage-1 overlap. These are positional observations, not proof of semantic agreement.

## Rationale and limitations
v1.2 is the more practical hybrid candidate on this pilot: it produces substantially more usable structured outputs, takes less time, and has slightly higher draft-relative F1 with equal recall on the common subset. LLM-only has the highest draft-relative F1 on this subset, so the pilot does not establish superiority of the hybrid method. v2.0 remains a valid negative development result; no effort should tune the algorithm against unverified AI labels alone.

## Next milestone
1. Freeze v1.2 code, prompt, rule and model hashes as the development baseline. Keep model variants intact.
2. Validate the annotation protocol with human reviewers. Use independently annotated held-out requirements (grouped by source document; remove cross-source duplicates). Resolve disagreements after independent review, report inter-annotator agreement and exclude uncertain/unavailable predictions transparently.
3. Inspect ReqEval original labels, annotated spans and train/test split before any mapping. Referential NOCUOUS/INNOCUOUS labels are not automatically equivalent to all six ambiguity categories or binary whole-requirement ambiguity. Document task-aligned mapping and evaluation coverage; use the official split without tuning on test labels.
4. Evaluate Rule-based, LLM-only and frozen v1.2 on the same independently reviewed samples, reporting coverage, detection, type-level agreement, explanation quality and latency. Analyze errors before deciding whether to implement another method variant. App prototype can integrate the frozen v1.2 as a provisional detection aid with human review, not automated ground truth.

See Week8_Evaluation_Pilot_v01.md and Week8_Hybrid_v20.md for protocols. Pilot outputs: PURE_HYBRID_Pilot50_v03.xlsx and PURE_HYBRID_Pilot50_v04.xlsx; reference: PURE_Annotation_Pilot50_AI_Draft.xlsx. Source artifacts are not included in this commit.
