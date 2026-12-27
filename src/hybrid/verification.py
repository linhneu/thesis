"""Hybrid v2.0: a new annotation from cached v1.2 hypotheses and the original sentence."""
import hashlib
import json
import random
from pathlib import Path

import pandas as pd

from src.llm.detector import LLMDetector, MODEL, ROOT, OPTIONS, digest, request_json
from .evidence_builder import link_evidence

TYPES = {f"AMB{i:02}" for i in range(1, 7)}
VERSION = "2.0"
HINT_BUDGET = 1800


def _span(record, text):
    start, end = int(record["span_start"]), int(record["span_end"])
    if not 0 <= start < end <= len(text) or text[start:end] != record["span"]:
        raise ValueError("Cached span does not match original text")
    return start, end


def read_cached_stage1(path):
    """Read only v1.2 predictions, proposals, and rule traces; no reference labels."""
    path = Path(path)
    config = pd.read_excel(path, sheet_name="Run_Config", dtype=str, keep_default_na=False)
    if config.parameter.duplicated().any():
        raise ValueError("Duplicate stage-1 metadata keys")
    meta = dict(zip(config.parameter, config.value))
    if meta.get("method") != "HYBRID" or meta.get("version") != "1.2":
        raise ValueError("Expected a completed Hybrid v1.2 workbook")
    for field in ("model", "model_digest", "options", "data_sha256", "schema_sha256",
                  "prompt_sha256", "rules_version", "rules_sha256", "sample_seed",
                  "limit", "total_selected", "sheet"):
        if not meta.get(field):
            raise ValueError("Missing stage-1 metadata: " + field)
    if json.loads(meta["options"]) != OPTIONS:
        raise ValueError("Stage-1 options differ from verifier options")
    predictions = pd.read_excel(path, sheet_name="Predictions", dtype=str, keep_default_na=False)
    if predictions.requirement_id.duplicated().any() or (predictions.requirement_id=="").any():
        raise ValueError("Duplicate or empty stage-1 IDs")
    if len(predictions) != int(meta["total_selected"]):
        raise ValueError("Stage-1 workbook is incomplete")
    records = {}
    for p in predictions.to_dict("records"):
        status = p["status"]
        label = p["ambiguity_label"] if status == "OK" else None
        if label not in ("0", "1", "U", None):
            raise ValueError("Invalid stage-1 label")
        r = {"text":p["requirement_text"], "status":status,
             "label":int(label) if label in ("0","1") else label,
             "types":p["ambiguity_types"], "proposals":[], "candidates":[],
             "elapsed_seconds":float(p["elapsed_seconds"])}
        records[p["requirement_id"]] = r
    for p in pd.read_excel(path, sheet_name="Issues", dtype=str, keep_default_na=False).to_dict("records"):
        r = records[p["requirement_id"]]
        if r["status"] != "OK" or p["type"] not in TYPES:
            raise ValueError("Invalid stage-1 issue")
        start,end = _span(p,r["text"])
        if not p["issue_id"] or any(x["id"]==p["issue_id"] for x in r["proposals"]):
            raise ValueError("Missing or duplicate stage-1 issue ID")
        r["proposals"].append({"id":p["issue_id"], "type":p["type"], "span":p["span"],
                               "start":start,"end":end})
    for p in pd.read_excel(path, sheet_name="Rule_Candidates", dtype=str, keep_default_na=False).to_dict("records"):
        r = records[p["requirement_id"]]
        start,end = _span(p,r["text"])
        supplied = p["supplied_to_llm"].lower()
        if p["ambiguity_type"] not in TYPES or supplied not in ("true","false"):
            raise ValueError("Invalid cached candidate type/supply flag")
        if not p["candidate_id"] or any(x["candidate_id"]==p["candidate_id"] for x in r["candidates"]):
            raise ValueError("Missing or duplicate cached candidate ID")
        # Keep the minimal trace only; no candidate reasons or dictionary senses enter stage 2.
        r["candidates"].append({"candidate_id":p["candidate_id"], "rule_id":p["rule_id"],
                                "ambiguity_type":p["ambiguity_type"],"span":p["span"],
                                "span_start":start,"span_end":end,"supplied_to_llm":supplied=="true"})
    for r in records.values():
        if (r["label"] == 1) != bool(r["proposals"]):
            raise ValueError("Stage-1 label/proposals disagree")
        if set(filter(None,r["types"].split(","))) != {p["type"] for p in r["proposals"]}:
            raise ValueError("Stage-1 type list/proposals disagree")
    return records,meta,hashlib.sha256(path.read_bytes()).hexdigest()


def verify_source_selection(path, sheet, limit, seed, records, meta):
    """Refuse to mix samples or reuse hypotheses on edited requirements."""
    data = pd.read_excel(path,sheet_name=sheet,dtype=str,keep_default_na=False)
    id_col = next((c for c in ("requirement_id","record_id","source_id") if c in data),None)
    if not id_col or "requirement_text" not in data:
        raise ValueError("Missing input ID or requirement_text")
    if data[id_col].duplicated().any() or data[id_col].str.strip().eq("").any():
        raise ValueError("Missing or duplicate input IDs")
    pairs = list(data[[id_col,"requirement_text"]].itertuples(index=False,name=None))
    if (sheet != meta["sheet"] or str(seed) != meta["sample_seed"] or str(limit) != meta["limit"]
            or digest(json.dumps(pairs,ensure_ascii=False)) != meta["data_sha256"]):
        raise ValueError("Stage-1 input fingerprint or sample settings differ")
    ix = sorted(random.Random(seed).sample(range(len(pairs)),min(limit,len(pairs)))) if limit else list(range(len(pairs)))
    selected = {pairs[i][0]:pairs[i][1] for i in ix}
    if selected != {rid:r["text"] for rid,r in records.items()}:
        raise ValueError("Cached stage-1 IDs/text do not match the selected input")


