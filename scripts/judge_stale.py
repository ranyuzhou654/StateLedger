"""Judge a run with STALE's official judge script, then write the accuracy table.

The official script (external/STALE/STALE/Evaluation/full_eval_performance.py) is called
unchanged so our numbers stay comparable with the paper. It reads JUDGE_API_KEY and
JUDGE_BASE_URL because we pass --judge-provider JUDGE.

The official script scores a failed judge call (e.g. HTTP 429) as "fail" for all three
dims, so we re-judge only those items in slower rounds and merge them back.
"""
import argparse
import hashlib
import json
import math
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


def valid_result(row: dict) -> bool:
    meta, evaluation = row.get("judge_meta"), row.get("evaluation")
    if not isinstance(meta, dict) or "error" in meta or not isinstance(evaluation, dict):
        return False
    for dim in stale_eval.DIM_NAMES:
        task = evaluation.get(f"{dim}_eval")
        if not isinstance(task, dict) or type(task.get("pass")) is not bool:
            return False
    return True


def input_digest(answers: dict, model: str) -> str:
    # Ignore cached-call counters and wall time. Neither reaches the official judge.
    content = [model, answers["summary"]["method"], answers["summary"]["model"], answers["data"]]
    for path in (OFFICIAL, OFFICIAL.with_name("judge_prompts.py"), stale.RAW_PATH):
        with path.open("rb") as stream:
            content.append(hashlib.file_digest(stream, "sha256").hexdigest())
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def collect(run_dir: Path, answers: dict, model: str, digest: str, concurrency: int, retries: int,
            batch_interval: float = 0) -> list:
    if not math.isfinite(batch_interval) or batch_interval < 0:
        raise ValueError("Expected a finite nonnegative batch interval")
    order = [r["uid"] for r in answers["data"]]
    if not order or len(order) != len(set(order)):
        raise ValueError("Expected a nonempty set of unique STALE IDs")
    checkpoint = run_dir / "judge_checkpoint.json"
    accepted = {}
    if checkpoint.exists():
        saved = json.loads(checkpoint.read_text(encoding="utf-8"))
        if saved["digest"] == digest:
            for row in saved["details"]:
                if row["uid"] in accepted or row["uid"] not in order or not valid_result(row):
                    raise ValueError("Invalid STALE checkpoint")
                accepted[row["uid"]] = row
    next_start = 0
    for attempt in range(retries + 1):
        pending = [r for r in answers["data"] if r["uid"] not in accepted]
        if not pending:
            break
        if attempt:
            print(f"[judge retry {attempt}] re-judging {len(pending)} items after 60 s", flush=True)
            time.sleep(60)
        # Each official call grades all three probes for one history independently.
        for i in range(0, len(pending), 10):
            chunk = pending[i:i + 10]
            expected = {r["uid"] for r in chunk}
            batch = run_dir / "judge_batch.json"
            llm._atomic_write(batch, json.dumps(dict(summary=answers["summary"], data=chunk), ensure_ascii=False))
            # Serial calls can still exceed the provider quota when inference is fast.
            remaining = next_start - time.monotonic()
            if remaining > 0:
                print(f"Waiting {remaining:.1f} s before the next STALE batch", flush=True)
                time.sleep(remaining)
            next_start = time.monotonic() + batch_interval
            rows = run_official(batch, run_dir / "judge_batch_eval.json", answers["summary"]["method"],
                                model, concurrency if not attempt else 1)
            ids = [r["uid"] for r in rows]
            if len(ids) != len(set(ids)) or set(ids) - expected:
                raise ValueError("Unexpected or repeated STALE verdict ID")
            accepted.update({d["uid"]: d for d in rows if valid_result(d)})
            llm._atomic_write(checkpoint, json.dumps(dict(digest=digest, details=list(accepted.values()))))
            print(f"Verified {len(accepted)}/{len(order)} STALE judgments", flush=True)
    if len(accepted) != len(order):
        raise ValueError(f"{len(order)-len(accepted)} incomplete STALE judgments. Resume with the same command.")
    return [accepted[uid] for uid in order]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--concurrency", type=int, default=10)
    ap.add_argument("--retry-rounds", type=int, default=5)
    ap.add_argument("--batch-interval", type=float,
                    help="Minimum seconds between ten-history batches (61 for serial Gemini 3.1 Flash Lite, else 0)")
    args = ap.parse_args()

    run_dir = ROOT / "results" / args.run
    answers = json.loads((run_dir / "answers.json").read_text(encoding="utf-8"))
    method = answers["summary"]["method"]
    judge = llm.endpoint("JUDGE")

    if args.concurrency <= 0 or args.retry_rounds < 0:
        ap.error("Expected positive concurrency and nonnegative retries")
    digest = input_digest(answers, judge["model"])
    interval = args.batch_interval
    if interval is None:
        interval = 61 if args.concurrency == 1 and judge["model"] == "gemini-3.1-flash-lite" else 0
    details = collect(run_dir, answers, judge["model"], digest, args.concurrency, args.retry_rounds, interval)
    llm._atomic_write(run_dir / "judge_details.json", json.dumps(details, ensure_ascii=False, indent=1))
    uid_type = {r["uid"]: r["type"] for r in answers["data"]}
    table = stale_eval.accuracy_table(details, uid_type)
    judge_usage = {k: sum((d["judge_meta"].get("usage") or {}).get(k, 0) for d in details)
                   for k in ("prompt_tokens", "completion_tokens")}
    summary = {
        "method": method,
        "backbone": answers["summary"]["model"],
        "judge": judge["model"],
        "accuracy": table,
        "judge_errors": [],
        "judge_input_sha256": digest,
        "answers_sha256": hashlib.sha256((run_dir / "answers.json").read_bytes()).hexdigest(),
        "verdicts_sha256": hashlib.sha256((run_dir / "judge_details.json").read_bytes()).hexdigest(),
        "usage": answers["summary"]["usage"],
        "judge_usage": judge_usage,
    }
    llm._atomic_write(run_dir / "summary.json", json.dumps(summary, indent=1))
    print(stale_eval.to_markdown({f"{method} ({summary['backbone']})": table}))


if __name__ == "__main__":
    main()
