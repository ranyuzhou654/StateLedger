"""Re-read empty extractions on the Never path, keeping the original M1 and M3."""
import argparse
import json
from collections import Counter
from unittest.mock import patch

from scripts.run_ledgerdial_batch import _aggregate_usage, _extract_all_turns, run_stateledger_variant
from scripts.run_writer_trial import PHI, QWEN, REVISION, ROOT, WEIGHTS, sha, verify_model
from stateledger import llm, recovery
from stateledger.ledger import FactLedger
from stateledger.ledgerdial.explorer import load_trace
from stateledger.memory import build_memory
from stateledger.mlx_batch import MLXBatchEngine
from stateledger.replay import CacheReplay

METHOD = "stateledger_recover"
NEVER = "stateledger_never"


def fill(histories: list, grid: list, records: list, reference: list, engine) -> tuple:
    requests = [recovery.messages(t["user"]) for d, group in zip(histories, grid, strict=True)
                for t, events in zip(d["turns"], group, strict=True) if not events]
    replies = engine.chat_json_batch(requests, max_tokens=recovery.LIMIT)
    if len(requests) != len(replies):
        raise ValueError("Unpaired second reads")
    results = iter(replies)
    checks = []
    for d, events, costs, baseline in zip(histories, grid, records, reference, strict=True):
        raw, trial = FactLedger(), FactLedger()
        log = dict(id=d["id"], candidates=list(events), second=[])
        for t, first, usage in zip(d["turns"], events, costs, strict=True):
            i, text = t["turn"], t["user"]
            if first:
                for event in first:
                    for book in (raw, trial):
                        book.apply_event(event, i, t["time"], text)
            else:
                obj, calls = next(results)
                event, decision = recovery.proposal(trial, text, obj)
                usage.extend(calls)
                if event:
                    events[i] = [event]
                    trial.apply_event(event, i, t["time"], text)
                at_limit = sum(c["usage"]["completion_tokens"] >= recovery.LIMIT for c in calls)
                log["second"].append(dict(turn=i, response=obj, decision=decision, at_limit=at_limit,
                                          usage=[c["usage"] for c in calls]))
        if baseline != (d["id"], raw.user_records_by_slot()):
            raise ValueError("Original M1 does not reproduce Never")
        checks.append(log)
    return checks, Counter(x["decision"] for item in checks for x in item["second"])


def check_public(histories: list, model: str, rows: list) -> None:
    """Run every turn sequentially without network or generation, including the optional path."""
    with patch.object(llm, "_client", side_effect=SystemExit("Cache miss in recovery trial")):
        for d, result in zip(histories, rows, strict=True):
            mem = build_memory(METHOD, {"model": model})
            for t in d["turns"]:
                mem.ingest(t["turn"], t["time"], t["user"], t["assistant"])
            answers = mem.answer_all([p["question"] for p in d["probes"]])
            if mem.export_records() != result["records"] or answers != [a["answer"] for a in result["answers"]]:
                raise ValueError("Recovery API disagrees with batch trial")
            for side, counts in mem.usage().items():
                for name, n in counts.items():
                    if name not in ("latency", "cached_calls") and n != result["usage"][side][name]:
                        raise ValueError(f"Request accounting changed for {d['id']}/{side}/{name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", choices=["dev", "test", "replication", "phi"])
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    phi = args.sample == "phi"
    split = "replication" if phi else args.sample
    source = ROOT / f"data/ledgerdial/{split}.jsonl"
    original = ROOT / f"results/ledgerdial_{args.sample}"
    meta = json.loads((original / "config.json").read_text())
    if sha(source) != meta["data_sha256"]:
        raise ValueError("Changed dialogue data")
    histories = list(map(json.loads, source.read_text().splitlines()))
    if phi:
        reference = [(x["id"], x["stores"][NEVER]) for x in load_trace(original/"writers.jsonl.xz")]
        histories = [dict(d, probes=[]) for d in histories]
    else:
        reference = [(x["dialogue"], x["records"]) for x in map(json.loads, (original/f"traces_{NEVER}.jsonl").read_text().splitlines())]
    model = f"{PHI}@{REVISION}" if phi else QWEN
    config = dict(data=f"data/ledgerdial/{split}.jsonl", data_sha256=sha(source), model=model, methods=[METHOD],
                  prompts={p: sha(ROOT / "prompts" / p) for p in ["sl_extract.txt", "sl_recover.txt", "sl_answer.txt"]},
                  batch_size=12, temperature=0, first_limit=512, second_limit=recovery.LIMIT, read_limit=0 if phi else 160)
    out = ROOT / f"results/ledgerdial_{args.sample}_recovery"
    out.mkdir(parents=True, exist_ok=True)
    path = out / "config.json"
    if args.replay or path.exists():
        if json.loads(path.read_text()) != config:
            raise ValueError("Trial configuration changed")
    elif not args.replay:
        llm._atomic_write(path, json.dumps(config, indent=2)+"\n")

    cached = CacheReplay(model)
    grid, records = _extract_all_turns(histories, cached)
    if args.replay:
        engine = cached
    else:
        import mlx.core as mx
        mx.set_cache_limit(512 * 1024**2)
        if phi:
            verify_model(False)
        engine = MLXBatchEngine(str(WEIGHTS) if phi else model, batch_size=12)
        engine.model_id = model
    logs, decisions = fill(histories, grid, records, reference, engine)
    rows = run_stateledger_variant(histories, "never", engine, grid, records)
    check_public(histories, model, rows)
    traces = [dict({k: v for k, v in row.items() if k != "answers"}, method=METHOD) for row in rows]
    answers = [dict(a, method=METHOD) for row in rows for a in row["answers"]]
    if len(answers) != sum(len(d["probes"]) for d in histories) or any(not a["answer"] for a in answers):
        raise ValueError("Incomplete answers")
    for prefix, contents in (("traces", traces), ("answers", answers), ("decisions", logs)):
        if not contents:
            continue
        dst = out / f"{prefix}_{METHOD}.jsonl"
        if args.replay:
            for old, cur in zip(map(json.loads, dst.read_text().splitlines()), contents, strict=True):
                if prefix == "traces":
                    for side, values in old["usage"].items():
                        for field in ("cached_calls", "latency"):
                            values[field] = cur["usage"][side][field]
                if old != cur:
                    raise ValueError(f"Changed {prefix} in second read")
        else:
            llm._atomic_write(dst, "".join(json.dumps(v, ensure_ascii=False)+"\n" for v in contents))
    result = {METHOD: _aggregate_usage(rows), "decisions": decisions}
    if not args.replay:
        llm._atomic_write(out / "usage_summary.json", json.dumps(result, indent=2)+"\n")
    print(args.sample, "replay" if args.replay else "run", len(histories), "histories,", len(answers), "answers")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
