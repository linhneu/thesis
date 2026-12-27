"""Run Hybrid v2.0 verification from an existing complete v1.2 pilot."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.hybrid.verification import VerificationDetector,read_cached_stage1,verify_source_selection
from scripts.run_llm import run_workbook


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage1",type=Path,required=True)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--sheet",default="Requirements")
    p.add_argument("--limit",type=int,default=50)
    p.add_argument("--seed",type=int,default=123)
    p.add_argument("--resume",action="store_true")
    p.add_argument("--check-only",action="store_true",help="Validate input/cache alignment without calling Ollama")
    a=p.parse_args()
    if a.limit<0:
        p.error("--limit must be >= 0")
    if a.output.resolve()==a.stage1.resolve():
        p.error("Output must not overwrite cached stage 1")
    records,meta,sha=read_cached_stage1(a.stage1)
    verify_source_selection(a.input,a.sheet,a.limit,a.seed,records,meta)
    if a.check_only:
        print(f"Cache/input alignment OK: {len(records)} requirements; no Ollama calls.")
        return
    d=VerificationDetector(records,meta,sha,model=meta["model"])
    print(json.dumps(run_workbook(d,a.input,a.output,a.sheet,a.limit,a.seed,a.resume),indent=2))
    print("Output:",a.output)


if __name__=="__main__":
    main()
