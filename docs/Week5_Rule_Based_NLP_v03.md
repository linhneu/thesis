# Week 5 – Rule-based NLP v0.3 (lexical candidate detection)

## Objective
Add AMB01 to the v0.2 AMB04/AMB06 candidate pipeline. The old versioned YAML files remain available. AMB01 is deliberately limited to a curated list of software-requirements-related English nouns and verbs, not an exhaustive lexical ambiguity detector. These terms are development hypotheses, not a published or validated ambiguity lexicon.

## Method
1. Tokenize the original requirement with Unicode-aware regex and retain character offsets.
2. POS-tag the tokens with NLTK's English averaged-perceptron tagger.
3. Map Penn Treebank tags to WordNet POS and lemmatize with WordNet.
4. Match the lemma/POS combination against the curated list.
5. Query WordNet synsets of the same POS. Emit a candidate if at least two dictionary senses exist. Ignore all-uppercase multi-letter tokens to reduce acronym collisions.
6. Return exact span, lemma, POS tag, number of senses, up to the first five WordNet sense IDs/definitions, rule ID and a clarification question. The sense list is not ranked by context.

Multiple dictionary senses are necessary for this particular heuristic, not proof of actionable ambiguity. A word may be disambiguated by context (e.g. "account balance"), or have a technical meaning absent from WordNet. The tagger is statistical, and the final candidate decision is rule-based. No language model API is used.

## Setup and run
```bash
python -m pip install -r requirements-nlp.txt
python -m nltk.downloader averaged_perceptron_tagger_eng wordnet
python -m unittest discover -s tests -v
python scripts/run_rule_based.py --types AMB01 --text "The system shall display the current balance."
python scripts/run_rule_based.py --types AMB01 --input data/processed/PURE_Processed.xlsx --output results/rule_based/PURE_AMB01_v03.xlsx
python scripts/run_rule_based.py --input data/processed/PURE_Processed.xlsx --output results/rule_based/PURE_AMB01_AMB04_AMB06_v03.xlsx
```

The data download is a one-time step. AMB01 fails explicitly if resources are unavailable; AMB04/AMB06 can still run using `--types AMB04 AMB06`. The default config contains all three types. To reproduce v0.2 choose `--rules configs/ambiguity_rules_v02.yaml`.

## Evidence and evaluation
The Candidates sheet adds `lemma`, `pos_tag`, `wordnet_sense_count`, and JSON `wordnet_senses`. Statistics records the actual NLTK and WordNet versions. Unselected types and non-lexical evidence remain blank. These are candidate definitions rather than verified alternative interpretations. Do not equate polysemy with ambiguity or calculate precision and recall without independent AMB01 gold annotations.

## Verification
In development, 26 tests passed; one true NLTK-resource integration test was skipped because the standard resource download was blocked by the environment's network configuration. No bypass was attempted. Run all 27 tests on the target machine with NLTK resources available; do not treat a skipped integration test as a successful integration test.

## Technical references
- NLTK POS tagging: https://www.nltk.org/api/nltk.tag.pos_tag.html
- NLTK WordNet usage: https://www.nltk.org/howto/wordnet.html
- NLTK lemmatization: https://www.nltk.org/api/nltk.stem.WordNetLemmatizer.html