def compact_payload(rid,text,proposals,system):
    # Round-robin is not necessary here: each item is a previously emitted issue.
    # Keep original order, without previous explanations, labels or rule evidence.
    payload = {"requirement_id":rid,"requirement_text":text,"previous_issues":[]}
    limit = min(len(json.dumps(payload).encode())+HINT_BUDGET,
                OPTIONS["num_ctx"]-OPTIONS["num_predict"]-256-len(system.encode()))
    supplied = []
    for p in proposals:
        hint = {"id":p["id"],"type":p["type"],"span":p["span"]}
        trial = {**payload,"previous_issues":payload["previous_issues"]+[hint]}
        if len(json.dumps(trial).encode()) <= limit:
            payload=trial
            supplied.append(p["id"])
    return payload,set(supplied)


def overlap_pair(p,i):
    return p["type"]==i["type"] and p["start"]<i["span_end"] and i["span_start"]<p["end"]


def transitions(proposals, supplied, annotation):
    """Trace positional continuity, never claim semantic confirmation or rejection."""
    final = (annotation or {}).get("issues",[])
    out=[]
    for p in proposals:
        links=[] if annotation is None else [f"I{j:03d}" for j,i in enumerate(final,1) if overlap_pair(p,i)]
        state = ("UNAVAILABLE" if annotation is None else "NOT_SUPPLIED" if p["id"] not in supplied
                 else "SAME_TYPE_OVERLAP" if links else "NO_SAME_TYPE_OVERLAP")
        out.append({"stage1_issue_id":p["id"],"type":p["type"],"span":p["span"],
                    "span_start":p["start"],"span_end":p["end"],"supplied_to_verifier":p["id"] in supplied,
                    "transition":state,"stage2_issue_ids":links})
    for j,i in enumerate(final,1):
        if not any(overlap_pair(p,i) for p in proposals):
            out.append({"stage1_issue_id":None,"type":i["type"],"span":i["span"],
                        "span_start":i["span_start"],"span_end":i["span_end"],
                        "supplied_to_verifier":None,"transition":"NEW_NO_STAGE1_OVERLAP",
                        "stage2_issue_ids":[f"I{j:03d}"]})
    return out


class VerificationDetector(LLMDetector):
    def __init__(self, stage1, stage1_meta, stage1_sha, model=MODEL, transport=request_json):
        super().__init__(model=model,transport=transport,version="0.2")
        # Standalone verifier prompt replaces baseline's "no candidate signals" premise.
        self.system = ((ROOT/"prompts/hybrid_verification_v20.txt").read_text()
                       +"\n\nGUIDELINE:\n"+(ROOT/"configs/annotation_guideline.md").read_text())
        if model != stage1_meta["model"] or self.metadata["schema_sha256"] != stage1_meta["schema_sha256"]:
            raise ValueError("Verifier model name or annotation schema differs from stage 1")
        self.stage1 = stage1
        self.stage1_meta = stage1_meta
        self.metadata.update(method="HYBRID",version=VERSION,prompt_sha256=digest(self.system),
            stage1_version="1.2",stage1_file_sha256=stage1_sha,stage1_prompt_sha256=stage1_meta["prompt_sha256"],
            rules_version=stage1_meta["rules_version"],rules_sha256=stage1_meta["rules_sha256"],
            verification_policy="fresh_all_requirements_from_text_and_minimal_cached_hypotheses",
            stage1_invalid_policy="verify_from_text_with_no_hypotheses",
            stage2_invalid_policy="no_fallback",stage2_hint_budget_bytes=HINT_BUDGET)

    def check_server(self):
        super().check_server()
        if self.metadata["model_digest"] != self.stage1_meta["model_digest"]:
            raise ValueError("Verifier model digest differs from stage 1")

    def detect(self,rid,text):
        old=self.stage1[rid]
        if old["text"]!=text:
            raise ValueError("Stage-1 text mismatch")
        payload,supplied=compact_payload(rid,text,old["proposals"],self.system)
        row=self._detect(rid,text,payload)
        row.update(stage1_status=old["status"],stage1_label=old["label"],stage1_types=old["types"],
                   stage1_elapsed_seconds=old["elapsed_seconds"],
                   combined_elapsed_seconds=round(old["elapsed_seconds"]+row["elapsed_seconds"],3),
                   stage1_proposal_count=len(old["proposals"]),stage2_supplied_proposal_count=len(supplied),
                   stage1_proposal_transitions=transitions(old["proposals"],supplied,row["annotation"]),
                   rule_candidates=old["candidates"],
                   rule_candidate_count=len(old["candidates"]),
                   supplied_candidate_count=sum(c["supplied_to_llm"] for c in old["candidates"]),
                   omitted_candidate_count=sum(not c["supplied_to_llm"] for c in old["candidates"]),
                   evidence_links=list(link_evidence(old["candidates"],row["annotation"])))
        return row
