"""Validate saved experimental runs and compute paired, dialogue-level diagnostics offline."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from stateledger.ledger import FactLedger, audit_ledger_dialogue, values_match
from stateledger.ledgerdial.diagnostics import active_at, dense_checkpoints, live_op_accuracy
from stateledger.ledgerdial.validate import check_data
from stateledger.paired_stats import estimate, exact_flip, resamples

ROOT = Path(__file__).resolve().parents[1]
CURRENT = {"current_after_update", "correction", "evidence_withdrawal", "temporal_negation",
           "historical_robust", "distractor_robust", "reaffirmed", "stable"}
RETRACT = {"correction", "ever_after_correction", "evidence_withdrawal"}
DISTRACTORS = {"historical", "hypothetical", "third_party"}
SL = "stateledger"
B3 = "llm_free"
NEVER = "stateledger_never"
ALWAYS = "stateledger_always"
REWRITE = "ablation_no_det"
BASE = [SL, B3, REWRITE, "window", "summary", "rag", "full_context", NEVER, ALWAYS]
CROSS = ["free_m3", "rewrite_m3", "never_full"]
OPS = ["ops_values", "ops_types"]
METRICS = {
    "overall": ("ok", "n"), "cfa": ("current_ok", "current_n"),
    "smr": ("stale_bad", "stale_n"), "pro": ("pro_bad", "pro_n"),
    "wrong": ("wrong_bad", "wrong_n"), "fir": ("false_invalidations", "fir_checks"),
    "strict_fir": ("strict_miss", "expected_live"), "spurious": ("spurious_live", "expected_empty"),
    "mur": ("missed_updates", "required_updates"), "source": ("source_matches", "source_checks"),
    "joint_source": ("source_matches", "fir_checks"), "transition": ("transitions_correct", "required_updates"),
    "distractor": ("distractor_false_invalidations", "distractor_slot_checks"),
    "lost": ("lost", "before_ok"), "matched_loss": ("matched_lost", "matched_at_risk"),
    "resolved": ("resolved_ok", "n"), "unknown": ("unexpected_unknown", "known_n"),
    "time": ("time_ok", "time_n"), "late": ("late_ok", "late_n"),
    "timed": ("timed_ok", "timed_n"), "untimed": ("untimed_ok", "untimed_n"),
    "same_day": ("same_day_ok", "same_day_n"), "paired_history": ("both_ok", "paired_n"),
    "all_turns": ("op_ok", "op_n"), "no_change": ("noop_ok", "noop_n"),
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def index_rows(path: Path, key: str) -> dict:
    rows = list(map(json.loads, path.read_text().splitlines()))
    idx = {r[key]: r for r in rows}
    if len(rows) != len(idx) or not rows:
        raise ValueError(f"Duplicate keys or empty input in {path}")
    return idx


def read_method(run: Path, method: str, dialogues: dict) -> tuple:
    answers = index_rows(run / f"answers_{method}.jsonl", "probe")
    judged = index_rows(run / f"judged_{method}.jsonl", "probe")
    keys = {p["id"] for d in dialogues.values() for p in d["probes"]}
    if set(answers) != keys or set(judged) != keys or len(keys) != sum(len(d["probes"]) for d in dialogues.values()):
        raise ValueError(f"Probe membership mismatch in {method}")
    traces = {} if method in CROSS else index_rows(run / f"traces_{method}.jsonl", "dialogue")
    if method not in CROSS and set(traces) != set(dialogues):
        raise ValueError(f"Incomplete trace in {method}")
    for d in dialogues.values():
        for p in d["probes"]:
            row = judged[p["id"]]
            if any(row[k] != v for k, v in answers[p["id"]].items()):
                raise ValueError(f"Answer changed during judging: {method}/{p['id']}")
            if row["dialogue"] != d["id"] or row["method"] != method or row["style"] != d["style"]:
                raise ValueError(f"Wrong method, style or dialogue: {p['id']}")
            if any(row[k] != p[k] for k in ("gold", "type", "slot", "stale", "wrong")):
                raise ValueError(f"Reference mismatch: {method}/{p['id']}")
            if row["reason"] == "judge_missing" or any(type(row[k]) is not bool for k in ("correct", "used_stale", "used_wrong")):
                raise ValueError(f"Missing or invalid verdict: {method}/{p['id']}")
    return judged, traces


def distractor_state(dialogue: dict, records: dict) -> dict:
    """Only the immediately preceding active value can be lost to a distractor."""
    out = {}
    for event in dialogue["events"]:
        if event["type"] not in DISTRACTORS:
            continue
        slot, turn = event["slot"], event["turn"]
        versions = dialogue["ledger"][f"user|{slot}"]
        # These chains have one stable current claim and at most a historical aside.
        ref, = [r for r in versions if r["status"] == "active"]
        if ref["source_turn"] >= turn:
            raise ValueError("Distractor has no preceding target")
        def present(at):
            live = active_at(records, at)
            return slot in live and values_match(live[slot]["value"], ref["value"], slot)

        out[turn] = (present(turn - 1), present(turn))
    return out


def late_group(d: dict, probe: dict) -> str:
    if probe["type"] != "as_of":
        return ""
    for e in d["events"]:
        if e["type"] == "late_update" and e["slot"] == probe["slot"]:
            if e["time"] == e["valid_from"]:
                return "same_day"
            text = d["turns"][e["turn"]]["user"]
            return "timed" if re.search(r"\b(days?|weeks?|months?|yesterday|ago)\b", text, re.I) else "untimed"
    return ""


def dialogue_counts(d: dict, judged: dict, trace: dict, method: str) -> Counter:
    c = Counter()
    ledger = None
    if trace:
        for bucket in ("write", "read", "adjudicator"):
            for field in ("calls", "prompt_tokens", "completion_tokens", "cached_calls", "candidate_turns", "triggers", "latency"):
                if field in trace["usage"][bucket]:
                    c[f"{bucket}_{field}"] = trace["usage"][bucket][field]
        if trace["records"] is not None:
            audited = audit_ledger_dialogue(d, trace["records"])
            if audited != trace["ledger_audit"]:
                raise ValueError(f"Trace audit drifted: {method}/{d['id']}")
            c.update(audited)
            c.update(live_op_accuracy(d, trace["records"]))
            dense = dense_checkpoints(d, trace["records"])
            if dense["expected_live"] != c["fir_checks"] or dense["loose_miss"] != c["false_invalidations"]:
                raise ValueError(f"Checkpoint counts disagree: {method}/{d['id']}")
            c.update(dense)
            ledger = FactLedger()
            ledger.records = {f"user|{s}": vs for s, vs in trace["records"].items()}
    history = {}
    for p in d["probes"]:
        row = judged[p["id"]]
        pt, ok = p["type"], int(row["correct"])
        c["n"] += 1
        c["ok"] += ok
        c["empty"] += int(not row["answer"].strip())
        c["inconsistent_flags"] += int(ok and (row["used_wrong"] or row["used_stale"]))
        if pt in CURRENT:
            c["current_n"] += 1
            c["current_ok"] += ok
        if pt in ("history", "current_after_update"):
            history.setdefault(p["slot"], {})[pt] = ok
        if p["stale"]:
            c["stale_n"] += 1
            c["stale_bad"] += int(row["used_stale"])
            if pt in RETRACT:
                c["pro_n"] += 1
                c["pro_bad"] += int(row["used_stale"])
        if p["wrong"]:
            c["wrong_n"] += 1
            c["wrong_bad"] += int(row["used_wrong"])
        if pt == "as_of":
            c["time_n"] += 1
            c["time_ok"] += ok
            group = late_group(d, p)
            if group:
                for name in ("late", group):
                    c[f"{name}_n"] += 1
                    c[f"{name}_ok"] += ok
        if ledger:
            ev = ledger.read_evidence(p["question"])
            c["slot_errors"] += int(ev["slot"] != p["slot"])
            resolved = ev["resolved_value"]
            hit = values_match(resolved, p["gold"], p["slot"])
            c["resolved_ok"] += int(hit)
            c["resolved_but_failed"] += int(hit and not ok)
            c["unmatched_but_passed"] += int(not hit and ok)
            if p["gold"] != "UNKNOWN":
                c["known_n"] += 1
                c["unexpected_unknown"] += int(resolved == "UNKNOWN")
                c["failed_unknown"] += int(resolved == "UNKNOWN" and not ok)
    for pair in history.values():
        if len(pair) == 2:
            c["both_ok"] += pair["history"] * pair["current_after_update"]
            c["paired_n"] += 1
    return c


def count_losses(d: dict, traces: dict, scores: dict) -> None:
    methods = [B3, SL, NEVER, ALWAYS]
    # Free ledger rewrites may overwrite earlier provenance, so exclude them from this reconstruction.
    pairs = {m: distractor_state(d, traces[m][d["id"]]["records"]) for m in methods}
    for m in methods:
        counts = scores[m][d["id"]]
        for t, (before, after) in pairs[m].items():
            counts["before_ok"] += int(before)
            counts["lost"] += int(before and not after)
            counts["already_bad"] += int(not before and not after)
            if m in (SL, B3) and pairs[B3][t][0] and pairs[SL][t][0]:
                counts["matched_at_risk"] += 1
                counts["matched_lost"] += int(not after)


def paired(a: list, b: list, metric: str, idx: np.ndarray) -> dict:
    top, base = METRICS[metric]
    if len(a) != len(b) or any(x[base] != y[base] for x, y in zip(a, b)):
        raise ValueError(f"Unequal paired denominator: {metric}")
    diffs = [x[top] - y[top] for x, y in zip(a, b)]
    delta = estimate(diffs, [x[base] for x in a], idx)
    delta.update(p_flip=exact_flip(diffs), wins=sum(x > 0 for x in diffs), losses=sum(x < 0 for x in diffs))
    return delta


def judge_consistency(ds: dict, judged: dict) -> dict:
    """Bound paired differences if every identical, judge-visible input gets one verdict."""
    questions = {p["id"]: p["question"] for d in ds.values() for p in d["probes"]}
    fields = ("correct", "used_stale", "used_wrong")
    groups = defaultdict(list)
    for m, rows in judged.items():
        if set(rows) != set(questions):
            raise ValueError(f"Nonmatching probes in {m}")
        for pid, row in rows.items():
            key = (questions[pid], row["type"], row["gold"], tuple(row["stale"]),
                   tuple(row["wrong"]), row["answer"])
            groups[key].append((m, pid, tuple(row[f] for f in fields)))
    conflicts = [g for g in groups.values() if len({r[2] for r in g}) > 1]
    result = dict(rows=len(questions) * len(judged), distinct=len(groups),
                  repeated=sum(len(g) > 1 for g in groups.values()),
                  conflicts=len(conflicts), affected_rows=sum(map(len, conflicts)),
                  affected=[[f"{m}/{p}" for m, p, _ in g] for g in conflicts], bounds={})
    pairs = [(SL, m) for m in judged if m != SL]
    pairs += [("ops_types", "ops_values"), (NEVER, "rewrite_m3"), ("never_full", REWRITE),
              (NEVER, "never_full"), ("rewrite_m3", REWRITE), ("free_m3", B3)]
    for i, (field, criterion) in enumerate(zip(fields, (None, "stale", "wrong"))):
        disordered = [g for g in conflicts if len({v[i] for _, _, v in g}) > 1]
        totals = {m: sum(r[field] for r in rows.values()) for m, rows in judged.items()}
        n = sum(criterion is None or bool(r[criterion]) for r in judged[SL].values())
        if not n:
            continue
        ranges = {}
        for a, b in pairs:
            if a not in judged or b not in judged:
                continue
            delta = lo = hi = totals[a] - totals[b]
            for g in disordered:
                # Both methods must get the SAME binary label for all members of a group.
                signs = [(int(m == a) - int(m == b), v[i]) for m, _, v in g]
                actual = sum(w * y for w, y in signs)
                weight = sum(w for w, _ in signs)
                lo += min(0, weight) - actual
                hi += max(0, weight) - actual
            ranges[f"{a}-{b}"] = dict(observed=delta, minimum=lo, maximum=hi)
        result["bounds"][field] = dict(den=n, conflicts=len(disordered), paired=ranges)
    return result


def crossed_effects(scores: dict, ids: list, idx: np.ndarray) -> dict:
    """Average over the two readers or writers, preserving the four paired cells on each draw."""
    cells = [NEVER, "never_full", "rewrite_m3", REWRITE]
    den = [scores[NEVER][uid]["n"] for uid in ids]
    if any([scores[m][uid]["n"] for uid in ids] != den for m in cells):
        raise ValueError("Crossed cells have different denominators")
    rows = [[scores[m][uid]["ok"] for m in cells] for uid in ids]
    return {
        "writer": estimate([a + b - c - d for a, b, c, d in rows], [2*n for n in den], idx),
        "reader": estimate([a - b + c - d for a, b, c, d in rows], [2*n for n in den], idx),
        "interaction": estimate([(a - c) - (b - d) for a, b, c, d in rows], den, idx),
    }


def summarize(scores: dict, ids: list, full: bool) -> dict:
    ids = sorted(ids)
    idx = resamples(len(ids))
    summary = {"n_dialogues": len(ids), "methods": {}, "paired": {}}
    for m, rows in scores.items():
        subset = [rows[i] for i in ids]
        metrics = {}
        totals = Counter()
        for row in subset:
            totals.update(row)
        for key, (num, den) in METRICS.items():
            if totals[den] and (full or key in ("overall", "smr", "fir", "cfa", "matched_loss")):
                if key == "resolved" and not totals["fir_checks"]:
                    continue
                metrics[key] = estimate([r[num] for r in subset], [r[den] for r in subset], idx)
        summary["methods"][m] = dict(metrics=metrics, totals=totals)
    comparisons = [(SL, m, "overall") for m in scores if m != SL]
    comparisons += [(SL, B3, metric) for metric in ("fir", "strict_fir", "spurious", "smr", "cfa", "mur",
                                                    "matched_loss", "joint_source", "paired_history",
                                                    "all_turns", "no_change")]
    comparisons += [(NEVER, REWRITE, "resolved"), (SL, B3, "resolved")]
    if "rewrite_m3" in scores:
        if full:
            summary["crossed"] = crossed_effects(scores, ids, idx)
        comparisons += [(x, y, "overall") for x, y in [
            (NEVER, "rewrite_m3"), ("never_full", REWRITE), (NEVER, "never_full"),
            ("rewrite_m3", REWRITE), (SL, "free_m3"), ("free_m3", B3)]]
    if "ops_types" in scores:
        comparisons += [(x, y, metric) for x, y in [
            ("ops_types", "ops_values"), ("ops_types", B3), ("ops_values", B3), (NEVER, "ops_types")]
            for metric in ("overall", "fir", "mur", "smr", "resolved")]
    for x, y, metric in comparisons:
        if not full and x != SL:
            continue
        if not summary["methods"][x]["totals"][METRICS[metric][1]]:
            continue
        summary["paired"][f"{x}-{y}/{metric}"] = paired([scores[x][i] for i in ids],
                                                        [scores[y][i] for i in ids], metric, idx)
    return summary


def analyze(split: str, cross: bool, operations: bool = False) -> tuple:
    data = ROOT / f"data/ledgerdial/{split}.jsonl"
    run = ROOT / f"results/ledgerdial_{split}"
    ds = index_rows(data, "id")
    config = json.loads((run / "config.json").read_text())
    if digest(data) != config["data_sha256"] or set(config["methods"]) != set(BASE):
        raise ValueError(f"Run mismatch: {split}")
    quality = check_data(ds, split)
    judged, traces, scores = {}, {}, {}
    source_hashes = {}
    folders = {}
    for m in BASE + (CROSS if cross else []) + (OPS if operations else []):
        suffix = "_cross" if m in CROSS else "_operations" if m in OPS else ""
        folder = folders[m] = run.with_name(run.name + suffix)
        metadata = json.loads((folder / "config.json").read_text())
        if (metadata["data_sha256"] != config["data_sha256"] or m not in metadata["methods"] or
                metadata["backbone"]["model"] != config["backbone"]["model"]):
            raise ValueError(f"Cross input drifted: {folder}")
        judged[m], traces[m] = read_method(folder, m, ds)
        for prefix in ("answers", "judged", "traces"):
            path = folder / f"{prefix}_{m}.jsonl"
            if path.exists():
                source_hashes[str(path.relative_to(ROOT))] = digest(path)
        scores[m] = {k: dialogue_counts(d, judged[m], traces[m].get(k), m) for k, d in ds.items()}
    for d in ds.values():
        count_losses(d, traces, scores)
    all_ids = sorted(ds)
    subsets = {"all": all_ids, "verified": [k for k, d in ds.items() if not d["verification"]["unresolved"]]}
    audit = ROOT / "results/final_analysis/event_audit.json"
    if audit.exists():
        reviewed = json.loads(audit.read_text())[split]["text"]
        flagged = set(reviewed["flagged_dialogues"])
        if not flagged <= set(ds):
            raise ValueError("Text review disagrees with input IDs")
        subsets["no_review_flags"] = sorted(set(subsets["verified"]) - flagged)
    if split == "test":
        pilot = index_rows(data.with_name("test_sub18.jsonl"), "id")
        if not all(ds[k] == d for k, d in pilot.items()):
            raise ValueError("Pilot is not a subset of test")
        subsets["unpiloted"] = sorted(set(ds) - set(pilot))
    for style in sorted({d["style"] for d in ds.values()}):
        subsets[style] = [k for k in ds if ds[k]["style"] == style]
    out = dict(config=config, quality=quality, files=source_hashes)
    out["judge_consistency"] = judge_consistency(ds, {m: judged[m] for m in BASE})
    if cross or operations:
        out["judge_consistency_expanded"] = judge_consistency(ds, judged)
    for key, ids in subsets.items():
        out[key] = summarize(scores, ids, key == "all")
    summary = json.loads((run / "eval_summary.json").read_text())
    out["judge"] = summary["judge"]["model"]
    for m in scores:
        if m in CROSS or m in OPS:
            source = json.loads((folders[m] / "eval_summary.json").read_text())
            if source["judge"]["model"] != out["judge"]:
                raise ValueError("Mismatched judges")
        else:
            source = summary
        ref = source["methods"][m]
        counts = out["all"]["methods"][m]["totals"]
        for field, name in [("ok", "overall_ok"), ("n", "overall_n"), ("stale_bad", "smr_bad"),
                            ("wrong_bad", "wrong_bad"), ("pro_bad", "pro_bad")]:
            if counts[field] != ref[name]:
                raise ValueError(f"Summary mismatch: {m}/{name}")
        if m not in CROSS:
            for side in ("write", "read", "adjudicator"):
                for key in ("calls", "prompt_tokens", "completion_tokens", "cached_calls"):
                    if ref["usage"][side][key] != counts[f"{side}_{key}"]:
                        raise ValueError(f"Cost mismatch: {m}/{side}/{key}")
    out["by_type"] = {}
    for m, verdicts in judged.items():
        by_type = defaultdict(Counter)
        for v in verdicts.values():
            by_type[v["type"]].update(n=1, ok=int(v["correct"]))
        out["by_type"][m] = by_type
    for other in (ALWAYS, NEVER):
        pairs = [(j["correct"], judged[other][k]["correct"]) for k, j in judged[SL].items()]
        out["all"]["paired"][f"{SL}-{other}/overall"].update(
            fixed=sum(a and not b for a, b in pairs), broken=sum(b and not a for a, b in pairs))
    table = [{"dialogue": k, "style": d["style"], "pilot": int(split == "test" and k in pilot),
              "flagged": int(bool(d["verification"]["unresolved"])), "method": m, **scores[m][k]}
             for k, d in ds.items() for m in scores]
    return out, table


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["test", "replication", "dev"])
    parser.add_argument("--cross", action="store_true")
    parser.add_argument("--operations", action="store_true")
    args = parser.parse_args()
    out, table = analyze(args.split, args.cross, args.operations)
    path = ROOT / "results/final_analysis"
    path.mkdir(exist_ok=True)
    (path / f"{args.split}.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    with (path / f"{args.split}.csv").open("w", newline="") as stream:
        keys = list(dict.fromkeys(k for row in table for k in row))
        writer = csv.DictWriter(stream, fieldnames=keys, lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    print(args.split, out["quality"]["dialogues"], out["quality"]["probes"])
    for key, result in out["all"]["paired"].items():
        print(key, result)


if __name__ == "__main__":
    main()
