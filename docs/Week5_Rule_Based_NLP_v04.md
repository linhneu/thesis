# Week 5 – Rule-based NLP v0.4 (syntactic candidate detection)

## Scope
Add AMB02 candidates to AMB01, AMB04 and AMB06. Retain previous versioned YAML. Use the already-installed NLTK English POS tagger and conservative shallow noun-phrase patterns, not a full dependency or constituency parser. This avoids adding a new model dependency on the current Mac environment.

## Rules
- SYN001: coordinated NPs followed by a limited PP or subject relative clause, e.g. "managers and employees with expired accounts". Attachment to the second NP or both NPs is a hypothesis to verify.
- SYN002: adjectival or participial premodifier followed by coordinated NPs, e.g. "approved users and managers". Modifier scope over the first or both NPs may differ.
- SYN003: verb + object NP + with-PP, e.g. "inspect the server with a camera". The with-phrase could describe the object or the means of the action.

The detector retains original character offsets, token/POS sequence, rule ID, attachment hypotheses, implementation impact, and clarification question. It flags candidates even if the context clearly selects one parse. The alternatives are templated hypotheses, not verified grammatically or semantically valid readings. The simple NP recognizer misses compound structures, coordination with commas, many relative clauses and other parse ambiguities. It can also mistake adjacent nouns, participles and prepositions for the targeted structure. The original six-category guideline separates syntactic attachment from logical quantifier/negation scope (AMB03).

## Setup
If v0.3 is already running, no new dependencies or downloads are required.
AMB02 alone needs only NLTK and the English POS tagger. AMB01 additionally requires WordNet.
```bash
python -m unittest discover -s tests -v
python scripts/run_rule_based.py --types AMB02 --text "The system shall notify managers and employees with expired accounts."
python scripts/run_rule_based.py --types AMB02 --input data/processed/PURE_Processed.xlsx --output results/rule_based/PURE_AMB02_v04.xlsx
python scripts/run_rule_based.py --input data/processed/PURE_Processed.xlsx --output results/rule_based/PURE_AMB01_AMB02_AMB04_AMB06_v04.xlsx
```
Reproduce v0.3 by using `--rules configs/ambiguity_rules_v03.yaml`. Results must have a fresh output path.

## Workbook
Candidates adds `syntax_pattern`, `pos_sequence` and `attachment_hypotheses` (JSON for sequences). Predictions contains per-type counts and binary candidate proxies. The statistical POS tagger gives evidence for the rule matcher; it does not supply a parse tree. Do not interpret the candidate flag as confirmed ambiguity, or measure classification accuracy without an independent AMB02 annotation set.

## Tests
34 tests passed locally using fixtures for POS/WordNet dependent rule logic. Two live-resource integration tests were skipped because the environment could not download the NLTK resources using the standard downloader. Run all 36 tests on the Mac with the data installed. The existing AMB01, AMB04 and AMB06 rules are unchanged.
