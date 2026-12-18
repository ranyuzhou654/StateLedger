"""Check second-review evidence pointers against frozen LongMemEval adapter traces."""
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def locate(ledger: dict, indices: list, category: str, pointers: list) -> str:
    versions = [v for group in ledger.values() for v in group]
    active = [i for i, v in enumerate(versions) if v["status"] == "active"]
    if len(indices) != len(set(indices)) or not set(indices) <= set(range(len(active))):
        raise ValueError("Invalid retrieval")
    shown = {active[j] for j in indices}
    if not set(pointers) <= set(range(len(versions))) or len(set(pointers)) != len(pointers):
        raise ValueError("Invalid version reference")
    if category not in ("direct", "derived", "partial", "absent") or (not pointers) != (category == "absent"):
        raise ValueError("Invalid review")
    if category in ("partial", "absent"):
        return category
    if set(pointers) <= shown:
        return "visible"
    if set(pointers) <= set(active):
        return "ranked_out"
    return "inactive"


def main():
    results = ROOT / "results"
    source = results / "longmemeval_ku"
    run = results / "transfer_lme_replay"
    dest = results / "final_analysis"
    dest.mkdir(exist_ok=True)
    ledgers = {r["uid"]: r["ledger"] for r in json.loads((run / "ledgers.json").read_text())}
    retrieved = {r["uid"]: r["fact_indices"] for r in json.loads((run / "retrieval.json").read_text())}
    errors = [r for r in map(json.loads, (source / "judged_stateledger_open.jsonl").read_text().splitlines())
              if r["correct"] is False]
    rag = {r["id"]: r["correct"] for r in map(json.loads, (source / "judged_rag.jsonl").read_text().splitlines())}
    with (ROOT / "docs/report/evidence/lme-failures.csv").open() as stream:
        reviews = list(csv.DictReader(stream))
    if [r["id"] for r in errors] != [r["id"] for r in reviews] or not errors:
        raise ValueError("Review must cover all and only the original errors in order")
    table = Counter()
    for review in reviews:
        uid = review["id"]
        where = locate(ledgers[uid], retrieved[uid], review["support"],
                       [int(x) for x in review["versions"].split()])
        review.update(location=where, rag_correct=int(rag[uid]))
        table[where] += 1
    result = dict(n=len(errors), locations=table, support=Counter(r["support"] for r in reviews),
                  visible_direct=sum(r["location"] == "visible" and r["support"] == "direct" for r in reviews),
                  rag_correct={k: sum(r["rag_correct"] for r in reviews if r["location"] == k) for k in table})
    (dest / "lme_failures.json").write_text(json.dumps(result, indent=2) + "\n")
    with (dest / "lme_failures.csv").open("w", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=list(reviews[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(reviews)
    print(result)


if __name__ == "__main__":
    main()
