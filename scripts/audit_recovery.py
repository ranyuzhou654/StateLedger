"""Replay every second read and compare retention, false assertions and answer grades."""
import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

from scripts.audit_lifetimes import classify
from scripts.audit_writers import NEVER, SL
from scripts.check_recovery_dev import PROPER_NAMES, accepted_type
from scripts.replay_diagnostics import recount
from scripts.verify_report import EVIDENCE, ROOT, FIELDS, paired
from stateledger.ledger import FactLedger, audit_ledger_dialogue
from stateledger.ledgerdial.diagnostics import dense_checkpoints
from stateledger.ledgerdial.explorer import archive_trace, load_trace
from stateledger.recovery import LIMIT, proposal

NEW = "stateledger_recover"
NAMES = "names_only"
SAMPLES = ("test", "replication", "phi")
USE = ("calls", "prompt_tokens", "completion_tokens")
FIELDS_W = {key: FIELDS[key] for key in ("fir", "strict_fir", "spurious", "mur")}
FIELDS_W.update(start=("start_miss", "versions"), end=("end_miss", "versions"))
STATS = ROOT / "results/final_analysis"


def fingerprint(records: dict) -> str:
    return hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()


def lines(path: Path) -> list:
    return list(map(json.loads, path.read_text(encoding="utf-8").splitlines()))


def bundle(write_only: bool) -> list:
    packet = [{}]
    for tag in SAMPLES:
        root = ROOT / f"results/ledgerdial_{tag}_recovery"
        meta = dict(config=json.loads((root/"config.json").read_text()),
                    usage=json.loads((root/"usage_summary.json").read_text()))
        packet[0][tag] = meta
        traces = lines(root / f"traces_{NEW}.jsonl")
        log = lines(root / f"decisions_{NEW}.jsonl")
        answers = root/f"answers_{NEW}.jsonl"
        if tag == "phi" and answers.exists():
            raise ValueError("Unexpected Phi answers")
        grades = {}
        if tag != "phi" and not write_only:
            report = json.loads((root/"eval_summary.json").read_text())
            info = report["methods"][NEW]
            if info["usage"] != meta["usage"][NEW]:
                raise ValueError("Graded recovery usage changed")
            meta.update(judge=report["judge"]["model"],
                        expected=[info[k] for k in ("overall_ok", "overall_n", "smr_bad", "smr_n")])
            for a, g in zip(lines(answers), lines(root/f"judged_{NEW}.jsonl"), strict=True):
                if g["method"] != NEW or g["probe"] in grades or any(g[k] != v for k, v in a.items()):
                    raise ValueError("Changed or repeated recovery answer")
                grades[g["probe"]] = g
        data = lines(ROOT / meta["config"]["data"])
        for d, row, trace in zip(data, log, traces, strict=True):
            if not d["id"] == row["id"] == trace["dialogue"] or trace["method"] != NEW:
                raise ValueError("Unpaired recovery dialogue")
            if audit_ledger_dialogue(d, trace["records"]) != trace["ledger_audit"]:
                raise ValueError("Stored recovery audit disagrees with trace")
            row.update(tag=tag, usage=trace["usage"], versions=fingerprint(trace["records"]), answers={})
            if "judge" in meta:
                for p in d["probes"]:
                    g = grades.pop(p["id"])
                    if g["dialogue"] != d["id"] or any(g[k] != p[k] for k in ("type", "slot", "gold", "stale", "wrong")):
                        raise ValueError("Incorrect question or reference")
                    row["answers"][p["id"]] = {k: g[k] for k in ("answer", "correct", "used_stale", "used_wrong")}
            packet.append(row)
        if grades:
            raise ValueError("Extra recovery grades")
    return packet


