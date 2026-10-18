"""Run the full-context (bare backbone) baseline on a STALE subset.

Writes results/<run>/answers.json in the format STALE's official judge expects.
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tqdm import tqdm

from stateledger import full_context, llm, stale

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uids", default="data/stale_subset50_seed0.json")
    ap.add_argument("--run", required=True, help="results/<run>/ is created")
    ap.add_argument("--limit", type=int, help="only the first N items, for smoke tests")
    # STALE's trim budget for 128K models: 128000 - 2048 output - 512 margin, minus room for the prompt.
    ap.add_argument("--max-history-tokens", type=int, default=125000)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    ep = llm.endpoint("BACKBONE")
    items = stale.load(uids=json.loads((ROOT / args.uids).read_text())[: args.limit])
    out_dir = ROOT / "results" / args.run
    out_dir.mkdir(parents=True, exist_ok=True)

    with ThreadPoolExecutor(args.workers) as pool:
        records = list(tqdm(pool.map(lambda it: full_context.answer_item(it, ep, args.max_history_tokens), items),
                            total=len(items)))

    calls = [{"usage": m["usage"], "cached": m["cached"]}
             for r in records for m in r["target_model_meta"].values()]
    summary = {
        "method": "full_context",
        "model": ep["model"],
        "backbone": llm.describe(ep),
        "n_items": len(records),
        "trimmed_items": sum(r["trim"]["kept_sessions"] < 50 for r in records),
        "usage": {"write": llm.sum_usage([]), "read": llm.sum_usage(calls)},
        "args": vars(args),
    }
    (out_dir / "answers.json").write_text(
        json.dumps({"summary": summary, "data": records}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
