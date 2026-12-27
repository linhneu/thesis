# Hybrid v1.1 — candidate verification (development experiment)

Hybrid v1.0 on the 50 PURE pilot records produced 50/50 valid outputs, 42 positives and 67 issues. All 38 rule-positive records were hybrid-positive; 62/67 issues had same-type overlap with supplied candidate spans. Several dictionary readings were implausible in railway requirements. These observations motivate candidate anchoring mitigation; they do not prove misclassification rates.

v1.1 uses one model call per requirement. It removes WordNet definitions from prompt hints (retained in the audit data), and explicitly prompts contextual verification of each supplied candidate. A generated candidate_reviews array contains one ACCEPT/REJECT/UNCERTAIN verdict and a short contextual reason for every supplied ID. Schema validation rejects missing, duplicate or unknown IDs. After exact span correction, ACCEPT must correspond to a same-type overlapping final issue, and vice versa. This is positional/type consistency, not independent verification of semantic correctness. Reclassified issues can still be reported. A rejected candidate does not force a negative requirement. All requirements are processed, even with zero candidates. Omitted hints are NOT_SUPPLIED; invalid responses are UNAVAILABLE, not rejected. No new factual context, no gold labels or automatic retries.

Model, temperature, seed, token limits, annotation schema, span validation, sample selection and rules are unchanged. The generation schema is extended with reviews. The two changes (no definitions and explicit verification) are bundled; this comparison does not isolate their effects. Additional review generation can increase latency or invalid/truncated outputs. Same development sample, not independent evaluation.

    python -m unittest discover -s tests -p 'test_hybrid*.py' -v
    python scripts/run_hybrid.py --version 1.1 --text "The system shall respond quickly."
    caffeinate -i python scripts/run_hybrid.py --version 1.1 --input data/processed/PURE_Processed.xlsx --output data/processed/PURE_HYBRID_Pilot50_v02.xlsx --limit 50 --seed 123

The Excel adds Candidate_Reviews to the previous six sheets with review verdict and reason. Statistics counts each verdict and omitted/unavailable candidates. v1.0 remains selectable via --version 1.0. Unit tests use mock transport; Mac integration must be tested. Freeze the architecture after this development round and evaluate against independent human labels before claiming gains.
