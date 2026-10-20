"""Generate a LedgerDial split: timeline -> gold ledger -> probes -> rendered and verified dialogue.

Example: python scripts/gen_ledgerdial.py --split dev --n 20 --seed-base 2000
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tqdm import tqdm

from stateledger import llm
from stateledger.ledgerdial import gold, probes, render, timeline

ROOT = Path(__file__).resolve().parents[1]


def build(dialogue_id: str, seed: int, styles: list, ep: dict) -> dict:
    spec = timeline.sample_spec(dialogue_id, seed, styles)
    ledger, transitions = gold.track(spec["events"])
    rendered = render.render_verified(spec, ep)
    return {**spec, "turns": rendered["turns"], "ledger": ledger,
            "transitions": {str(t): ops for t, ops in transitions.items()},
            "probes": probes.make_probes(spec, ledger),
            "verification": {"unresolved": rendered["unresolved"],
                             "failed_turns_per_round": rendered["failed_turns_per_round"]}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--n", type=int, required=True)
    ap.add_argument("--seed-base", type=int, required=True, help="dialogue i uses seed seed_base + i")
    # dev uses direct and conversational phrasing; "indirect" is held out for test (PROJECT_PROPOSAL.md §5.1).
    ap.add_argument("--styles", default="direct,conversational")
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    ep = llm.endpoint("GENERATOR")
    jobs = [(f"{args.split}-{i:02d}", args.seed_base + i) for i in range(args.n)]
    with ThreadPoolExecutor(args.workers) as pool:
        dialogues = list(tqdm(pool.map(lambda j: build(*j, args.styles.split(","), ep), jobs), total=len(jobs)))

    out = ROOT / "data/ledgerdial" / f"{args.split}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in dialogues), encoding="utf-8")

    unresolved = sum(len(d["verification"]["unresolved"]) for d in dialogues)
    turns = sum(len(d["turns"]) for d in dialogues)
    print(f"wrote {len(dialogues)} dialogues, {sum(len(d['probes']) for d in dialogues)} probes to {out}")
    print(f"generator: {llm.describe(ep)}; turns failing verification after repair: {unresolved}/{turns}")


if __name__ == "__main__":
    main()