def replay(d: dict, row: dict, base: dict) -> tuple:
    if not d["id"] == row["id"] == base["id"]:
        raise ValueError("Dialogue IDs differ")
    raw, trial, named = FactLedger(), FactLedger(), FactLedger()
    extra, decisions = Counter(), Counter()
    empty = [t["turn"] for t, events in zip(d["turns"], row["candidates"], strict=True) if not events]
    if empty != [x["turn"] for x in row["second"]]:
        raise ValueError("Did not re-read exactly the empty turns")
    answers = iter(row["second"])
    for t, initial in zip(d["turns"], row["candidates"], strict=True):
        i, text = t["turn"], t["user"]
        if initial:
            for event in initial:
                for book in (raw, trial, named):
                    book.apply_event(event, i, t["time"], text)
            continue
        item = next(answers)
        event, reason = proposal(trial, text, item["response"])
        if item["decision"] != reason:
            raise ValueError("Changed supplementary decision")
        decisions[reason] += 1
        extra["second"] += 1
        at_limit = sum(r["completion_tokens"] >= LIMIT for r in item["usage"])
        if at_limit != item["at_limit"] or not 1 <= len(item["usage"]) <= 3:
            raise ValueError("Unexpected retry or output limit")
        extra.update(calls=len(item["usage"]), at_limit=at_limit)
        for request in item["usage"]:
            extra.update(request)
        if event:
            trial.apply_event(event, i, t["time"], text)
            kind = accepted_type(d, i, event)
            extra.update(accepted=1, matches_open=int(kind == "matched"), filler=int(kind == "filler"))
        name, _ = proposal(named, text, item["response"])
        if name and name["slot"] in PROPER_NAMES:
            if event != name:
                raise ValueError("Different decisions for the same named attribute")
            named.apply_event(name, i, t["time"], text)
            kind = accepted_type(d, i, name)
            extra.update(names=1, names_matched=int(kind == "matched"), names_filler=int(kind == "filler"))
    if (raw.user_records_by_slot() != base["stores"][NEVER]
            or fingerprint(trial.user_records_by_slot()) != row["versions"]):
        raise ValueError("Inconsistent first or second write history")
    for key in USE:
        if row["usage"]["write"][key] != base["usage"][NEVER]["write"][key] + extra[key]:
            raise ValueError("Unexpected change to write usage")
    if row["usage"]["adjudicator"]["calls"] or row["usage"]["read"]["calls"] != len(d["probes"])*(row["tag"] != "phi"):
        raise ValueError("Unexpected review or read requests")
    return trial.user_records_by_slot(), named.user_records_by_slot(), extra, decisions


def score(d: dict, stores: dict, uses: dict) -> dict:
    result = {}
    for m, store in stores.items():
        c = Counter(audit_ledger_dialogue(d, store))
        c.update(dense_checkpoints(d, store))
        if c["false_invalidations"] != c["loose_miss"]:
            raise ValueError("Inconsistent active errors")
        for side in ("write", "read"):
            for k in USE:
                c[side+"_"+k] = uses[m][side][k]
        result[m] = c
    for version in classify(d, stores):
        for m, counts in result.items():
            counts.update(versions=1, start_miss=version[m+"_start_miss"], end_miss=version[m+"_end_miss"])
    return result


def grade(d: dict, row: dict, main: dict, counts: dict) -> None:
    if set(row["answers"]) != {p["id"] for p in d["probes"]}:
        raise ValueError("Incomplete recovery answers")
    for p, q in zip(d["probes"], main["questions"], strict=True):
        own = row["answers"][p["id"]]
        if p["id"] != q["id"] or not own["answer"].strip():
            raise ValueError("Incorrect pair or missing answer")
        for m, cell in counts.items():
            result = own if m == NEW else q["answers"][m]
            cell.update(recount(p, result))
            if m != NEW:
                old, now = result["correct"], own["correct"]
                cell.update(fixed=int(now and not old), broken=int(old and not now),
                            changed=int(own["answer"] != result["answer"]),
                            inconsistent=int(own["answer"] == result["answer"] and
                                             any(own[k] != result[k] for k in ("correct", "used_stale", "used_wrong"))))


def summarize(groups: list, metrics: dict, method: str = NEW) -> dict:
    rng = random.Random(0)
    n = len(groups)
    draws = [rng.choices(range(n), k=n) for _ in range(10_000)]
    totals, effects = {}, {}
    bases = (NEVER, SL, NEW) if method == NAMES else (NEVER, SL)
    for m in (method, *bases):
        totals[m] = Counter()
        for row in groups:
            totals[m].update(row[m])
    for label, (num, den) in metrics.items():
        sizes = [row[method][den] for row in groups]
        for base in bases:
            if any(r[base][den] != r[method][den] for r in groups):
                raise ValueError("Recovery denominator mismatch")
            effects[label+"_"+base] = paired([r[method][num] for r in groups], [r[base][num] for r in groups],
                                               sizes, draws)
    return dict(totals=totals, paired=effects)


