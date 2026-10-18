"""Compare judged STALE runs: accuracy table, paired difference with bootstrap CI, and cost.

Example: python scripts/compare_stale_runs.py stale50_full_context stale50_cupmem
"""
import argparse
import json
from pathlib import Path

from stateledger import stale_eval

ROOT = Path(__file__).resolve().parents[1]
PRICE = {"in": 0.15, "out": 0.60}  # $/M tokens, DeepSeek V4.1 Flash off-peak on OpenCode Go


def load(run: str):
    d = ROOT / "results" / run
    summary = json.loads((d / "summary.json").read_text(encoding="utf-8"))
    details = json.loads((d / "judge_details.json").read_text(encoding="utf-8"))
    answers = json.loads((d / "answers.json").read_text(encoding="utf-8"))
    uid_type = {r["uid"]: r["type"] for r in answers["data"]}
    return summary, details, uid_type


def cost_row(summary: dict) -> str:
    u, n = summary["usage"], summary["accuracy"]["n_items"]
    tin = u["write"]["prompt_tokens"] + u["read"]["prompt_tokens"]
    tout = u["write"]["completion_tokens"] + u["read"]["completion_tokens"]
    dollars = tin / 1e6 * PRICE["in"] + tout / 1e6 * PRICE["out"]
    return (f"| {summary['method']} | {u['write']['calls'] / n:.0f} / {u['read']['calls'] / n:.0f} "
            f"| {u['write']['prompt_tokens'] / n / 1e6:.2f}M / {u['read']['prompt_tokens'] / n / 1e6:.2f}M "
            f"| {tout / n / 1e3:.1f}K | ${dollars / n:.3f} | ${dollars:.2f} |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help="first run is the reference for paired differences")
    args = ap.parse_args()

    loaded = {r: load(r) for r in args.runs}
    # Score every run on the same items, so a sample missing from one run cannot shift the table.
    shared = set.intersection(*(set(uid_type) for _, _, uid_type in loaded.values()))
    print(f"Items judged in every run: {len(shared)}\n")
    print(stale_eval.to_markdown({
        s["method"]: stale_eval.accuracy_table([d for d in details if d["uid"] in shared], uid_type)
        for s, details, uid_type in loaded.values()}))

    passes = {r: stale_eval.item_passes(details) for r, (_, details, _) in loaded.items()}
    ref_summary, ref = loaded[args.runs[0]][0], passes[args.runs[0]]
    print("\nPaired difference vs", ref_summary["method"], "(mean of 3 dims per item, 95% bootstrap CI over items)")
    for run in args.runs[1:]:
        diff, lo, hi = stale_eval.bootstrap_diff(ref, passes[run])
        print(f"- {loaded[run][0]['method']}: {diff:+.1f} pp [{lo:+.1f}, {hi:+.1f}] on {len(shared)} items")

    print("\n| Method | calls/item (write / read) | input tokens/item (write / read) | output/item | $/item | $ total |")
    print("|---|---|---|---|---|---|")
    for s, _, _ in loaded.values():
        print(cost_row(s))


if __name__ == "__main__":
    main()
