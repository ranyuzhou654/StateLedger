"""Judge a run with STALE's official judge script, then write the accuracy table.

The official script (external/STALE/STALE/Evaluation/full_eval_performance.py) is called
unchanged so our numbers stay comparable with the paper. It reads JUDGE_API_KEY and
JUDGE_BASE_URL because we pass --judge-provider JUDGE.

The official script scores a failed judge call (e.g. HTTP 429) as "fail" for all three
dims, so we re-judge only those items in slower rounds and merge them back.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from stateledger import llm, stale, stale_eval

ROOT = Path(__file__).resolve().parents[1]
OFFICIAL = ROOT / "external/STALE/STALE/Evaluation/full_eval_performance.py"


def run_official(answers_path: Path, out_path: Path, method: str, model: str, concurrency: int) -> list:
    subprocess.run([
        sys.executable, str(OFFICIAL),
        "--answers-path", str(answers_path),
        "--dataset-path", str(stale.RAW_PATH),
        "--output-path", str(out_path),
        "--conflict-type", "T1_T2",
        "--model-method", method,
        "--judge-model", model,
        "--judge-provider", "JUDGE",
        "--concurrency", str(concurrency),
    ], check=True, env=os.environ.copy())
    return json.loads(out_path.read_text(encoding="utf-8"))["details"]


def failed(details: list) -> list:
    return [d["uid"] for d in details if "error" in d.get("judge_meta", {})]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--concurrency", type=int, default=10)
    ap.add_argument("--retry-rounds", type=int, default=5)
    args = ap.parse_args()

    run_dir = ROOT / "results" / args.run
    answers = json.loads((run_dir / "answers.json").read_text(encoding="utf-8"))
    method = answers["summary"]["method"]
    judge = llm.endpoint("JUDGE")

    details = run_official(run_dir / "answers.json", run_dir / "eval.json", method, judge["model"], args.concurrency)
    for round_ in range(args.retry_rounds):
        todo = set(failed(details))
        if not todo:
            break
        print(f"[judge retry {round_ + 1}] re-judging {len(todo)} items after 60 s")
        time.sleep(60)  # Gemini's 429 responses ask for a ~30-60 s back-off
        retry_answers = run_dir / "judge_retry_answers.json"
        retry_answers.write_text(json.dumps(
            {"summary": answers["summary"], "data": [r for r in answers["data"] if r["uid"] in todo]},
            ensure_ascii=False), encoding="utf-8")
        redone = {d["uid"]: d for d in run_official(
            retry_answers, run_dir / "judge_retry_eval.json", method, judge["model"], concurrency=1)}
        details = [redone.get(d["uid"], d) for d in details]

    (run_dir / "judge_details.json").write_text(json.dumps(details, ensure_ascii=False, indent=1), encoding="utf-8")
    errors = failed(details)
    uid_type = {r["uid"]: r["type"] for r in answers["data"]}
    table = stale_eval.accuracy_table(details, uid_type)
    judge_usage = {k: sum((d["judge_meta"].get("usage") or {}).get(k, 0) for d in details)
                   for k in ("prompt_tokens", "completion_tokens")}
    summary = {
        "method": method,
        "backbone": answers["summary"]["model"],
        "judge": judge["model"],
        "accuracy": table,
        "judge_errors": errors,
        "usage": answers["summary"]["usage"],
        "judge_usage": judge_usage,
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(stale_eval.to_markdown({f"{method} ({summary['backbone']})": table}))
    if errors:
        print(f"WARNING: {len(errors)} judge calls still failed and were scored as fail: {errors}")


if __name__ == "__main__":
    main()
