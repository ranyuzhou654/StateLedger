"""Reconstruct the paired calendar inputs and score the two writers on each frozen extraction."""
import argparse
import csv
import hashlib
import json
import random
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from scripts.verify_report import EVIDENCE, ROOT, paired
from stateledger.ledger import FactLedger, norm_text
from stateledger.ledgerdial.explorer import load_trace
from stateledger.ledgerdial.ontology import SLOTS
from stateledger.time_anchor import anchor_single_change

FORMS = ROOT / "data/ledgerdial/calendar_forms.json"
SEED = 5701
KINDS = ("iso", "days", "approx", "absent")


def examples() -> list:
    """Two true dates per group. The two imprecise inputs must be identical across worlds."""
    rng = random.Random(SEED)
    rows = []
    choices = json.loads(FORMS.read_text())
    for i in range(60):
        slot = list(choices)[i % 2]
        template = choices[slot][(i // 2) % 3]
        old, new = rng.sample(SLOTS[slot]["values"], 2)
        report = date(2026, 1, 9) + timedelta(days=i*5)
        weeks = 2 + i % 5
        for extra in (0, 3):
            delta = 7*weeks + extra
            effective = report - timedelta(days=delta)
            phrases = dict(iso="on " + effective.isoformat(), days=f"{delta} days ago",
                           approx=f"about {weeks} weeks ago", absent="recently")
            for kind, phrase in phrases.items():
                msg = template.format(old=old, new=new, when=phrase)
                request = dict(turn=1, time=report.isoformat(), user=msg)
                rows.append(dict(group=i, kind=kind, old=old, new=new, slot=slot,
                                 prior=(report - timedelta(days=70)).isoformat(),
                                 effective=effective.isoformat(), request=request))
    return rows


def key(request: dict) -> str:
    return hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()


def requests() -> dict:
    # Only these three fields reach M1. Content-addressing shares the ambiguous inputs.
    return {key(x["request"]): x["request"] for x in examples()}


def predict(slot: str, old: str, prior: str, request: dict, events: list) -> tuple:
    ledger = FactLedger()
    ledger.apply_event(dict(slot=slot, entity="user", value=old, utterance_type="assertion"), 0, prior)
    for event in events:
        ledger.apply_event(event, request["turn"], request["time"], source_text=request["user"])
    return ledger.current_value(slot), ledger.user_records_by_slot().get(slot, [])


def outcome(records: list, old: str, new: str, start: str) -> int:
    # Requiring one open version with a unique start gives the paired ambiguity bound.
    before = [v for v in records if v["status"] == "superseded" and v["source_turn"] == 0]
    after = [v for v in records if v["status"] == "active"]
    return int(len(before) == len(after) == 1 and norm_text(before[0]["value"]) == norm_text(old)
               and norm_text(after[0]["value"]) == norm_text(new)
               and before[0]["valid_to"] == start == after[0]["valid_from"] and after[0]["source_turn"] == 1)


def score(rows: list, outputs: list) -> list:
    events = {x["key"]: x["events"] for x in outputs}
    if len(events) != len(outputs) or set(events) != {key(x["request"]) for x in rows}:
        raise ValueError("Missing, duplicate or unexpected extraction")
    result = []
    for row in rows:
        request = row["request"]
        original = events[key(request)]
        anchored = anchor_single_change(original, request["user"], request["time"])
        info = {k: v for k, v in row.items() if k != "request"}
        info.update(key=key(request), modified=int(anchored != original))
        if row["kind"] in ("absent", "approx") and info["modified"]:
            raise ValueError("Changed an imprecise request")
        current = {}
        for name, candidates in (("base", original), ("anchor", anchored)):
            now, records = predict(row["slot"], row["old"], row["prior"], request, candidates)
            current[name] = now
            info[name] = outcome(records, row["old"], row["new"], row["effective"])
            info[name+"_current"] = int(norm_text(now) == norm_text(row["new"]))
        if current["base"] != current["anchor"]:
            raise ValueError("A calendar-only intervention changed the current value")
        result.append(info)
    return result


def totals(rows: list) -> dict:
    results = {}
    for kind in KINDS:
        subset = [r for r in rows if r["kind"] == kind]
        groups = defaultdict(list)
        for r in subset:
            groups[r["group"]].append(r)
        ids = sorted(groups)
        ambiguous = kind in ("absent", "approx")
        for pair in groups.values():
            if len(pair) != 2 or len({r["effective"] for r in pair}) != 2:
                raise ValueError("Expected two different true dates per group")
            if (pair[0]["key"] == pair[1]["key"]) != ambiguous:
                raise ValueError("Unexpected information about the true date")
            if ambiguous and sum(x["base"] for x in pair) > 1:
                raise ValueError("Exceeded the identical-input bound")
        rng = random.Random(0)
        draws = [rng.choices(range(len(ids)), k=len(ids)) for _ in range(10_000)]
        a, b = [[sum(r[k] for r in groups[i]) for i in ids] for k in ("anchor", "base")]
        counts = {k: sum(r[k] for r in subset) for k in ("base_current", "modified")}
        counts.update(paired(a, b, [2]*len(ids), draws))
        counts["gain"] = sum(r["anchor"] > r["base"] for r in subset)
        counts["loss"] = sum(r["anchor"] < r["base"] for r in subset)
        counts["by_slot"] = {s: {m: sum(r[m] for r in subset if r["slot"] == s)
                                  for m in ("base", "anchor", "base_current")}
                             for s in sorted({r["slot"] for r in subset})}
        results[kind] = counts
    return results


def primary_scope(dialogues: list) -> dict:
    """Check whether the rule would modify the original Qwen candidates at all."""
    counts = {s: dict(turns=0, modified=0) for s in ("test", "replication")}
    for d in dialogues:
        row = counts[d["split"]]
        for t in d["steps"]:
            before = t["candidates"]
            row["turns"] += 1
            row["modified"] += int(anchor_single_change(before, t["user"], t["time"]) != before)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, help="Directory with local per-backbone extractions")
    args = parser.parse_args()
    stats, rows = {}, []
    for model in ("qwen", "phi"):
        folder = args.run or EVIDENCE
        output = load_trace(folder / f"calendar-{model}.jsonl.xz")
        scored = score(examples(), output)
        rows.extend(dict(model=model, **r) for r in scored)
        stats[model] = totals(scored)
        for kind, val in stats[model].items():
            print(model, kind, val["a"], val["b"], val["den"], "current", val["base_current"],
                  "gain/loss", val["gain"], val["loss"], val["lo"], val["hi"])
    stats["primary_scope"] = primary_scope(load_trace(EVIDENCE/"primary-trace.jsonl.xz"))
    print("Original Qwen candidates:", stats["primary_scope"])
    if args.run:
        out = ROOT / "results/final_analysis"
        out.mkdir(exist_ok=True, parents=True)
        (out / "calendar.json").write_text(json.dumps(stats, indent=2) + "\n")
        with (out / "calendar.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    elif stats != json.loads((EVIDENCE / "calendar.json").read_text()):
        raise ValueError("Calendar scores do not match the published evidence")


if __name__ == "__main__":
    main()
