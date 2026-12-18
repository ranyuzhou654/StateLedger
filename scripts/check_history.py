"""Compare transaction-time snapshots with complete, independent prefix replay from cached inputs."""
import argparse
import json
from collections import Counter
from pathlib import Path

from run_ledgerdial_batch import _extract_all_turns, run_stateledger_variant
from stateledger.history import evidence_at, records_at
from stateledger.replay import CacheReplay

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=("dev", "test", "replication"))
    args = parser.parse_args()
    run = ROOT / f"results/ledgerdial_{args.split}"
    cfg = json.loads((run / "config.json").read_text())
    ds = list(map(json.loads, (ROOT / cfg["data"]).read_text().splitlines()))
    traces = list(map(json.loads, (run / "traces_stateledger.jsonl").read_text().splitlines()))
    replay = CacheReplay(cfg["backbone"]["model"])
    grid, recs = _extract_all_turns(ds, replay)
    summary, reports = Counter(), []
    for i, (d, tr) in enumerate(zip(ds, traces, strict=True)):
        if d["id"] != tr["dialogue"]:
            raise ValueError("Trace mismatch")
        records = tr["records"]
        for t, event in enumerate(d["events"]):
            prefix = dict(d, turns=d["turns"][:t+1], events=d["events"][:t+1], probes=[])
            actual, = run_stateledger_variant([prefix], "selective", replay, [grid[i][:t+1]], [recs[i][:t+1]])
            expected = {s: vs for s, vs in actual["records"].items() if vs}
            summary["prefixes_with_empty_keys"] += int(expected != actual["records"])
            if expected != records_at(records, t):
                raise ValueError(f"Different versions for {d['id']} at turn {t}")
            summary["prefixes_match"] += 1
            if event["type"] != "late_update":
                continue
            probe, = [p for p in d["probes"] if p["slot"] == event["slot"] and p["type"] == "as_of"]
            pre, post = [evidence_at(records, probe["question"], k) for k in (t-1, t)]
            summary["late_reports"] += 1
            summary["value_changed"] += int(pre["resolved_value"] != post["resolved_value"])
            reports.append(dict(id=probe["id"], report_turn=t, report_date=event["time"],
                                reference_date=event["valid_from"], asked_date=post["query_date"],
                                before=pre["resolved_value"], after=post["resolved_value"], gold=probe["gold"]))
        summary["dialogues"] += 1
    dest = ROOT / "results/final_analysis"
    dest.mkdir(parents=True, exist_ok=True)
    print(args.split, summary)
    (dest / f"{args.split}_snapshots.json").write_text(json.dumps(
        dict(summary=summary, late_reports=reports), indent=2) + "\n")


if __name__ == "__main__":
    main()
