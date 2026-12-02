"""Compare user-version survival and required writes with the per-turn fixture."""
import json
from collections import Counter
from pathlib import Path


def audit(row: dict, records: dict) -> dict:
    active = {}
    counts = Counter()
    for event in row["events"]:
        turn = event["turn"]
        actual_ops = []
        live = {}
        for slot, versions in records.items():
            for version in versions:
                start, end = version["source_turn"], version["closed_turn"]
                if start <= turn and (end is None or end > turn):
                    live[slot] = (version["value"], start)
                if start == turn:
                    actual_ops.append(("open", slot, version["value"]))
                if end == turn:
                    op = "retract" if version["status"] == "retracted" else "supersede"
                    actual_ops.append((op, slot, version["value"]))
        expected = []
        for item in row["transitions"][str(turn)]:
            if item["entity"] != "user":
                continue
            op, slot, value = item["op"], item["slot"], item["value"]
            expected.append((op, slot, value))
            if op == "open":
                active[slot] = (value, turn)
            elif op in ("supersede", "retract"):
                del active[slot]
        if event["type"] in ("temporal_update", "late_update", "correction", "evidence_withdrawal"):
            counts["required_updates"] += 1
            counts["missed_updates"] += sorted(expected) != sorted(actual_ops)
        # Count a terminal checkpoint once if it is also a non-changing turn.
        if event["type"] in ("filler", "third_party", "hypothetical", "historical", "reaffirmation") or turn == row["events"][-1]["turn"]:
            counts["version_checks"] += len(active)
            counts["missing_versions"] += sum(live.get(s) != v for s, v in active.items())
    return counts


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    run = root / "results/ledgerdial_rules_dev"
    rows = {d["id"]: d for d in map(json.loads, (root / "data/ledgerdial/dev.jsonl").read_text().splitlines())}
    totals = {"rules": Counter(), "latest": Counter()}
    seen = set()
    for trace in map(json.loads, (run / "traces.jsonl").read_text().splitlines()):
        key = trace["method"], trace["dialogue"]
        if key in seen:
            raise ValueError("Duplicate trace")
        seen.add(key)
        totals[key[0]].update(audit(rows[key[1]], trace["records"]))
    if len(seen) != len(rows) * len(totals):
        raise ValueError("Missing traces")
    report = json.dumps(totals, indent=2)
    (run / "writes.json").write_text(report + "\n")
    print(report)
