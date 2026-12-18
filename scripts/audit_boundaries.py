"""Evaluate both sides of each change from frozen histories without generating answers."""
import argparse
import csv
import json
import random
from collections import defaultdict
from datetime import date, timedelta

from scripts.verify_report import EVIDENCE, ROOT, paired
from stateledger.history import records_at
from stateledger.ledger import UNKNOWN, FactLedger, norm_text, values_match
from stateledger.ledgerdial.diagnostics import active_at
from stateledger.ledgerdial.explorer import load_trace
from stateledger.ledgerdial.gold import value_at


def evaluate(d: dict, records: dict) -> list:
    dates = [t["time"] for t in d["turns"]]
    if not dates or dates != sorted(set(dates)):
        raise ValueError("This audit requires distinct, increasing recording dates")
    rows = []
    for e in d["events"]:
        if e["type"] not in ("temporal_update", "late_update") or e["entity"] != "user":
            continue
        t, slot, start = e["turn"], e["slot"], e["valid_from"]
        if dates[t] != e["time"] or start > dates[t]:
            raise ValueError("Invalid recording date")
        days = [(date.fromisoformat(start) - timedelta(days=1)).isoformat(), start]
        gold = [value_at(d["ledger"], "user|" + slot, day) for day in days]
        if gold != [e["old_value"], e["value"]] or None in gold or gold[0] == gold[1]:
            raise ValueError("The two dates do not uniquely bracket the reference change")

        # Both lookups stop at the same report turn. Never read information from later turns.
        prefix = records_at({slot: records.get(slot, [])}, t)
        store = FactLedger()
        store.records["user|" + slot] = prefix.get(slot, [])
        valid = [store.value_as_of(slot, day) for day in days]
        recorded = []
        for day in days:
            cutoff = sum(x <= day for x in dates[:t+1]) - 1
            recorded.append(active_at(prefix, cutoff).get(slot, {}).get("value", UNKNOWN))

        lag = (date.fromisoformat(dates[t]) - date.fromisoformat(start)).days
        row = dict(group=d["id"], turn=t, slot=slot, type=e["type"], effective=start, report=dates[t],
                   delayed=int(lag > 0), lag_days=lag, partial_week=int(bool(lag % 7)),
                   old=gold[0], new=gold[1])
        for key, values in (("valid", valid), ("recorded", recorded)):
            checks = [values_match(v, target, slot) for v, target in zip(values, gold, strict=True)]
            row.update({key+"_old": values[0], key+"_new": values[1], key+"_before": int(checks[0]),
                        key+"_on": int(checks[1]), key+"_pair": int(all(checks)),
                        key+"_strict": int(list(map(norm_text, values)) == list(map(norm_text, gold)))})
        rows.append(row)
    return rows


def compare(rows: list, draws: int = 10_000) -> dict:
    clusters = defaultdict(list)
    for row in rows:
        clusters[row["group"]].append(row)
    ids = sorted(clusters)
    if not ids:
        raise ValueError("Expected nonempty changes")
    rng = random.Random(0)
    boot = [rng.choices(range(len(ids)), k=len(ids)) for _ in range(draws)]
    n = [len(clusters[k]) for k in ids]
    report = {field: sum(r[field] for r in rows) for field in
              ("valid_before", "valid_on", "recorded_before", "recorded_on", "partial_week")}
    for label in ("pair", "strict"):
        a, b = [[sum(r[mode+"_"+label] for r in clusters[k]) for k in ids] for mode in ("valid", "recorded")]
        report[label] = paired(a, b, n, boot)
    report["won"] = sum(r["valid_pair"] > r["recorded_pair"] for r in rows)
    report["lost"] = sum(r["valid_pair"] < r["recorded_pair"] for r in rows)
    return report


def audit(archive: list) -> tuple:
    summary, all_rows = {}, []
    for split in ("test", "replication"):
        data = ROOT / f"data/ledgerdial/{split}.jsonl"
        inputs = list(map(json.loads, data.read_text().splitlines()))
        traces = [d for d in archive if d["split"] == split]
        stores = {d["id"]: d["records"] for d in traces}
        if len(traces) != len(stores) or len(inputs) != len(stores) or {d["id"] for d in inputs} != set(stores):
            raise ValueError("Mismatched calendar histories")
        rows = [r for d in inputs for r in evaluate(d, stores[d["id"]])]
        summary[split] = dict(all=compare(rows), same_day=compare([r for r in rows if not r["delayed"]]),
                              delayed=compare([r for r in rows if r["delayed"]]))
        all_rows.extend(rows)
    return summary, all_rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Compare to the published counts without writing files")
    args = parser.parse_args()
    summary, rows = audit(load_trace(EVIDENCE / "primary-trace.jsonl.xz"))
    if args.check:
        if summary != json.loads((EVIDENCE / "boundaries.json").read_text()):
            raise ValueError("Stored calendar estimates disagree with the trace")
    else:
        path = ROOT / "results/final_analysis"
        path.mkdir(parents=True, exist_ok=True)
        (path / "boundaries.json").write_text(json.dumps(summary, indent=2) + "\n")
        with (path / "boundaries.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for split, subsets in summary.items():
        for name, d in subsets.items():
            print(split, name, d["pair"], "gains/losses", d["won"], d["lost"])


if __name__ == "__main__":
    main()
