"""Vary one event field visible to the frozen four-action controller, with M1 held fixed."""
import argparse
import hashlib
import json
from pathlib import Path

from stateledger import llm
from stateledger.mlx_batch import MLXBatchEngine
from stateledger.replay import CacheReplay

ROOT = Path(__file__).resolve().parents[1]
NOTE = (ROOT / "prompts/b3_candidate_note.txt").read_text()
FIELDS = ("entity", "slot", "value", "old_value", "polarity")


def show_candidates(message: list, events: list, typed: bool) -> list:
    fields = FIELDS + (("utterance_type",) if typed else ())
    data = json.loads(message[1]["content"])
    data["candidate_mentions"] = [{k: e.get(k) for k in fields} for e in events]
    return [dict(message[0], content=message[0]["content"] + "\n" + NOTE),
            dict(message[1], content=json.dumps(data, ensure_ascii=False))]


class ControllerInput:
    """Inject candidates just before B3 writes. Its controller, execution code and reader stay fixed."""

    def __init__(self, engine: MLXBatchEngine, mentions: dict, typed: bool):
        self.engine = engine
        self.mentions = mentions
        self.typed = typed

    def chat_json_batch(self, messages: list, max_tokens: int) -> list:
        requests, costs = [], []
        for msg in messages:
            data = json.loads(msg[1]["content"])
            events, records = self.mentions[data["turn"], data["date"], data["user_message"]]
            requests.append(show_candidates(msg, events, self.typed))
            costs.append(records)
        updates = self.engine.chat_json_batch(requests, max_tokens=max_tokens)
        return [(obj, prior + recs) for prior, (obj, recs) in zip(costs, updates, strict=True)]

    def chat_batch(self, messages: list, max_tokens: int, json_mode: bool) -> list:
        return self.engine.chat_batch(messages, max_tokens=max_tokens, json_mode=json_mode)


def main():
    from run_ledgerdial_batch import _aggregate_usage, _extract_all_turns, run_llm_free

    ap = argparse.ArgumentParser()
    ap.add_argument("split", choices=("test", "replication", "dev"))
    ap.add_argument("--batch-size", type=int, default=12)
    ap.add_argument("--check", action="store_true", help="Only validate frozen inputs and unmodified B3 replay")
    args = ap.parse_args()
    run = ROOT / f"results/ledgerdial_{args.split}"
    out = run.with_name(f"{run.name}_operations")
    out.mkdir(exist_ok=True)
    config = json.loads((run / "config.json").read_text())
    data = ROOT / config["data"]
    if hashlib.sha256(data.read_bytes()).hexdigest() != config["data_sha256"]:
        raise ValueError("Input differs from original")
    ds = list(map(json.loads, data.read_text().splitlines()))
    replay = CacheReplay(config["backbone"]["model"])
    candidates, m1_costs = _extract_all_turns(ds, replay)
    mentions = {}
    for d, batches, calls in zip(ds, candidates, m1_costs, strict=True):
        for t, events, records in zip(d["turns"], batches, calls, strict=True):
            key = t["turn"], t["time"], t["user"]
            if mentions.setdefault(key, (events, records))[0] != events:
                raise ValueError("Same extractor input returned different events")
    original = run_llm_free(ds, replay)
    traces = list(map(json.loads, (run / "traces_llm_free.jsonl").read_text().splitlines()))
    expected = list(map(json.loads, (run / "answers_llm_free.jsonl").read_text().splitlines()))
    if (any((r["dialogue"], r["records"]) != (t["dialogue"], t["records"])
            for r, t in zip(original, traces, strict=True)) or [a for r in original for a in r["answers"]] != expected):
        raise ValueError("Control replay disagrees with saved B3")
    print(f"Verified {len(ds)} B3 histories, {len(expected)} answers and {len(mentions)} distinct M1 inputs.")
    if args.check:
        return
    modes = {"ops_values": False, "ops_types": True}
    config.update(methods=list(modes), shared_fields=FIELDS, added_field="utterance_type", source_run=run.name)
    config["backbone"]["batch_size"] = args.batch_size
    llm._atomic_write(out / "config.json", json.dumps(config, indent=2) + "\n")
    engine = MLXBatchEngine(config["backbone"]["model"], batch_size=args.batch_size)
    usage = {}
    for name, typed in modes.items():
        rows = run_llm_free(ds, ControllerInput(engine, mentions, typed))
        answers = [dict(a, method=name) for r in rows for a in r["answers"]]
        traces = [dict({k: v for k, v in r.items() if k != "answers"}, method=name) for r in rows]
        for prefix, values in (("answers", answers), ("traces", traces)):
            llm._atomic_write(out / f"{prefix}_{name}.jsonl", "".join(json.dumps(v, ensure_ascii=False) + "\n" for v in values))
        usage[name] = _aggregate_usage(rows)
        print(name, usage[name]["write"]["calls"], usage[name]["read"]["calls"])
    llm._atomic_write(out / "usage_summary.json", json.dumps(usage, indent=2) + "\n")


if __name__ == "__main__":
    main()
