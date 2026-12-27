"""Prepare blind ReqEval test input and evaluate only marked AMB04 risk."""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd


def read_reference(path):
    df = pd.read_excel(path, sheet_name="Requirements", dtype=str, keep_default_na=False)
    required = {"record_id", "requirement_text", "original_split", "original_label",
                "target_spans", "target_span_count", "span_review_status"}
    if not required <= set(df) or df.record_id.duplicated().any():
        raise ValueError("Missing columns or duplicate record IDs")
    if set(df.original_split) != {"training", "test"}:
        raise ValueError("Original train/test split required")
    norm = lambda t: " ".join(t.split())
    train = set(map(norm, df[df.original_split == "training"].requirement_text))
    ref = {}
    for r in df[df.original_split == "test"].to_dict("records"):
        rid, text = r["record_id"], r["requirement_text"]
        if not rid.strip() or not text.strip() or "<referential>" in text.lower():
            raise ValueError(f"{rid}: invalid unmarked input")
        spans = json.loads(r["target_spans"])
        if (r["span_review_status"] != "Valid" or not spans
                or len(spans) != int(r["target_span_count"])):
            raise ValueError(f"{rid}: invalid target spans")
        targets = [validate_span(text, v["start"], v["end"], v["text"]) for v in spans]
        if r["original_label"] not in ("NOCUOUS", "INNOCUOUS"):
            raise ValueError(f"{rid}: unknown original label")
        ref[rid] = dict(text=text, label=int(r["original_label"] == "NOCUOUS"),
                        targets=targets, train_overlap=norm(text) in train)
    return ref


def validate_span(text, start, end, span):
    a, b = int(start), int(end)
    if not 0 <= a < b <= len(text) or text[a:b] != span:
        raise ValueError(f"Invalid span offsets: {span!r}")
    return a, b


def prepare(reference, output):
    ref = read_reference(reference)
    output = Path(output)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = [{"requirement_id": rid, "requirement_text": r["text"]} for rid, r in ref.items()]
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        pd.DataFrame(rows).to_excel(writer, sheet_name="Requirements", index=False)
        for row in writer.book["Requirements"].iter_rows():
            for cell in row:
                if cell.data_type == "f":
                    cell.data_type = "s"
    print(f"Test records: {len(ref)}; nocuous: {sum(r['label'] for r in ref.values())}; "
          f"train overlap: {sum(r['train_overlap'] for r in ref.values())}")
    print("Blind input:", output)


def overlap(a, b):
    return a[0] < b[1] and b[0] < a[1]


def read_predictions(path, method, ref):
    rule = method == "RULE_BASED"
    frame = pd.read_excel(path, "Predictions", dtype=str, keep_default_na=False)
    if set(frame.method) != {method} or frame.requirement_id.duplicated().any():
        raise ValueError(f"{method}: wrong method or duplicate IDs")
    if set(frame.requirement_id) != set(ref):
        raise ValueError(f"{method}: require complete, identical test IDs")
    pred = frame.set_index("requirement_id").to_dict("index")
    if rule:
        if set(frame.rules_version) != {"0.5.0"} or any("AMB04" not in x.split(",") for x in frame.evaluated_types):
            raise ValueError("Rule v0.5.0 with AMB04 required")
        config = {"version": "0.5.0"}
    else:
        cfg = pd.read_excel(path, "Run_Config", dtype=str, keep_default_na=False)
        config = dict(zip(cfg.parameter, cfg.value))
        expected = "0.2" if method == "LLM_ONLY" else "1.2"
        if (config.get("method") != method or config.get("version") != expected
                or config.get("model") != "qwen2.5:7b-instruct" or not config.get("model_digest")
                or config.get("limit") != "0"
                or (method == "HYBRID" and config.get("rules_version") != "0.5.0")):
            raise ValueError(f"{method}: frozen configuration mismatch")
    spans = {rid: [] for rid in ref}
    sheet, typ = ("Candidates", "ambiguity_type") if rule else ("Issues", "type")
    issues = pd.read_excel(path, sheet, dtype=str, keep_default_na=False)
    for row in issues.to_dict("records"):
        rid = row["requirement_id"]
        if rid not in ref:
            raise ValueError(f"{method}: unknown issue ID")
        if row[typ] == "AMB04":
            spans[rid].append(validate_span(ref[rid]["text"], row["span_start"], row["span_end"], row["span"]))
    result = {}
    for rid, r in ref.items():
        p = pred[rid]
        if p["requirement_text"] != r["text"]:
            raise ValueError(f"{method}/{rid}: text mismatch")
        status = p["candidate_status"] if rule else p["status"]
        flag = p["AMB04_rule_prediction"] if rule else p["AMB04"]
        valid = status in ("CANDIDATE_FOUND", "NO_SIGNAL") if rule else status == "OK" and p["ambiguity_label"] in ("0", "1")
        if not valid:
            value = None
        else:
            if flag not in ("0", "1") or int(flag) != bool(spans[rid]):
                raise ValueError(f"{method}/{rid}: AMB04 flag/spans disagree")
            value = int(any(overlap(a, b) for a in spans[rid] for b in r["targets"]))
        result[rid] = {"prediction": value, "status": status,
                       "amb04_spans": spans[rid], "elapsed_seconds": p.get("elapsed_seconds", "")}
    return result, config


