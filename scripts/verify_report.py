"""Reproduce the paper's paired contrasts with Python 3.11 and the bundled counts alone."""
import argparse
import csv
import hashlib
import json
import random
import statistics
from collections import Counter, defaultdict
from itertools import product
from math import comb
from pathlib import Path
from typing import Optional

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
    lo, hi = limits(change, n, draws)
    return dict(clusters=len(n), a=sum(x), b=sum(y), den=sum(n), pp=f"{100 * sum(change) / sum(n):.3f}",
                lo=f"{lo:.3f}", hi=f"{hi:.3f}", p=f"{exact_tail(change):.10g}",
                nonzero=sum(v != 0 for v in change))


def limits(change: list, n: list, draws: list) -> list:
    samples = []
    for idx in draws:
        den = sum(map(n.__getitem__, idx))
        if den:
            samples.append(100 * sum(map(change.__getitem__, idx)) / den)
    samples.sort()
    if not samples:
        raise ValueError("No nonempty resamples")
    return [round(samples[int(len(samples) * q)], 3) for q in (.025, .975)]


def factorial(rows: list) -> dict:
    index = {(r["dialogue"], r["method"]): r for r in rows}
    ids = sorted({r["dialogue"] for r in rows})
    if not ids or len(index) != len(rows):
        raise ValueError("Repeated or empty crossed cells")
    contrasts = {k: [] for k in ("writer", "reader", "interaction")}
    sizes = []
    for uid in ids:
        cells = [index[uid, m] for m in ("stateledger_never", "never_full", "rewrite_m3", "ablation_no_det")]
        n = int(cells[0]["n"])
        if n <= 0 or any(int(r["n"]) != n or not 0 <= int(r["ok"]) <= n for r in cells):
            raise ValueError(f"Invalid crossed cells for {uid}")
        sizes.append(n)
        a, b, c, d = [int(r["ok"]) for r in cells]
        contrasts["writer"].append((a - c) + (b - d))
        contrasts["reader"].append((a - b) + (c - d))
        contrasts["interaction"].append((a - b) - (c - d))
    rng = random.Random(0)
    boot = [rng.choices(range(len(ids)), k=len(ids)) for _ in range(10_000)]
    result = {}
    for name, change in contrasts.items():
        n = sizes if name == "interaction" else [2*k for k in sizes]
        result[name] = dict(num=sum(change), den=sum(n), pct=round(100 * sum(change) / sum(n), 3),
                            ci=limits(change, n, boot))
    return result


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


def query_costs(rows: list, draws: int = 10_000) -> dict:
    """Estimate token use at a fixed mix of questions, reusing each completed history."""
    index = defaultdict(dict)
    for row in rows:
        if row["method"] in index[row["dialogue"]]:
            raise ValueError("Repeated cost observation")
        index[row["dialogue"]][row["method"]] = row
    if not index or draws <= 0:
        raise ValueError("Costs need histories and resamples")
    ids = sorted(index)
    size = len(ids)
    rng = random.Random(0)
    samples = [rng.choices(range(size), k=size) for _ in range(draws)]
    summary = {}
    for method in ("llm_free", "stateledger_never", "stateledger", "stateledger_always"):
        writes, reads, full, questions = [], [], [], []
        for uid in ids:
            if {method, "full_context"} - index[uid].keys():
                raise ValueError(f"Missing cost pair in {uid}")
            pair = [index[uid][m] for m in (method, "full_context")]
            n = int(pair[0]["n"])
            if n <= 0 or any(int(r["n"]) != n or int(r["read_calls"]) != n for r in pair):
                raise ValueError(f"Unpaired read workloads in {uid}")
            questions.append(n)
            for is_full, r in enumerate(pair):
                w, x, a, b = (int(r[p + "_" + s + "_tokens"]) for p in ("write", "read")
                              for s in ("prompt", "completion"))
                if min(w, x, a, b) < 0 or a + b == 0 or (is_full and w + x):
                    raise ValueError(f"Invalid token counts in {uid}")
                if is_full:
                    full.append(a + b)
                else:
                    writes.append(w + x)
                    reads.append(a + b)

        def estimate(idx):
            w, r, f, n = (sum(map(v.__getitem__, idx)) for v in (writes, reads, full, questions))
            # With no marginal saving the threshold is unbounded, even if only one draw has this property.
            threshold = n * w / (size * (f - r)) if f > r else float("inf")
            return threshold, 100 * ((w + r) / f - 1), 100 * (1 - r / f)

        def finite(v):
            return None if v == float("inf") else round(v, 4)

        summary[method] = dict(write=sum(writes), read=sum(reads), full=sum(full), n=sum(questions),
                               histories=size, cheaper=sum(w + r < f for w, r, f in zip(writes, reads, full)))
        values = estimate(range(size))
        columns = zip(*(estimate(i) for i in samples))
        for tag, point, sample in zip(("break_even", "total_change", "read_saving"), values, columns):
            ordered = sorted(sample)
            summary[method][tag] = dict(value=finite(point), ci=[finite(ordered[int(draws*q)]) for q in (.025, .975)])
    return summary


