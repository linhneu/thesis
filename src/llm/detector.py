"""Ollama transport and independent validation of the annotation schema."""
import copy
import hashlib
import json
import time
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
MODEL = "qwen2.5:7b-instruct"
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 12288, "num_predict": 2048}
VERSION = "0.2"
VERSIONS = ("0.1", "0.2")
ISOLATED_FIELDS = {"context_evidence": [], "resolution_status": "NOT_SEARCHED",
                   "resolved_meaning": None}


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def request_json(path, payload=None, timeout=300):
    # Never use a remote endpoint or proxy for requirement text.
    req = Request("http://127.0.0.1:11434" + path,
                  data=None if payload is None else json.dumps(payload).encode("utf-8"),
                  headers={"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=timeout) as response:
        return json.load(response)


def validate_annotation(result, schema, rid, text):
    Draft202012Validator(schema).validate(result)
    if result["requirement_id"] != rid:
        raise ValueError("requirement_id mismatch")
    if set(result["ambiguity_types"]) != {i["type"] for i in result["issues"]}:
        raise ValueError("ambiguity_types do not match issues")
    if result["ambiguity_label"] == "U" and not result["review_note"].strip():
        raise ValueError("U requires a review note")
    repairs = []
    for issue in result["issues"]:
        span = issue["span"]
        start, end = issue["span_start"], issue["span_end"]
        if not span.strip() or span not in text:
            raise ValueError("span is not a verbatim substring")
        if not (start is not None and end is not None and
                0 <= start < end <= len(text) and text[start:end] == span):
            first = text.index(span)
            if text.find(span, first + 1) < 0:
                issue["span_start"], issue["span_end"] = first, first + len(span)
                repairs.append({"span": span, "old_offsets": [start, end],
                                "new_offsets": [first, first + len(span)]})
            else:
                # Do not guess which occurrence is intended.
                raise ValueError("ambiguous offset for repeated span")
        if not issue["explanation"].strip() or not issue["impact"].strip():
            raise ValueError("explanation and impact must be nonempty")
        if issue["type"] == "AMB06":
            if not (issue["missing_criterion"] or "").strip():
                raise ValueError("AMB06 requires a missing criterion")
        elif len({s.strip().casefold() for s in issue["interpretations"] if s.strip()}) < 2:
            raise ValueError("AMB01–05 require two distinct interpretations")
        if (issue["context_evidence"] or issue["resolution_status"] != "NOT_SEARCHED"
                or issue["resolved_meaning"] is not None):
            raise ValueError("No external context supplied in this baseline")
    return repairs


class LLMDetector:
    def __init__(self, model=MODEL, transport=request_json, version=VERSION):
        if version not in VERSIONS:
            raise ValueError(f"Unknown LLM baseline version: {version}")
        self.version = version
        self.model = model
        self.transport = transport
        schema_text = (ROOT / "configs/annotation_schema.json").read_text()
        guideline = (ROOT / "configs/annotation_guideline.md").read_text()
        prompt = (ROOT / "prompts/annotation_prompt.txt").read_text()
        self.schema = json.loads(schema_text)
        Draft202012Validator.check_schema(self.schema)
        self.system = (prompt + "\n\nGUIDELINE:\n" + guideline +
                       "\nNo context items are provided. All issues must use NOT_SEARCHED, "
                       "empty context_evidence and null resolved_meaning. Explanations in English.")
        self.generation_schema = self.schema
        if version == "0.2":
            # Context has not been supplied; these fields are protocol metadata,
            # not predictions. Do not ask the model to manufacture them.
            self.generation_schema = copy.deepcopy(self.schema)
            issue_schema = self.generation_schema["properties"]["issues"]["items"]
            for field in ISOLATED_FIELDS:
                del issue_schema["properties"][field]
                issue_schema["required"].remove(field)
            Draft202012Validator.check_schema(self.generation_schema)
            self.system = ((ROOT / "prompts/annotation_prompt_v02.txt").read_text() +
                           "\n\nGUIDELINE:\n" + guideline)
        self.metadata = {"method": "LLM_ONLY", "version": version, "model": model,
                         "options": OPTIONS.copy(), "prompt_sha256": digest(self.system),
                         "schema_sha256": digest(schema_text), "context": "NONE",
                         "offset_policy": "repair_unique_exact_match_only"}

        if version == "0.2":
            self.metadata.update(
                generation_schema_sha256=digest(json.dumps(self.generation_schema, sort_keys=True)),
                context_field_policy="application_constants_after_generation_validation",
            )

    def check_server(self):
        version = self.transport("/api/version")["version"]
        models = self.transport("/api/tags")["models"]
        match = next((m for m in models if m.get("name") == self.model), None)
        if not match or not match.get("digest"):
            raise RuntimeError(f"Local model not found: {self.model}. Run ollama pull {self.model}")
        self.metadata.update(ollama_version=version, model_digest=match["digest"])

    def detect(self, rid, text):
        return self._detect(rid, text, {"requirement_id": rid, "requirement_text": text})

    def _detect(self, rid, text, user_data):
        row = {"requirement_id": rid, "requirement_text": text, "status": "ERROR",
               "annotation": None, "repairs": [], "raw_response": None, "error": None}
        start = time.perf_counter()
        try:
            if not text.strip():
                row.update(status="EMPTY_TEXT", error="Empty requirement")
                return row
            user = json.dumps(user_data)
            # Conservative byte-length guard: not an exact tokenizer.
            if len((self.system + user).encode("utf-8")) + 256 > OPTIONS["num_ctx"] - OPTIONS["num_predict"]:
                row.update(status="INPUT_TOO_LONG", error="Conservative context-size guard")
                return row
            payload = {"model": self.model, "stream": False, "format": self.generation_schema,
                       "options": OPTIONS, "keep_alive": "2m",
                       "messages": [{"role": "system", "content": self.system},
                                    {"role": "user", "content": user}]}
            response = self.transport("/api/chat", payload)
            row.update(raw_response=response.get("message", {}).get("content"),
                       done_reason=response.get("done_reason"),
                       prompt_eval_count=response.get("prompt_eval_count"),
                       eval_count=response.get("eval_count"))
            if response.get("done") is not True or response.get("done_reason") not in ("stop", None):
                row.update(status="INCOMPLETE", error="Generation did not finish normally")
                return row
            if (response.get("prompt_eval_count") or 0) + OPTIONS["num_predict"] > OPTIONS["num_ctx"]:
                row.update(status="INCOMPLETE", error="Insufficient reserved context for generation")
                return row
            row["status"] = "INVALID_OUTPUT"
            result = json.loads(row["raw_response"])
            result, extras = self._decode_generated(result, user_data)
            row["repairs"] = validate_annotation(result, self.schema, rid, text)
            self._validate_extras(result, extras, user_data)
            row.update(status="OK", annotation=result, **extras)
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            row["elapsed_seconds"] = round(time.perf_counter() - start, 3)
        return row

    def _decode_generated(self, result, user_data):
        if self.version == "0.2":
            Draft202012Validator(self.generation_schema).validate(result)
            for issue in result["issues"]:
                issue.update(copy.deepcopy(ISOLATED_FIELDS))
        return result, {}

    def _validate_extras(self, result, extras, user_data):
        """Subclass extension point; baseline has no extra output."""
