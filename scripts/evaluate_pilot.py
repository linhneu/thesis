"""Exploratory comparison to AI_DRAFT annotations; not a gold-standard evaluation."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import pandas as pd

TYPES = tuple(f"AMB{i:02}" for i in range(1, 7))
TYPE_COLUMNS = set(TYPES)
METHODS = ("RULE_BASED", "LLM_ONLY", "HYBRID")


def check_columns(frame, columns, where):
    if missing := set(columns) - set(frame.columns):
        raise ValueError(f"{where}: missing columns {sorted(missing)}")


def index_records(frame, where):
    check_columns(frame, ["requirement_id", "requirement_text"], where)
    if frame.requirement_id.str.strip().eq("").any() or frame.requirement_id.duplicated().any():
        raise ValueError(f"{where}: blank or duplicate requirement IDs")
    if frame.empty or frame.requirement_text.str.strip().eq("").any():
        raise ValueError(f"{where}: empty records or text")
    return frame.set_index("requirement_id").to_dict("index")


def binary(value, where):
    if value not in ("0", "1"):
        raise ValueError(f"{where}: expected binary value, got {value!r}")
    return int(value)


def read_reference(path):
    # Only the AI-draft reference protocol is supported by this pilot evaluator.
    header = pd.read_excel(path, sheet_name="Labels", header=None, nrows=5,
                           dtype=str, keep_default_na=False)
    if "AI_DRAFT" not in " ".join(header.astype(str).to_numpy().ravel()):
        raise ValueError("Reference must explicitly identify AI_DRAFT provenance")
    labels = pd.read_excel(path, sheet_name="Labels", header=5, dtype=str, keep_default_na=False)
    check_columns(labels, ["label (0/1/U)", "review_note"], "Labels")
    records = index_records(labels, "Labels")
    issues = pd.read_excel(path, sheet_name="Issues", header=5, dtype=str, keep_default_na=False)
    check_columns(issues, ["requirement_id", "type", "span", "interpretation_1",
                           "interpretation_2", "missing_criterion", "explanation", "impact"], "Issues")
    by_id = {rid: set() for rid in records}
    for i in issues.to_dict("records"):
        rid = i["requirement_id"]
        if not rid.strip():
            if any(i[k].strip() for k in ("type", "span", "interpretation_1",
                                         "interpretation_2", "missing_criterion", "explanation", "impact")):
                raise ValueError("Issue contains data but no requirement ID")
            continue
        if rid not in records or i["type"] not in TYPE_COLUMNS:
            raise ValueError(f"Invalid reference issue ID/type: {rid}")
        if not i["span"].strip() or i["span"] not in records[rid]["requirement_text"]:
            raise ValueError(f"{rid}: reference span not verbatim")
        if not i["explanation"].strip() or not i["impact"].strip():
            raise ValueError(f"{rid}: missing explanation or impact")
        if i["type"] == "AMB06":
            if not i["missing_criterion"].strip():
                raise ValueError(f"{rid}: missing vagueness criterion")
        elif (not i["interpretation_1"].strip() or not i["interpretation_2"].strip()
              or i["interpretation_1"].strip().casefold() == i["interpretation_2"].strip().casefold()):
            raise ValueError(f"{rid}: two distinct interpretations required")
        by_id[rid].add(i["type"])
    for rid, r in records.items():
        label = r["label (0/1/U)"]
        if label not in ("0", "1", "U"):
            raise ValueError(f"{rid}: reference unfinished/invalid: {label!r}")
        if (label == "1") != bool(by_id[rid]):
            raise ValueError(f"{rid}: reference label and issue types disagree")
        if label == "U" and not r["review_note"].strip():
            raise ValueError(f"{rid}: U requires a note")
        r["label"] = None if label == "U" else int(label)
        r["types"] = by_id[rid]
    return records


def read_predictions(path, method, reference):
    frame = pd.read_excel(path, sheet_name="Predictions", dtype=str, keep_default_na=False)
    check_columns(frame, ["method"], method)
    if set(frame.method) != {method}:
        raise ValueError(f"{method}: unexpected method column")
    rule = method == "RULE_BASED"
    flags = [f"{t}_rule_prediction" if rule else t for t in TYPES]
    cols = (["candidate_status", "rule_prediction", "evaluated_types", "rules_version"] if rule
            else ["status", "ambiguity_label", "ambiguity_types", "error"]) + flags
    check_columns(frame, cols, method)
    data = index_records(frame, method)
    if not set(reference) <= set(data):
        raise ValueError(f"{method}: missing {len(set(reference)-set(data))} reference IDs")
    if not rule and set(reference) != set(data):
        raise ValueError(f"{method}: pilot IDs differ from the reference")
    if rule and (len(set(frame.rules_version)) != 1
                 or any(set(x.split(",")) != TYPE_COLUMNS for x in frame.evaluated_types)):
        raise ValueError("RULE_BASED: require a single rule version and all six evaluated types")
    version = frame.rules_version.iloc[0] if rule else ""
    if not rule:
        cfg = pd.read_excel(path, sheet_name="Run_Config", dtype=str, keep_default_na=False)
        check_columns(cfg, ["parameter", "value"], method+" Run_Config")
        if cfg.parameter.duplicated().any():
            raise ValueError(f"{method}: duplicate config keys")
        config = dict(zip(cfg.parameter, cfg.value))
        if config.get("method") != method or not config.get("version"):
            raise ValueError(f"{method}: missing/inconsistent configuration")
        version = config["version"]
    else:
        config = {"method": method, "version": version}
    result = {}
    for rid, ref in reference.items():
        r = data[rid]
        if r["requirement_text"] != ref["requirement_text"]:
            raise ValueError(f"{method}: source text mismatch for {rid}")
        status = r["candidate_status"] if rule else r["status"]
        label, types = None, set()
        valid_status = status in ("CANDIDATE_FOUND", "NO_SIGNAL") if rule else status == "OK"
        if valid_status:
            raw = r["rule_prediction"] if rule else r["ambiguity_label"]
            if not rule and raw == "U":
                status = "PREDICTED_U"
                if r["ambiguity_types"] or any(r[col] not in ("", "0") for col in flags):
                    raise ValueError(f"{method}/{rid}: U has predicted types")
            else:
                label = binary(raw, f"{method}/{rid}")
                types = {t for t, col in zip(TYPES, flags) if binary(r[col], f"{method}/{rid}/{t}")}
                if (label == 1) != bool(types):
                    raise ValueError(f"{method}/{rid}: predicted label/type flags disagree")
                if rule and (status == "CANDIDATE_FOUND") != bool(label):
                    raise ValueError(f"{method}/{rid}: candidate status disagrees")
                if not rule and set(filter(None, r["ambiguity_types"].split(","))) != types:
                    raise ValueError(f"{method}/{rid}: type list/flags disagree")
        result[rid] = {"label": label, "types": types, "status": status,
                       "error": r.get("error", ""), "review_consistency": r.get("review_consistency", "")}
    return result, config


def ratio(n, d):
    return n / d if d else None


def confusion(pairs):
    pairs = list(pairs)
    tp = sum(a == 1 and b == 1 for a, b in pairs)
    tn = sum(a == 0 and b == 0 for a, b in pairs)
    fp = sum(a == 0 and b == 1 for a, b in pairs)
    fn = sum(a == 1 and b == 0 for a, b in pairs)
    return dict(n=len(pairs), positive_support=tp+fn, negative_support=tn+fp,
                TP=tp, TN=tn, FP=fp, FN=fn, precision=ratio(tp, tp+fp), recall=ratio(tp, tp+fn),
                f1=ratio(2*tp, 2*tp+fp+fn), accuracy=ratio(tp+tn, len(pairs)))


def compare(reference, predictions):
    known = [rid for rid, r in reference.items() if r["label"] is not None]
    common = [rid for rid in known if all(p[rid]["label"] is not None for p in predictions.values())]
    metrics, per_type, details = [], [], []
    for method, pred in predictions.items():
        available = [rid for rid in known if pred[rid]["label"] is not None]
        for cohort, ids in (("COMMON_BINARY", common), ("METHOD_AVAILABLE_BINARY", available)):
            metrics.append({"reference_source": "AI_DRAFT", "method": method, "cohort": cohort,
                            "reference_total": len(reference), "reference_binary": len(known),
                            "reference_U": len(reference)-len(known),
                            "method_available_binary": len(available),
                            "method_unavailable_on_known": len(known)-len(available),
                            "method_binary_coverage": ratio(len(available), len(known)),
                            **confusion((reference[i]["label"], pred[i]["label"]) for i in ids)})
            for typ in (*TYPES, "MICRO_ALL_TYPES"):
                ts = TYPES if typ == "MICRO_ALL_TYPES" else (typ,)
                per_type.append({"reference_source": "AI_DRAFT", "method": method, "cohort": cohort,
                                 "type": typ, "requirements": len(ids),
                                 **confusion((int(t in reference[i]["types"]), int(t in pred[i]["types"]))
                                             for i in ids for t in ts)})
        for rid, ref in reference.items():
            p = pred[rid]
            if ref["label"] is None:
                outcome = "REFERENCE_U"
            elif p["label"] is None:
                outcome = "PREDICTION_UNAVAILABLE"
            else:
                outcome = {(1,1):"TP", (0,0):"TN", (0,1):"FP", (1,0):"FN"}[ref["label"],p["label"]]
            comparable = ref["label"] is not None and p["label"] is not None
            details.append({"reference_source": "AI_DRAFT", "requirement_id": rid, "method": method,
                "reference_label": ref["label"] if ref["label"] is not None else "U",
                "predicted_label": p["label"], "prediction_status": p["status"],
                "outcome_vs_AI_DRAFT": outcome, "in_common_cohort": rid in common,
                "reference_types": ",".join(sorted(ref["types"])),
                "predicted_types": ",".join(sorted(p["types"])) if p["label"] is not None else None,
                "extra_types_vs_AI_DRAFT": ",".join(sorted(p["types"]-ref["types"])) if comparable else None,
                "missing_types_vs_AI_DRAFT": ",".join(sorted(ref["types"]-p["types"])) if comparable else None,
                "review_consistency": p["review_consistency"], "prediction_error": p["error"],
                "review_note": ref["review_note"], "requirement_text": ref["requirement_text"]})
    return metrics, per_type, details, common


def write_csv(path, rows):
    # UTF-8 BOM for Excel. Escape formula-like untrusted text in CSV only;
    # exact requirement text is preserved in the JSON report.
    def safe(v):
        return "'"+v if isinstance(v,str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({k:safe(v) for k,v in r.items()} for r in rows)


def run(reference_path, prediction_paths, output_dir):
    ref = read_reference(reference_path)
    preds, configs = {}, {}
    for method, path in prediction_paths.items():
        preds[method], configs[method] = read_predictions(path, method, ref)
    if set(preds) != set(METHODS):
        raise ValueError("Exactly RULE_BASED, LLM_ONLY and HYBRID are required")
    # Baseline and hybrid must have the same model/settings/input fingerprint.
    for key in ("model_digest", "options", "data_sha256", "sample_seed", "schema_sha256"):
        a, b = configs["LLM_ONLY"].get(key), configs["HYBRID"].get(key)
        if not a or a != b:
            raise ValueError(f"LLM/hybrid configuration mismatch: {key}")
    if configs["RULE_BASED"]["version"] != configs["HYBRID"].get("rules_version"):
        raise ValueError("Rule-based and hybrid rules versions differ")
    metric, types, details, common = compare(ref, preds)
    review = [d for d in details if d["outcome_vs_AI_DRAFT"] not in ("TP","TN")
              or d["extra_types_vs_AI_DRAFT"] or d["missing_types_vs_AI_DRAFT"]
              or d["review_consistency"] == "CONFLICT"]
    meta = {"reference_source": "AI_DRAFT", "evaluation_scope": "EXPLORATORY_AGREEMENT_NOT_GROUND_TRUTH",
            "common_ids": common, "configuration": configs,
            "inputs": {name: {"filename": Path(p).name, "sha256": hashlib.sha256(Path(p).read_bytes()).hexdigest()}
                       for name,p in {"REFERENCE":reference_path, **prediction_paths}.items()},
            "undefined_metrics": "null in JSON, blank in CSV; zero only when mathematically defined"}
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    for name, rows in (("metrics.csv", metric), ("per_type_metrics.csv", types),
                       ("details.csv", details), ("review_queue.csv", review)):
        if rows:
            write_csv(output_dir/name, rows)
        else:
            # An empty review queue still carries its expected headers.
            with (output_dir/name).open("w", encoding="utf-8-sig", newline="") as f:
                csv.DictWriter(f, fieldnames=list(details[0])).writeheader()
    (output_dir/"report.json").write_text(json.dumps({**meta, "metrics":metric,
        "per_type_metrics":types,"details":details}, ensure_ascii=False, indent=2), encoding="utf-8")
    return metric


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--rule", type=Path, required=True)
    parser.add_argument("--llm", type=Path, required=True)
    parser.add_argument("--hybrid", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    a = parser.parse_args()
    result = run(a.reference, {"RULE_BASED":a.rule, "LLM_ONLY":a.llm, "HYBRID":a.hybrid}, a.output_dir)
    print("Reference: AI_DRAFT; exploratory agreement only, not accuracy against human gold labels.")
    print(pd.DataFrame([r for r in result if r["cohort"] == "COMMON_BINARY"])[
        ["method","n","TP","TN","FP","FN","precision","recall","f1","accuracy"]].round(3).to_string(index=False))
    print("Output:", a.output_dir)


if __name__ == "__main__":
    main()
