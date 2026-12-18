"""Audit seed disjointness, rendered-dialogue overlap, gold regeneration and verification flags."""
import hashlib
import json
import re
from itertools import combinations
from pathlib import Path

from stateledger.ledgerdial.validate import check_data

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "data/ledgerdial"
SPLITS = {"dev": (2000, 20), "test": (3000, 60), "replication": (4000, 60)}


def identity(d: dict) -> tuple:
    return tuple(t["user"].strip().casefold() for t in d["turns"])


def main():
    report, all_rows = {}, {}
    for name, (start, n) in SPLITS.items():
        path = DIR / f"{name}.jsonl"
        rows = list(map(json.loads, path.read_text().splitlines()))
        if [d["seed"] for d in rows] != list(range(start, start + n)):
            raise ValueError(f"Incorrect seed sequence: {name}")
        ds = {d["id"]: d for d in rows}
        if len(ds) != n or len({identity(d) for d in rows}) != n:
            raise ValueError(f"Duplicate dialogue: {name}")
        info = check_data(ds, name)
        info["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        info["flagged_dialogues"] = len({f["dialogue"] for f in info["flags"]})
        for flag in info["flags"]:
            turn = ds[flag["dialogue"]]["turns"][flag["turn"]]
            words = re.findall(r"\bcar\w*", turn["user"] + " " + turn["assistant"], re.I)
            if "['car']" in flag["reason"]:
                flag["car_tokens"] = words
        all_rows[name] = ds
        report[name] = info
    for a, b in combinations(SPLITS, 2):
        left, right = all_rows[a].values(), all_rows[b].values()
        overlap = {identity(d) for d in left} & {identity(d) for d in right}
        if overlap:
            raise ValueError(f"Overlapping dialogues: {a}/{b}")
        shared = {t for d in left for t in identity(d)} & {t for d in right for t in identity(d)}
        report[f"{a}_{b}"] = dict(shared_dialogues=len(overlap), shared_user_strings=len(shared))
    pilot = list(map(json.loads, (DIR / "test_sub18.jsonl").read_text().splitlines()))
    if len({d["id"] for d in pilot}) != 18 or not all(d == all_rows["test"][d["id"]] for d in pilot):
        raise ValueError("Unexpected pilot subset")
    report["pilot"] = dict(dialogues=len(pilot), probes=sum(len(d["probes"]) for d in pilot))
    out = ROOT / "results/final_analysis"
    out.mkdir(parents=True, exist_ok=True)
    (out / "splits.json").write_text(json.dumps(report, indent=2) + "\n")
    for split in SPLITS:
        print(split, {k: report[split][k] for k in ("dialogues", "turns", "probes", "cells", "flags")})


if __name__ == "__main__":
    main()
