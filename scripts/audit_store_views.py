"""Recount the four views, pairing every contrast within the same histories."""
import argparse
import json
import random
from collections import Counter

from scripts.audit_question_mix import GROUPS
from scripts.replay_diagnostics import recount
from scripts.run_store_views import METHODS, ROOT, RUN, SOURCE, TRACE, cost, settings
from scripts.verify_report import EVIDENCE, limits, paired
from stateledger.ledgerdial.explorer import archive_trace, load_trace

OUT = ROOT / "results/final_analysis"
FLAGS = ("correct", "used_stale", "used_wrong")
FAMILIES = {t: name for name, types in GROUPS.items() for t in types}
METRICS = {"overall": ("ok", "n"), "smr": ("stale_bad", "stale_n"), "time": ("time_ok", "time_n"),
           "rest": ("rest_ok", "rest_n")}
COMPARISONS = {"fixed_open_active": ("fixed_active", "open_active"), "fixed_open_all": ("fixed_all", "open_all"),
               "fixed_history": ("fixed_all", "fixed_active"), "open_history": ("open_all", "open_active")}


def bundle() -> list:
    report = json.loads((RUN / "eval_summary.json").read_text())
    meta = dict(config=json.loads((RUN / "config.json").read_text()), judge=report["judge"]["model"],
                usage=json.loads((RUN / "usage_summary.json").read_text()), expected={})
    states = json.loads((RUN / "ledgers.json").read_text())
    rows = [dict(state=s, answers={m: [] for m in METHODS}) for s in states]
    by_id = {r["state"]["uid"]: r for r in rows}
    for m in METHODS:
        info = report["methods"][m]
        if meta["usage"][m] != info["usage"]:
            raise ValueError("Usage changed after grading")
        meta["expected"][m] = [info[k] for k in ("overall_ok", "overall_n", "smr_bad", "smr_n")]
        raw = load_jsonl(RUN / f"answers_{m}.jsonl")
        graded = load_jsonl(RUN / f"judged_{m}.jsonl")
        for a, g in zip(raw, graded, strict=True):
            if any(g[k] != v for k, v in a.items()):
                raise ValueError("Prediction and grade differ")
            by_id[a["dialogue"]]["answers"][m].append({k: v for k, v in g.items() if k != "reason"})
    return [meta, *rows]


def load_jsonl(path) -> list:
    return list(map(json.loads, path.read_text().splitlines()))


def record_grade(p: dict, row: dict, seen: dict) -> Counter:
    flags = tuple(row[k] for k in FLAGS)
    if not row["answer"].strip() or seen.setdefault(row["answer"], flags) != flags:
        raise ValueError("Empty response or inconsistent verdict on identical responses")
    c = recount(p, row)
    family = FAMILIES[p["type"]]
    for group in ([family] if family == "time" else [family, "rest"]):
        c[group+"_ok"] += c["ok"]
        c[group+"_n"] += 1
    return c


def measure(sample: list, bootstrap: list, metric: str) -> dict:
    num, den = METRICS[metric]
    n = [r[METHODS[0]][den] for r in sample]
    if any([r[m][den] for r in sample] != n for m in METHODS):
        raise ValueError("Unpaired denominators")
    cols = {m: [r[m][num] for r in sample] for m in METHODS}
    results = {k: paired(cols[a], cols[b], n, bootstrap) for k, (a, b) in COMPARISONS.items()}
    # Use the very same history draws in both increments.
    change = [(fa - fc) - (oa - oc) for fc, fa, oc, oa in zip(*(cols[m] for m in METHODS), strict=True)]
    lo, hi = limits(change, n, bootstrap)
    results["interaction"] = dict(den=sum(n), pp=f"{100*sum(change)/sum(n):.3f}", lo=f"{lo:.3f}", hi=f"{hi:.3f}")
    return results


