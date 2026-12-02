"""Score a complete pair of canonical-value prediction files against dev labels."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random


def score(dialogues: list, predictions: list) -> dict:
    gold = {(d["id"], p["id"]): p for d in dialogues for p in d["probes"] if p["type"] != "premise"}
    counts, totals = defaultdict(Counter), Counter(p["type"] for p in gold.values())
    seen, paired = set(), defaultdict(Counter)
    for row in predictions:
        key = row["dialogue"], row["probe"]
        method = row["method"]
        if method not in ("latest", "rules") or (key, method) in seen:
            raise ValueError("Unknown or duplicated prediction")
        seen.add((key, method))
        p = gold[key]
        ok = row["answer"] == p["gold"]
        counts[method][p["type"]] += ok
        paired[key[0]][method] += ok
    if len(seen) != 2 * len(gold):
        raise ValueError("Missing predictions")
    sizes = Counter(d for d, _ in gold)
    clusters = [(v["rules"] - v["latest"], sizes[d]) for d, v in sorted(paired.items())]
    rng = random.Random(0)
    estimates = []
    for _ in range(10000):
        sample = rng.choices(clusters, k=len(clusters))
        diff, size = map(sum, zip(*sample))
        estimates.append(100 * diff / size)
    estimates.sort()
    return dict(dialogues=len(dialogues), total=len(gold), per_type=totals, correct=counts,
                correct_total={m: sum(c.values()) for m, c in counts.items()},
                delta_ci95_pp=[round(estimates[i], 2) for i in (250, 9750)], seed=0, draws=10000)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=root / "data/ledgerdial/dev.jsonl")
    parser.add_argument("--run", type=Path, default=root / "results/ledgerdial_rules_dev")
    args = parser.parse_args()
    def load(path):
        return [json.loads(line) for line in path.read_text().splitlines()]
    summary = score(load(args.data), load(args.run / "answers.jsonl"))
    result = json.dumps(summary, indent=2)
    (args.run / "summary.json").write_text(result + "\n")
    print(result)
