"""Replay the offline explorer's recorded candidates, decisions and scores without model dependencies."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from scripts.replay_diagnostics import check_supplement, recount
from scripts.trace_extras import attach, attach_recovery
from stateledger.guarded_read import guarded_messages
from stateledger.history import records_at
from stateledger.ledger import FactLedger, audit_ledger_dialogue, norm_text
from stateledger.ledgerdial.diagnostics import active_at
from stateledger.ledgerdial.explorer import as_html, load_trace

ROOT = Path(__file__).resolve().parents[1]
STRUCTURED = {"llm_free", "ablation_no_det", "stateledger_never", "stateledger_always"}
METHODS = STRUCTURED | {"stateledger", "full_context", "window", "summary", "rag"}


def replay_turn(ledger: FactLedger, step: dict) -> None:
    direct, requested = [], []
    for event in step["candidates"]:
        review = ledger.needs_adjudication(event)[0]
        (requested if review else direct).append(event)
    if requested != [r["candidate"] for r in step["reviews"]]:
        raise ValueError("Stored decisions do not match the gate")
    for r in step["reviews"]:
        v = r["decision"]
        if v.get("should_apply", True):
            direct.append(v["event"] if isinstance(v.get("event"), dict) else r["candidate"])
    for ev in direct:
        ledger.apply_event(ev, step["turn"], step["time"], step["user"])


def same_fields(a: dict, b: dict) -> bool:
    return all(k in b and b[k] == v for k, v in a.items())


def check_dialogue(d: dict, src: dict, table: dict, labels: dict, risk: dict) -> Counter:
    uid = d["id"]
    if (d["style"] != src["style"] or set(d["others"]) != STRUCTURED or set(d["usage"]) != METHODS
            or len(d["questions"]) != len(src["probes"]) or len(d["steps"]) != len(src["turns"])):
        raise ValueError(f"Incomplete trace for {uid}")
    system = FactLedger()
    totals = {m: Counter() for m in METHODS}
    result = Counter(dialogues=1)
    for step, turn, event in zip(d["steps"], src["turns"], src["events"], strict=True):
        if not same_fields(turn, step) or step["reference"] != event:
            raise ValueError(f"Wrong reference turn in {uid}")
        replay_turn(system, step)
        now = system.user_records_by_slot()
        if records_at(d["records"], turn["turn"]) != {s: vs for s, vs in now.items() if vs}:
            raise ValueError(f"Failed to reproduce {uid} at turn {turn['turn']}")
        for q in d["questions"]:
            packet = system.read_evidence(q["question"])
            if packet["resolved_value"] != q["snapshots"][turn["turn"]]:
                raise ValueError(f"Snapshot mismatch in {q['id']}")
            source = packet.get("supporting_record")
            if source and (source["source_turn"] > turn["turn"] or source["value"] != packet["resolved_value"]):
                raise ValueError(f"Wrong version in {q['id']}")
            if source and packet["intent"] == "as_of":
                day = packet["query_date"]
                if day < source["valid_from"] or (source["valid_to"] is not None and day >= source["valid_to"]):
                    raise ValueError(f"Cited interval excludes query date in {q['id']}")
        result.update(turns=1, readings=len(d["questions"]), reviews=len(step["reviews"]))
    if system.user_records_by_slot() != d["records"]:
        raise ValueError(f"Ledger drift in {uid}")
    for q, original in zip(d["questions"], src["probes"], strict=True):
        ev = system.read_evidence(q["question"])
        route, _ = guarded_messages(system, q["question"], src["turns"])
        guard = "stateledger" if route == "ledger" else "full_context"
        if (not same_fields(original, q) or len(q["snapshots"]) != len(d["steps"])
                or ev != q["evidence"] or guard != q["guard"] or set(q["answers"]) != METHODS):
            raise ValueError(f"Question, packet or guard mismatch in {q['id']}")
        for m, r in q["answers"].items():
            totals[m].update(recount(q, r))
            if q["stale"] and m in ("stateledger", "llm_free"):
                item = {k: q[k] for k in ("question", "type", "gold", "stale", "wrong")}
                item["answer"] = r["answer"]
                sha = hashlib.sha256(json.dumps(item, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                if risk.get(sha) != (r.get("risk_id"), r.get("risk")):
                    raise ValueError(f"Risk review mismatch for {m} in {q['id']}")
                result["risk_reviews"] += 1
            elif "risk" in r or "risk_id" in r:
                raise ValueError(f"Ineligible review for {m} in {q['id']}")
            if q["slot"] in ("residence.city", "job.employer") and q["type"] != "premise":
                item = dict(question=q["question"], gold=q["gold"], answer=r["answer"])
                sha = hashlib.sha256(json.dumps(item, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                if labels.get(sha) != (r.get("code"), r.get("review")):
                    raise ValueError(f"Name review mismatch for {m} in {q['id']}")
                result["names"] += 1
        result.update(probes=1, answers=len(q["answers"]))
    for m, records in dict(stateledger=d["records"], **d["others"]).items():
        audit = audit_ledger_dialogue(src, records)
        for k in ("fir_checks", "false_invalidations", "required_updates", "missed_updates",
                  "source_checks", "source_matches"):
            totals[m][k] = audit.get(k, 0)
    totals["stateledger"]["adjudicator_triggers"] = result["reviews"]
    for m, counts in totals.items():
        for side in ("write", "read"):
            for field in ("calls", "cached_calls", "prompt_tokens", "completion_tokens"):
                counts[f"{side}_{field}"] = d["usage"][m][side][field]
        for k, observed in counts.items():
            if observed != int(table[uid, m][k]):
                raise ValueError(f"Recount failed on {uid}/{m}/{k}")
    return result


def history_controls(sample: list) -> dict:
    """Test an exact-value reader with the correct history and every possible different history."""
    n = len(sample)
    if n < 2 or len({d["id"] for d in sample}) != n or len({d["split"] for d in sample}) != 1:
        raise ValueError("Expected at least two distinct histories from one sample")
    probes = [(i, p["question"], norm_text(p["gold"])) for i, d in enumerate(sample) for p in d["questions"]]
    reference = defaultdict(Counter)
    for _, question, target in probes:
        reference[question][target] += 1
    predictions = {}
    for method in ("stateledger", "llm_free"):
        values = defaultdict(list)
        for d in sample:
            records = d["records"] if method == "stateledger" else d["others"][method]
            reader = FactLedger()
            reader.records = {f"user|{k}": entries for k, entries in records.items()}
            for question in reference:
                values[question].append(norm_text(reader.read_evidence(question)["resolved_value"]))
        predictions[method] = values
    report = {}
    for key in ("all", "varying"):
        # The ceiling deliberately optimizes on this sample, including unique questions.
        included = {q for q, c in reference.items() if key == "all" or len(c) > 1}
        selected = [(i, q, y) for i, q, y in probes if q in included]
        result = dict(histories=n, questions=len(included), probes=len(selected),
                      ceiling=sum(max(reference[q].values()) for q in included),
                      swaps=(n - 1) * len(selected), methods={})
        for method, values in predictions.items():
            own = sum(values[q][i] == y for i, q, y in selected)
            swapped = sum(values[q].count(y) for _, q, y in selected) - own
            result["methods"][method] = dict(own=own, swapped=swapped)
        report[key] = result
    return report


def inspect(data: list, probe: str, through: int | None) -> None:
    hits = [(d, q) for d in data for q in d["questions"] if q["id"] == probe]
    if len(hits) != 1:
        raise ValueError(f"Expected one question named {probe}")
    d, q = hits[0]
    limit = len(d["steps"]) - 1 if through is None else through
    if not 0 <= limit < len(d["steps"]):
        raise ValueError(f"Turn must be between 0 and {len(d['steps']) - 1}")
    system = FactLedger()
    for step in d["steps"][:limit+1]:
        replay_turn(system, step)
    evidence = system.read_evidence(q["question"])
    slot = evidence["slot"]
    view = dict(probe=probe, through=limit, user=d["steps"][limit]["user"], question=q["question"],
                current_values=dict(stateledger=system.current_value(slot),
                                    llm_free=active_at(d["others"]["llm_free"], limit).get(slot, {}).get("value", "UNKNOWN")),
                evidence=evidence)
    print(json.dumps(view, indent=2, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, help="Read a .jsonl.xz archive or an existing HTML explorer")
    parser.add_argument("--html", type=Path, nargs="?", const=ROOT / "results/delivery/StateLedger-Trace.html",
                        help="Write the explorer after validating the complete trace")
    parser.add_argument("--evidence", type=Path, default=ROOT / "docs/report/evidence")
    parser.add_argument("--probe")
    parser.add_argument("--check-runs", action="store_true", help="Also match reworded answers against local judgments")
    parser.add_argument("--through", type=int)
    parser.add_argument("--analysis-dir", type=Path, help="Export history-swap and question-only diagnostics")
    args = parser.parse_args()
    source = args.trace or args.evidence / "primary-trace.jsonl.xz"
    if not args.trace and not source.exists():
        source = ROOT / "results/delivery/StateLedger-Trace.html"
    data = load_trace(source)
    if args.probe:
        if args.html or args.analysis_dir:
            parser.error("Building or analyzing the full archive requires omitting --probe")
        inspect(data, args.probe, args.through)
        return
    if args.through is not None:
        parser.error("--through requires --probe")
    if not data:
        raise ValueError("No dialogues")
    if args.trace is None and {d["split"] for d in data} != {"test", "replication"}:
        raise ValueError("The release must include both samples")
    with (args.evidence / "stale-use-audit.csv").open() as file:
        risk = {r["sha256"]: (int(r["blind"]), r["label"]) for r in csv.DictReader(file)}
    for split in sorted({d["split"] for d in data}):
        if split not in {"test", "replication"}:
            raise ValueError("Unknown sample")
        dataset = ROOT / f"data/ledgerdial/{split}.jsonl"
        src = {d["id"]: d for d in map(json.loads, dataset.read_text().splitlines())}
        sample = [d for d in data if d["split"] == split]
        if len(sample) != len(src) or set(src) != {d["id"] for d in sample}:
            raise ValueError("Unmatched dialogue IDs")
        with (args.evidence / f"{split}-counts.csv").open() as file:
            table = {(r["dialogue"], r["method"]): r for r in csv.DictReader(file)}
        with (args.evidence / f"{split}-names-audit.csv").open() as file:
            marks = {r["sha256"]: (int(r["blind"]), bool(int(r["ok"]))) for r in csv.DictReader(file)}
        report = Counter()
        for d in sample:
            report.update(check_dialogue(d, src[d["id"]], table, marks, risk))
        print(split, dict(report))
        check_supplement(sample, src, split, args.evidence)
        check = history_controls(sample)
        expected = args.evidence / f"{split}-histories.json"
        if expected.exists() and check != json.loads(expected.read_text()):
            raise ValueError(f"Unexpected history control estimates in {split}")
        print(split, "strict value controls", check["all"])
        if args.analysis_dir:
            args.analysis_dir.mkdir(parents=True, exist_ok=True)
            (args.analysis_dir / f"{split}_histories.json").write_text(json.dumps(check, indent=2) + "\n")
    recovered = attach_recovery(data, args.evidence)
    if args.check_runs and recovered != sum(len(d["questions"]) for d in data):
        raise ValueError("Missing supplementary Retry questions")
    if recovered:
        print("Matched second reads and supplementary Retry grades for", recovered, "questions")
    extras = attach(data, args.evidence, ROOT / "results/ledgerdial_wording" if args.check_runs else None)
    if args.check_runs and extras != sum(len(d["questions"]) for d in data if d["split"] == "replication"):
        raise ValueError("Missing follow-ups for the replication")
    if extras:
        print("Matched supplementary writing, store and rewording answers for", extras, "replication questions")
    if args.html:
        if args.html.suffix.lower() != ".html":
            parser.error("The explorer destination must end in .html")
        template = (ROOT / "docs/report/trace-template.html").read_text(encoding="utf-8")
        args.html.parent.mkdir(parents=True, exist_ok=True)
        args.html.write_text(as_html(data, template), encoding="utf-8", newline="\n")
        print(args.html)


if __name__ == "__main__":
    main()
