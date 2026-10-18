"""Judge a run with STALE's official judge script, then write the accuracy table.

The official script (external/STALE/STALE/Evaluation/full_eval_performance.py) is called
unchanged so our numbers stay comparable with the paper. It reads JUDGE_API_KEY and
JUDGE_BASE_URL because we pass --judge-provider JUDGE.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from stateledger import llm, stale, stale_eval

ROOT = Path(__file__).resolve().parents[1]
OFFICIAL = ROOT / "external/STALE/STALE/Evaluation/full_eval_performance.py"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--concurrency", type=int, default=10)
    args = ap.parse_args()

    run_dir = ROOT / "results" / args.run
    answers = json.loads((run_dir / "answers.json").read_text(encoding="utf-8"))
    eval_path = run_dir / "eval.json"
    judge = llm.endpoint("JUDGE")

    subprocess.run([
        sys.executable, str(OFFICIAL),
        "--answers-path", str(run_dir / "answers.json"),
        "--dataset-path", str(stale.RAW_PATH),
        "--output-path", str(eval_path),
        "--conflict-type", "T1_T2",
        "--model-method", answers["summary"]["method"],
        "--judge-model", judge["model"],
        "--judge-provider", "JUDGE",
        "--concurrency", str(args.concurrency),
    ], check=True, env=os.environ.copy())

    evaluation = json.loads(eval_path.read_text(encoding="utf-8"))
    errors = [d["uid"] for d in evaluation["details"] if "error" in d.get("judge_meta", {})]
    uid_type = {r["uid"]: r["type"] for r in answers["data"]}
    table = stale_eval.accuracy_table(evaluation["details"], uid_type)
    summary = {
        "method": answers["summary"]["method"],
        "backbone": answers["summary"]["model"],
        "judge": judge["model"],
        "accuracy": table,
        "judge_errors": errors,
        "usage": answers["summary"]["usage"],
        "judge_usage": evaluation["summary"]["judge_stats"],
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(stale_eval.to_markdown({f"{summary['method']} ({summary['backbone']})": table}))
    if errors:
        print(f"WARNING: {len(errors)} judge calls failed and were scored as fail: {errors}")


if __name__ == "__main__":
    main()
