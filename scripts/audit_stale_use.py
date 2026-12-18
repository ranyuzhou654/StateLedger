"""Second-pass, method-blind review of every primary answer with a nonempty stale list."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from stateledger.paired_stats import comparisons

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/final_analysis"
LABELS = ROOT / "docs/report/evidence/stale-use-audit.csv"
SPLITS = ("test", "replication")
METHODS = ("stateledger", "llm_free")
PROMPT_FIELDS = ("question", "type", "gold", "stale", "wrong")
POST = {"correction", "ever_after_correction", "evidence_withdrawal"}


def index(path: Path) -> dict:
    rows = list(map(json.loads, path.read_text().splitlines()))
    items = {r["probe"]: r for r in rows}
    if not items or len(items) != len(rows):
        raise ValueError(f"Empty or duplicate rows in {path}")
    return items


def masked(probe: dict, answer: str) -> tuple:
    item = {k: probe[k] for k in PROMPT_FIELDS}
    item["answer"] = answer
    digest = hashlib.sha256(json.dumps(item, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return digest, item


def prepare() -> tuple:
    tasks, rows = {}, []
    for split in SPLITS:
        data = map(json.loads, (ROOT / f"data/ledgerdial/{split}.jsonl").read_text().splitlines())
        answers = {m: index(ROOT / f"results/ledgerdial_{split}/answers_{m}.jsonl") for m in METHODS}
        probes = set()
        for d in data:
            for p in d["probes"]:
                uid = p["id"]
                if uid in probes:
                    raise ValueError(f"Duplicate probe {uid}")
                probes.add(uid)
                if not p["stale"]:
                    continue
                if p["gold"] in p["stale"]:
                    raise ValueError(f"Ambiguous reference for {uid}")
                row = dict(split=split, group=d["id"], probe=uid, type=p["type"], known=int(p["gold"] != "UNKNOWN"))
                for m in METHODS:
                    a = answers[m][uid]
                    if a["dialogue"] != d["id"] or a["method"] != m:
                        raise ValueError(f"Misaligned prediction for {uid}")
                    h, task = masked(p, a["answer"])
                    tasks[h] = task
                    row[m + "_sha"] = h
                rows.append(row)
        if any(set(answers[m]) != probes for m in METHODS):
            raise ValueError(f"Incomplete answer pairs for {split}")
    blind = [dict(blind=i+1, sha256=h, **tasks[h]) for i, h in enumerate(sorted(tasks))]
    return blind, rows


def decisions(tasks: list, labels: list) -> dict:
    result = {}
    for task, row in zip(tasks, labels, strict=True):
        if int(row["blind"]) != task["blind"] or row["sha256"] != task["sha256"]:
            raise ValueError("Masked order or text has changed")
        code = row["label"]
        if code not in ("C", "S", "U", "O") or (code == "C" and task["gold"] == "UNKNOWN"):
            raise ValueError(f"Invalid decision for {task['blind']}")
        result[task["sha256"]] = (task, code)
    return result


def outcomes(label: str, known: int) -> tuple:
    # A withdrawal calls for uncertainty. For a known answer the same response is an abstention error.
    return int(label == "S"), int(label == "C" or (label == "U" and not known)), int(label == "U" and known)


def score(split: str, rows: list, reviews: dict) -> dict:
    for m in METHODS:
        judged = index(ROOT / f"results/ledgerdial_{split}/judged_{m}.jsonl")
        for row in rows:
            grade = judged[row["probe"]]
            task, code = reviews[row.pop(m+"_sha")]
            if any(task[f] != grade[f] for f in ("type", "gold", "answer", "stale", "wrong")):
                raise ValueError(f"Judgment differs from input at {row['probe']}")
            row[m+"_blind"] = task["blind"]
            row[m+"_label"] = code
            row[m], row[m+"_correct"], row[m+"_abstain"] = outcomes(code, row["known"])
            row[m+"_original"] = int(grade["used_stale"])
            row[m+"_graded"] = int(grade["correct"])
    out = {}
    population = {r["group"] for r in rows}
    for name, suffix, subset in (
        ("all", "", rows), ("correct", "_correct", rows), ("original", "_original", rows),
        ("abstain", "_abstain", [r for r in rows if r["known"]]),
        ("excluding_dates", "", [r for r in rows if r["type"] != "as_of"]),
        ("post", "", [r for r in rows if r["type"] in POST]),
        ("post_full", "", [r for r in rows if r["type"] in POST]),
    ):
        keys = [m + suffix for m in METHODS]
        out[name] = comparisons(subset, keys, keys[1], population if name == "post_full" else None)
        print(split, name, [t["num"] for t in out[name]["methods"].values()], out[name]["deltas"][keys[0]])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--score", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    blind, rows = prepare()
    path = OUT / "blind_stale_use.jsonl"
    expected = "".join(json.dumps(t, ensure_ascii=False) + "\n" for t in blind)
    print(len(rows), "paired probes,", len(blind), "distinct rating tasks")
    if not args.score:
        path.write_text(expected)
        return
    if path.read_text() != expected:
        raise ValueError("Changed masked material")
    with LABELS.open() as stream:
        marked = decisions(blind, list(csv.DictReader(stream)))
    for split in SPLITS:
        subset = [r for r in rows if r["split"] == split]
        out = score(split, subset, marked)
        (OUT / f"{split}_misuse.json").write_text(json.dumps(out, indent=2) + "\n")
        with (OUT / f"{split}_misuse.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, list(subset[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(subset)


if __name__ == "__main__":
    main()
