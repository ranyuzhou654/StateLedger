"""Evaluate all-or-nothing continuation sets with source histories as clusters."""
import csv
import json
from collections import defaultdict
from pathlib import Path

from analyze_ledgerdial import digest, index_rows, read_method
from stateledger.ledgerdial.contrast import contrasts
from stateledger.paired_stats import comparisons

ROOT = Path(__file__).resolve().parents[1]
METHODS = ["llm_free", "full_context", "stateledger_never", "stateledger"]


def main():
    out = ROOT / "results"
    folder = out / "ledgerdial_contrast"
    data = folder / "contrast.jsonl"
    ds = index_rows(data, "id")
    raw = index_rows(ROOT / "data/ledgerdial/replication.jsonl", "id")
    if [r for d in raw.values() for r in contrasts(d)] != list(ds.values()):
        raise ValueError("Contrast data changed")
    cfg = json.loads((folder / "config.json").read_text())
    summary = json.loads((folder / "eval_summary.json").read_text())
    ref = json.loads((out / "ledgerdial_replication/config.json").read_text())
    if (digest(data) != cfg["data_sha256"] or cfg["backbone"]["model"] != ref["backbone"]["model"]
            or summary["judge"]["model"] != "gemini-3.1-flash-lite" or set(cfg["methods"]) != set(METHODS)):
        raise ValueError("Incorrect contrast model, judge or data")
    votes = {m: read_method(folder, m, ds)[0] for m in METHODS}
    probes, units = [], defaultdict(list)
    for d in ds.values():
        for p in d["probes"]:
            row = dict(group=d["group"], family=d["family"], condition=d["condition"], probe=p["id"],
                       slot=p["slot"], query="ever" if p["type"].startswith("ever_") else "current")
            for m in METHODS:
                row[m] = int(votes[m][p["id"]]["correct"])
            probes.append(row)
            units[d["group"], d["family"]].append(row)
    sets = []
    for (group, family), points in units.items():
        if len(points) != (6 if family == "existence" else 2):
            raise ValueError(f"Incomplete contrast at {group}/{family}")
        sets.append(dict(group=group, family=family, **{m: min(p[m] for p in points) for m in METHODS}))
    def compare(rows):
        return comparisons(rows, METHODS, "llm_free")
    result = dict(config=cfg, judge=summary["judge"]["model"], all=compare(probes),
                  pairs=compare([u for u in sets if u["family"] != "existence"]),
                  by_set={k: compare([u for u in sets if u["family"] == k]) for k in sorted({u["family"] for u in sets})},
                  condition={k: compare([p for p in probes if p["condition"] == k])
                             for k in sorted({p["condition"] for p in probes})})
    # A secondary comparison separates performance against the transcript from the B3 contrast.
    for endpoint, existence in (("pairs_full", False), ("existence_full", True)):
        subset = [u for u in sets if (u["family"] == "existence") == existence]
        result[endpoint] = comparisons(subset, METHODS, "full_context")
    for q in ("current", "ever"):
        result[q] = compare([p for p in probes if p["family"] == "existence" and p["query"] == q])
    for m in METHODS:
        if result["all"]["methods"][m]["num"] != summary["methods"][m]["overall_ok"]:
            raise ValueError(f"Inconsistent totals for {m}")
    dest = out / "final_analysis"
    dest.mkdir(exist_ok=True)
    (dest / "contrast.json").write_text(json.dumps(result, indent=2) + "\n")
    with (dest / "contrast.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(probes[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(probes)
    print("Both continuations", result["pairs"])
    print("All six answers", result["by_set"]["existence"])


if __name__ == "__main__":
    main()
