"""Draw a method-masked sample before reading verdicts, then compare independent AI labels."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
METHODS = ("window", "summary", "rag", "llm_free", "full_context", "ablation_no_det",
           "stateledger_never", "stateledger", "stateledger_always")
FLAGS = ("correct", "used_stale", "used_wrong")
POLICIES = ("stateledger", "stateledger_never", "stateledger_always")


def rank(*parts: str) -> str:
    return hashlib.sha256("|".join(("ledger-review-v1", *parts)).encode()).hexdigest()


def sample(split: str, changes: bool = False, recorded: dict | None = None) -> list:
    data = ROOT / f"data/ledgerdial/{split}.jsonl"
    probes = {p["id"]: p for d in map(json.loads, data.read_text().splitlines()) for p in d["probes"]}
    rows = []
    differences = defaultdict(dict)
    for method in (POLICIES if changes else METHODS):
        if recorded is None:
            answers = ROOT / f"results/ledgerdial_{split}/answers_{method}.jsonl"
            values = list(map(json.loads, answers.read_text().splitlines()))
            indexed = {r["probe"]: r for r in values}
            if len(indexed) != len(values):
                raise ValueError("Repeated probe")
        else:
            indexed = {q: row for (m, q), row in recorded.items() if m == method}
        if set(indexed) != set(probes):
            raise ValueError("Inconsistent answer coverage")
        if changes:
            for q, r in indexed.items():
                differences[q].setdefault(r["answer"], []).append(method)
            continue
        for q in sorted(probes, key=lambda s: rank("draw", split, method, s))[:20]:
            p = probes[q]
            blind = {k: p[k] for k in ("question", "type", "gold", "stale", "wrong")}
            blind["answer"] = indexed[q]["answer"]
            rows.append((rank("order", split, q, method), method, q, blind))
    if changes:
        for q, options in differences.items():
            if len(options) > 1:
                for text, writers in options.items():
                    blind = {k: probes[q][k] for k in ("question", "type", "gold", "stale", "wrong")}
                    rows.append((rank("changes", split, q, text), writers[0], q, dict(blind, answer=text)))
    prefix = ("P" if split == "test" else "Q") if changes else split[0].upper()
    return [(f"{prefix}{i:03}", m, q, row)
            for i, (_, m, q, row) in enumerate(sorted(rows), 1)]


def agreement(pairs: list) -> dict:
    count = Counter(pairs)
    n = sum(count.values())
    if not n:
        raise ValueError("No eligible examples")
    same = count[True, True] + count[False, False]
    a = sum(x for x, _ in pairs)
    b = sum(y for _, y in pairs)
    chance = a * b + (n - a) * (n - b)
    kappa = (n * same - chance) / (n * n - chance) if n * n != chance else None
    return dict(n=n, agree=same, both_positive=count[True, True], original_only=count[True, False],
                review_only=count[False, True], both_negative=count[False, False],
                pct=round(100 * same / n, 3), kappa=None if kappa is None else round(kappa, 4))


def compare(split: str, selected: list, labels: Path, changes: bool = False, recorded: dict | None = None) -> dict:
    with labels.open() as stream:
        reviews = list(csv.DictReader(stream))
    decisions = {r["id"]: r for r in reviews}
    if len(decisions) != len(reviews) or set(decisions) != {i for i, *_ in selected}:
        raise ValueError("Review IDs do not match the masked sample")
    originals = recorded
    if originals is None:
        originals = {}
        for m in METHODS:
            path = ROOT / f"results/ledgerdial_{split}/judged_{m}.jsonl"
            for r in map(json.loads, path.read_text().splitlines()):
                originals[m, r["probe"]] = r
    flags, by_method, audit = defaultdict(list), defaultdict(list), []
    for code, m, q, item in selected:
        orig = originals[m, q]
        if orig["answer"] != item["answer"]:
            raise ValueError(f"Answer changed for {code}")
        pair = {}
        for field in FLAGS:
            label = decisions[code][field]
            if label not in ("0", "1"):
                raise ValueError(f"Invalid label for {code}")
            if field != "correct" and not item[field[5:]]:
                if label == "1" or orig[field]:
                    raise ValueError(f"Ineligible flag for {code}")
                continue
            pair[field] = (orig[field], label == "1")
            flags[field].append(pair[field])
        by_method[m].append(pair["correct"])
        audit.append(dict(id=code, probe=q, method=m, comparisons=pair))
    summary = dict(metrics={f: agreement(pairs) for f, pairs in flags.items()}, audit=audit)
    if not changes:
        summary["by_method"] = {m: agreement(pairs) for m, pairs in by_method.items()}
    else:
        reviewed = {(q, item["answer"]): int(decisions[code]["correct"]) for code, _, q, item in selected}
        changed = {q for q, _ in reviewed}
        summary["changed_probes"] = len(changed)
        summary["changed_scores"] = {}
        for m in POLICIES:
            summary["changed_scores"][m] = {
                "original": sum(originals[m, q]["correct"] for q in changed),
                "review": sum(reviewed[q, originals[m, q]["answer"]] for q in changed)}
        if recorded is None:
            print(summary["changed_probes"], summary["changed_scores"])
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split", choices=["test", "replication"])
    ap.add_argument("--score", action="store_true")
    ap.add_argument("--changes", action="store_true", help="All distinct answers where adjudication policies differ")
    args = ap.parse_args()
    rows = sample(args.split, args.changes)
    out = ROOT / "results/final_analysis"
    out.mkdir(exist_ok=True)
    tag = args.split + ("-changes" if args.changes else "")
    path = out / f"blind_{tag}.jsonl"
    masked = "".join(json.dumps(dict(id=code, **item), ensure_ascii=False) + "\n" for code, m, q, item in rows)
    if not args.score:
        path.write_text(masked)
        print(len(rows), path)
        return
    if masked != path.read_text():
        raise ValueError("Sample changed between drawing and scoring")
    labels = ROOT / f"docs/report/evidence/{tag}-audit.csv"
    verdicts = compare(args.split, rows, labels, args.changes)
    verdicts["masked_sha256"] = hashlib.sha256(masked.encode()).hexdigest()
    print(verdicts["metrics"])
    (out / f"judge_{tag}.json").write_text(json.dumps(verdicts, indent=2) + "\n")


if __name__ == "__main__":
    main()
