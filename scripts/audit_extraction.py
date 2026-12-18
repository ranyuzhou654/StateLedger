"""Audit the frozen extraction cache, trigger denominators and a gold-event executor replay."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from stateledger import llm
from stateledger.ledger import FactLedger, audit_ledger_dialogue, values_match
from stateledger.ledgerdial.diagnostics import assertion_only, gate_outcomes, value_ablation
from stateledger.mlx_batch import MLXBatchEngine
from run_ledgerdial_batch import _extract_all_turns, run_stateledger_variant

ROOT = Path(__file__).resolve().parents[1]


class CacheReplay(MLXBatchEngine):
    """Reuse the runner's serialization and JSON handling, but fail closed on a cache miss."""

    def __init__(self, model_id: str):
        self.model_id = model_id
        self.batch_size = 1
        self.adjudications = []

    def _tokenize(self, messages: list) -> list:
        raise FileNotFoundError("Prediction is absent from the MLX cache, replay stopped")

    def chat_json_batch(self, batch_messages: list, max_tokens: int = 512) -> list:
        for messages in batch_messages:
            payload = json.loads(messages[1]["content"])
            if "candidate_event" in payload:
                self.adjudications.append(payload)
        return super().chat_json_batch(batch_messages, max_tokens)


def oracle_replay(d: dict) -> Counter:
    oracle = FactLedger()
    for e in d["events"]:
        event = dict(e, utterance_type=e["type"])
        if e["type"] == "correction":
            event.update(old_value=e["value"], value=e["new_value"])
        if e["type"] == "late_update":
            event["effective_date"] = e["valid_from"]
        if e["type"] == "historical":
            event["year"] = int(e["valid_from"][:4])
        oracle.apply_event(event, e["turn"], e["time"])
    totals = Counter(audit_ledger_dialogue(d, oracle.user_records_by_slot()))
    for p in d["probes"]:
        evidence = oracle.read_evidence(p["question"])
        totals["probes"] += 1
        totals["value_exact"] += int(evidence["resolved_value"] == p["gold"])
    return totals


def diagnose(p: dict, records: dict, candidates: list, gold_records: list, resolved: str) -> str:
    """Classify observable discrepancies, without inferring that a stage alone caused an error."""
    slot = p["slot"]
    if values_match(resolved, p["gold"], slot):
        return "matched_value"
    if p["type"] == "as_of" and any(v["status"] != "retracted" and values_match(v["value"], p["gold"], slot)
                                    for v in records.get(slot, [])):
        return "date_with_value_in_store"
    sources = [v["source_turn"] for v in gold_records if v["status"] != "retracted" and v["value"] == p["gold"]]
    if len(sources) == 1:
        events = candidates[sources[0]]
        if not events:
            return "no_tracked_event_at_source"
        if not any(e["slot"] == slot and e.get("entity") == "user" for e in events):
            return "missing_user_slot_at_source"
    return "other_state_or_read_mismatch"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=("test", "replication", "dev"))
    args = parser.parse_args()
    run = ROOT / f"results/ledgerdial_{args.split}"
    config = json.loads((run / "config.json").read_text())
    dialogues = list(map(json.loads, (ROOT / config["data"]).read_text().splitlines()))
    traces = list(map(json.loads, (run / "traces_stateledger.jsonl").read_text().splitlines()))
    controls = {m: {row["dialogue"]: row for row in map(
        json.loads, (run / f"traces_stateledger_{m}.jsonl").read_text().splitlines())}
        for m in ("never", "always")}
    judged = {r["probe"]: r for r in map(json.loads, (run / "judged_stateledger.jsonl").read_text().splitlines())}
    engine = CacheReplay(config["backbone"]["model"])
    events, recs = _extract_all_turns(dialogues, engine)
    # One dialogue at a time retains the identity of turns with more than one candidate.
    support, counts, oracle = defaultdict(Counter), Counter(), Counter()
    stages, errors, gate = defaultdict(Counter), [], Counter()
    ablations, by_dialogue = defaultdict(Counter), {}
    for i, (d, trace) in enumerate(zip(dialogues, traces, strict=True)):
        engine.adjudications.clear()
        replay, = run_stateledger_variant([d], "selective", engine, [events[i]], [recs[i]])
        if trace["dialogue"] != d["id"] or trace["records"] != replay["records"]:
            raise ValueError(f"Ledger replay mismatch in {d['id']}")
        reviewed = {r["turn"] for r in engine.adjudications}
        policies = {m: rows[d["id"]] for m, rows in controls.items()}
        policies["selective"] = trace
        effects = gate_outcomes(d, {m: row["records"] for m, row in policies.items()}, reviewed)
        for m, row in policies.items():
            if effects[f"{m}_missed_updates"] != row["ledger_audit"].get("missed_updates", 0):
                raise ValueError(f"Policy trace mismatch: {m}/{d['id']}")
        gate.update(effects)
        ablated = assertion_only(d["turns"], events[i])
        by_dialogue[d["id"]] = value_ablation(d, {"never": policies["never"]["records"],
                                                  "assertion_only": ablated})
        for name, outcomes in by_dialogue[d["id"]].items():
            ablations[name].update(outcomes)
        counts["triggered_turns"] += len(reviewed)
        counts["triggered_events"] += len(engine.adjudications)
        oracle.update(oracle_replay(d))
        for e, group in zip(d["events"], events[i], strict=True):
            counts["candidate_turns"] += bool(group)
            counts["candidate_events"] += len(group)
            if e["type"] == "assertion":
                c = support[d["style"]]
                c["assertions"] += 1
                c["target_slot"] += int(any(v["slot"] == e["slot"] and v.get("entity") == "user" for v in group))
                c["no_event"] += int(not group)
        ledger = FactLedger()
        ledger.records = {f"user|{s}": vs for s, vs in trace["records"].items()}
        for p, actual in zip(d["probes"], replay["answers"], strict=True):
            row = judged[p["id"]]
            counts["same_answer"] += int(actual["answer"] == row["answer"])
            if row["correct"]:
                continue
            value = ledger.read_evidence(p["question"])["resolved_value"]
            stage = diagnose(p, trace["records"], events[i], d["ledger"][f"user|{p['slot']}"], value)
            stages[d["style"]][stage] += 1
            errors.append(dict(probe=p["id"], gold=p["gold"], resolved=value, stage=stage))
    usage = json.loads((run / "usage_summary.json").read_text())
    if (len(judged) != counts["same_answer"] or
            usage["stateledger"]["adjudicator"]["triggers"] != counts["triggered_events"] or
            usage["stateledger_always"]["adjudicator"]["triggers"] != counts["candidate_events"]):
        raise ValueError("Cached replay did not reproduce the original system")
    out = dict(replay=counts, gate=gate, assertion_detection=support, oracle=oracle, stages=stages)
    print(json.dumps(out, indent=2))
    out["ablations"] = ablations
    out["ablations_by_dialogue"] = by_dialogue
    out["errors"] = errors
    path = ROOT / "results/final_analysis"
    path.mkdir(exist_ok=True)
    (path / f"{args.split}_extraction.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