def evaluate(packet: list) -> dict:
    meta, *rows = packet
    if meta["config"] != settings() or meta["judge"] != "gemini-3.1-flash-lite" or len(rows) != 60:
        raise ValueError("Changed replication inputs or models")
    histories = load_jsonl(SOURCE)
    primary = [d for d in load_trace(TRACE) if d["split"] == "replication"]
    used = {"fixed": cost([d["usage"]["stateledger"]["write"] for d in primary]),
            "open": cost([r["state"]["write"] for r in rows])}
    counts, audit = [], Counter()
    unchanged = Counter()
    for d, t, row in zip(histories, primary, rows, strict=True):
        state, answers = row["state"], row["answers"]
        diary = state["audit"]
        versions = [v for records in state["ledger"].values() for v in records]
        if not (d["id"] == t["id"] == state["uid"] and len(d["turns"]) == diary["sessions"]
                and diary["written"] == len(versions) and diary["active"] == sum(v["status"] == "active" for v in versions)
                and state["write"]["calls"] == diary["sessions"]+diary["retries"]):
            raise ValueError("Invalid extracted history")
        for v in versions:
            if not 1 <= v["session"] <= len(d["turns"]) or v["date"] != d["turns"][v["session"]-1]["time"]:
                raise ValueError("Invalid source session")
        audit.update(diary)
        if set(answers) != set(METHODS) or not all(len(v) == len(d["probes"]) for v in answers.values()):
            raise ValueError("Unbalanced views")
        scores = {m: Counter() for m in METHODS}
        for i, (p, old) in enumerate(zip(d["probes"], t["questions"], strict=True)):
            if old["id"] != p["id"] or old["question"] != p["question"]:
                raise ValueError("Unexpected question")
            seen = {v["answer"]: tuple(v[k] for k in FLAGS) for v in old["answers"].values()}
            for m in METHODS:
                a = answers[m][i]
                if (a["probe"] != p["id"] or a["method"] != m or a["dialogue"] != d["id"] or a["style"] != d["style"]
                        or any(a[k] != p[k] for k in ("type", "slot", "gold", "stale", "wrong"))
                        or len(a["request_sha256"]) != 64 or min(a["input_tokens"], a["output_tokens"]) <= 0):
                    raise ValueError("Incorrect probe, context key or token count")
                scores[m].update(record_grade(p, a, seen))
                scores[m].update(prompt_tokens=a["input_tokens"], completion_tokens=a["output_tokens"],
                                 calls=1, capped=int(a["output_tokens"] >= meta["config"]["read_limit"]))
            for name, (a, b) in COMPARISONS.items():
                if answers[a][i]["request_sha256"] == answers[b][i]["request_sha256"]:
                    unchanged[name] += 1
                    if answers[a][i]["answer"] != answers[b][i]["answer"]:
                        raise ValueError("Different answers to identical cached requests")
        counts.append(scores)
    totals = {m: sum((r[m] for r in counts), Counter()) for m in METHODS}
    for m, row in totals.items():
        if (meta["expected"][m] != [row[k] for k in ("ok", "n", "stale_bad", "stale_n")]
                or meta["usage"][m] != dict(write=used[m.split("_")[0]], read=cost([row]))
                or (row["n"], row["stale_n"], row["time_n"], row["rest_n"]) != (784, 394, 220, 564)):
            raise ValueError("Unreconciled scores or costs")
    rng = random.Random(0)
    draws = [rng.choices(range(len(rows)), k=len(rows)) for _ in range(10_000)]
    return dict(audit=audit, totals=totals, usage=meta["usage"], identical=unchanged,
                effects={k: measure(counts, draws, k) for k in METRICS})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true")
    parser.add_argument("--check-runs", action="store_true")
    args = parser.parse_args()
    if args.export:
        packet = bundle()
    else:
        packet = load_trace(EVIDENCE / "views.jsonl.xz")
        if args.check_runs and packet != bundle():
            raise ValueError("Archived views no longer match original runs")
    result = evaluate(packet)
    if args.export:
        OUT.mkdir(exist_ok=True, parents=True)
        archive_trace(packet, OUT / "views.jsonl.xz")
        (OUT / "views.json").write_text(json.dumps(result, indent=2)+"\n")
    elif json.loads((EVIDENCE / "views.json").read_text()) != result:
        raise ValueError("Unreconciled store view results")
    for m, row in result["totals"].items():
        print(m, "ok / time / rest / stale / capped", *(row[k] for k in ("ok", "time_ok", "rest_ok", "stale_bad", "capped")))
    for metric, effects in result["effects"].items():
        print(metric, ", ".join(f"{name} {v['pp']} [{v['lo']},{v['hi']}]" for name, v in effects.items()))


if __name__ == "__main__":
    main()
