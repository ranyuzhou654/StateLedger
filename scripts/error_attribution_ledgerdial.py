"""EvalMem-style 5-stage error attribution & M4 gate diagnostics for LedgerDial runs.

Stages (PROJECT_PROPOSAL.md §2.5 & §6.6):
  1. ledger_write_error (FIR / MUR / wrong active value stored)
  2. temporal_interval_error (value present, but valid_from/valid_to missed as_of query date)
  3. generation_error (M3 deterministic reader resolved exact gold value, yet LLM answer failed judge)
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from stateledger.ledger import FactLedger, values_match


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--method", default="stateledger")
    args = ap.parse_args()

    dialogues = {d["id"]: d for d in map(json.loads, args.data.read_text(encoding="utf-8").splitlines()) if d}
    traces = {r["dialogue"]: r for r in map(json.loads, (args.run / f"traces_{args.method}.jsonl").read_text(encoding="utf-8").splitlines())}
    judged = [json.loads(l) for l in (args.run / f"judged_{args.method}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    stages = Counter()
    by_style = {}
    examples = []

    for r in judged:
        if r["correct"]:
            continue
        did = r["dialogue"]
        style = r["style"]
        d = dialogues[did]
        p = next(x for x in d["probes"] if x["id"] == r["probe"])

        # Reconstruct FactLedger from exported user records to check what M3 deterministically resolved
        led = FactLedger()
        recs = traces[did]["records"] or {}
        for slot, vs in recs.items():
            led.records[f"user|{slot}"] = vs
        ev = led.read_evidence(p["question"])
        resolved = ev.get("resolved_value", "UNKNOWN")

        m3_matched = values_match(resolved, p["gold"], p["slot"])
        if m3_matched:
            stage = "generation_or_judge"
        elif p["type"] == "as_of":
            # Check if gold value exists in slot history at all -> temporal interval vs missing value
            slot_vals = [v["value"] for v in recs.get(p["slot"], []) if v.get("status") != "retracted"]
            stage = "temporal_interval_error" if any(values_match(v, p["gold"], p["slot"]) for v in slot_vals) else "extraction_or_transition_error"
        else:
            stage = "extraction_or_transition_error"

        stages[stage] += 1
        by_style.setdefault(style, Counter())[stage] += 1
        examples.append({
            "probe": r["probe"], "style": style, "type": p["type"], "slot": p["slot"],
            "gold": p["gold"], "m3_resolved": resolved, "answer": r["answer"], "stage": stage,
        })

    report = {
        "method": args.method,
        "total_probes": len(judged),
        "total_errors": sum(stages.values()),
        "stages": dict(stages),
        "by_style": {k: dict(v) for k, v in sorted(by_style.items())},
        "sample_errors": examples[:25],
    }
    out = args.run / f"error_attribution_{args.method}.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "sample_errors"}, indent=2))


if __name__ == "__main__":
    main()