def verify(directory: Path, split: str) -> None:
    rows = read_csv(directory / f"{split}-counts.csv")
    pairs = read_csv(directory / f"{split}-contrasts.csv")
    n = verify_counts(rows, pairs)
    costs = query_costs(rows)
    if costs != json.loads((directory / f"{split}-costs.json").read_text()):
        raise ValueError(f"Inconsistent resource estimates in {split}")
    print(f"  Selective vs Full: query threshold {costs['stateledger']['break_even']}")
    if any(r["method"] == "never_full" for r in rows):
        if factorial(rows) != json.loads((directory / f"{split}-crossed.json").read_text()):
            raise ValueError(f"Crossed estimates disagree in {split}")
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


def check_hashes(directory: Path, manifest: Optional[Path] = None) -> None:
    entries = set()
    for line in (manifest or directory / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split("  ", 1)
        path = (directory / name).resolve()
        if (name in entries or not path.is_relative_to(directory.resolve()) or not path.is_file()
                or hashlib.sha256(path.read_bytes()).hexdigest() != sha):
            raise ValueError(f"Evidence checksum mismatch: {name}")
        entries.add(name)
    if not entries:
        raise ValueError("Empty checksum list")
    if manifest is None:
        expected = {p.name for p in directory.iterdir() if p.suffix in (".csv", ".json", ".sha256", ".xz")}
        if entries != expected:
            raise ValueError("Unlisted evidence")


def check_predictions(run: Path, method: str, rows: list, references: dict, column: str) -> None:
    """Join the shuffled observations to saved generations and judgments, including negative cases."""
    def by_probe(path: Path):
        entries = [json.loads(line) for line in path.read_text().splitlines()]
        keyed = {r["probe"]: r for r in entries}
        if len(keyed) != len(entries) or set(keyed) != set(references):
            raise ValueError(f"Duplicate or missing predictions in {path.name}")
        return keyed

    answers = by_probe(run / f"answers_{method}.jsonl")
    labels = by_probe(run / f"judged_{method}.jsonl")
    if len(rows) != len(references) or {r["probe"] for r in rows} != set(references):
        raise ValueError("Probe mismatch between evidence table and source")
    for row in rows:
        k = row["probe"]
        dialogue, probe = references[k]
        verdict = labels[k]
        if (verdict["dialogue"] != dialogue["id"] or verdict["method"] != method
                or any(verdict[key] != v for key, v in answers[k].items())
                or any(verdict[key] != probe[key] for key in ("type", "slot", "gold", "stale", "wrong"))
                or verdict["reason"] == "judge_missing"
                or any(type(verdict[key]) is not bool for key in ("correct", "used_stale", "used_wrong"))
                or int(row[column]) != verdict["correct"]):
            raise ValueError(f"Source or verdict mismatch at {column}/{k}")
        if "family" in row:
            meta = (dialogue["group"], dialogue["family"], dialogue["condition"], probe["slot"],
                    "ever" if probe["type"].startswith("ever_") else "current")
            if tuple(row[f] for f in ("group", "family", "condition", "slot", "query")) != meta:
                raise ValueError(f"Changed continuation at {k}")
        elif (row["group"] != dialogue["id"] or row["type"] != probe["type"]
              or int(row["stale"]) != bool(probe["stale"]) or int(row[column+"_smr"]) != verdict["used_stale"]):
            raise ValueError(f"Changed wording outcome at {k}")


def intervention_sources(directory: Path, tag: str) -> list:
    """Check every derived outcome and return the exact files required for an independent recount."""
    if tag not in ("contrast", "wording"):
        raise ValueError("Expected continuation or wording study")
    run = ROOT / f"results/ledgerdial_{tag}"
    files = [run / n for n in ("config.json", "eval_summary.json", "usage_summary.json", f"{tag}.jsonl")]
    config = json.loads(files[0].read_text())
    data = [json.loads(line) for line in files[-1].read_text().splitlines()]
    refs = {p["id"]: (d, p) for d in data for p in d["probes"]}
    methods = ["stateledger", "llm_free", "full_context", "stateledger_never" if tag == "contrast" else "assisted"]
    if (sorted(methods) != sorted(config["methods"]) or len(data) != config["n_dialogues"]
            or len(refs) != sum(len(d["probes"]) for d in data) or len(refs) != config["n_probes"]
            or hashlib.sha256(files[-1].read_bytes()).hexdigest() != config["data_sha256"]):
        raise ValueError(f"Unexpected configuration for {tag}")
    rows = read_csv(directory / f"{tag}.csv")
    for m in methods:
        check_predictions(run, m, rows, refs, m)
        files.extend(run / f"{kind}_{m}.jsonl" for kind in ("answers", "judged"))
        if tag == "contrast":
            files.append(run / f"traces_{m}.jsonl")
        elif m != "assisted":
            check_predictions(ROOT / "results/ledgerdial_replication", m, rows, refs, m+"_original")
    extra = ("design.json",) if tag == "contrast" else (
        "forms.jsonl", "nearest.json", "premise_check.json", "route_checks.jsonl", "routing.json", "supported.jsonl")
    print(f"{tag}: matched {len(rows)} probes to {len(methods)} sets of original predictions")
    return files + [run / name for name in extra]


def check_continuations(rows: list, spec: dict) -> None:
    methods = {"llm_free", "full_context", "stateledger_never", "stateledger"}
    conditions = {"temporal_negation", "correction", "evidence_withdrawal"}
    required = {"all", "pairs", "existence", "pairs_full", "existence_full",
                "current", "ever", "keep", "change"} | conditions
    if set(spec) != required:
        raise ValueError("Incomplete continuation analysis")
    for key, table in spec.items():
        baseline = "full_context" if key.endswith("_full") else "llm_free"
        if table["against"] != baseline or set(table["methods"]) != methods:
            raise ValueError(f"Wrong comparison for continuation endpoint {key}")
    groups = defaultdict(list)
    for row in rows:
        if any(row[m] not in ("0", "1") for m in methods):
            raise ValueError("Nonbinary continuation outcome")
        groups[row["group"]].append(row)
    if len(groups) != 60 or len({r["probe"] for r in rows}) != len(rows):
        raise ValueError("Repeated probes or missing source histories")
    # Counts alone would accept two copies of a keep branch with distinct IDs.
    for group, block in groups.items():
        families = {r["family"] for r in block}
        other = families - {"historical", "existence"}
        if len(other) != 1 or not other <= {"third_party", "hypothetical"}:
            raise ValueError(f"Ambiguous distractor in {group}")
        expected = set(product({"existence"}, conditions, {"current", "ever"}))
        expected.update(product(other | {"historical"}, {"keep", "change"}, {"current"}))
        actual = {(r["family"], r["condition"], r["query"]) for r in block}
        if (len(block) != len(expected) or actual != expected or
                any(len({r["slot"] for r in block if r["family"] == f}) != 1 for f in families)):
            raise ValueError(f"Unmatched continuation branches in {group}")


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


def verify_routes(checks: list, probes: set, premises: set, scores: dict) -> None:
    if set(scores) != {r["reader"] for r in checks} or not premises <= probes:
        raise ValueError("Inconsistent readers or probes")
    for reader, expected in scores.items():
        subset = [r for r in checks if r["reader"] == reader]
        paired_ids = {r["probe"] for r in subset if int(r["paired"])}
        if len(subset) != len(probes) or {r["probe"] for r in subset} != probes or paired_ids != premises:
            raise ValueError("Wrong or repeated routing IDs")
        for r in subset:
            a, b, t, route = (int(r[k]) for k in ("outdated", "supported", "paired", "routed"))
            if not (0 <= min(a, b) <= max(a, b) <= t <= 1 and route in (0, 1)):
                raise ValueError("Invalid routing flag")
        counts = {k: sum(int(r[k]) for r in subset) for k in ("outdated", "supported")}
        counts["both"] = sum(int(r["outdated"]) * int(r["supported"]) for r in subset)
        counts.update(total=len(premises), routes=sum(int(r["routed"]) for r in subset))
        if counts != expected:
            raise ValueError(f"Premise counts changed for {reader}")


def allocation_mass(rows: list) -> Counter:
    """Enumerate only outcome-sensitive masks. Count the rest as interchangeable slots."""
    changing = []
    base = budget = free = 0
    for row in rows:
        k, chosen, outcomes = int(row["k"]), int(row["chosen"]), row["outcomes"]
        if (len(outcomes) != 2 ** k or set(outcomes) - {"0", "1"} or not 0 <= chosen < len(outcomes)
                or bin(chosen).count("1") != int(row["reviewed"])):
            raise ValueError("Invalid local gate mask")
        budget += bin(chosen).count("1")
        if len(set(outcomes)) == 1:
            free += k
            base += int(outcomes[0])
        else:
            changing.append([(bin(m).count("1"), int(v)) for m, v in enumerate(outcomes)])
    mass = Counter()
    for options in product(*changing):
        remaining = budget - sum(x for x, _ in options)
        if 0 <= remaining <= free:
            mass[base + sum(v for _, v in options)] += comb(free, remaining)
    if sum(mass.values()) != comb(sum(int(r["k"]) for r in rows), budget):
        raise ValueError("Invalid reference distribution")
    return mass


def verify_gate(directory: Path, split: str) -> None:
    rows = read_csv(directory / f"{split}-gate.csv")
    ref = json.loads((directory / f"{split}-gate.json").read_text())
    clusters = defaultdict(list)
    totals = Counter()
    for r in rows:
        clusters[r["dialogue"]].append(r)
        no, selected, full = (int(r["outcomes"][int(i)]) for i in (0, r["chosen"], -1))
        count, need = int(r["reviewed"]), int(r["required"])
        active = count > 0
        viable = not no and "1" in r["outcomes"]
        totals.update(turns=1, candidates=int(r["k"]), reviewed=count, triggered_turns=active,
                      required=need, required_triggered=need * active, no_review=no,
                      selective=selected, all_review=full, fixed=selected > no, broken=selected < no,
                      any_fix=viable, fixable_skipped=viable and not active, triggered_on_wrong=active and not no,
                      no_candidate_errors=int(r["k"]) == 0 and not no)
    if dict(totals) != ref["totals"]:
        raise ValueError(f"Gate recount mismatch for {split}")
    distribution = {0: 1}
    for cluster in clusters.values():
        if len({r["turn"] for r in cluster}) != len(cluster):
            raise ValueError("Duplicate turn in review trial")
        add = allocation_mass(cluster)
        result = Counter()
        for i, v in distribution.items():
            for j, w in add.items():
                result[i+j] += v * w
        distribution = result
    total = sum(distribution.values())
    def cutoff(q):
        return min(t for t in distribution if 40 * sum(v for k, v in distribution.items() if k <= t) >= q * total)
    stats = dict(allocations=str(total), expected=sum(x * w for x, w in distribution.items()) / total,
                 interval=[cutoff(1), cutoff(39)],
                 at_least_gated=sum(w for x, w in distribution.items() if x >= totals["selective"]) / total)
    if stats != ref["random"]:
        raise ValueError(f"Reference distribution mismatch for {split}")
    print(f"{split}/gate: {len(rows)} turns and equal-budget distribution verified")


def check_misuse(rows: list, labels: list) -> None:
    masked = {r["blind"]: r["label"] for r in labels}
    if len(labels) != len(masked) or len({r["probe"] for r in rows}) != len(rows):
        raise ValueError("Repeated masked decision or risk probe")
    for r in rows:
        known = int(r["known"])
        if known != int(r["type"] != "evidence_withdrawal"):
            raise ValueError("Unexpected uncertainty reference")
        for method in ("stateledger", "llm_free"):
            code = r[method+"_label"]
            if (masked.get(r[method+"_blind"]) != code or code not in {"C", "S", "O", "U"}
                    or (code == "C" and not known)):
                raise ValueError(f"Wrong masked decision at {r['probe']}/{method}")
            bits = tuple(int(r[method+k]) for k in ("", "_correct", "_abstain"))
            if bits != (code == "S", code == "C" or (code == "U" and not known), code == "U" and known):
                raise ValueError(f"Inconsistent flags at {r['probe']}/{method}")


def check_usage(usage: dict, extraction: dict, history_count: int, questions: int) -> None:
    """Count embedding calls once per batch, generation once per question, extraction retries as calls."""
    metrics = ("calls", "cached_calls", "prompt_tokens", "completion_tokens")
    for m, u in usage.items():
        for part in u.values():
            if any(type(part[k]) is not int or part[k] < 0 for k in metrics) or part["cached_calls"] > part["calls"]:
                raise ValueError(f"Invalid token accounting: {m}")
        if m == "full_context":
            if u["write"]["calls"] != 0 or u["read"]["calls"] != questions:
                raise ValueError("Unexpected tail baseline cost")
            continue
        for side, a, b in (("write", "extraction", "indexing"), ("read", "query", "generation")):
            if any(u[side][k] != u[a][k] + u[b][k] for k in metrics):
                raise ValueError(f"Incorrect {side} accounting for {m}")
        uses_raw = m in ("rag", "hybrid")
        uses_facts = m not in ("rag", "all_user", "untruncated")
        facts = extraction["ranked_histories"] if uses_facts else 0
        requests = dict(extraction=extraction["sessions"] + extraction["retries"] if uses_facts else 0,
                        indexing=facts + (history_count if uses_raw else 0),
                        query=history_count if uses_raw else facts, generation=questions)
        if any(u[key]["calls"] != count for key, count in requests.items()):
            raise ValueError(f"Call count mismatch for {m}")


def check_transfer(record: dict, budget: dict, rows: list, usage: dict, tag: str) -> None:
    """Reconcile the tokenized inputs, complete score grid and external model run."""
    cfg = record["config"]
    limits = (160, 512) if tag == "lme" else (2048, 1024)
    ids = {r["id"] for r in rows}
    dim = {"qa"} if tag == "lme" else {"dim1", "dim2", "dim3"}
    raw_dims = {"qa": "qa", "SR": "dim1", "PR": "dim2", "IPA": "dim3"}
    coords = {(r["id"], raw_dims[r.get("dimension", "qa")]) for r in rows}
    if (coords != set(product(ids, dim)) or len(coords) != len(rows) or cfg["n"] != len(ids)
            or set(cfg["uids"]) != ids or len(cfg["uids"]) != len(ids)
            or cfg["dataset"] != tag or cfg["phase"] != "main" or cfg["temperature"] != 0
            or (cfg["answer_max_tokens"], cfg["extract_max_tokens"]) != limits
            or cfg["data_sha256"] != budget["input_sha256"] or record["judge"] != "gemini-3.1-flash-lite"):
        raise ValueError(f"Inconsistent input or evaluation grid on {tag}")
    if (set(record["answers"]) != set(cfg["methods"])
            or set(cfg["methods"]) != set(usage) - {"full_context"}):
        raise ValueError(f"Unexpected prediction methods on {tag}")
    for m, a in record["answers"].items():
        capped = {(x["uid"], x["dim"]) for x in a["capped"]}
        if (m != a["method"] or a["model"] != cfg["model"] or len(capped) != a["max_length_outputs"]
                or len(capped) != len(a["capped"]) or not capped <= coords
                or (a["answer_max_tokens"], a["extract_max_tokens"]) != limits
                or any(len(a[k]) != 64 for k in ("answers_sha256", "verdicts_sha256"))):
            raise ValueError(f"Unexpected length or method on {tag}/{m}")
        if m in ("all_user", "untruncated"):
            expected = budget[m]
            if (expected["capped"] or expected["items"] != len(rows) or a["max_input_tokens"] != expected["maximum"]
                    or usage[m]["generation"]["prompt_tokens"] != expected["retained"]):
                raise ValueError(f"Truncated or changed input on {tag}/{m}")
    for field, part in (("index", "indexing"), ("query", "query")):
        if usage["rag"][part]["prompt_tokens"] != budget[field]["retained"]:
            raise ValueError(f"Changed retrieval token count on {tag}/{field}")


def check_timing(data: dict) -> None:
    cfg = data["config"]
    if set(cfg["methods"]) != set(data["methods"]) or len(data["methods"]) != 9 or cfg["warm_repeats"] != 3:
        raise ValueError("Missing benchmark measurements")
    for m, t in data["methods"].items():
        cold, warm = t["cold"], t["warm"]
        if (len(warm) != cfg["warm_repeats"] or t["warm_median_s"] != statistics.median(w["seconds"] for w in warm)
                or any(w["seconds"] <= 0 or w["sha256"] != cold["sha256"] for w in [cold, *warm])):
            raise ValueError(f"Timing or replay mismatch for {m}")
        for side in ("write", "read", "adjudicator"):
            for w in warm:
                a, b = cold["usage"][side], w["usage"][side]
                if b["cached_calls"] != b["calls"] or any(a[k] != b[k] for k in
                                                         ("calls", "prompt_tokens", "completion_tokens")):
                    raise ValueError(f"Cache replay changed for {m}/{side}")


def overlap(rows: list) -> dict:
    """Track the hybrid and unfiltered reader on the same paired outcomes for two evidence sources."""
    cells = {k: dict(n=0, hybrid=0, all_user=0) for k in ("both", "raw_only", "facts_only", "neither")}
    seen = set()
    for row in rows:
        key = (row["id"], row.get("dimension"))
        if key in seen:
            raise ValueError("Repeated external probe")
        seen.add(key)
        a, b, mix, full = [int(row[k]) for k in ("rag", "stateledger_open", "hybrid", "all_user")]
        if not {a, b, mix, full} <= {0, 1}:
            raise ValueError("Expected binary external outcomes")
        cell = cells[{(1, 1): "both", (1, 0): "raw_only", (0, 1): "facts_only", (0, 0): "neither"}[a, b]]
        cell["n"] += 1
        cell["hybrid"] += mix
        cell["all_user"] += full
    return cells


def verify_grouped(directory: Path, tag: str) -> None:
    rows = read_csv(directory / f"{tag}.csv")
    spec = json.loads((directory / f"{tag}-scores.json").read_text())
    if tag == "contrast":
        check_continuations(rows, spec)
    if tag in ("lme", "lme_replay", "stale"):
        usage = json.loads((directory / f"{tag}-usage.json").read_text())
        extraction = json.loads((directory / f"{tag}-extraction.json").read_text())
        if set(usage) != set(spec["all"]["methods"]):
            raise ValueError(f"Missing costs for {tag}")
        check_usage(usage, extraction, len({r["id"] for r in rows}), len(rows))
    if tag in ("lme", "stale"):
        record = json.loads((directory / f"{tag}-run.json").read_text())
        inputs = json.loads((directory / "input-budget.json").read_text())
        if {record["config"][k] for k in ("model", "embed")} != set(inputs["models"]):
            raise ValueError(f"Different input models for {tag}")
        check_transfer(record, inputs["lengths"][tag], rows, usage, tag)
        print(tag, "retrieval and ledger partitions", overlap(rows))
    if tag.endswith("_misuse"):
        check_misuse(rows, read_csv(directory / "stale-use-audit.csv"))
        if set(spec) != {"all", "original", "abstain", "correct", "excluding_dates", "post", "post_full"}:
            raise ValueError("Incomplete risk review")
    if tag.endswith("_names"):
        for r in rows:
            for m in spec["all"]["methods"]:
                if (int(r[m+"_omitted"]) != int(r[m+"_grade"]) * (1 - int(r[m]))
                        or int(r[m+"_unique"]) > int(r[m]) or int(r[m+"_no_name"]) + int(r[m]) > 1
                        or int(r[m+"_accepted_uncertainty"]) != int(r[m+"_uncertainty"]) * int(r[m+"_grade"])):
                    raise ValueError(f"Inconsistent name flags at {r['probe']}/{m}")
    for key, table in spec.items():
        if key == "premises":
            verify_routes(read_csv(directory / "wording-routes.csv"), {r["probe"] for r in rows},
                          {r["probe"] for r in rows if r["type"] == "premise"}, table)
            continue
        if key == "official":
            for m, score in table.items():
                if stale_macro(rows, m) != score:
                    raise ValueError(f"Macro score mismatch for {tag}/{m}")
            continue
        methods = list(table["methods"])
        if table["against"] not in methods or set(table["deltas"]) != set(methods) - {table["against"]}:
            raise ValueError(f"Unpaired method in {tag}/{key}")
        subset = rows
        if tag.endswith("_misuse"):
            if key == "excluding_dates":
                subset = [r for r in rows if r["type"] != "as_of"]
            if key in ("post", "post_full"):
                subset = [r for r in rows if r["type"] in ("correction", "ever_after_correction", "evidence_withdrawal")]
            if key == "abstain":
                subset = [r for r in rows if int(r["known"])]
        if key in ("pairs", "existence", "pairs_full", "existence_full"):
            subset = collapse_sets(rows, methods, key.startswith("existence"))
        if tag == "contrast" and key in {r["condition"] for r in rows}:
            subset = [r for r in rows if r["condition"] == key]
        if tag == "contrast" and key in ("current", "ever"):
            subset = [r for r in rows if r["family"] == "existence" and r["query"] == key]
        if key == "answerable":
            subset = [r for r in rows if not int(r["abstention"])]
        if tag == "wording":
            if key == "fresh":
                subset = [r for r in rows if int(r["fresh"])]
            if key == "clear":
                subset = [r for r in rows if not r["concern"]]
            if key == "current":
                current = {"current_after_update", "correction", "evidence_withdrawal", "temporal_negation",
                           "historical_robust", "distractor_robust", "reaffirmed", "stable"}
                subset = [r for r in rows if r["type"] in current]
            if key in ("smr", "pro"):
                retract = {"correction", "ever_after_correction", "evidence_withdrawal"}
                subset = [r for r in rows if int(r["stale"]) and (key == "smr" or r["type"] in retract)]
        grouped = defaultdict(list)
        if tag.endswith("_misuse") and key == "post_full":
            grouped.update({r["group"]: [] for r in rows})
        for row in subset:
            grouped[row["group"]].append(row)
        ids = sorted(grouped)
        if table["n"] != len(subset) or table["groups"] != len(ids):
            raise ValueError(f"Wrong denominator: {tag}/{key}")
        if any(int(r[m]) not in (0, 1) for r in subset for m in methods):
            raise ValueError(f"Nonbinary event in {tag}/{key}")
        values = {m: [sum(int(r[m]) for r in grouped[i]) for i in ids] for m in methods}
        den = [len(grouped[i]) for i in ids]
        rng = random.Random(0)
        boot = [rng.choices(range(len(ids)), k=len(ids)) for _ in range(10_000)]
        base = table["against"]
        for m in methods:
            total = sum(values[m])
            estimate = dict(num=total, den=len(subset), pct=round(100 * total / len(subset), 3),
                            ci=limits(values[m], den, boot))
            if estimate != table["methods"][m]:
                raise ValueError(f"Wrong estimate: {tag}/{key}/{m}")
            if m == base:
                continue
            ans = paired(values[m], values[base], den, boot)
            ref = table["deltas"][m]
            gaps = [int(r[m]) - int(r[base]) for r in subset]
            if (ref["gained"] != gaps.count(1) or ref["lost"] != gaps.count(-1) or
                    ref["num"] != sum(gaps) or ref["den"] != len(subset)):
                raise ValueError(f"Wrong discordant pairs for {tag}/{key}/{m}")
            if (float(ans["pp"]) != ref["pct"] or [float(ans["lo"]), float(ans["hi"])] != ref["ci"]
                    or ans["p"] != format(ref["p_flip"], ".10g")):
                raise ValueError(f"Group contrast mismatch for {tag}/{key}/{m}")
        print(f"{tag}/{key}: {len(subset)} observations, {len(ids)} clusters, {len(methods)} methods verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=EVIDENCE)
    parser.add_argument("--check-runs", action="store_true", help="Also verify the locally stored predictions and traces")
    args = parser.parse_args()
    check_hashes(args.evidence)
    check_timing(json.loads((args.evidence / "cache-timing.json").read_text()))
    print("Timing, response hashes and cache hits verified for nine methods")
    for split in ("test", "replication"):
        if args.check_runs:
            check_hashes(ROOT, args.evidence / f"{split}-sources.sha256")
            print(f"{split}: run artifacts match their recorded byte digests")
        verify(args.evidence, split)
        verify_gate(args.evidence, split)
        verify_grouped(args.evidence, split+"_names")
        verify_grouped(args.evidence, split+"_misuse")
    for tag in ("wording", "contrast", "lme", "stale", "stale_historical"):
        if args.check_runs and tag in ("wording", "contrast"):
            check_hashes(ROOT, args.evidence / f"{tag}-sources.sha256")
            intervention_sources(args.evidence, tag)
        verify_grouped(args.evidence, tag)


if __name__ == "__main__":
    main()
