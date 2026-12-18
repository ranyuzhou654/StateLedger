"""Bound external score changes when capped answer labels are untrusted."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/report/evidence"
DIM = {"SR": "dim1", "PR": "dim2", "IPA": "dim3"}


def bounds(rows: list, outputs: dict, whole_history: bool = False) -> dict:
    if not rows or "rag" not in outputs:
        raise ValueError("Missing observations or retrieval baseline")
    stale = "dimension" in rows[0]
    if stale:
        cells = Counter((r["type"], r["dimension"]) for r in rows)
        if set(cells) != {(k, d) for k in ("T1", "T2") for d in DIM} or len(set(cells.values())) != 1:
            raise ValueError("Raw success counts require six balanced STALE cells")
    elif whole_history:
        raise ValueError("History-level sensitivity is specific to STALE")
    ids = [(r["id"], DIM[r["dimension"]] if stale else "qa") for r in rows]
    if len(set(ids)) != len(rows) or len({u for u, _ in ids})*(3 if stale else 1) != len(rows):
        raise ValueError("Incorrect task coverage")
    result = {}
    for method, meta in outputs.items():
        capped = {(v["uid"], v["dim"]) for v in meta["capped"]}
        if (len(capped) != meta["max_length_outputs"] or len(capped) != len(meta["capped"])
                or not capped <= set(ids)):
            raise ValueError("Invalid cap coordinates")
        affected = {key for key in ids if key[0] in {u for u, _ in capped}} if whole_history else capped
        values = {key: int(r[method]) for key, r in zip(ids, rows, strict=True)}
        if not set(values.values()) <= {0, 1}:
            raise ValueError("Expected binary grades")
        fixed = sum(v for key, v in values.items() if key not in affected)
        result[method] = dict(correct=sum(values.values()), at_limit=len(capped), uncertain=len(affected),
                              lower=fixed, upper=fixed+len(affected))
    baseline = result["rag"]
    for method, entry in result.items():
        if method != "rag":
            entry["gap"] = [entry["lower"]-baseline["upper"], entry["upper"]-baseline["lower"]]
    return dict(n=len(rows), methods=result)


def calculate(folder: Path) -> dict:
    findings = {}
    for tag in ("lme", "stale"):
        run = json.loads((folder/f"{tag}-run.json").read_text())
        with (folder/f"{tag}.csv").open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        findings[tag] = bounds(rows, run["answers"])
        if tag == "stale":
            # Three predictions for the same history enter one joint grading prompt.
            findings["stale_history"] = bounds(rows, run["answers"], whole_history=True)
    return findings


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--evidence", type=Path, default=EVIDENCE)
    ap.add_argument("--export", action="store_true")
    args = ap.parse_args()
    result = calculate(args.evidence)
    if args.export:
        path = ROOT / "results/final_analysis/output-limits.json"
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(json.dumps(result, indent=2)+"\n")
    elif result != json.loads((args.evidence/"output-limits.json").read_text()):
        raise ValueError("Output-limit analysis changed")
    for tag, item in result.items():
        for name, r in item["methods"].items():
            print(tag, name, r["correct"], [r["lower"], r["upper"]], "/", item["n"], r.get("gap", "reference"))


if __name__ == "__main__":
    main()
