# LLM-only baseline v0.1 (local pilot)

This baseline predicts isolated ambiguity using the existing six-category annotation guideline and schema. It does not read rule-based candidates, existing labels or other document context. It uses Ollama's local HTTP API at 127.0.0.1:11434 with structured JSON. No external API key is required. Model proposals are not human ground truth.

## macOS setup

From THESIS (feature/rule-based-nlp):
- Activate .venv and install requirements-llm.txt.
- Start Ollama if not running (ollama serve in a separate terminal).
- ollama pull qwen2.5:7b-instruct
- ollama list

Smoke test:
    python scripts/run_llm.py --text "The system shall respond quickly."

Pilot (10 deterministic random records, seed 42):
    python scripts/run_llm.py --input data/processed/PURE_Processed.xlsx --output data/processed/PURE_LLM_Pilot10_v01.xlsx --limit 10

Use the identical command with --resume to continue after interruption. On a fresh run choose a new output filename. Checkpoint JSONL files under checkpoints/ are ignored by Git. Do not edit them or run concurrent writers for the same output. They preserve raw model responses, including failed/invalid rows. Resume skips already attempted records, including errors; for a fresh retry use another output name.

## Output

- Predictions: one row per attempted requirement, label 0/1/U only on valid output, raw response, error, timing, token counts, per-type flags.
- Issues: one row per confirmed model-proposed issue with exact span, offsets, explanation, readings, missing criterion and impact.
- Statistics: counts, not accuracy; errors/uncertainty are not negatives.
- Run_Config: model digest, Ollama version, prompt/schema/data hashes and generation options. Exact selected IDs in the checkpoint; attempted IDs in Predictions.

Settings: temperature 0, seed 42, context 12288, generation max 2048, keep_alive 2m. Conservative input byte-length guard may skip some requests; it is not an exact tokenizer. The local model can still make substantive mistakes even when the JSON passes validation. Exact unique span offsets may be repaired programmatically and are logged; ambiguous repeated offsets are rejected. No automatic model retry or external retrieval. JSON Schema and additional validation do not establish whether interpretations are actually plausible. Python dependency versions and model digest should be recorded for final experiments.

Do not run all 995 requirements before reviewing the pilot. Next: inspect invalid outputs, latency, explanation quality, and finalize the prompt/configuration before locked evaluation. Build hybrid later with the same settings and independent human gold labels. No F1/accuracy claim until gold labels exist. Integration with the actual Ollama model must be tested on the Mac; automated tests use mocked transport.
