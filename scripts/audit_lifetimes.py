"""Separate errors already present on a version's opening turn from later losses."""
import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from scripts.verify_report import EVIDENCE, ROOT, paired
from stateledger.ledger import audit_ledger_dialogue, norm_text, values_match
from stateledger.ledgerdial.diagnostics import STABLE_TYPES, active_at
from stateledger.ledgerdial.explorer import load_trace

SL, B3 = "stateledger", "llm_free"


def windows(d: dict) -> list:
    """The clock here is ingestion turn. Open versions include those later corrected away."""
    active = {}
    versions = []
    for event in d["events"]:
        t = event["turn"]
        for op in d["transitions"][str(t)]:
            slot = op["slot"]
            if op["entity"] != "user":
                continue
            if op["op"] in ("retract", "supersede"):
                if slot not in active or active[slot]["value"] != op["value"]:
                    raise ValueError(f"Unmatched close at {d['id']}/{t}")
                active.pop(slot)
            elif op["op"] == "open":
                if slot in active:
                    raise ValueError(f"Multiple live values for {d['id']}/{t}")
                record = dict(group=d["id"], slot=slot, value=op["value"], source=t, end=t, checks=[])
                versions.append(record)
                active[slot] = record
        for record in active.values():
            record["end"] = t
            if event["type"] in STABLE_TYPES or t == d["events"][-1]["turn"]:
                record["checks"].append(t)
    return versions


def classify(d: dict, stores: dict) -> list:
    observed = {m: {e["turn"]: active_at(store, e["turn"]) for e in d["events"]} for m, store in stores.items()}
    observations = []
    for v in windows(d):
        row = dict(group=v["group"], source=v["source"], last=v["end"], slot=v["slot"],
                   versions=1, checks=len(v["checks"]), exposed=int(bool(v["checks"])))
        for m in (SL, B3):
            for suffix in ("", "_strict"):
                def hit(t):
                    value = observed[m][t].get(v["slot"], {}).get("value")
                    if suffix:
                        return value is not None and norm_text(value) == norm_text(v["value"])
                    return values_match(value, v["value"], v["slot"])

                first, last = hit(v["source"]), hit(v["end"])
                wrong = sum(not hit(t) for t in v["checks"])
                flags = dict(start_miss=not first, end_miss=not last, recovered=not first and last,
                             lost=first and not last, both_wrong=not first and not last,
                             wrong=wrong, from_hit=wrong if first else 0, from_miss=wrong if not first else 0)
                row.update({m+"_"+k+suffix: int(n) for k, n in flags.items()})
        observations.append(row)
    for m, records in stores.items():
        ref = audit_ledger_dialogue(d, records)
        if (sum(r["checks"] for r in observations) != ref.get("fir_checks", 0)
                or sum(r[m+"_wrong"] for r in observations) != ref.get("false_invalidations", 0)):
            raise ValueError(f"Version partition does not recover original FIR on {d['id']}/{m}")
    return observations


def partition(rows: list, draws: int = 10_000) -> dict:
    clusters = defaultdict(Counter)
    for r in rows:
        clusters[r["group"]].update({k: v for k, v in r.items() if isinstance(v, int)})
    counts = [clusters[k] for k in sorted(clusters)]
    rng = random.Random(0)
    boot = [rng.choices(range(len(counts)), k=len(counts)) for _ in range(draws)]
    data = dict(groups=len(counts), exposed=sum(c["exposed"] for c in counts))
    for suffix in ("", "_strict"):
        for key in ("start_miss", "end_miss", "recovered", "lost", "both_wrong", "wrong", "from_hit", "from_miss"):
            a, b = [[c[m+"_"+key+suffix] for c in counts] for m in (SL, B3)]
            field = "checks" if key in ("wrong", "from_hit", "from_miss") else "versions"
            data[key+suffix] = paired(a, b, [c[field] for c in counts], boot)
    return data


def collect(dialogues: list, source: dict) -> list:
    if len(dialogues) != len(source) or {d["id"] for d in dialogues} != set(source):
        raise ValueError("Mismatched lifecycle sample")
    return [r for d in dialogues for r in classify(source[d["id"]], {SL: d["records"], B3: d["others"][B3]})]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=ROOT / "results/final_analysis")
    args = parser.parse_args()
    args.dest.mkdir(parents=True, exist_ok=True)
    archive = load_trace(EVIDENCE / "primary-trace.jsonl.xz")
    for split in ("test", "replication"):
        source = ROOT / f"data/ledgerdial/{split}.jsonl"
        inputs = {d["id"]: d for d in map(json.loads, source.read_text().splitlines())}
        rows = collect([d for d in archive if d["split"] == split], inputs)
        estimates = partition(rows)
        with (args.dest / f"{split}_versions.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        (args.dest / f"{split}_versions.json").write_text(json.dumps(estimates, indent=2) + "\n")
        print(split, len(rows), "versions,", estimates["exposed"], "checked at least once")
        for k in ("wrong", "from_hit", "from_miss", "start_miss", "end_miss", "lost", "both_wrong", "recovered"):
            print(k, estimates[k])


if __name__ == "__main__":
    main()
