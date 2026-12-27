"""Run versioned hybrid with the same sampling/checkpoint/export code as LLM-only."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.hybrid.detector import HybridDetector, MODEL, VERSION, VERSIONS
from scripts.run_llm import run_workbook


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
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--seed", type=int, default=123)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    d = HybridDetector(args.model, version=args.version)
    if args.text is not None:
        d.check_server()
        print(json.dumps(d.detect(args.id, args.text), indent=2, ensure_ascii=False))
    else:
        if not args.output:
            parser.error("--output required with --input")
        print(json.dumps(run_workbook(d, args.input, args.output, args.sheet,
                                      args.limit, args.seed, args.resume), indent=2))
        print("Output:", args.output)


if __name__ == "__main__":
    main()
