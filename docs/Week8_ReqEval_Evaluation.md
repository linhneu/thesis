# ReqEval benchmark — frozen AMB04 development candidate

## Scope and provenance

Source: [NLP4RE ReqEval dataset and annotation protocol](https://github.com/frieden84/nlp4re-reqeval), CC BY 4.0; [shared task](https://nlp4re.github.io/2020/reqeval.html).
The released repository defines NOCUOUS as at least one annotator finding the pronoun ambiguous, or annotators disagreeing about its antecedent; INNOCUOUS means agreement on an antecedent. The labels concern the marked reference, not all ambiguity in the sentence. This study evaluates target-overlap AMB04 detection as a proxy for the original nocuous-risk detection task, not resolution and not general six-category gold accuracy.

Checked the existing processed workbook: 212 records, 198 unique normalized sentences; training 139 (73 NOCUOUS, 66 INNOCUOUS), test 73 (41 NOCUOUS, 32 INNOCUOUS). Eight records have multiple marked spans, including one test record with three. Preserve row-level label and count any overlap with its marked spans; do not invent independent labels for individual mentions. Two normalized test sentences overlap training; report 71-row sensitivity cohort alongside all 73. No exact case-insensitive whitespace-normalized test sentence matches the available 995 PURE rule predictions or 50 PURE pilot sentences, but shared source documents and near duplicates remain possible. Prior rule experiments on ReqEval mean this is not proof of a completely untouched benchmark; freeze current versions and do not optimize against test outcomes.

## Protocol

Input is only unmarked requirement text and ID. No original tag, reference label, antecedent or training row enters inference. Rule baseline v0.5.0, AMB04 only (independent detector); LLM-only v0.2 and Hybrid v1.2 frozen, full six-category prompts, same qwen2.5:7b-instruct digest. Only AMB04 spans contribute to scores. Prediction positive if any AMB04 span overlaps a marked target by at least one character, otherwise negative for valid binary outputs. Offsets are zero-based half-open. Inference unavailable/uncertain is never negative; compare common valid records plus per-method available metrics and coverage. Additional single-target-only sensitivity cohort. Predictions on unmarked pronouns are not scored as false positives by this benchmark. Explanation quality and antecedent resolution need separate evaluation.

## Reproduce from repository root (Mac)

```sh
source .venv/bin/activate
python scripts/evaluate_reqeval.py prepare --reference data/processed/ReqEval_Processed.xlsx --output data/processed/ReqEval_Test_Blind.xlsx
python scripts/run_rule_based.py --types AMB04 --input data/processed/ReqEval_Test_Blind.xlsx --output results/rule_based/ReqEval_Test_Rule_v05.xlsx
caffeinate -i python scripts/run_llm.py --version 0.2 --input data/processed/ReqEval_Test_Blind.xlsx --output data/processed/ReqEval_Test_LLM_v02.xlsx --limit 0
caffeinate -i python scripts/run_hybrid.py --version 1.2 --input data/processed/ReqEval_Test_Blind.xlsx --output data/processed/ReqEval_Test_Hybrid_v12.xlsx --limit 0
python scripts/evaluate_reqeval.py evaluate --reference data/processed/ReqEval_Processed.xlsx --rule results/rule_based/ReqEval_Test_Rule_v05.xlsx --llm data/processed/ReqEval_Test_LLM_v02.xlsx --hybrid data/processed/ReqEval_Test_Hybrid_v12.xlsx --output-dir results/evaluation_reqeval_v01
```

Run LLM and Hybrid sequentially (not simultaneously on 16GB Mac). If interrupted, rerun same command with --resume; don't change model, version, output or input. The evaluator requires all test IDs in each file, even invalid outputs; output directory must be new.

## Initial baseline verification

A local implementation check on the full existing 73 test records returned TP=40, TN=3, FP=29, FN=1, precision=0.5797, recall=0.9756, F1=0.7273, accuracy=0.5890, coverage=100%. This is candidate-risk agreement against original human labels, not six-type accuracy or proof of method superiority. LLM/Hybrid actual inference pending on user Mac. Freeze protocol before examining comparative results. All three results must be evaluated on common available records for like-for-like comparison.
