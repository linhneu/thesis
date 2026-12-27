# Hybrid v2.0 — requirement-local verification (development protocol)

## Error analysis motivating the experiment

On the 42 common, binary-coded rows, hybrid v1.2 had draft-relative TP=17, FP=20, FN=1, TN=4. These counts compare against AI_DRAFT, not verified ground truth. Per-type disagreements: AMB01 21 extra, AMB04 15 extra, AMB03 7 extra, AMB02 4 extra, AMB06 1 extra; missing draft types: AMB06 7, AMB02 3, AMB05 2. Counts are requirement/type indicators, and multiple types may occur on one requirement.

Inspection of the development output found a software-driver reading in a group radio call, equivalent meanings of "run" on browsers, a dummy "It" treated as a referential ambiguity, and a system treated as a possible antecedent of "he" in an explicit notification to the user. A missed draft-positive environmental tolerance requirement contained an undefined qualifier despite a quantified rain condition elsewhere. These motivate domain-local plausibility, material difference, concrete antecedents and independent whole-sentence checks; they are not proof that all disagreements are model errors.

## Method

1. Use the already generated complete v1.2 workbook as stage 1. Validate exact IDs, source text, spans and sample fingerprint. Retain the stage-1 file hash. No reference/annotation file is read.
2. With the same Qwen model, options and final annotation schema, supply only the original requirement and compact previously proposed type/span pairs (1800-byte maximum). Omit prior explanations, overall label, dictionary senses and candidate verdicts. A new verification prompt requires two contextually plausible and materially distinct readings (or a missing measurable criterion for vagueness).
3. Produce a fresh annotation for **every** requirement including stage-1 negatives and invalid outputs. Stage-1 invalid outputs have no hypotheses; stage 2 still analyzes the original requirement. Unsuccessful stage-2 output is not replaced with stage-1 output or silently made negative.
4. Audit stage-1/final same-type positional overlap, unmatched proposals and new issues. Overlap is positional, not proof of semantic retention or rejection. Record whether a prior issue was supplied to the verifier. Retain original rule traces from stage 1.

This is a two-pass algorithm, but an existing stage-1 run can be reused to avoid repeating inference. The workbook's elapsed_seconds values measure the extra verification pass. combined_elapsed_seconds adds the earlier cached generation time, for correct end-to-end comparisons (not only cached verification latency).

The word context refers to the wording within the selected requirement, not retrieval of document context. This is not RAG or stakeholder validation. The verifier is the same model, so errors can be correlated; there is no claim of independent verification. The prompt and additional pass are bundled changes. Later isolate the contribution of previous hypotheses using an otherwise identical no-hypothesis verifier and compare on the same held-out human-reviewed sample. Pilot results only guide development; no expected accuracy improvement is assumed.

## Run locally

    python scripts/run_hybrid_v2.py --stage1 data/processed/PURE_HYBRID_Pilot50_v03.xlsx --input data/processed/PURE_Processed.xlsx --output data/processed/PURE_HYBRID_Pilot50_v04.xlsx --limit 50 --seed 123 --check-only
    caffeinate -i python scripts/run_hybrid_v2.py --stage1 data/processed/PURE_HYBRID_Pilot50_v03.xlsx --input data/processed/PURE_Processed.xlsx --output data/processed/PURE_HYBRID_Pilot50_v04.xlsx --limit 50 --seed 123

The first command validates the cached sample without calling Ollama. Resume the second command with --resume if stopped. Use a new output path for every distinct experiment.

Output: Predictions, Issues, Statistics, Run_Config, Rule_Candidates, Evidence_Links, Verification_Transitions. To compare v2.0 against the same rule and LLM baselines, run evaluate_pilot.py with v04.xlsx as --hybrid and a new output directory. Compare fixed common IDs across v1.2/v2.0, not just cohort-specific F1; also report unavailable predictions and draft-relative type metrics. Final testing requires independently reviewed reference labels.
