# LLM-only baseline v0.2 (development pilot)

## Motivation from pilot 10 v0.1
On 10 randomly selected PURE records (seed 42), 9 valid responses: 8 negative, 1 positive with 2 issues, 1 invalid. Total measured time 91.722 s; mean 9.1722 s. PURE-001-0115 had invented context fields despite no context being supplied. This is an output-validity failure, not a negative prediction. The valid positive's two offsets were repaired. Rule-based candidate flags and LLM predictions disagreed on 5 of 9 valid records; neither is ground truth.

## Changes
- v0.2 generation schema omits context_evidence, resolution_status and resolved_meaning. Strictly validate generated JSON before adding deterministic protocol constants [], NOT_SEARCHED, null respectively. Then validate the full original annotation schema and span/semantic constraints. Unexpected context fields are rejected, not silently overwritten.
- New prompt reviews all six categories and all clauses; requires distinct material readings or missing acceptance criteria. Same taxonomy and original final schema, no NLP candidate signals, no context, no labels, no retry.
- Same Ollama model and decoding settings. Record both final schema and generation schema hashes. Raw model response remains separate from enriched annotation; no substantive predictions are added by the application.
- Default CLI version is 0.2; --version 0.1 retains the original prompt/schema/settings for replication.

## Run same pilot
    python -m unittest discover -s tests -p 'test_llm*.py' -v
    python scripts/run_llm.py --version 0.2 --text "The system shall respond quickly."
    caffeinate -i python scripts/run_llm.py --version 0.2 --input data/processed/PURE_Processed.xlsx --output data/processed/PURE_LLM_Pilot10_v02.xlsx --limit 10 --seed 42

Resume with the identical command plus --resume. Use new output names for new runs. Compare selected IDs and data/model hashes with v0.1. Since the prompt was adjusted after viewing this development sample, it is not an independent test set. Do not claim improved precision/recall without human gold labels. Model integration and actual v0.2 quality must be verified locally on the Mac. Unit tests use mock transport.
