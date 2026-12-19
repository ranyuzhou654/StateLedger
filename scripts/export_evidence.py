"""Export compact score counts and source fingerprints without model weights or transcripts."""
import argparse
import csv
import hashlib
import json
import lzma
from pathlib import Path

from trace_extras import collect_wording
from verify_report import EVIDENCE, FIELDS, intervention_sources, query_costs, read_csv, verify, verify_gate, verify_grouped

ROOT = Path(__file__).resolve().parents[1]
ANALYSIS = ROOT / "results/final_analysis"
COSTS = tuple(f"{side}_{field}" for side in ("write", "read") for field in
              ("calls", "prompt_tokens", "completion_tokens", "cached_calls"))
COUNTS = list(dict.fromkeys(k for v in FIELDS.values() for k in v)) + [
    "source_checks", "before_ok", "lost", "already_bad", "time_ok", "time_n", "late_ok", "late_n",
    "adjudicator_calls", "adjudicator_triggers", "known_n", "failed_unknown", "unexpected_unknown", *COSTS]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(path: Path, rows: list) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        out = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def export_diagnostics(split: str, dest: Path) -> None:
    data = json.loads((ANALYSIS / f"{split}_extraction.json").read_text())
    checks = {k: data[k] for k in ("ablations", "oracle", "assertion_detection", "stages", "gate")}
    for suffix in ("", "-changes"):
        file = f"{split}{suffix}"
        reviews = json.loads((ANALYSIS / f"judge_{file}.json").read_text())
        checks["review"+suffix] = {k: v for k, v in reviews.items() if k != "audit"}
    folder = ROOT / f"results/ledgerdial_{split}_guard"
    checks["guard"] = json.loads((folder / "summary.json").read_text())
    checks["versions"] = json.loads((ANALYSIS / f"{split}_versions.json").read_text())
    (dest / f"{split}-diagnostics.json").write_text(json.dumps(checks, indent=2) + "\n")
    if dest.resolve() != EVIDENCE.resolve():
        for name in ("primary-trace.jsonl.xz", "stale-use-audit.csv", f"{split}-names-audit.csv",
                     f"{split}-audit.csv", f"{split}-changes-audit.csv"):
            (dest / name).write_bytes((EVIDENCE / name).read_bytes())


def export(split: str, dest: Path) -> None:
    summary = json.loads((ANALYSIS / f"{split}.json").read_text())
    cfg = summary["config"]
    fingerprints = {cfg["data"]: cfg["data_sha256"], **summary["files"]}
    for path, expected in fingerprints.items():
        if digest(ROOT / path) != expected:
            raise ValueError(f"Input changed after scoring: {path}")
    (dest / f"{split}-sources.sha256").write_text(
        "".join(f"{sha}  {path}\n" for path, sha in sorted(fingerprints.items())))
    review = json.loads((ANALYSIS / "event_audit.json").read_text())
    flags = set(review[split]["text"]["flagged_dialogues"])
    data = read_csv(ANALYSIS / f"{split}.csv")
    rows = []
    for r in data:
        row = {k: r[k] for k in ("dialogue", "style", "pilot", "flagged", "method")}
        row["review_flag"] = int(r["dialogue"] in flags)
        row.update({k: int(r.get(k) or 0) for k in COUNTS})
        rows.append(row)
    methods = summary["all"]["methods"]
    if {r["method"] for r in rows} != set(methods):
        raise ValueError("Method mismatch")
    for method, stats in methods.items():
        subset = [r for r in rows if r["method"] == method]
        if any(sum(r[k] for r in subset) != stats["totals"].get(k, 0) for k in COUNTS):
            raise ValueError(f"Counts disagree for {method}")
    write_csv(dest / f"{split}-counts.csv", rows)
    export_diagnostics(split, dest)
    (dest / f"{split}-costs.json").write_text(json.dumps(query_costs(rows), indent=2) + "\n")
    histories = ANALYSIS / f"{split}_histories.json"
    if histories.exists():
        (dest / f"{split}-histories.json").write_bytes(histories.read_bytes())
    elif dest.resolve() == EVIDENCE.resolve():
        raise ValueError("Reproduce the history controls with scripts.replay_trace first")
    pairs = []
    for key, val in summary["all"]["paired"].items():
        methods_key, metric = key.split("/")
        left, right = methods_key.split("-")
        num, den = FIELDS[metric]
        a, b = (methods[m]["totals"].get(num, 0) for m in (left, right))
        if a - b != val["num"] or methods[left]["totals"][den] != val["den"]:
            raise ValueError(f"Mismatch for {key}")
        pairs.append(dict(left=left, right=right, metric=metric, clusters=cfg["n_dialogues"],
                          a=a, b=b, den=val["den"], pp=f"{val['pct']:.3f}", lo=f"{val['ci'][0]:.3f}",
                          hi=f"{val['ci'][1]:.3f}", p=f"{val['p_flip']:.10g}",
                          nonzero=val["wins"] + val["losses"]))
    write_csv(dest / f"{split}-contrasts.csv", pairs)
    if "crossed" in summary["all"]:
        (dest / f"{split}-crossed.json").write_text(json.dumps(summary["all"]["crossed"], indent=2) + "\n")
    by_type = [dict(method=m, type=pt, ok=v["ok"], n=v["n"])
               for m, scores in summary["by_type"].items() for pt, v in scores.items()]
    write_csv(dest / f"{split}-types.csv", by_type)
    for tag in ("retention", "provenance"):
        (dest / f"{split}-{tag}.csv").write_bytes((ANALYSIS / f"{split}_{tag}.csv").read_bytes())
    verify(dest, split)


