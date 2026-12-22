# Week 5 – Rule-based NLP v0.5 (six candidate categories)

## Additions
- AMB03 semantic scope: SEM001 distributive quantifier (each/every) with indefinite entity; SEM002 negation over coordinated expressions; SEM003 mixed AND/OR within a bounded punctuation-delimited clause.
- AMB05 pragmatic/contextual cues: PRA001 calendar/time conventions, PRA002 operational applicability/trigger conditions, PRA003 external policies or conventions.
- Each candidate preserves the exact source span, rule ID, dimension, explanation, two interpretation hypotheses (templates), impact and clarification question. This is not formal logical parsing, context retrieval, verified alternative interpretation, or stakeholder-intent inference.
- Prior versions and all four earlier rule groups are preserved. AMB03/AMB05 themselves need no NLP dependencies, while the combined engine reuses the existing NLTK data for AMB01/AMB02.

## Limitations
SEM rules use bounded lexical patterns, not parse trees; they may capture unrelated connectives in one clause. For example, natural-language "A or B ... and C" may join an action rather than Boolean conditions. Parenthesized mixed connectives and certain explicit qualifiers are skipped heuristically, not proven clear. The quantifier rule can miss other quantifier scopes. PRA phrases flag contexts for verification, not merely missing detail as confirmed ambiguity; a supplied calendar, policy, or explicit definition may resolve the issue. The interpretation hypotheses are generic alternatives, not necessarily plausible for the particular requirement. Neither no signal nor a signal is a definitive ambiguity decision.

## Run (no new dependencies if v0.4 worked)
```bash
python -m unittest discover -s tests -v
python scripts/run_rule_based.py --types AMB03 AMB05 --text "Every department shall have access to a report during business hours."
python scripts/run_rule_based.py --input data/processed/PURE_Processed.xlsx --output results/rule_based/PURE_ALL_v05.xlsx
```

The combined output contains all six categories. `Candidates` includes `interpretation_pattern` and JSON `interpretation_hypotheses` for AMB03/AMB05. `Predictions` has per-type candidate counts and binary candidate-presence indicators. Use a different output path for reruns. To reproduce v0.4 choose `--rules configs/ambiguity_rules_v04.yaml`.

## Development checks
On 995 requirements using the previous PURE output text, the new modules flagged 61 AMB03 records (67 cues) and 5 AMB05 records (5 cues); prior exact AMB04/AMB06 spans matched v0.4. The full six-type pipeline has a fixture-backed test; real NLTK/WordNet resource integration must be confirmed on the Mac. Local test result: 48 successful, 2 skipped because NLTK data could not be downloaded in this environment. Counts are exploratory, not evaluation metrics. No tuning or performance claims on independent test data.

## Next stage
Freeze v0.5 as a candidate-only baseline after verification; complete independent human labels and leakage checks. Build LLM-only inference with the existing annotation schema, then a hybrid that passes candidate evidence alongside the same requirement text and lets the model also detect missed issues. Compare the methods on the same scope and untouched gold labels; separately evaluate explanations.
