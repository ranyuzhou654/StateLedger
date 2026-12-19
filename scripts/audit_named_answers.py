"""Validate the two-attribute reader against turn-level logs, inputs and paired judgments."""
import argparse
import json
from collections import Counter

from scripts.audit_recovery import (EVIDENCE, FIELDS, NAMES, NEVER, NEW, ROOT, SL, STATS,
                                    USE, archive_trace, fingerprint, lines, load_trace,
                                    recount, replay, summarize)
from scripts.run_named_answers import METHOD, TAGS, expected_hash, folder, settings
from scripts.trace_extras import slim

ARCHIVE = "named-answers.jsonl.xz"
REPORT = "named-answers.json"


def collect() -> list:
    meta, rows = {}, []
    for tag in TAGS:
        run = folder(tag)
        usage = json.loads((run/"usage_summary.json").read_text())[METHOD]
        report = json.loads((run/"eval_summary.json").read_text())
        info = report["methods"][METHOD]
        if (info["usage"] != usage or report["data"] != f"data/ledgerdial/{tag}.jsonl"
                or report["n_dialogues"] != 60 or report["n_probes"] != info["overall_n"]):
            raise ValueError("Changed sample or usage in the evaluation")
        meta[tag] = dict(config=json.loads((run/"config.json").read_text()),
                         judge=report["judge"]["model"], usage=usage,
                         expected=[info[k] for k in ("overall_ok", "overall_n", "smr_bad", "smr_n")])
        answers = lines(run / f"answers_{METHOD}.jsonl")
        judged = lines(run / f"judged_{METHOD}.jsonl")
        source = lines(ROOT / report["data"])
        it = iter(zip(answers, judged, strict=True))
        for d, store in zip(source, lines(run/"stores.jsonl"), strict=True):
            packed = {}
            for p in d["probes"]:
                pred, g = next(it)
                if (pred["dialogue"] != d["id"] or pred["style"] != d["style"] or pred["method"] != METHOD
                        or pred["probe"] != p["id"] or p["id"] in packed
                        or any(g[k] != v for k, v in pred.items())
                        or any(g[k] != p[k] for k in ("type", "slot", "gold", "stale", "wrong"))):
                    raise ValueError("Unpaired grade, prediction or reference")
                packed[p["id"]] = {**slim(g), **{k: pred[k] for k in ("request_sha256", *USE[1:])}}
            rows.append(dict(tag=tag, store=store, answers=packed))
        if next(it, None) is not None:
            raise ValueError("Unexpected additional answers")
    return [meta, *rows]


def contrast(p: dict, x: dict, last: int, named: dict, retry: dict, grades: dict, counts: dict) -> None:
    key = expected_hash(named, p, last)
    if key != x["request_sha256"]:
        raise ValueError("Restricted reader did not receive the reconstructed evidence")
    same = key == expected_hash(retry, p, last)
    answer = slim(x)
    counts[NAMES].update(recount(p, answer))
    counts[NAMES].update(input_changes=int(not same))
    for m, raw in grades.items():
        original = slim(raw)
        changed = original["answer"] != answer["answer"]
        if m == NEW and same and changed:
            raise ValueError("Changed answer to an identical cached request")
        if not changed and original != answer:
            raise ValueError("Different judgments for the same answer")
        counts[m].update(recount(p, original))
        counts[m].update(changed=int(changed), fixed=int(answer["correct"] and not original["correct"]),
                         broken=int(not answer["correct"] and original["correct"]))


def evaluate(packet: list) -> dict:
    meta, *rows = packet
    primary = load_trace(EVIDENCE/"primary-trace.jsonl.xz")
    _, *logs = load_trace(EVIDENCE/"recovery.jsonl.xz")
    if set(meta) != set(TAGS) or len(rows) != 120:
        raise ValueError("Unexpected sample coverage")
    results = {}
    for tag in TAGS:
        cfg = meta[tag]
        if cfg["config"] != settings(tag) or cfg["judge"] != "gemini-3.1-flash-lite":
            raise ValueError("Changed protocol or judge")
        src = lines(ROOT/f"data/ledgerdial/{tag}.jsonl")
        groups, usage = [], {"write": Counter(), "read": Counter()}
        for d, t, r, u in zip(src, (a for a in primary if a["split"] == tag),
                              (a for a in logs if a["tag"] == tag),
                              (a for a in rows if a["tag"] == tag), strict=True):
            base = dict(id=t["id"], usage=t["usage"], stores={SL: t["records"], NEVER: t["others"][NEVER]})
            retry, named, _, _ = replay(d, r, base)
            store = dict(dialogue=d["id"], versions=fingerprint(named),
                         write={k: r["usage"]["write"][k] for k in USE})
            if store != u["store"] or set(u["answers"]) != {p["id"] for p in d["probes"]}:
                raise ValueError("Changed two-attribute store, usage or probe set")
            usage["write"].update(store["write"])
            counts = {m: Counter() for m in (SL, NEVER, NEW, NAMES)}
            for p, q in zip(d["probes"], t["questions"], strict=True):
                if p["id"] != q["id"]:
                    raise ValueError("Changed probe order")
                x = u["answers"][p["id"]]
                usage["read"].update(calls=1, **{k: x[k] for k in USE[1:]})
                grades = {m: q["answers"][m] for m in (SL, NEVER)}
                contrast(p, x, d["turns"][-1]["turn"], named, retry,
                         {**grades, NEW: r["answers"][p["id"]]}, counts)
            groups.append(counts)
        for cost in usage.values():
            cost["cached_calls"] = cost["calls"]
        results[tag] = summarize(groups, {k: FIELDS[k] for k in ("overall", "smr", "cfa")}, NAMES)
        total = results[tag]["totals"][NAMES]
        if cfg["usage"] != usage or cfg["expected"] != [total[k] for k in ("ok", "n", "stale_bad", "stale_n")]:
            raise ValueError("Stored totals do not match the turn logs")
        results[tag]["usage"] = usage
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--export", action="store_true")
    mode.add_argument("--check-runs", action="store_true")
    args = parser.parse_args()
    packet = collect() if args.export else load_trace(EVIDENCE/ARCHIVE)
    if args.check_runs and packet != collect():
        raise ValueError("Raw predictions and two-attribute evidence differ")
    results = evaluate(packet)
    if args.export:
        STATS.mkdir(exist_ok=True)
        archive_trace(packet, STATS/ARCHIVE)
        (STATS/REPORT).write_text(json.dumps(results, indent=2)+"\n")
    elif results != json.loads((EVIDENCE/REPORT).read_text()):
        raise ValueError("Two-attribute analysis did not reproduce")
    for tag, info in results.items():
        print(tag, info["totals"][NAMES], info["paired"]["overall_"+NEW])


if __name__ == "__main__":
    main()
