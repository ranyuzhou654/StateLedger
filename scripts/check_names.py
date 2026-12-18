"""Check named answers using the fixed city and employer lists without a model judge."""
import argparse
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

from stateledger.ledgerdial.ontology import SLOTS
from stateledger.paired_stats import comparisons

ROOT = Path(__file__).resolve().parents[1]
NAMED = ("residence.city", "job.employer")
UNCERTAIN = re.compile(
    r"\b(unknown|unclear|uncertain|insufficient|unspecified|undetermined|not known|cannot confirm|"
    r"cannot (?:be )?determine\w*|not (?:explicitly |specifically )?"
    r"(?:mention|specif|provid|stat|reveal|indicat)\w*|no (?:information|evidence))\b"
)


def normal(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).casefold().replace("&", " and ")
    return " " + " ".join(re.findall(r"\w+", s)) + " "


def name_flags(slot: str, gold: str, answer: str) -> dict:
    if slot not in NAMED or gold not in SLOTS[slot]["values"]:
        raise ValueError("Expected a name from one of the two predefined pools")
    text = normal(answer)
    seen = {v for v in SLOTS[slot]["values"] if normal(v) in text}
    return dict(contains=int(gold in seen), unique=int(seen == {gold}), no_name=int(not seen),
                uncertainty=int(not seen and bool(UNCERTAIN.search(text))))


def collect(data: dict, grades: dict) -> list:
    rows = []
    for d in data.values():
        for p in d["probes"]:
            if p["slot"] not in NAMED or p["type"] == "premise":
                continue
            qid = p["id"]
            row = dict(group=d["id"], probe=qid, slot=p["slot"], type=p["type"])
            for m, graded in grades.items():
                flags = name_flags(p["slot"], p["gold"], graded[qid]["answer"])
                ok = int(graded[qid]["correct"])
                row[m] = flags["contains"]
                for field in ("unique", "no_name", "uncertainty"):
                    row[f"{m}_{field}"] = flags[field]
                row[f"{m}_grade"] = ok
                row[f"{m}_omitted"] = ok * (1 - flags["contains"])
                row[f"{m}_accepted_uncertainty"] = ok * flags["uncertainty"]
            rows.append(row)
    return rows


def blinded(data: dict, grades: dict, rows: list) -> tuple:
    questions = {p["id"]: p for d in data.values() for p in d["probes"]}
    unique, keys = {}, {}
    for row in rows:
        qid = row["probe"]
        p = questions[qid]
        for m, judgments in grades.items():
            item = dict(question=p["question"], gold=p["gold"], answer=judgments[qid]["answer"])
            digest = hashlib.sha256(json.dumps(item, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            keys[qid, m] = digest
            unique[digest] = item
    return [dict(blind=i+1, sha256=h, **unique[h]) for i, h in enumerate(sorted(unique))], keys


def attach_review(rows: list, tasks: list, keys: dict, grades: dict, labels: Path) -> None:
    with labels.open() as source:
        judgments = list(csv.DictReader(source))
    marked = {}
    for a, b in zip(judgments, tasks, strict=True):
        if int(a["blind"]) != b["blind"] or a["sha256"] != b["sha256"] or a["ok"] not in ("0", "1"):
            raise ValueError("Blinded labels no longer match the assigned names")
        marked[a["sha256"]] = int(a["ok"])
    for r in rows:
        for m in grades:
            r[m+"_review"] = marked[keys[r["probe"], m]]


def main():
    from analyze_ledgerdial import BASE, digest, index_rows, read_method

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("dev", "test", "replication"))
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    sample = args.split
    run = ROOT / f"results/ledgerdial_{sample}"
    cfg = json.loads((run / "config.json").read_text())
    data = ROOT / cfg["data"]
    if digest(data) != cfg["data_sha256"]:
        raise ValueError("Input dialogues changed")
    ds = index_rows(data, "id")
    grades = {m: read_method(run, m, ds)[0] for m in BASE}
    rows = collect(ds, grades)
    tasks, keys = blinded(ds, grades, rows)
    dest = ROOT / "results/final_analysis"
    dest.mkdir(exist_ok=True, parents=True)
    (dest / f"blind_{sample}_names.jsonl").write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in tasks))
    print(len(tasks), "distinct question, reference and answer triples")
    counts = {m: {f: sum(r[m+"_"+f] for r in rows)
                  for f in ("no_name", "uncertainty", "omitted", "accepted_uncertainty")} for m in BASE}
    summary = dict(all=comparisons(rows, BASE, "llm_free"),
                   unique=comparisons(rows, [m+"_unique" for m in BASE], "llm_free_unique"),
                   grade=comparisons(rows, [m+"_grade" for m in BASE], "llm_free_grade"), counts=counts,
                   types=dict(Counter(r["type"] for r in rows)), slots=dict(Counter(r["slot"] for r in rows)))
    if args.score:
        attach_review(rows, tasks, keys, grades, ROOT / f"docs/report/evidence/{sample}-names-audit.csv")
        summary["review"] = comparisons(rows, [m+"_review" for m in BASE], "llm_free_review")
        summary["distinct"] = len(tasks)
        for m in BASE:
            pairs = [(r[m+"_review"], r[m+"_grade"]) for r in rows]
            counts[m]["only_review"] = pairs.count((1, 0))
            counts[m]["only_judge"] = pairs.count((0, 1))
            counts[m]["review_without_name"] = sum(r[m+"_review"] and not r[m] for r in rows)
            print(m, "review", sum(x for x, _ in pairs), counts[m])
    (dest / f"{sample}_names.json").write_text(json.dumps(summary, indent=2) + "\n")
    with (dest / f"{sample}_names.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(sample, summary["slots"], "out of", len(rows), "in", summary["all"]["groups"], "dialogues")
    for m in BASE:
        print(m, summary["all"]["methods"][m]["num"], summary["unique"]["methods"][m+"_unique"]["num"],
              summary["grade"]["methods"][m+"_grade"]["num"], counts[m])
    print(summary["all"]["deltas"]["stateledger"], summary["unique"]["deltas"]["stateledger_unique"])


if __name__ == "__main__":
    main()
