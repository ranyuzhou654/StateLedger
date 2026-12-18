"""Separate acquisition from retention and check the provenance supplied to the answer model."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from stateledger.ledger import FactLedger, norm_text, values_match
from stateledger.ledgerdial.diagnostics import active_at

ROOT = Path(__file__).resolve().parents[1]
SL, B3 = "stateledger", "llm_free"
KINDS = ("historical", "hypothetical", "third_party")


def distractors(d: dict, stores: dict) -> list:
    rows = []
    for e in d["events"]:
        if e["type"] not in KINDS:
            continue
        t, slot = e["turn"], e["slot"]
        ref, = [v for v in d["ledger"][f"user|{slot}"] if v["status"] == "active"]
        if ref["source_turn"] >= t:
            raise ValueError("Expected a fact established before the distractor")
        row = dict(group=d["id"], turn=t, kind=e["type"], slot=slot)
        for m in (SL, B3):
            for position, at in (("before", t-1), ("after", t)):
                live = active_at(stores[m], at)
                v = live.get(slot, {}).get("value")
                row[f"{m}_{position}"] = int(values_match(v, ref["value"], slot))
                row[f"{m}_{position}_strict"] = int(v is not None and norm_text(v) == norm_text(ref["value"]))
        rows.append(row)
    return rows


def provenance(d: dict, records: dict) -> list:
    ledger = FactLedger()
    ledger.records = {f"user|{s}": vs for s, vs in records.items()}
    rows = []
    for p in d["probes"]:
        if p["gold"] == "UNKNOWN":
            continue
        slot = p["slot"]
        # For these probes the exact target has one non-retracted source.
        candidates = [r for r in d["ledger"][f"user|{slot}"] if r["status"] in ("active", "superseded")
                      and r["value"] == p["gold"]]
        if len(candidates) != 1:
            raise ValueError(f"Ambiguous gold provenance at {p['id']}")
        ref = candidates[0]
        ev = ledger.read_evidence(p["question"])
        sr = ev.get("supporting_record")
        target = ref["source_turn"]
        row = dict(group=d["id"], probe=p["id"], gold_turn=target, cited_turn="", cited=int(bool(sr)),
                   correct=0, joint=0, verbatim=0)
        if sr:
            source = sr["source_turn"]
            row["cited_turn"] = source
            row["correct"] = int(ev["slot"] == slot and values_match(sr["value"], p["gold"], slot))
            if row["correct"] and source == target:
                row["joint"] = 1
                # M3 supplies the source turn. This is a separate audit of its underlying record.
                matching = [v for v in records[slot] if all(v[k] == val for k, val in sr.items())]
                evidence = {v["evidence"] for v in matching}
                if len(evidence) != 1:
                    raise ValueError(f"Ambiguous stored evidence at {p['id']}")
                text, = evidence
                row["verbatim"] = int(bool(text) and text in d["turns"][source]["user"])
        rows.append(row)
    return rows


def preservation(rows: list, suffix: str = "") -> dict:
    matched = [r for r in rows if all(r[f"{m}_before{suffix}"] for m in (SL, B3))]
    result = dict(n=len(rows), matched=len(matched))
    for m in (SL, B3):
        before, after = f"{m}_before{suffix}", f"{m}_after{suffix}"
        result[m] = dict(before=sum(r[before] for r in rows), lost=sum(r[before] * (1-r[after]) for r in rows),
                         recovered=sum((1-r[before]) * r[after] for r in rows),
                         missed_both=sum((1-r[before]) * (1-r[after]) for r in rows),
                         matched_lost=sum(1-r[after] for r in matched))
    return result


def main():
    from stateledger.paired_stats import comparisons

    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=("test", "replication", "dev"))
    split = parser.parse_args().split
    folder = ROOT / f"results/ledgerdial_{split}"
    cfg = json.loads((folder / "config.json").read_text())
    path = ROOT / cfg["data"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != cfg["data_sha256"]:
        raise ValueError("Input hash mismatch")
    ds = list(map(json.loads, path.read_text().splitlines()))
    traces = {}
    for m in (SL, B3):
        tr = list(map(json.loads, (folder / f"traces_{m}.jsonl").read_text().splitlines()))
        if [t["dialogue"] for t in tr] != [d["id"] for d in ds]:
            raise ValueError("Invalid dialogue order")
        traces[m] = [t["records"] for t in tr]
    rows, sources = [], []
    for i, d in enumerate(ds):
        stores = {m: v[i] for m, v in traces.items()}
        rows.extend(distractors(d, stores))
        sources.extend(provenance(d, stores[SL]))
    out = dict(all=preservation(rows), strict=preservation(rows, "_strict"))
    for k in KINDS:
        out[k] = preservation([r for r in rows if r["kind"] == k])
    for when in ("before", "after"):
        table = [dict(group=r["group"], **{m: r[f"{m}_{when}"] for m in (SL, B3)}) for r in rows]
        out[when] = comparisons(table, [SL, B3], B3)
    out["sources"] = dict(n=len(sources), **{k: sum(r[k] for r in sources)
                                          for k in ("cited", "correct", "joint", "verbatim")})
    dest = ROOT / "results/final_analysis"
    dest.mkdir(parents=True, exist_ok=True)
    for tag, values in (("retention", rows), ("provenance", sources)):
        with (dest / f"{split}_{tag}.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, list(values[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(values)
    (dest / f"{split}_preservation.json").write_text(json.dumps(out, indent=2) + "\n")
    print(split, out["all"], out["strict"], out["sources"])
    for t in ("before", "after"):
        print(t, out[t]["deltas"][SL])


if __name__ == "__main__":
    main()
