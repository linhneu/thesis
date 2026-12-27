"""Compact, bounded and auditable candidate evidence; no ground-truth labels."""
import json
from collections import defaultdict, deque

from src.llm.detector import OPTIONS


def candidate_evidence(candidates, text, rid, system, include_senses=True):
    """All candidates are retained locally; only selected hints enter the prompt."""
    groups = defaultdict(deque)
    complete = []
    for n, hit in enumerate(candidates, 1):
        h = dict(hit)
        start, end = h["span_start"], h["span_end"]
        if not (0 <= start < end <= len(text) and text[start:end] == h["span"]):
            raise ValueError("Invalid rule candidate span")
        cid = f"C{n:03d}"
        h["candidate_id"] = cid
        complete.append(h)
        compact = {"id": cid, "type": h["ambiguity_type"], "rule": h["rule_id"],
                   "span": h["span"], "start": start, "end": end}
        # Keep compact hypotheses, not long generic rule explanations.
        if include_senses and h.get("wordnet_senses"):
            compact["senses"] = [s["definition"][:100] for s in h["wordnet_senses"][:2]]
        groups[h["ambiguity_type"]].append(compact)
    payload = {"requirement_id": rid, "requirement_text": text, "rule_candidates": []}
    # Same conservative byte guard as LLM-only, plus fixed 1800-byte hint budget.
    ceiling = OPTIONS["num_ctx"] - OPTIONS["num_predict"] - 256 - len(system.encode("utf-8"))
    base_bytes = len(json.dumps(payload).encode("utf-8"))
    max_bytes = min(ceiling, base_bytes + 1800)
    while any(groups.values()):
        for typ in sorted(groups):
            if not groups[typ]:
                continue
            compact = groups[typ].popleft()
            trial = {**payload, "rule_candidates": payload["rule_candidates"] + [compact]}
            if len(json.dumps(trial).encode("utf-8")) <= max_bytes:
                payload = trial
    supplied = {h["id"]: h for h in payload["rule_candidates"]}
    for h in complete:
        h["supplied_to_llm"] = h["candidate_id"] in supplied
        h["prompt_hint"] = supplied.get(h["candidate_id"])
    return payload, complete


def overlap(a, b):
    return a["span_start"] < b["span_end"] and b["span_start"] < a["span_end"]


def link_evidence(candidates, annotation):
    """Post-hoc positional links, NOT model verdicts or validated semantic agreement."""
    issues = (annotation or {}).get("issues", [])
    for n, issue in enumerate(issues, 1):
        issue_id = f"I{n:03d}"
        matches = [c["candidate_id"] for c in candidates if c["supplied_to_llm"]
                   and c["ambiguity_type"] == issue["type"] and overlap(c, issue)]
        other = [c["candidate_id"] for c in candidates if c["supplied_to_llm"]
                 and c["ambiguity_type"] != issue["type"] and overlap(c, issue)]
        yield {"issue_id": issue_id, "type": issue["type"], "span": issue["span"],
               "same_type_overlap_ids": matches, "other_type_overlap_ids": other,
               "link_status": "SAME_TYPE_OVERLAP" if matches else
                              "OTHER_TYPE_OVERLAP" if other else "NO_SUPPLIED_OVERLAP"}