def transfer_record(tag: str, results: dict, dest: Path) -> None:
    folder = ROOT / f"results/transfer_{tag}"
    config = results["run"]["config"]
    record = dict(config=config, answers={}, timing=json.loads((folder / "timing.json").read_text()))
    if tag == "lme":
        record["judge"] = results["judge"]
        record["distinct_grades"] = results["distinct_grades"]
        record["tail_verdicts_sha256"] = digest(ROOT / "results/longmemeval_ku/judged_full_context.jsonl")
    else:
        record["judge"] = results["summary"]["rag"]["judge"]
        record["official_sha256"] = digest(ROOT / "external/STALE/STALE/Evaluation/full_eval_performance.py")
    for method, meta in results["run"]["methods"].items():
        checks = {k: v for k, v in meta.items() if k != "usage"}
        answers = folder / method / "answers.json"
        if json.loads(answers.read_text())["summary"] != meta:
            raise ValueError(f"New prediction metadata for {tag}/{method}")
        verdicts = folder / (f"judged_{method}.jsonl" if tag == "lme" else f"{method}/judge_details.json")
        checks.update(answers_sha256=digest(answers), verdicts_sha256=digest(verdicts))
        if tag == "stale":
            summary = results["summary"][method]
            if any(checks[k] != summary[k] for k in ("answers_sha256", "verdicts_sha256")):
                raise ValueError(f"External files changed for {tag}/{method}")
            checks["judge_usage"] = summary["judge_usage"]
        record["answers"][method] = checks
    (dest / f"{tag}-run.json").write_text(json.dumps(record, indent=2) + "\n")


