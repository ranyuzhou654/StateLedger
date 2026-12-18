"""Prepare a text-only second review of rendered messages and audit the cached M1 candidates."""
import argparse
import csv
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from stateledger.ledger import _norm_entity

ROOT = Path(__file__).resolve().parents[1]
SLOTS = {"residence.city": "c", "commute.mode": "t", "diet": "d", "job.employer": "j",
         "meeting.weekly_sync": "m", "pet": "p", "allergy": "a", "hobby": "h"}
PREFIX = {"historical": "P", "hypothetical": "H", "third_party": "T",
          "correction": "C", "evidence_withdrawal": "W"}
SPLITS = ("dev", "test", "replication")


def target(e: dict) -> str:
    if e["type"] == "filler":
        return "-"
    if e["type"] == "temporal_update" and e["value"] == "NONE":
        return "N" + SLOTS[e["slot"]]
    return PREFIX.get(e["type"], "") + SLOTS[e["slot"]]


def sample(dialogues: dict) -> list:
    rng = random.Random(56)
    rows = []
    for split in SPLITS:
        for d in dialogues[split]:
            extra = []
            for t, e in zip(d["turns"], d["events"], strict=True):
                code = target(e)
                risk = len(code) > 1 and code[0] in "CTWN"
                row = dict(split=split, dialogue=d["id"], turn=t["turn"], user=t["user"],
                           gold=code, risk=int(risk), delayed=int(e["type"] == "late_update"))
                if split == "dev" or risk or row["delayed"]:
                    rows.append(row)
                else:
                    extra.append(row)
            if extra:
                rows.append(rng.choice(extra))
    rng.shuffle(rows)
    for i, r in enumerate(rows, 1):
        r["id"] = f"L{i:03}"
        r["hash"] = hashlib.sha256(r["user"].encode()).hexdigest()[:12]
    return rows


def agreement(rows: list) -> dict:
    n = len(rows)
    same = sum(r["gold"] == r["observed"].rstrip("*") for r in rows)
    uncertain = sum("*" in r["observed"] or r["observed"] == "?" for r in rows)
    clear = sum(r["gold"] == r["observed"] for r in rows)
    return dict(n=n, agree=same, clear_agree=clear, inference_or_ambiguous=uncertain,
                flagged_dialogues=sorted({r["dialogue"] for r in rows if r["gold"] != r["observed"]}))


def event_audit(e: dict, candidates: list) -> Counter:
    c = Counter(turns=1, candidates=len(candidates))
    if e["type"] == "filler":
        c.update(fillers=1, filler_positive=int(bool(candidates)))
        return c
    user = e["entity"] == "user"
    matched = [v for v in candidates if v["slot"] == e["slot"]]
    aligned = [v for v in matched if (_norm_entity(v.get("entity")) == "user") == user]
    exact = [v for v in aligned if str(v.get("utterance_type")).lower() == e["type"]]
    c.update(eligible=1, detected=int(bool(candidates)), slot=int(bool(matched)), slot_role=int(bool(aligned)),
             exact_type_slot_role=int(bool(exact)), user_if_other=int(not user and len(matched) > len(aligned)))
    return c


def write_csv(file: Path, rows: list) -> None:
    with file.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    out = ROOT / "results/final_analysis"
    out.mkdir(exist_ok=True, parents=True)
    ds = {s: list(map(json.loads, (ROOT / f"data/ledgerdial/{s}.jsonl").read_text().splitlines())) for s in SPLITS}
    rows = sample(ds)
    if not args.score:
        write_csv(out / "text_review.csv", [{k: r[k] for k in ("id", "hash", "user")} for r in rows])
        print("Review items", len(rows))
        return
    with (ROOT / "docs/report/evidence/text-review.csv").open() as stream:
        for row, rating in zip(rows, csv.DictReader(stream), strict=True):
            if (row["id"] != rating["id"] or row["hash"] != rating["hash"] or
                    not re.fullmatch(r"(?:[PHTCWN]?[ctdjmpha]\*?|[-?])", rating["observed"])):
                raise ValueError(f"Invalid review {row['id']}")
            row["observed"] = rating["observed"]
            row["note"] = rating["note"]
    write_csv(out / "text_review_scored.csv", rows)
    from run_ledgerdial_batch import _extract_all_turns
    from stateledger.replay import CacheReplay

    report, turns = {}, []
    for split, dialogues in ds.items():
        cfg = json.loads((ROOT / f"results/ledgerdial_{split}/config.json").read_text())
        engine = CacheReplay(cfg["backbone"]["model"])
        grid, _ = _extract_all_turns(dialogues, engine)
        per_type, total = defaultdict(Counter), Counter()
        for d, groups in zip(dialogues, grid, strict=True):
            for e, events in zip(d["events"], groups, strict=True):
                c = event_audit(e, events)
                per_type[e["type"]].update(c)
                total.update(c)
                turns.append(dict(split=split, dialogue=d["id"], turn=e["turn"], type=e["type"],
                                  slot=e.get("slot", "-"), candidates=len(events),
                                  detected=int(bool(events)), target_slot=c["slot"],
                                  slot_role=c["slot_role"], typed=c["exact_type_slot_role"]))
        subset = [r for r in rows if r["split"] == split]
        report[split] = dict(text=agreement(subset), high_risk=agreement([r for r in subset if r["risk"]]),
                             delayed=agreement([r for r in subset if r["delayed"]]), m1=total, by_type=per_type)
        print(split, report[split]["text"], report[split]["high_risk"], total)
    write_csv(out / "event_audit.csv", turns)
    (out / "event_audit.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