def evaluate(packet: list) -> dict:
    meta, *records = packet
    if set(meta) != set(SAMPLES) or len(records) != 180:
        raise ValueError("Unexpected number of samples")
    primary = load_trace(EVIDENCE / "primary-trace.jsonl.xz")
    phi_records = load_trace(EVIDENCE / "phi-writers.jsonl.xz")
    phi_model = json.loads((ROOT/"data/ledgerdial/phi_manifest.json").read_text())
    out = {}
    for tag in SAMPLES:
        cfg = meta[tag]["config"]
        phi = tag == "phi"
        model = (phi_model["model"]+"@"+phi_model["revision"]) if phi else "mlx-community/Qwen3-4B-Instruct-2507-4bit"
        split = "replication" if phi else tag
        src = ROOT / f"data/ledgerdial/{split}.jsonl"
        expected = dict(data=str(src.relative_to(ROOT).as_posix()), model=model, methods=[NEW],
                        data_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                        prompts={p: hashlib.sha256((ROOT/"prompts"/p).read_bytes()).hexdigest()
                                 for p in ("sl_extract.txt", "sl_answer.txt", "sl_recover.txt")},
                        batch_size=12, temperature=0, first_limit=512, second_limit=LIMIT, read_limit=0 if phi else 160)
        if cfg != expected:
            raise ValueError("Unmatched extraction or sample")
        main = [d for d in primary if d["split"] == split]
        logs = [r for r in records if r["tag"] == tag]
        groups, styles, total, decisions = [], {}, Counter(), Counter()
        scored = "judge" in meta[tag]
        if scored and (phi or meta[tag]["judge"] != "gemini-3.1-flash-lite"):
            raise ValueError("Unexpected judge")
        for i, (d, orig, row) in enumerate(zip(lines(src), main, logs, strict=True)):
            if phi:
                base = phi_records[i]
            else:
                if row["candidates"] != [t["candidates"] for t in orig["steps"]]:
                    raise ValueError("Changed M1 output")
                base = dict(id=orig["id"], usage=orig["usage"],
                            stores={SL: orig["records"], NEVER: orig["others"][NEVER]})
            new, named, extra, choices = replay(d, row, base)
            stores = {m: base["stores"][m] for m in (NEVER, SL)}
            names_use = {"write": row["usage"]["write"], "read": dict.fromkeys(USE, 0)}
            counts = score(d, {**stores, NEW: new, NAMES: named}, {**base["usage"], NEW: row["usage"], NAMES: names_use})
            if scored:
                grade(d, row, orig, {m: counts[m] for m in (SL, NEVER, NEW)})
            elif row["answers"]:
                raise ValueError("Unexpected grades")
            groups.append(counts)
            total.update(extra)
            decisions.update(choices)
            z = styles.setdefault(d["style"], Counter())
            z.update(histories=1, accepted=extra["accepted"], n=counts[NEW]["fir_checks"])
            for m in counts:
                z[m] += counts[m]["false_invalidations"]
        usage = meta[tag]["usage"]
        if dict(decisions) != usage["decisions"]:
            raise ValueError("Re-read counts changed")
        for side, cost in usage[NEW].items():
            for k, n in cost.items():
                if k != "latency" and sum(r["usage"][side][k] for r in logs) != n:
                    raise ValueError("Changed token accounting or request counts")
        stats = summarize(groups, FIELDS_W)
        names = summarize(groups, FIELDS_W, NAMES)
        result = dict(stats, second=total, decisions=decisions, styles=styles,
                      named_only=names["totals"][NAMES], named_effect=names["paired"])
        if scored:
            w = stats["totals"][NEW]
            if [w[k] for k in ("ok", "n", "stale_bad", "stale_n")] != meta[tag]["expected"]:
                raise ValueError("Inconsistent answer counts")
            result["paired"].update(summarize(groups, {k: FIELDS[k] for k in ("overall", "smr", "cfa")})["paired"])
        out[tag] = result
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--writes-only", action="store_true")
    mode.add_argument("--export", action="store_true")
    mode.add_argument("--check-runs", action="store_true")
    args = parser.parse_args()
    archive = "recovery.jsonl.xz"
    if args.export or args.writes_only:
        packet = bundle(args.writes_only)
    else:
        packet = load_trace(EVIDENCE / archive)
        if args.check_runs and packet != bundle(False):
            raise ValueError("Raw predictions and recovery evidence differ")
    results = evaluate(packet)
    if args.export or args.writes_only:
        STATS.mkdir(exist_ok=True)
        path = STATS / ("recovery_writes.json" if args.writes_only else "recovery.json")
        path.write_text(json.dumps(results, indent=2)+"\n")
        if args.export:
            archive_trace(packet, STATS / archive)
    elif results != json.loads((EVIDENCE/"recovery.json").read_text()):
        raise ValueError("Recovery comparisons did not reproduce")
    for tag, result in results.items():
        print(tag, result["second"], result["paired"]["fir_"+NEVER], result["paired"]["spurious_"+NEVER])


if __name__ == "__main__":
    main()
