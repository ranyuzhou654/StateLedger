"""Pick a fixed, type-balanced subset of STALE uids so every method runs on the same items."""
import argparse
import json
from pathlib import Path

from stateledger import stale

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    uids = stale.stratified_uids(stale.load(), args.n, args.seed)
    out = ROOT / f"data/stale_subset{args.n}_seed{args.seed}.json"
    out.write_text(json.dumps(uids, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(uids)} uids to {out}")


if __name__ == "__main__":
    main()
