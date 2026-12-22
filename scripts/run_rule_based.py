"""Run the six-category ambiguity candidate baseline on a single sentence or a processed workbook."""
import argparse
import json
from pathlib import Path
import sys

import pandas as pd

# Supports invocation from the repository root or any working directory.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.nlp.detector import RuleBasedDetector, DEFAULT_RULES, SUPPORTED_TYPES

ID_COLUMNS = ("requirement_id", "record_id", "source_id")
CANDIDATE_COLUMNS = [
    "requirement_id", "source_row", "rule_id", "ambiguity_type", "dimension",
    "span", "span_start", "span_end", "explanation", "missing_criterion",
    "impact", "clarification_question",
    "lemma", "pos_tag", "wordnet_sense_count", "wordnet_senses",
    "syntax_pattern", "pos_sequence", "attachment_hypotheses",
    "interpretation_pattern", "interpretation_hypotheses",
]
PREDICTION_COLUMNS = [
    "requirement_id", "source_row", "requirement_text", "method", "rules_version",
    "evaluated_types", "candidate_status", "rule_prediction", "candidate_count",
    *[f"{t}_{field}" for t in SUPPORTED_TYPES for field in ("candidate_count", "rule_prediction")],
]


def run_workbook(detector, input_path, output_path, sheet="Requirements"):
    input_path, output_path = Path(input_path), Path(output_path)
    if output_path.suffix.lower() != ".xlsx":
        raise ValueError("Output must be an .xlsx workbook")
    if input_path.resolve() == output_path.resolve():
        raise ValueError("Output must not overwrite the input dataset")
    if output_path.exists():
        raise FileExistsError(f"Output already exists: {output_path}; choose another name")
    data = pd.read_excel(input_path, sheet_name=sheet, dtype=str, keep_default_na=False)
    id_col = next((col for col in ID_COLUMNS if col in data.columns), None)
    if id_col is None or "requirement_text" not in data.columns:
        raise ValueError("Expected requirement_id/record_id/source_id and requirement_text")
    if data[id_col].str.strip().eq("").any() or data[id_col].duplicated().any():
        raise ValueError(f"{id_col} must be nonempty and unique")
    predictions, candidates = [], []
    for row_number, (rid, text) in enumerate(
            data[[id_col, "requirement_text"]].itertuples(index=False, name=None), start=2):
        result = detector.detect(rid, text)
        hits = result.pop("candidates")
        result["evaluated_types"] = ",".join(result["evaluated_types"])
        result.update(source_row=row_number, candidate_count=len(hits))
        for t in SUPPORTED_TYPES:
            count = sum(h["ambiguity_type"] == t for h in hits)
            evaluated = t in detector.types and bool(text.strip())
            result[f"{t}_candidate_count"] = count if evaluated else None
            result[f"{t}_rule_prediction"] = int(bool(count)) if evaluated else None
        predictions.append(result)
        for hit in hits:
            row = {"requirement_id": rid, "source_row": row_number, **hit}
            for key in ("wordnet_senses", "pos_sequence", "attachment_hypotheses", "interpretation_hypotheses"):
                if key in row:
                    row[key] = json.dumps(row[key], ensure_ascii=False)
            candidates.append(row)
    summary = [
        ("method", "RULE_BASED"),
        ("evaluated_type", ",".join(detector.types)),
        ("rules_version", detector.version),
        ("input_file", input_path.name),
        ("input_sheet", sheet),
        ("total_records", len(predictions)),
        ("records_with_candidates", sum(p["candidate_status"] == "CANDIDATE_FOUND" for p in predictions)),
        ("records_without_signal", sum(p["candidate_status"] == "NO_SIGNAL" for p in predictions)),
        ("empty_text_records", sum(p["candidate_status"] == "EMPTY_TEXT" for p in predictions)),
        ("total_candidates", len(candidates)),
    ]
    summary.extend(sorted(detector.backend_metadata.items()))
    for t in detector.types:
        summary.extend([
            (f"{t}_records_with_candidates", sum(p[f"{t}_rule_prediction"] == 1 for p in predictions)),
            (f"{t}_total_candidates", sum(h["ambiguity_type"] == t for h in candidates)),
        ])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        pd.DataFrame(predictions, columns=PREDICTION_COLUMNS).to_excel(writer, sheet_name="Predictions", index=False)
        pd.DataFrame(candidates, columns=CANDIDATE_COLUMNS).to_excel(writer, sheet_name="Candidates", index=False)
        pd.DataFrame(summary, columns=["metric", "value"]).to_excel(writer, sheet_name="Statistics", index=False)
        # Preserve literal requirement text even if it starts with "=".
        for ws in writer.book.worksheets:
            for row in ws.iter_rows():
                for cell in row:
                    if cell.data_type == "f":
                        cell.data_type = "s"
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    return dict(summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--text", help="Analyze one English requirement")
    mode.add_argument("--input", type=Path, help="Input processed XLSX")
    parser.add_argument("--id", default="DEMO-001", help="ID for --text")
    parser.add_argument("--sheet", default="Requirements")
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    parser.add_argument("--types", nargs="+", choices=SUPPORTED_TYPES, help="Restrict evaluated types")
    parser.add_argument("--output", type=Path, help="Required in workbook mode")
    args = parser.parse_args()
    detector = RuleBasedDetector(args.rules, types=args.types)
    if args.text is not None:
        print(json.dumps(detector.detect(args.id, args.text), indent=2, ensure_ascii=False))
    else:
        if args.output is None:
            parser.error("--output is required with --input")
        summary = run_workbook(detector, args.input, args.output, args.sheet)
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        print("Output:", args.output)


if __name__ == "__main__":
    main()
