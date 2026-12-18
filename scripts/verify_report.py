"""Reproduce the paper's paired contrasts with Python 3.11 and the bundled counts alone."""
import argparse
import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/report/evidence"
FIELDS = {
    "overall": ("ok", "n"), "cfa": ("current_ok", "current_n"),
    "smr": ("stale_bad", "stale_n"), "pro": ("pro_bad", "pro_n"),
    "wrong": ("wrong_bad", "wrong_n"), "fir": ("false_invalidations", "fir_checks"),
    "mur": ("missed_updates", "required_updates"), "joint_source": ("source_matches", "fir_checks"),
    "strict_fir": ("strict_miss", "expected_live"), "spurious": ("spurious_live", "expected_empty"),
    "matched_loss": ("matched_lost", "matched_at_risk"), "paired_history": ("both_ok", "paired_n"),
    "all_turns": ("op_ok", "op_n"), "no_change": ("noop_ok", "noop_n"), "resolved": ("resolved_ok", "n"),
}


def read_csv(path: Path) -> list:
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows or any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Empty or malformed evidence in {path}")
    return rows


def exact_tail(changes: list) -> float:
    """Independent sign enumeration by subset sums of the absolute cluster differences."""
    mass = Counter({0: 1})
    total = 0
    for jump in filter(bool, map(abs, changes)):
        total += jump
        mass.update({s + jump: count for s, count in mass.items()})
    observed = abs(sum(changes))
    return sum(w for s, w in mass.items() if abs(2 * s - total) >= observed) / sum(mass.values())


def paired(x: list, y: list, n: list, draws: list) -> dict:
    sizes = [len(x), len(y), len(n)]
    if not n or len(set(sizes)) > 1 or not sum(n) or not draws:
        raise ValueError("Need aligned nonempty clusters and draws")
    if any(not 0 <= a <= d or not 0 <= b <= d for a, b, d in zip(x, y, n)):
        raise ValueError("Illegal event counts")
    change = [a - b for a, b in zip(x, y)]
    samples = []
    for idx in draws:
        den = sum(map(n.__getitem__, idx))
        if den:
            samples.append(100 * sum(map(change.__getitem__, idx)) / den)
    samples.sort()
    if not samples:
        raise ValueError("No nonempty resamples")
    fmt = lambda v: f"{v:.3f}"
    return dict(clusters=len(n), a=sum(x), b=sum(y), den=sum(n), pp=fmt(100 * sum(change) / sum(n)),
                lo=fmt(samples[int(len(samples) * .025)]), hi=fmt(samples[int(len(samples) * .975)]),
                p=f"{exact_tail(change):.10g}", nonzero=sum(v != 0 for v in change))


def verify_counts(rows: list, pairs: list, draws: int = 10_000) -> int:
    index = defaultdict(dict)
    for row in rows:
        bucket = index[row["method"]]
        if row["dialogue"] in bucket:
            raise ValueError("Repeated dialogue and method")
        bucket[row["dialogue"]] = row
    ids = sorted(index["stateledger"])
    if not ids or any(sorted(v) != ids for v in index.values()):
        raise ValueError("Unmatched dialogue membership")
    rng = random.Random(0)
    boot = [rng.choices(range(len(ids)), k=len(ids)) for _ in range(draws)]
    keys = set()
    for c in pairs:
        ma, mb, metric = key = c["left"], c["right"], c["metric"]
        if key in keys:
            raise ValueError("Repeated comparison")
        keys.add(key)
        target, denom = FIELDS[metric]
        def counts(method, field):
            return [int(index[method][i][field] or 0) for i in ids]
        n = counts(ma, denom)
        if n != counts(mb, denom):
            raise ValueError(f"Denominator mismatch for {key}")
        result = paired(counts(ma, target), counts(mb, target), n, boot)
        if any(str(v) != c[k] for k, v in result.items()):
            raise ValueError(f"Recomputed {key} differs from evidence: {result}")
    required = {("stateledger", "llm_free", m) for m in ("fir", "smr", "overall")}
    required |= {("stateledger", f"stateledger_{p}", "overall") for p in ("always", "never")}
    if not required <= keys:
        raise ValueError("Missing a primary contrast")
    return len(ids)


