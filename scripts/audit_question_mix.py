"""Partition the answer gap by question family and standardize over the 13 original probe types."""
import json
import lzma
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRACE = ROOT / "docs/report/evidence/primary-trace.jsonl.xz"
METHODS = ("stateledger", "llm_free", "full_context")
GROUPS = {
    "ordinary": ("current_after_update", "reaffirmed", "stable"),
    "time": ("history", "as_of"),
    "distraction": ("historical_robust", "distractor_robust"),
    "revision": ("temporal_negation", "ever_after_negation", "correction",
                 "ever_after_correction", "evidence_withdrawal"),
    "premise": ("premise",),
}


def collect(dialogues: list) -> dict:
    ids = sorted(d["id"] for d in dialogues)
    types = [k for keys in GROUPS.values() for k in keys]
    if not ids or len(ids) != len(set(ids)) or len(types) != len(set(types)):
        raise ValueError("Need unique histories and an exhaustive partition")
    buckets = {k: [Counter() for _ in ids] for k in types}
    seen = set()
    for i, d in enumerate(sorted(dialogues, key=lambda x: x["id"])):
        for q in d["questions"]:
            if q["type"] not in buckets or q["id"] in seen:
                raise ValueError("Duplicate or unassigned question")
            seen.add(q["id"])
            cell = buckets[q["type"]][i]
            cell["n"] += 1
            for m in METHODS:
                label = q["answers"][m]["correct"]
                if type(label) is not bool:
                    raise ValueError("Invalid answer label")
                cell[m] += int(label)
    return buckets


def estimate(cells: list, draws: list) -> dict:
    """Keep draws in order so that a difference of paired differences uses the same histories."""
    n = [c["n"] for c in cells]
    sizes = [sum(map(n.__getitem__, idx)) for idx in draws]
    if not sum(n) or not all(sizes):
        raise ValueError("Some resamples lack this type. Change the design before standardizing.")
    out = {"n": sum(n), "correct": {m: sum(c[m] for c in cells) for m in METHODS}}
    for m in METHODS[1:]:
        change = [c[METHODS[0]] - c[m] for c in cells]
        out[m] = [100 * sum(map(change.__getitem__, idx)) / size for idx, size in zip(draws, sizes, strict=True)]
    return out


def summarize(draws: list) -> dict:
    point, *samples = draws
    samples.sort()
    if not samples:
        raise ValueError("Missing uncertainty draws")
    return dict(pct=round(point, 3), ci=[round(samples[int(len(samples) * q)], 3) for q in (.025, .975)])


def analyze(dialogues: list, repeats: int = 10_000) -> dict:
    buckets = collect(dialogues)
    size = len(dialogues)
    rng = random.Random(0)
    draws = [list(range(size))] + [rng.choices(range(size), k=size) for _ in range(repeats)]
    exact = {k: estimate(c, draws) for k, c in buckets.items()}
    groups = {}
    for group, types in GROUPS.items():
        cells = [sum((buckets[k][i] for k in types), Counter()) for i in range(size)]
        groups[group] = estimate(cells, draws) if len(types) > 1 else exact[types[0]]
    output = {}
    for group, data in groups.items():
        output[group] = dict(n=data["n"], correct=data["correct"])
        for m in METHODS[1:]:
            output[group][m] = summarize(data[m])
            output[group][m]["vs_ordinary"] = summarize(
                [x-y for x, y in zip(data[m], groups["ordinary"][m], strict=True)])
    output["equal_types"] = {}
    for m in METHODS[1:]:
        output["equal_types"][m] = summarize(
            [sum(row)/len(exact) for row in zip(*(t[m] for t in exact.values()), strict=True)])
    return output


def audit(trace: Path = TRACE) -> dict:
    with lzma.open(trace, "rt", encoding="utf-8") as stream:
        data = [json.loads(line) for line in stream]
    return {s: analyze([d for d in data if d["split"] == s]) for s in ("test", "replication")}


if __name__ == "__main__":
    result = audit()
    dest = ROOT / "results/final_analysis/question_mix.json"
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_text(json.dumps(result, indent=2) + "\n")
    for split, estimates in result.items():
        for group, r in estimates.items():
            print(split, group, r.get("n"), r.get("correct"), r["llm_free"]["pct"], r["full_context"]["pct"])
