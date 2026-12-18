"""Evaluate the empty-slot fallback from immutable Qwen caches, without any new sampling."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from analyze_ledgerdial import (NEVER, SL, dialogue_counts, digest, index_rows, paired, read_method, resamples)
from stateledger.replay import CacheReplay
from stateledger import llm
from stateledger.guarded_read import guarded_messages
from stateledger.ledger import FactLedger

ROOT = Path(__file__).resolve().parents[1]


def predict(ds: dict, traces: dict, model: str) -> tuple:
    requests, decisions = [], {}
    for d, dialogue in ds.items():
        ledger = FactLedger()
        ledger.records = {f"user|{s}": vs for s, vs in traces[d]["records"].items()}
        for p in dialogue["probes"]:
            route, messages = guarded_messages(ledger, p["question"], dialogue["turns"])
            decisions[p["id"]] = route
            requests.append(messages)
    results = CacheReplay(model).chat_batch(requests, max_tokens=160, json_mode=False)
    return decisions, dict(zip(decisions, results, strict=True))


def summarize(ds: dict, run: Path, method: str, decisions: dict, results: dict) -> tuple:
    # Compare predictions to the actual saved answer before reusing its frozen verdict.
    base, _ = read_method(run, method, ds)
    full, _ = read_method(run, "full_context", ds)
    selected = {}
    for q, route in decisions.items():
        verdict = full[q] if route == "full_context" else base[q]
        if results[q]["text"].strip() != verdict["answer"]:
            raise ValueError(f"Prediction changed on replay for {q}")
        selected[q] = dict(verdict, method=method + "_guard", route=route)
    counts, controls, totals = [], [], Counter()
    for d in sorted(ds):
        row = dialogue_counts(ds[d], selected, None, method)
        old = dialogue_counts(ds[d], base, None, method)
        for p in ds[d]["probes"]:
            q = p["id"]
            if decisions[q] == "full_context":
                row["routed"] += 1
                row["gained"] += int(selected[q]["correct"] and not base[q]["correct"])
                row["lost"] += int(not selected[q]["correct"] and base[q]["correct"])
                row["target_unknown"] += int(p["gold"] == "UNKNOWN")
                row["fallback_correct"] += int(selected[q]["correct"])
        counts.append(row)
        controls.append(old)
        totals.update(row)
    idx = resamples(len(ds))
    deltas = {key: paired(counts, controls, key, idx) for key in ("overall", "cfa", "smr", "pro", "wrong")}
    usage = json.loads((run / "usage_summary.json").read_text())[method]
    usage["read"] = llm.sum_usage(list(results.values()))
    table = [dict(dialogue=d, style=ds[d]["style"], method=method, **c) for d, c in zip(sorted(ds), counts)]
    return dict(totals=totals, paired=deltas, usage=usage), selected, table


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=("dev", "test", "replication"))
    args = parser.parse_args()
    run = ROOT / f"results/ledgerdial_{args.split}"
    out = run.with_name(f"{run.name}_guard")
    out.mkdir(exist_ok=True)
    config = json.loads((run / "config.json").read_text())
    data = ROOT / config["data"]
    if digest(data) != config["data_sha256"]:
        raise ValueError("Changed input")
    ds = index_rows(data, "id")
    config.update(source_run=str(run.relative_to(ROOT)), methods=[SL, NEVER],
                  policy="M3 UNKNOWN + recognized slot + empty user history for slot",
                  judge=json.loads((run / "eval_summary.json").read_text())["judge"]["model"],
                  costs="Original writer plus one routed generation per question. Read cache replay.")
    (out / "config.json").write_text(json.dumps(config, indent=2) + "\n")
    summaries, rows = {}, []
    for m in config["methods"]:
        traces = index_rows(run / f"traces_{m}.jsonl", "dialogue")
        decisions, results = predict(ds, traces, config["backbone"]["model"])
        report, judged, table = summarize(ds, run, m, decisions, results)
        summaries[m] = report
        rows.extend(table)
        (out / f"judged_{m}_guard.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n"
                                                           for r in judged.values()))
        print(args.split, m, report["paired"]["overall"], report["totals"]["routed"])
    (out / "summary.json").write_text(json.dumps(summaries, indent=2) + "\n")
    with (out / "dialogues.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for r in rows for k in r)), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
