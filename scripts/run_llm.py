"""Run the local LLM-only pilot, with resumable checkpoints and Excel export."""
import argparse
import json
import os
from pathlib import Path
import random
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.llm.detector import LLMDetector, MODEL, VERSION, VERSIONS, digest

TYPES = [f"AMB{i:02}" for i in range(1, 7)]


def export_workbook(rows, meta, output):
    predictions, issues = [], []
    for r in rows:
        a = r["annotation"] or {}
        p = {k: v for k, v in r.items() if k not in ("annotation", "repairs", "rule_candidates", "evidence_links", "candidate_reviews", "stage1_proposal_transitions")}
        p.update(method=meta["method"], ambiguity_label=a.get("ambiguity_label"),
                 ambiguity_types=",".join(a.get("ambiguity_types", [])),
                 review_note=a.get("review_note"), review_status=a.get("review_status"),
                 offset_repairs=json.dumps(r["repairs"], ensure_ascii=False))
        for t in TYPES:
            p[t] = int(t in a["ambiguity_types"]) if a.get("ambiguity_label") in (0, 1) else None
        predictions.append(p)
        for issue_number, issue in enumerate(a.get("issues", []), 1):
            link_id = {"issue_id": f"I{issue_number:03d}"} if meta["method"] == "HYBRID" else {}
            issues.append({"requirement_id": r["requirement_id"], **link_id, **{
                k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                for k, v in issue.items()}})
    stats = {"total_selected": meta["total_selected"], "total_processed": len(rows),
             "ok": sum(r["status"] == "OK" for r in rows)}
    for label in (0, 1, "U"):
        stats[f"label_{label}"] = sum((r["annotation"] or {}).get("ambiguity_label") == label for r in rows)
    for status in sorted({r["status"] for r in rows}):
        stats[f"status_{status}"] = sum(r["status"] == status for r in rows)
    for t in TYPES:
        stats[f"{t}_records"] = sum(t in (r["annotation"] or {}).get("ambiguity_types", []) for r in rows)
    if meta["method"] == "HYBRID":
        for key in ("rule_candidate_count", "supplied_candidate_count", "omitted_candidate_count"):
            stats[f"total_{key}"] = sum(r.get(key) or 0 for r in rows)
        for status in ("SAME_TYPE_OVERLAP", "OTHER_TYPE_OVERLAP", "NO_SUPPLIED_OVERLAP"):
            stats[f"issue_{status}"] = sum(l["link_status"] == status for r in rows for l in r.get("evidence_links", []))
    if meta["method"] == "HYBRID" and meta["version"] in ("1.1", "1.2"):
        for verdict in ("ACCEPT", "REJECT", "UNCERTAIN", "UNAVAILABLE", "NOT_SUPPLIED"):
            stats[f"candidate_{verdict}"] = sum(c.get("review_status") == verdict
                for r in rows for c in r.get("rule_candidates", []))
    if meta["method"] == "HYBRID" and meta["version"] == "1.2":
        for state in ("CONSISTENT", "CONFLICT", "NOT_APPLICABLE", "UNAVAILABLE"):
            stats[f"review_{state}_records"] = sum(
                r.get("review_consistency", "UNAVAILABLE") == state for r in rows)
        stats["review_conflict_candidates"] = sum(r.get("review_conflict_count") or 0 for r in rows)
    if meta["method"] == "HYBRID" and meta["version"] == "2.0":
        stats["stage1_proposals"] = sum(r["stage1_proposal_count"] for r in rows)
        stats["stage2_supplied_proposals"] = sum(r["stage2_supplied_proposal_count"] for r in rows)
        stats["stage1_unavailable_records"] = sum(r["stage1_status"] != "OK" for r in rows)
        stats["stage2_elapsed_seconds"] = sum(r["elapsed_seconds"] for r in rows)
        stats["combined_elapsed_seconds"] = sum(r["combined_elapsed_seconds"] for r in rows)
        for state in ("SAME_TYPE_OVERLAP","NO_SAME_TYPE_OVERLAP","NEW_NO_STAGE1_OVERLAP","NOT_SUPPLIED","UNAVAILABLE"):
            stats[f"transition_{state}"] = sum(p["transition"]==state for r in rows
                                               for p in r["stage1_proposal_transitions"])
    # Preserve complete raw output in JSONL. Excel has a hard 32767-char cell limit.
    tmp = output.with_name(output.stem + ".tmp.xlsx")
    issue_cols = ["requirement_id", "type", "span", "span_start", "span_end", "explanation",
                  "interpretations", "missing_criterion", "impact", "context_evidence",
                  "resolution_status", "resolved_meaning"]
    if meta["method"] == "HYBRID":
        issue_cols.insert(1, "issue_id")
    with pd.ExcelWriter(tmp, engine="openpyxl") as writer:
        frames = {"Predictions": pd.DataFrame(predictions),
                  "Issues": pd.DataFrame(issues, columns=issue_cols),
                  "Statistics": pd.DataFrame(stats.items(), columns=["metric", "value"]),
                  "Run_Config": pd.DataFrame([(k, json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
                                              for k, v in meta.items() if k != "selected_ids"], columns=["parameter", "value"])}
        if meta["method"] == "HYBRID":
            def encode(row):
                return {k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, tuple, dict)) else v
                        for k, v in row.items()}
            rule_rows, link_rows = [], []
            for r in rows:
                for candidate in r.get("rule_candidates", []):
                    rule_rows.append(encode({"requirement_id": r["requirement_id"], **candidate}))
                for link in r.get("evidence_links", []):
                    link_rows.append(encode({"requirement_id": r["requirement_id"], **link}))
            frames["Rule_Candidates"] = pd.DataFrame(rule_rows) if rule_rows else pd.DataFrame(
                columns=["requirement_id", "candidate_id", "ambiguity_type", "span", "supplied_to_llm"])
            frames["Evidence_Links"] = pd.DataFrame(link_rows) if link_rows else pd.DataFrame(
                columns=["requirement_id", "issue_id", "type", "span", "link_status"])
            if meta["version"] in ("1.1", "1.2"):
                review_rows = [{"requirement_id": r["requirement_id"], "candidate_id": c["candidate_id"],
                                "type": c["ambiguity_type"], "span": c["span"],
                                "verdict": c.get("review_status"), "reason": c.get("review_reason"),
                                **({"consistency": c.get("review_consistency")}
                                   if meta["version"] == "1.2" else {})}
                               for r in rows for c in r.get("rule_candidates", [])]
                frames["Candidate_Reviews"] = pd.DataFrame(review_rows, columns=[
                    "requirement_id", "candidate_id", "type", "span", "verdict", "reason"] +
                    (["consistency"] if meta["version"] == "1.2" else []))
            if meta["version"] == "2.0":
                transition_rows = [encode({"requirement_id":r["requirement_id"], **p})
                                   for r in rows for p in r["stage1_proposal_transitions"]]
                frames["Verification_Transitions"] = pd.DataFrame(transition_rows,columns=[
                    "requirement_id","stage1_issue_id","type","span","span_start","span_end",
                    "supplied_to_verifier","transition","stage2_issue_ids"])
        for name, df in frames.items():
            df = df.map(lambda x: "".join(c if c not in "\x00\x01\x02\x03\x04\x05\x06\x07\x08\x0b\x0c\x0e\x0f\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f" else f"\\u{ord(c):04x}" for c in x) if isinstance(x, str) else x)
            df.to_excel(writer, sheet_name=name, index=False)
            ws = writer.book[name]
            for row in ws.iter_rows():
                for cell in row:
                    if cell.data_type == "f":
                        cell.data_type = "s"
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    os.replace(tmp, output)
    return stats