def export_grouped(tag: str, dest: Path) -> None:
    results = json.loads((ANALYSIS / f"{tag}.json").read_text())
    keys = ("all", "answerable", "active_control", "version_control", "truncation_control",
            "against_user_text", "pairs", "official")
    selected = {k: results[k] for k in keys if k in results}
    if tag in ("lme", "stale"):
        transfer_record(tag, results, dest)
    if tag == "contrast":
        selected["existence"] = results["by_set"]["existence"]
        selected.update({key: results[key] for key in ("current", "ever", "pairs_full", "existence_full")})
        selected.update(results["condition"])
    if tag in ("lme", "lme_replay", "stale"):
        usage = {m: row["usage"] for m, row in results["run"]["methods"].items()}
        if tag.startswith("lme"):
            usage["full_context"] = results["full_context_usage"]
        (dest / f"{tag}-usage.json").write_text(json.dumps(usage, indent=2) + "\n")
        (dest / f"{tag}-extraction.json").write_text(json.dumps(results["run"]["extraction"], indent=2) + "\n")
    if tag.endswith("_names"):
        selected.update({k: results[k] for k in ("unique", "grade", "review")})
    if tag.endswith("_misuse"):
        selected = results
        source = EVIDENCE / "stale-use-audit.csv"
        if dest.resolve() != EVIDENCE.resolve():
            (dest / source.name).write_bytes(source.read_bytes())
    if tag == "wording":
        selected = results
        checks = ROOT / "results/ledgerdial_wording/route_checks.jsonl"
        write_csv(dest / "wording-routes.csv", list(map(json.loads, checks.read_text().splitlines())))
        with lzma.open(dest / "wording-answers.jsonl.xz", "wt", encoding="utf-8", newline="\n") as out:
            for row in collect_wording(checks.parent):
                out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    (dest / f"{tag}-scores.json").write_text(json.dumps(selected, indent=2) + "\n")
    (dest / f"{tag}.csv").write_bytes((ANALYSIS / f"{tag}.csv").read_bytes())
    if tag in ("contrast", "wording"):
        paths = intervention_sources(dest, tag)
        (dest / f"{tag}-sources.sha256").write_text(
            "".join(f"{digest(p)}  {p.relative_to(ROOT).as_posix()}\n" for p in sorted(paths)))
    verify_grouped(dest, tag)


def export_gate(split: str, dest: Path) -> None:
    results = json.loads((ANALYSIS / f"{split}_gate.json").read_text())
    stats = {k: results[k] for k in ("totals", "random")}
    (dest / f"{split}-gate.json").write_text(json.dumps(stats, indent=2) + "\n")
    (dest / f"{split}-gate.csv").write_bytes((ANALYSIS / f"{split}_gate.csv").read_bytes())
    verify_gate(dest, split)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest", type=Path, default=EVIDENCE)
    all_sets = ("test", "replication", "test_gate", "replication_gate", "test_names", "replication_names",
                "test_misuse", "replication_misuse", "wording", "contrast", "lme", "stale", "stale_historical")
    parser.add_argument("--splits", nargs="+", choices=(*all_sets, "lme_replay"), default=all_sets)
    args = parser.parse_args()
    args.dest.mkdir(parents=True, exist_ok=True)
    if set(args.splits) & {"lme", "stale"} and args.dest.resolve() != EVIDENCE.resolve():
        (args.dest / "input-budget.json").write_bytes((EVIDENCE / "input-budget.json").read_bytes())
    for split in args.splits:
        if split in ("test", "replication"):
            export(split, args.dest)
        elif split.endswith("_gate"):
            export_gate(split.removesuffix("_gate"), args.dest)
        else:
            export_grouped(split, args.dest)
    if set(args.splits) >= set(all_sets):
        for source in (ANALYSIS / "boundaries.json", ANALYSIS / "calendar.json",
                       ANALYSIS / "recovery.json", ANALYSIS / "recovery.jsonl.xz", ANALYSIS / "recovery_costs.json",
                       ANALYSIS / "named-answers.json", ANALYSIS / "named-answers.jsonl.xz",
                       ANALYSIS / "views.json", ANALYSIS / "views.jsonl.xz",
                       ANALYSIS / "policy.json", ANALYSIS / "policy.jsonl.xz", ANALYSIS / "output-limits.json",
                       ROOT / "results/calendar_trial/calendar-qwen.jsonl.xz",
                       ROOT / "results/calendar_trial/calendar-phi.jsonl.xz"):
            (args.dest / source.name).write_bytes(source.read_bytes())
        (args.dest / "cache-timing.json").write_bytes((ROOT / "results/cache_benchmark/results.json").read_bytes())
        (args.dest / "phi-scores.json").write_bytes((ANALYSIS / "ledgerdial_phi.json").read_bytes())
        (args.dest / "phi-writers.jsonl.xz").write_bytes((ROOT / "results/ledgerdial_phi/writers.jsonl.xz").read_bytes())
    paths = sorted(p for p in args.dest.iterdir() if p.suffix in (".csv", ".sha256", ".json", ".xz"))
    (args.dest / "SHA256SUMS").write_text("".join(f"{digest(p)}  {p.name}\n" for p in paths))


if __name__ == "__main__":
    main()