def metrics(ref, predictions):
    def rate(a, b):
        return a / b if b else None
    rows = []
    cohorts = {"ORIGINAL_TEST": list(ref),
               "NO_TRAIN_SENTENCE_OVERLAP": [i for i, r in ref.items() if not r["train_overlap"]],
               "SINGLE_TARGET_ONLY": [i for i, r in ref.items() if len(r["targets"]) == 1]}
    for cohort, ids in cohorts.items():
        common = [i for i in ids if all(p[i]["prediction"] is not None for p in predictions.values())]
        for method, p in predictions.items():
            available = [i for i in ids if p[i]["prediction"] is not None]
            for scope, selected in (("COMMON_VALID", common), ("METHOD_AVAILABLE", available)):
                pairs = [(ref[i]["label"], p[i]["prediction"]) for i in selected]
                tp, tn, fp, fn = [pairs.count(x) for x in ((1,1),(0,0),(0,1),(1,0))]
                rows.append(dict(cohort=cohort, scope=scope, method=method, total=len(ids),
                                 available=len(available), coverage=rate(len(available), len(ids)),
                                 n=len(pairs), TP=tp, TN=tn, FP=fp, FN=fn,
                                 precision=rate(tp,tp+fp), recall=rate(tp,tp+fn),
                                 f1=rate(2*tp,2*tp+fp+fn), accuracy=rate(tp+tn,len(pairs))))
    return rows


def evaluate(reference, rule, llm, hybrid, output_dir):
    ref = read_reference(reference)
    predictions, configs = {}, {}
    for method, path in (("RULE_BASED", rule), ("LLM_ONLY", llm), ("HYBRID", hybrid)):
        predictions[method], configs[method] = read_predictions(path, method, ref)
    if configs["LLM_ONLY"]["model_digest"] != configs["HYBRID"]["model_digest"]:
        raise ValueError("LLM and Hybrid model digests differ")
    rows = metrics(ref, predictions)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    frame = pd.DataFrame(rows)
    frame.to_csv(output_dir / "metrics.csv", index=False)
    detail = [{"requirement_id": rid, "gold_nocuous": r["label"],
               "train_overlap": r["train_overlap"], "target_count": len(r["targets"]),
               **{f"{m}_{k}": v for m,p in predictions.items() for k,v in p[rid].items()}}
              for rid,r in ref.items()]
    pd.DataFrame(detail).to_csv(output_dir / "record_details.csv", index=False)
    (output_dir / "run_metadata.json").write_text(json.dumps({
        "task": "target-overlap AMB04 nocuous-risk detection",
        "reference_sha256": hashlib.sha256(Path(reference).read_bytes()).hexdigest(),
        "configs": configs, "metrics": rows}, indent=2), encoding="utf-8")
    print(frame[(frame.cohort == "ORIGINAL_TEST") & (frame.scope == "COMMON_VALID")].to_string(index=False))
    print("Output:", output_dir)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--reference", required=True)
    prep.add_argument("--output", required=True)
    ev = sub.add_parser("evaluate")
    for name in ("reference", "rule", "llm", "hybrid", "output-dir"):
        ev.add_argument("--"+name, required=True)
    a = p.parse_args()
    if a.command == "prepare":
        prepare(a.reference, a.output)
    else:
        evaluate(a.reference, a.rule, a.llm, a.hybrid, a.output_dir)


if __name__ == "__main__":
    main()
