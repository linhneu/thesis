# Week 5 – Rule-based NLP v0.2

## Scope
Version 0.2 extends the phrase-level AMB06 vagueness baseline with AMB04 referential candidate detection. This is an exploratory cue detector, not coreference resolution or a semantic ambiguity classifier. All findings remain hypotheses pending human/LLM verification.

## Changes from v0.1
- Preserve `configs/ambiguity_rules.yaml` (v0.1.0) for reproducing the first run.
- New default `configs/ambiguity_rules_v02.yaml`: match "about" only before a supported numerical expression. This excludes topic uses ("information about users") but still misses some approximations and can match non-approximation uses before numerical identifiers.
- Add phrases such as "clearly readable", "normal reading distance", "small number of", and "rugged". These are development hypotheses derived from the initial PURE inspection, not results from a held-out test.
- New referential rules REF001 (personal), REF002 (possessive), REF003 (demonstrative). A narrow clause-initial dummy-it guard excludes patterns like "It shall be possible to ...". Demonstratives such as "that" are omitted to avoid common conjunction/relative uses. Pronouns with clear antecedents can still be flagged, and non-pronominal references can be missed.
- Preserve exact span text and offsets, with separate per-type workbook counts and predictions. Empty or unevaluated types are blank. A candidate-presence prediction is not ground truth.

## Run
```bash
python -m unittest discover -s tests -v
python scripts/run_rule_based.py --text "The manager shall notify the customer when they respond quickly."
python scripts/run_rule_based.py --input data/processed/PURE_Processed.xlsx --types AMB06 --output results/rule_based/PURE_AMB06_v02.xlsx
python scripts/run_rule_based.py --input data/processed/ReqEval_Processed.xlsx --types AMB04 --output results/rule_based/ReqEval_AMB04_v02.xlsx
python scripts/run_rule_based.py --input data/processed/PURE_Processed.xlsx --output results/rule_based/PURE_AMB04_AMB06_v02.xlsx
```

For legacy behavior use `--rules configs/ambiguity_rules.yaml --types AMB06` and a fresh output name. The original v0.1 commit is also preserved in Git history.

## Evaluation protocol
Use a separate untouched test set after freezing the taxonomy and rules. The PURE v0.1 output has been inspected to refine rules, so it is development evidence only. ReqEval provides record-level nocuous/innocuous judgments scoped to marked referential expressions, not gold labels for every pronoun. Do not calculate precision/recall/F1 directly by comparing the presence of any candidate to those judgments. For a target-conditioned experiment, align predictions to marked spans, preserve records with multiple spans and their record-level labels, and independently verify actionability. For a free detection experiment obtain human annotations of all relevant spans. Run blind predictions without target markers, gold spans or labels. Keep results separate from original data and do not train/tune on the final evaluation set.
