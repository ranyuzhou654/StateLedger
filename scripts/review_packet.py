"""Prepare masked offline forms or score separately supplied review files. No model calls."""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from scripts import audit_event_labels, check_judge
from stateledger.ledgerdial.explorer import as_html, load_trace

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "results/review"
PACKETS = ("replication", "test", "messages")


def prepare(tag: str) -> tuple:
    if tag == "messages":
        sets = {s: [json.loads(line) for line in (ROOT / f"data/ledgerdial/{s}.jsonl").read_text().splitlines()]
                for s in audit_event_labels.SPLITS}
        rows = audit_event_labels.sample(sets)
        items = [dict(id=r["id"], user=r["user"]) for r in rows]
        reference = {r["id"]: r["gold"] for r in rows}
    else:
        trace = load_trace(ROOT / "docs/report/evidence/primary-trace.jsonl.xz")
        answers = {(m, q["id"]): a for d in trace if d["split"] == tag for q in d["questions"]
                   for m, a in q["answers"].items()}
        rows = check_judge.sample(tag, recorded=answers)
        items = [dict(id=key, **r) for key, _, _, r in rows]
        reference = {key: {f: answers[m, q][f] for f in check_judge.FLAGS} for key, m, q, _ in rows}
    if len(items) != len(reference) or len(items) != (705 if tag == "messages" else 180):
        raise ValueError("Missing samples or duplicate IDs in packet")
    version = dict(protocol="review-v1", task=tag, items=items)
    sha = hashlib.sha256(json.dumps(version, sort_keys=True).encode()).hexdigest()
    return dict(version, sha256=sha), reference


def validate(packet: dict, submission: dict) -> dict:
    if submission.get("sha256") != packet["sha256"]:
        raise ValueError("This file belongs to a different sample")
    items = {row["id"]: row for row in packet["items"]}
    answers = {}
    for key, label in submission["ratings"]:
        if key in answers or key not in items:
            raise ValueError("Repeated or unrecognized item")
        if packet["task"] == "messages":
            if not isinstance(label, str) or not re.fullmatch(r"(?:[PHTCWN]?[ctdjmpha]\*?|[-?])", label):
                raise ValueError(f"Invalid event choice: {key}")
        else:
            if (not isinstance(label, dict) or set(label) != set(check_judge.FLAGS)
                    or any(type(v) is not bool for v in label.values())):
                raise ValueError(f"Missing or malformed verdict: {key}")
            if any(label["used_"+f] and not items[key][f] for f in ("stale", "wrong")):
                raise ValueError(f"Flag on an empty reference set: {key}")
        answers[key] = label
    if answers.keys() != items.keys():
        raise ValueError(f"Partial review: {len(answers)}/{len(items)} items")
    return answers


def score(packet: dict, left: dict, right: dict) -> dict:
    items = packet["items"]
    if packet["task"] != "messages":
        return {f: check_judge.agreement([(left[r["id"]][f], right[r["id"]][f]) for r in items
                                        if f == "correct" or r[f[5:]]]) for f in check_judge.FLAGS}
    # Uncertainty is reported separately. A '?' is retained as an explicit category.
    a, b = [[labels[r["id"]].rstrip("*") for r in items] for labels in (left, right)]
    ca, cb = Counter(a), Counter(b)
    n, same = len(a), sum(x == y for x, y in zip(a, b, strict=True))
    chance = sum(ca[k] * cb[k] for k in ca)
    return dict(n=n, agree=same, pct=round(100 * same / n, 3),
                kappa=round((n * same - chance) / (n * n - chance), 4) if chance != n * n else None,
                ambiguous=[sum(v.endswith(("*", "?")) for v in labels.values()) for labels in (left, right)])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("task", choices=PACKETS)
    ap.add_argument("--score", nargs="+", type=Path, metavar="LABELS.json")
    args = ap.parse_args()
    packet, reference = prepare(args.task)
    if args.score:
        if len(args.score) > 2:
            ap.error("Supply one or two independently exported rating files")
        labels = [validate(packet, json.loads(p.read_text(encoding="utf-8"))) for p in args.score]
        target = "timeline" if args.task == "messages" else "model_grades"
        result = {f"{target}_vs_review_{i}": score(packet, reference, r) for i, r in enumerate(labels, 1)}
        if len(labels) == 2:
            result["review_1_vs_review_2"] = score(packet, *labels)
        print(json.dumps(dict(sha256=packet["sha256"], task=args.task, comparisons=result), indent=2))
        return
    OUTPUT.mkdir(exist_ok=True, parents=True)
    html = as_html(packet, Path(__file__).with_name("review_packet.html").read_text(encoding="utf-8"))
    path = OUTPUT / f"{args.task}.html"
    path.write_text(html, encoding="utf-8")
    print(path, len(packet["items"]), packet["sha256"])


if __name__ == "__main__":
    main()