def run_workbook(detector, input_path, output, sheet="Requirements", limit=10, seed=42, resume=False):
    input_path, output = Path(input_path), Path(output)
    if output.suffix.lower() != ".xlsx" or input_path.resolve() == output.resolve():
        raise ValueError("Provide a separate .xlsx output")
    if limit < 0:
        raise ValueError("limit must be >= 0 (0 means all)")
    data = pd.read_excel(input_path, sheet_name=sheet, dtype=str, keep_default_na=False)
    id_col = next((c for c in ("requirement_id", "record_id", "source_id") if c in data), None)
    if id_col is None or "requirement_text" not in data:
        raise ValueError("Expected ID and requirement_text columns")
    if data[id_col].str.strip().eq("").any() or data[id_col].duplicated().any():
        raise ValueError("IDs must be unique and nonempty")
    records = list(data[[id_col, "requirement_text"]].itertuples(index=False, name=None))
    if not records:
        raise ValueError("No input records")
    indices = sorted(random.Random(seed).sample(range(len(records)), min(limit, len(records)))) if limit else list(range(len(records)))
    detector.check_server()
    meta = {**detector.metadata, "input_file": input_path.name, "sheet": sheet,
            "data_sha256": digest(json.dumps(records, ensure_ascii=False)),
            "sample_seed": seed, "limit": limit, "total_selected": len(indices),
            "selected_ids": [records[i][0] for i in indices]}
    checkpoint = ROOT / "checkpoints" / f"llm_{digest(str(output.resolve()))[:20]}.jsonl"
    output.parent.mkdir(parents=True, exist_ok=True)
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    if resume:
        with checkpoint.open() as f:
            if json.loads(next(f)) != meta:
                raise ValueError("Checkpoint settings/input/model changed; choose a new output")
            rows = [json.loads(line) for line in f if line.strip()]
        expected = [records[i][0] for i in indices[:len(rows)]]
        if [r["requirement_id"] for r in rows] != expected:
            raise ValueError("Checkpoint does not match selection")
    else:
        if output.exists() or checkpoint.exists():
            raise FileExistsError("Output/checkpoint exists. Choose a new output or use --resume")
        with checkpoint.open("x") as f:
            f.write(json.dumps(meta, ensure_ascii=False) + "\n")
    try:
        with checkpoint.open("a", buffering=1) as f:
            for n, i in enumerate(indices[len(rows):], start=len(rows)+1):
                rid, req = records[i]
                result = detector.detect(rid, req)
                result["source_row"] = i + 2
                f.write(json.dumps(result, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
                rows.append(result)
                print(f"[{n}/{len(indices)}] {rid}: {result['status']} ({result['elapsed_seconds']}s)", flush=True)
    except KeyboardInterrupt:
        print("\nStopped. Saving partial workbook; use --resume to continue.")
    stats = export_workbook(rows, meta, output)
    print("Checkpoint:", checkpoint)
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--text")
    mode.add_argument("--input", type=Path)
    parser.add_argument("--id", default="DEMO-001")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--version", choices=VERSIONS, default=VERSION)
    parser.add_argument("--sheet", default="Requirements")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--limit", type=int, default=10, help="0=all; default=10")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    detector = LLMDetector(args.model, version=args.version)
    if args.text is not None:
        detector.check_server()
        print(json.dumps(detector.detect(args.id, args.text), ensure_ascii=False, indent=2))
    else:
        if not args.output:
            parser.error("--output is required with --input")
        print(json.dumps(run_workbook(detector, args.input, args.output, args.sheet,
                                      args.limit, args.seed, args.resume), indent=2))
        print("Output:", args.output)


if __name__ == "__main__":
    main()