def verify(directory: Path, split: str) -> None:
    rows = read_csv(directory / f"{split}-counts.csv")
    pairs = read_csv(directory / f"{split}-contrasts.csv")
    n = verify_counts(rows, pairs)
    retention = read_csv(directory / f"{split}-retention.csv")
    methods = ("stateledger", "llm_free")
    for row in rows:
        m = row["method"]
        if m not in methods:
            continue
        events = [r for r in retention if r["group"] == row["dialogue"]]
        matched = [r for r in events if all(int(r[k + "_before"]) for k in methods)]
        if (len(events) != 2 or len(matched) != int(row["matched_at_risk"])
                or sum(1 - int(r[m + "_after"]) for r in matched) != int(row["matched_lost"])):
            raise ValueError(f"Retention mismatch for {row['dialogue']}/{m}")
    sources = read_csv(directory / f"{split}-provenance.csv")
    for r in sources:
        if not (0 <= int(r["verbatim"]) <= int(r["joint"]) <= int(r["correct"]) <= int(r["cited"]) <= 1):
            raise ValueError(f"Inconsistent provenance for {r['probe']}")
        if int(r["joint"]) and r["gold_turn"] != r["cited_turn"]:
            raise ValueError(f"Invalid source for {r['probe']}")
    print(f"{split}: {len(rows)} rows, {n} dialogues, {len(pairs)} paired contrasts verified")
    print(f"  matching value + source on known probes: {sum(int(r['joint']) for r in sources)}/{len(sources)}")
    for c in pairs:
        if c["left"] == "stateledger" and (
            (c["right"] == "llm_free" and c["metric"] in ("fir", "smr", "overall")) or
            (c["right"] in ("stateledger_always", "stateledger_never") and c["metric"] == "overall")
        ):
            print(f"  {c['metric']} vs {c['right']}: {c['a']} vs {c['b']} / {c['den']}, "
                  f"{c['pp']} pp [{c['lo']}, {c['hi']}], p={c['p']}")


def check_hashes(directory: Path) -> None:
    for line in (directory / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split("  ", 1)
        path = (directory / name).resolve()
        if not path.is_relative_to(directory.resolve()) or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise ValueError(f"Evidence checksum mismatch: {name}")


def collapse_sets(rows: list, methods: list, existence: bool) -> list:
    """A continuation unit only passes when all its branch answers pass."""
    sets = defaultdict(list)
    for r in rows:
        if (r["family"] == "existence") == existence:
            sets[r["group"], r["family"]].append(r)
    result = []
    for (g, _), cluster in sets.items():
        if len(cluster) != (6 if existence else 2) or len({r["probe"] for r in cluster}) != len(cluster):
            raise ValueError("Missing or repeated continuation")
        result.append(dict(group=g, **{m: min(int(r[m]) for r in cluster) for m in methods}))
    return result


def stale_macro(rows: list, method: str) -> dict:
    cells = defaultdict(list)
    for r in rows:
        cells[r["type"] + " " + r["dimension"]].append(int(r[method]))
    if len(cells) != 6:
        raise ValueError("Incomplete STALE cells")
    table = {k: round(sum(c) * 100 / len(c), 1) for k, c in sorted(cells.items())}
    table["Overall"] = round(sum(table.values()) / len(table), 1)
    table["n_items"] = len({r["group"] for r in rows})
    return table


def verify_grouped(directory: Path, tag: str) -> None:
    rows = read_csv(directory / f"{tag}.csv")
    spec = json.loads((directory / f"{tag}-scores.json").read_text())
    for key, table in spec.items():
        if key == "official":
            for m, score in table.items():
                if stale_macro(rows, m) != score:
                    raise ValueError(f"Macro score mismatch for {tag}/{m}")
            continue
        methods = list(table["methods"])
        subset = rows
        if key in ("pairs", "existence"):
            subset = collapse_sets(rows, methods, key == "existence")
        if key == "answerable":
            subset = [r for r in rows if not int(r["abstention"])]
        grouped = defaultdict(list)
        for row in subset:
            grouped[row["group"]].append(row)
        ids = sorted(grouped)
        if table["n"] != len(subset) or table["groups"] != len(ids):
            raise ValueError(f"Wrong denominator: {tag}/{key}")
        values = {m: [sum(int(r[m]) for r in grouped[i]) for i in ids] for m in methods}
        den = [len(grouped[i]) for i in ids]
        rng = random.Random(0)
        boot = [rng.choices(range(len(ids)), k=len(ids)) for _ in range(10_000)]
        base = table["against"]
        for m in methods:
            if sum(values[m]) != table["methods"][m]["num"]:
                raise ValueError(f"Wrong total: {tag}/{key}/{m}")
            if m == base:
                continue
            ans = paired(values[m], values[base], den, boot)
            ref = table["deltas"][m]
            if (float(ans["pp"]) != ref["pct"] or [float(ans["lo"]), float(ans["hi"])] != ref["ci"]
                    or ans["p"] != format(ref["p_flip"], ".10g")):
                raise ValueError(f"Group contrast mismatch for {tag}/{key}/{m}")
        print(f"{tag}/{key}: {len(subset)} observations, {len(ids)} clusters, {len(methods)} methods verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=EVIDENCE)
    args = parser.parse_args()
    check_hashes(args.evidence)
    for split in ("test", "replication"):
        verify(args.evidence, split)
    for tag in ("contrast", "lme", "stale", "stale_historical"):
        verify_grouped(args.evidence, tag)


if __name__ == "__main__":
    main()
