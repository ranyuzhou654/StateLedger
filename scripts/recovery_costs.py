"""Descriptive sensitivity of recorded checkpoint errors to the cost of filling an empty slot."""
import argparse
import json
from fractions import Fraction
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
METHODS = ("stateledger_recover", "names_only", "stateledger", "stateledger_never")


def regions(lines: dict) -> list:
    """Find changes in the minimized count at nonnegative relative costs using exact arithmetic."""
    if not lines or any(len(pair) != 2 or any(type(n) is not int or n < 0 for n in pair)
                        for pair in lines.values()):
        raise ValueError("Each alternative needs two nonnegative counts")
    crossings = {Fraction(0)}
    for (a, b), (c, d) in combinations(lines.values(), 2):
        if b != d:
            x = Fraction(c - a, b - d)
            if x > 0:
                crossings.add(x)
    ordered = sorted(crossings)
    result = []
    for left, right in zip(ordered, [*ordered[1:], ordered[-1]+2], strict=True):
        x = (left+right)/2
        costs = {key: a+b*x for key, (a, b) in lines.items()}
        winners = sorted(k for k, cost in costs.items() if cost == min(costs.values()))
        if not result or winners != result[-1]["methods"]:
            result.append({"from": str(left), "methods": winners})
    return result


def sensitivity(data: dict) -> dict:
    report = {}
    for tag in ("test", "replication", "phi"):
        cells = {**data[tag]["totals"], "names_only": data[tag]["named_only"]}
        if len({(cells[m]["fir_checks"], cells[m]["expected_empty"]) for m in METHODS}) != 1:
            raise ValueError("Cannot weight different evaluation populations")
        counts = {m: [cells[m]["false_invalidations"], cells[m]["spurious_live"]] for m in METHODS}
        report[tag] = dict(counts=counts, equal_cost={k: sum(v) for k, v in counts.items()}, regions=regions(counts))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="Use local writing results and save thresholds")
    args = parser.parse_args()
    evidence = ROOT / "docs/report/evidence"
    stats = ROOT / "results/final_analysis"
    path = stats / "recovery_writes.json" if args.export else evidence / "recovery.json"
    report = sensitivity(json.loads(path.read_text()))
    if args.export:
        (stats/"recovery_costs.json").write_text(json.dumps(report, indent=2)+"\n")
    elif report != json.loads((evidence/"recovery_costs.json").read_text()):
        raise ValueError("Weighted counts or thresholds changed")
    for tag, result in report.items():
        print(tag, list(result["equal_cost"].values()), result["regions"])


if __name__ == "__main__":
    main()
