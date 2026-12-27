# Hybrid evidence-guided detection v1.0 (development pilot)

## Motivation
On the LLM-only v0.2 PURE pilot 50 (sample seed 123), 49 valid outputs, 27 positive, 22 negative, one invalid. Rule-only v0.5 flagged 38/50. On 49 jointly valid records the methods agree on 27 (55.1%): 21 positive and 6 negative; 16 rule-only signals and 6 LLM-only positives. Neither is ground truth. This motivates a testable evidence-guided hybrid, not a proven improvement.

## Method
Run all six rule modules first, retaining every candidate with exact original offsets. Build compact hints (type, rule ID, span and offsets; up to two abbreviated WordNet definitions where available). Supply them as data, never as ground truth or document context. Select in deterministic round-robin order across types with a maximum additional 1800 serialized bytes and the same conservative context guard as LLM-only. All omitted hints and exact supplied hints remain traceable. Run the LLM on the full original requirement even when no rules match; no rule gate. The prompt asks the model to reject unjustified candidates, consider different classifications, and find independent issues. A rule failure is an error, never a zero. Use the same LLM v0.2 generation/final schemas, model, decoding parameters, offset repair and validation.

Post-hoc link every valid LLM issue to supplied rule spans by interval overlap and type: SAME_TYPE_OVERLAP, OTHER_TYPE_OVERLAP, NO_SUPPLIED_OVERLAP. These are positional associations only, not verified semantic confirmation or explicit model accept/reject decisions. The final label and types come from the validated LLM output, not a union/intersection of flags. Candidate trace retains supplied_to_llm and prompt_hint. No external context or label information.

## Run on Mac
    python -m unittest discover -s tests -p 'test_hybrid.py' -v
    python scripts/run_hybrid.py --text "The system shall respond quickly."
    caffeinate -i python scripts/run_hybrid.py --input data/processed/PURE_Processed.xlsx --output data/processed/PURE_HYBRID_Pilot50_v01.xlsx --limit 50 --seed 123

Use same input file and sampling algorithm as LLM-only v0.2; verify IDs/text/hash and model/backend metadata when comparing. Use --resume on exactly the same command; checkpoints preserve all attempted records including errors. Output workbook adds Rule_Candidates and Evidence_Links sheets to the four existing sheets. Timing includes rules, evidence and LLM. Prompt and rule configuration hashes are recorded. Real NLTK resources and Ollama are needed on the Mac; unit tests use mocked backend/transport. Long texts/hints may be omitted or rejected by the conservative guard; trace counts and statuses. Test sample has been inspected and is development-only. For final comparison freeze settings and use independently annotated held-out data grouped by document; avoid overlapping PURE and Replication data. No claims of accuracy gains until evaluation.

Dry evidence-budget check using the already-exported v0.5 candidate workbook for the same 50 development inputs: 96 candidates, 93 supplied and 3 omitted, no input exceeding the conservative byte guard. This is not a live hybrid inference run.
